from __future__ import annotations

import pytest

from pipeline import config


def test_interval_defaults(monkeypatch):
    monkeypatch.delenv("HN_INTERVAL_MINUTES", raising=False)
    monkeypatch.delenv("RSS_INTERVAL_MINUTES", raising=False)
    assert (config.hn_interval_minutes(), config.rss_interval_minutes()) == (15, 60)


@pytest.mark.parametrize("value", ["0", "-5", "abc", "1.5", "", "\u00b2"])
def test_interval_rejects_non_positive_integers(monkeypatch, value):
    monkeypatch.setenv("RSS_INTERVAL_MINUTES", value)
    with pytest.raises(SystemExit):
        config.rss_interval_minutes()
