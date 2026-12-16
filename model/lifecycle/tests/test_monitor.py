from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from monitor import _aggregate, render  # noqa: E402


def test_aggregate_accuracy_and_brier():
    rows = [
        {"p_spike_total": 0.9, "spike_total": True, "p_spike_pico": 0.1, "spike_pico": False,
         "p_spike_resto": 0.6, "spike_resto": True},
        {"p_spike_total": 0.2, "spike_total": False, "p_spike_pico": 0.8, "spike_pico": True,
         "p_spike_resto": 0.4, "spike_resto": False},
    ]
    out = _aggregate(rows)
    assert out["n"] == 2
    assert out["targets"]["total"]["accuracy"] == 1.0
    assert out["targets"]["pico"]["accuracy"] == 1.0
    assert out["targets"]["resto"]["accuracy"] == 1.0
    # brier total: ((0.9-1)^2 + (0.2-0)^2)/2 = (0.01 + 0.04)/2 = 0.025
    assert out["targets"]["total"]["brier"] == 0.025


def test_aggregate_ignores_nulls():
    rows = [{"p_spike_total": None, "spike_total": True, "p_spike_pico": 0.5,
             "spike_pico": True, "p_spike_resto": None, "spike_resto": None}]
    out = _aggregate(rows)
    assert out["targets"]["total"]["n"] == 0
    assert out["targets"]["total"]["accuracy"] is None


def test_render_contains_gauges():
    rolling = {"n": 3, "targets": {
        "total": {"n": 3, "accuracy": 0.67, "brier": 0.2},
        "pico": {"n": 3, "accuracy": 0.33, "brier": 0.3},
        "resto": {"n": 0, "accuracy": None, "brier": None},
    }}
    text = render(rolling, lag_h=12.5)
    assert "m2_up 1" in text
    assert "m2_ingest_lag_hours 12.50" in text
    assert "m2_ingest_stale 0" in text
    assert 'm2_rolling_accuracy{target="total"} 0.6700' in text
    assert 'm2_rolling_brier{target="resto"} NaN' in text
