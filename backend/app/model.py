"""Risk models: one model for all weeks, trained on the 2013 presentations only."""

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.model_selection import GroupKFold, cross_val_predict
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from app.features import Tables, build_features

TRAIN_YEAR, TEST_YEAR = "2013", "2014"
AT_RISK = ("Fail", "Withdrawn")
SEED = 401

# Fixed directions for boosting: with everything else equal, more missing work can never lower the risk and a
# better score can never raise it. This keeps single predictions easy to defend.
RAISES_RISK = [
    "days_since_active",
    "inactive_weeks_share",
    "missing_rate",
    "missing_count",
    "missing_weight",
    "last_missing",
    "late_rate",
]
LOWERS_RISK = [
    "active_days_last_week",
    "active_days_recent",
    "active_days_average",
    "active_days_week_before",
    "active_days_rank",
    "activity_rank",
    "handed_in_ahead",
    "score_vs_class",
    "last_score_vs_class",
    "lowest_score_vs_class",
    "score_rank",
]


def estimators() -> dict:
    """Settings were chosen inside 2013, see docs/modelling-notes.md. The test year never influences them."""
    return {
        "logistic_regression": make_pipeline(
            SimpleImputer(strategy="median", add_indicator=True, keep_empty_features=True),
            StandardScaler(),
            LogisticRegression(max_iter=1000),
        ),
        "gradient_boosting": HistGradientBoostingClassifier(
            learning_rate=0.05,
            max_iter=300,
            max_leaf_nodes=7,
            min_samples_leaf=50,
            l2_regularization=1,
            max_features=0.5,
            monotonic_cst=dict.fromkeys(RAISES_RISK, 1) | dict.fromkeys(LOWERS_RISK, -1),
            early_stopping=False,
            random_state=SEED,
        ),
    }


@dataclass
class Dataset:
    """One row per student and week. `info` holds the label and keys and is never passed to a model."""

    x: pd.DataFrame
    info: pd.DataFrame

    @property
    def y(self) -> np.ndarray:
        return self.info["final_result"].isin(AT_RISK).to_numpy(dtype=int)

    def where(self, mask: pd.Series) -> "Dataset":
        return Dataset(self.x[mask], self.info[mask])


def join(parts: list[Dataset]) -> Dataset:
    return Dataset(pd.concat([p.x for p in parts]), pd.concat([p.info for p in parts]))


def make_dataset(tables: Tables, week: int) -> Dataset:
    x = build_features(tables, week)
    info = tables.enrollments.set_index("enrollment_id").loc[x.index]
    # These students left on an unknown day, so we cannot tell whether they were still registered.
    unknown = (info["final_result"] == "Withdrawn") & info["unregistered_day"].isna()
    return Dataset(x, info).where(~unknown)


def split(data: Dataset) -> tuple[Dataset, Dataset]:
    """Train on 2013, test on 2014. A student seen in both years is removed from training."""
    year = data.info["term"].str[:4]
    test = data.where(year == TEST_YEAR)
    train = data.where((year == TRAIN_YEAR) & ~data.info["student_id"].isin(test.info["student_id"]))
    return train, test


def fit(train: Dataset) -> tuple[dict, dict[str, dict[int, float]]]:
    """Fit calibrated models. Also return PR-AUC per week from cross-validation inside the training year."""
    # All weeks and courses of a student stay within one fold.
    folds = list(GroupKFold(n_splits=5).split(train.x, train.y, train.info["student_id"]))
    models, cv_scores = {}, {}
    for name, estimator in estimators().items():
        held_out = cross_val_predict(estimator, train.x, train.y, cv=folds, method="predict_proba")[:, 1]
        cv_scores[name] = {
            int(week): float(average_precision_score(train.y[rows], held_out[rows]))
            for week in train.x["week"].unique()
            if (rows := (train.x["week"] == week).to_numpy()).any()
        }
        # Sigmoid calibration learned on held-out folds, then one model fitted on the whole training year.
        calibrated = CalibratedClassifierCV(estimator, method="sigmoid", cv=folds, ensemble=False)
        models[name] = calibrated.fit(train.x, train.y)
    return models, cv_scores


def coefficients(model: CalibratedClassifierCV) -> dict[str, float]:
    """Standardised logistic regression weights. Positive means associated with higher risk."""
    pipeline = model.calibrated_classifiers_[0].estimator
    names = pipeline[0].get_feature_names_out()
    weights = dict(zip(names, pipeline[-1].coef_[0].round(3).tolist(), strict=True))
    return dict(sorted(weights.items(), key=lambda item: -abs(item[1])))
