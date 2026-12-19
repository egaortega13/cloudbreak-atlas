from datetime import date
from pathlib import Path

import yaml

from floodlens.events import load_events, reference_season
from floodlens.settings import load_settings


def test_events_match_prd() -> None:
    ev = load_events()
    assert list(ev) == ["2020-01", "2021-02", "2025-03", "2026-01"]
    assert [p.relative_orbit for p in ev["2026-01"].passes] == [98, 98]
    for e in ev.values():
        assert all(e.window_start <= p.time <= e.window_end for p in e.passes)


def test_reference_season_previous_dry_season() -> None:
    p = load_events()["2020-01"].passes[0]
    assert reference_season(p) == (date(2019, 7, 1), date(2019, 9, 30))


def test_v1_extends_v0_with_reasons() -> None:
    raw = yaml.safe_load(Path("config/method/v1.yaml").read_text(encoding="utf8"))
    assert all("reason" in v for v in raw.values())
    v0 = yaml.safe_load(Path("config/method/v0.yaml").read_text(encoding="utf8"))
    assert all(raw[k]["value"] == v["value"] for k, v in v0.items())
    s = load_settings(method_version="v1")
    assert s.method["rain_3h_watch_mm"] == 30 and s.method["hand_max_m"] == 15
