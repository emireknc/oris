"""Metrics on real data. Nothing here may be called with simulated students."""

import numpy as np
import pandas as pd
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    precision_recall_fscore_support,
    roc_auc_score,
)

THRESHOLD = 0.5  # calibrated probability: "more likely than not"
TOP_SHARE = 0.10


def rounded(value) -> float | None:
    return None if value is None or np.isnan(value) else round(float(value), 4)


def flag_metrics(y: np.ndarray, flagged: np.ndarray) -> dict:
    precision, recall, f1, _ = precision_recall_fscore_support(y, flagged, average="binary", zero_division=0)
    tn, fp, fn, tp = confusion_matrix(y, flagged, labels=[0, 1]).ravel().tolist()
    return {
        "precision": rounded(precision),
        "recall": rounded(recall),
        "f1": rounded(f1),
        "confusion": {"tn": tn, "fp": fp, "fn": fn, "tp": tp},
    }


def top_share_metrics(y: np.ndarray, probability: np.ndarray, course: np.ndarray) -> dict:
    """The highest-risk 10% within each course: the people a lecturer would contact."""
    frame = pd.DataFrame({"y": y, "p": probability, "course": course})
    rank = frame.groupby("course")["p"].rank(method="first", ascending=False)
    size = np.ceil(frame.groupby("course")["p"].transform("size") * TOP_SHARE)
    chosen = frame["y"][rank <= size]
    return {
        "students": len(chosen),
        "precision": rounded(chosen.mean()),
        "recall": rounded(chosen.sum() / y.sum()),
        "best_possible_recall": rounded(min(1, len(chosen) / y.sum())),
    }


def calibration_bins(y: np.ndarray, probability: np.ndarray) -> list[dict]:
    frame = pd.DataFrame({"y": y, "p": probability, "bin": np.minimum((probability * 10).astype(int), 9)})
    return [
        {
            "from": b / 10,
            "students": len(g),
            "predicted": rounded(g["p"].mean()),
            "observed": rounded(g["y"].mean()),
        }
        for b, g in frame.groupby("bin")
    ]


def model_metrics(y: np.ndarray, probability: np.ndarray, course: np.ndarray) -> dict:
    bins = calibration_bins(y, probability)
    error = sum(b["students"] * abs(b["predicted"] - b["observed"]) for b in bins) / len(y)
    return {
        **flag_metrics(y, probability >= THRESHOLD),
        "pr_auc": rounded(average_precision_score(y, probability)),
        "roc_auc": rounded(roc_auc_score(y, probability)),
        "brier": rounded(brier_score_loss(y, probability)),
        "calibration_error": rounded(error),
        "calibration": bins,
        "top_10_percent": top_share_metrics(y, probability, course),
    }


def group_metrics(y: np.ndarray, probability: np.ndarray, group: pd.Series) -> dict:
    """Error rates per group, used for the fairness check and for single modules."""
    out = {}
    for name in sorted(group.dropna().unique()):
        mask = (group == name).to_numpy()
        actual, flagged = y[mask], probability[mask] >= THRESHOLD
        both = len(np.unique(actual)) == 2
        out[str(name)] = {
            "students": int(mask.sum()),
            "at_risk_share": rounded(actual.mean()),
            "false_alarm_rate": rounded(flagged[actual == 0].mean()) if (actual == 0).any() else None,
            "missed_rate": rounded((~flagged)[actual == 1].mean()) if (actual == 1).any() else None,
            "roc_auc": rounded(roc_auc_score(actual, probability[mask])) if both else None,
        }
    return out
