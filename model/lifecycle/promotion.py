"""Regla de promoción de versiones (pura, testeable sin cloud)."""

from __future__ import annotations


def mean_pr_auc(metrics: dict) -> float:
    """PR-AUC promedio sobre los targets presentes (total/pico/resto)."""
    vals = [m["pr_auc"] for m in metrics.values() if isinstance(m, dict) and "pr_auc" in m]
    return round(sum(vals) / len(vals), 6) if vals else 0.0


def should_promote(new_score: float, prev_score: float | None, min_gain: float = 0.0) -> bool:
    """La versión nueva reemplaza a la activa si estrictamente mejora en >= min_gain.

    Un empate NO promociona (no hay mejora). Si no hay versión previa, se promociona.
    """
    if prev_score is None:
        return True
    return new_score > prev_score + min_gain
