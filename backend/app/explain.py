"""The main reasons behind a score, in plain Turkish.

For each group of related features we ask: how much lower would the score be if this student had the typical
(median) values of the class? The groups with the largest drop become reasons, provided that a true and
relevant sentence can be written about them. This shows what the score is associated with, not causes.
"""

import numpy as np
import pandas as pd

GROUPS = {
    "recency": [
        "active_days_last_week",
        "active_days_week_before",
        "active_days_recent",
        "days_since_active",
    ],
    "activity": [
        "clicks_vs_class",
        "clicks_last_week_vs_class",
        "clicks_week_before_vs_class",
        "total_clicks_vs_class",
        "activity_rank",
        "active_days_average",
        "active_days_rank",
        "inactive_weeks_share",
    ],
    "materials": ["materials_vs_class"],
    "trend": ["own_trend"],
    "missing": ["missing_rate", "missing_count", "missing_weight", "last_missing"],
    "timing": ["late_rate", "days_early", "handed_in_ahead"],
    "scores": ["score_vs_class", "last_score_vs_class", "lowest_score_vs_class", "score_rank"],
}
# "week" is in no group: it is the same for the whole class.
MAX_REASONS = 3
MIN_DROP = 0.01
NOTICEABLE = -0.3  # log ratio: roughly a quarter below the comparison value
LOW_SCORE = -5  # points below the class average


def sentence(group: str, x: pd.Series) -> str | None:
    """Describe the student's own values, or return None when there is nothing notable to say."""

    def below(log_ratio):
        return f"%{round(100 * (1 - np.exp(log_ratio)))}"

    inactive = x["active_days_recent"] == 0
    if group == "recency":
        if inactive:
            return "Son 2 haftadır sisteme girmedi"
        if x["active_days_last_week"] == 0:
            return f"Son {int(x['days_since_active'])} gündür sisteme girmedi"
        if x["active_days_recent"] <= 2:
            return f"Son 2 haftada yalnızca {int(x['active_days_recent'])} gün sisteme girdi"
    # "No login" already covers the three comparisons below.
    elif group == "activity" and not inactive and x["clicks_vs_class"] < NOTICEABLE:
        return f"Son 2 haftadaki etkinliği sınıf ortancasının {below(x['clicks_vs_class'])} altında"
    elif group == "materials" and not inactive and x["materials_vs_class"] < NOTICEABLE:
        gap = below(x["materials_vs_class"])
        return f"Son 2 haftadaki materyal görüntülemesi sınıf ortancasının {gap} altında"
    elif group == "trend" and not inactive and x["own_trend"] < NOTICEABLE:
        return f"Etkinliği kendi önceki haftalarına göre {below(x['own_trend'])} azaldı"
    elif group == "missing" and x["missing_count"] > 0:
        due = round(x["missing_count"] / x["missing_rate"])
        return f"Süresi dolan {due} çalışmadan {int(x['missing_count'])} tanesi eksik"
    elif group == "timing" and x["late_rate"] > 0:
        return f"Geç teslim oranı %{round(100 * x['late_rate'])}"
    elif group == "scores" and x["score_vs_class"] <= LOW_SCORE:
        return f"Açıklanan notları sınıf ortalamasının {round(-x['score_vs_class'])} puan altında"
    return None


def explain(model, x: pd.DataFrame, course: pd.Series) -> list[list[str]]:
    """Up to three sentences per row of x, strongest association first."""
    score = model.predict_proba(x)[:, 1]
    typical = x.groupby(course).transform("median")
    drops = {}
    for group, columns in GROUPS.items():
        replaced = x.copy()
        replaced[columns] = typical[columns]
        drops[group] = score - model.predict_proba(replaced)[:, 1]
    drops = pd.DataFrame(drops, index=x.index)

    reasons = []
    for index, row in x.iterrows():
        ranked = drops.loc[index].sort_values(ascending=False)
        found = [sentence(group, row) for group, drop in ranked.items() if drop >= MIN_DROP]
        reasons.append([text for text in found if text][:MAX_REASONS])
    return reasons
