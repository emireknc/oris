import numpy as np


class ToyModel:
    """Predictable stand-in: inactivity and missing work raise the score. It says nothing about accuracy."""

    def predict_proba(self, x):
        z = 2 - 0.8 * x["active_days_recent"].to_numpy() + 0.5 * x["missing_count"].to_numpy()
        p = 1 / (1 + np.exp(-z))
        return np.column_stack([1 - p, p])
