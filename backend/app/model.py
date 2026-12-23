"""Risk models: one per week, trained on the 2013 presentations only."""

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


def estimators() -> dict:
    """Settings are fixed in advance, not tuned, so the test year never influences them."""
    return {
        "logistic_regression": make_pipeline(
            SimpleImputer(strategy="median", add_indicator=True, keep_empty_features=True),
            StandardScaler(),
            LogisticRegression(max_iter=1000),
        ),
        # Small trees: chosen by cross-validation inside 2013, see docs/modelling-notes.md.
        "gradient_boosting": HistGradientBoostingClassifier(
            learning_rate=0.05,
            max_iter=200,
            max_leaf_nodes=7,
            min_samples_leaf=50,
            l2_regularization=1,
            early_stopping=False,
            random_state=SEED,
        ),
    }


@dataclass
class Dataset:
    """Features for one week. `info` holds the label and keys and is never passed to a model."""

    x: pd.DataFrame
    info: pd.DataFrame

    @property
    def y(self) -> np.ndarray:
        return self.info["final_result"].isin(AT_RISK).to_numpy(dtype=int)

    def where(self, mask: pd.Series) -> "Dataset":
        return Dataset(self.x[mask], self.info[mask])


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


def fit(train: Dataset) -> tuple[dict, dict[str, float]]:
    """Fit calibrated models. Also return PR-AUC from cross-validation inside the training year."""
    # A student who takes two courses always stays within one fold.
    folds = list(GroupKFold(n_splits=5).split(train.x, train.y, train.info["student_id"]))
    models, cv_scores = {}, {}
    for name, estimator in estimators().items():
        held_out = cross_val_predict(estimator, train.x, train.y, cv=folds, method="predict_proba")[:, 1]
        cv_scores[name] = float(average_precision_score(train.y, held_out))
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
