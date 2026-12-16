import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from promotion import mean_pr_auc, should_promote  # noqa: E402


def test_mean_pr_auc():
    assert mean_pr_auc({"total": {"pr_auc": 0.5}, "pico": {"pr_auc": 0.7}}) == 0.6
    assert mean_pr_auc({}) == 0.0


def test_promote_first_version_always():
    assert should_promote(0.4, None) is True


def test_promote_requires_gain():
    assert should_promote(0.61, 0.60) is True
    assert should_promote(0.60, 0.60) is False
    assert should_promote(0.59, 0.60) is False


def test_promote_with_min_gain():
    assert should_promote(0.605, 0.60, min_gain=0.01) is False
    assert should_promote(0.615, 0.60, min_gain=0.01) is True
