import json
from pathlib import Path
import pytest

import export_web_data as ewd


def test_normalize_iso_date_formats():
    assert ewd.normalize_iso_date("2026-12-16") == "2026-12-16"
    assert ewd.normalize_iso_date("June 3, 2026") == "2026-06-03"
    assert ewd.normalize_iso_date("16 December 2026") == "2026-12-16"
    assert ewd.normalize_iso_date("invalid-date") is None
    assert ewd.normalize_iso_date(None) is None


def test_parse_day_span_and_extract_days():
    assert ewd.parse_day_span("Villa action across Days 4-6.") == [4, 5, 6]
    assert ewd.parse_day_span("Single day note on Day 12.") == [12]
    assert ewd.parse_day_span("No day markers here.") == []
    assert ewd.extract_days("Day 9 and Day 2 then Day 9 again.") == [2, 9]


def test_enrich_islander_analytics_filters_single_and_safe():
    islanders = [
        {"short_name": "Alex", "entry_day": 1, "exit_day": 10, "entered_raw": "Day 1"},
        {"short_name": "Sam", "entry_day": 1, "exit_day": 10, "entered_raw": "Day 1"},
        {"short_name": "Jordan", "entry_day": 4, "exit_day": None, "entered_raw": "Day 4"},
    ]
    events = [
        {
            "event_id": 1,
            "event_day": 2,
            "ceremony_order": 1,
            "islander_short_name": "Alex",
            "partner_short_name": "Single",
            "state_code": "SINGLE",
        },
        {
            "event_id": 2,
            "event_day": 3,
            "ceremony_order": 2,
            "islander_short_name": "Alex",
            "partner_short_name": "Safe",
            "state_code": "SAFE_HOLD",
        },
        {
            "event_id": 3,
            "event_day": 4,
            "ceremony_order": 3,
            "islander_short_name": "Alex",
            "partner_short_name": "Sam",
            "state_code": "COUPLED",
        },
        {
            "event_id": 4,
            "event_day": 4,
            "ceremony_order": 3,
            "islander_short_name": "Sam",
            "partner_short_name": "Alex",
            "state_code": "COUPLED",
        },
        {
            "event_id": 5,
            "event_day": 6,
            "ceremony_order": 4,
            "islander_short_name": "Alex",
            "partner_short_name": "Jordan",
            "state_code": "COUPLED",
        },
    ]
    episodes = [{"episode_number": 1, "days": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]}]

    enriched, graph = ewd.enrich_islander_analytics(islanders, events, episodes)
    by_name = {i["short_name"]: i["metrics"] for i in enriched}

    assert "Single" not in by_name["Alex"]["unique_partners"]
    assert "Safe" not in by_name["Alex"]["unique_partners"]
    assert by_name["Alex"]["unique_partners"] == ["Sam", "Jordan"]
    assert by_name["Alex"]["unique_partner_count"] == 2
    assert by_name["Alex"]["partner_switches"] == 1
    assert by_name["Alex"]["current_partner"] == "Jordan"
    assert by_name["Alex"]["days_in_villa"] == 9
    assert by_name["Alex"]["entry_wave"] == "OG"
    assert by_name["Jordan"]["entry_wave"] == "Bombshell"
    assert by_name["Jordan"]["is_active_span"] is True
    assert graph["partner_transitions"] == [
        {"from_partner": "Sam", "to_partner": "Jordan", "switch_count": 1}
    ]


def test_validate_gold_contract_blocks_drift_and_verifies_assets(tmp_path: Path, monkeypatch):
    site_dir = tmp_path / "site"
    portrait_rel = "assets/islanders/us/s8_alex.jpg"
    portrait_file = site_dir / portrait_rel
    portrait_file.parent.mkdir(parents=True, exist_ok=True)
    portrait_file.write_bytes(b"fake-jpeg-bytes")

    out_dir = site_dir / "data" / "us"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "manifest.json").write_text(
        json.dumps({"row_counts": {"episodes": 2, "islanders": 1}}),
        encoding="utf-8",
    )

    monkeypatch.setattr(ewd, "SITE_ROOT", site_dir)

    episodes = [
        {"episode_number": 1, "airdate_iso": "2026-06-01", "tvmaze_pending": False},
        {"episode_number": 2, "airdate_iso": "2026-06-02", "tvmaze_pending": False},
    ]
    islanders = [
        {
            "short_name": "Alex",
            "entry_day": 1,
            "exit_day": None,
            "portrait_path": f"./{portrait_rel}",
            "occupation": "Analyst",
        }
    ]
    events = [
        {
            "event_id": 10,
            "islander_short_name": "Alex",
            "partner_short_name": "Single",
            "state_code": "SINGLE",
        }
    ]

    result = ewd.validate_gold_contract("US", 8, episodes, islanders, events, out_dir)
    assert result["passed"] is True
    assert result["warnings"] == []

    with pytest.raises(ewd.DataContractError, match="Drift gate failed"):
        ewd.validate_gold_contract("US", 8, episodes[:1], islanders, events, out_dir)


@pytest.mark.parametrize("franchise", ["us", "au"])
def test_live_gold_marts_exist_and_pass_contract(franchise: str):
    out_dir = Path("site/data") / franchise
    manifest_path = out_dir / "manifest.json"
    if not manifest_path.exists():
        pytest.skip(f"No exported manifest yet at {manifest_path}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["medallion_layer"] == "gold"
    assert manifest["validation"]["passed"] is True

    islanders = json.loads((out_dir / "islanders.json").read_text(encoding="utf-8"))
    episodes = json.loads((out_dir / "episodes.json").read_text(encoding="utf-8"))
    events = json.loads((out_dir / "events.json").read_text(encoding="utf-8"))

    for isl in islanders:
        assert "metrics" in isl
        assert isinstance(isl["metrics"]["unique_partner_count"], int)
        if isl.get("portrait_path"):
            p = Path("site") / isl["portrait_path"].lstrip("./")
            assert p.exists() and p.stat().st_size > 0

    for ep in episodes:
        if ep.get("airdate_iso"):
            assert ewd.ISO_DATE_RE.match(ep["airdate_iso"])

    for ev in events:
        assert ev.get("state_code")