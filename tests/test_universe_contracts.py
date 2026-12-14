import json
from pathlib import Path
import sqlite3
import pytest

import build_universe_silver as bus
import export_universe_data as eud


def test_canonical_person_id_aliases():
    assert bus.canonical_person_id("Lauren Chamblin", "LC") == "lauren-chamblin"
    assert bus.canonical_person_id("LC", "LC") == "lauren-chamblin"
    assert bus.canonical_person_id("Amber Desiree Smith", "AD") == "amber-desiree-smith"
    assert bus.canonical_person_id("James Miller", "Joey") == "james-joey-miller"
    assert bus.canonical_person_id("Justine Joy Ndiba", "Justine") == "justine-joy-ndiba"
    assert bus.canonical_person_id("Brianna Balram", "Bri") == "brianna-balram"


def test_universe_silver_and_gold_chronology_and_contracts(tmp_path: Path):
    db_file = tmp_path / "test_universe.sqlite"
    out_dir = tmp_path / "gold_universe"

    conn = sqlite3.connect(db_file)
    bus.ensure_silver_schema(conn)

    # Insert crossover appearance first, origin appearance second to verify chronological ordering
    pid = bus.canonical_person_id("Chloe Veitch", "Chloe")
    bus.upsert_person(conn, pid, "Chloe Veitch", "Chloe", 24, "TOO_HOT_TO_HANDLE")
    bus.upsert_appearance(
        conn,
        person_id=pid,
        franchise="PERFECT_MATCH",
        season=1,
        role_or_wave="Origin: Too Hot to Handle S1",
        outcome_status="Finalist",
        source_name="wikipedia_contestant_table",
        raw_payload={"season": 1, "full_name": "Chloe Veitch"},
    )
    bus.upsert_appearance(
        conn,
        person_id=pid,
        franchise="TOO_HOT_TO_HANDLE",
        season=1,
        role_or_wave="Episode 1",
        outcome_status="Winner",
        source_name="wikipedia_season_cast",
        raw_payload={"season": 1, "full_name": "Chloe Veitch"},
    )
    conn.execute(
        """
        INSERT INTO crossover_links (
            person_id, from_franchise, from_season, to_franchise, to_season, link_type
        )
        VALUES (?, 'TOO_HOT_TO_HANDLE', 1, 'PERFECT_MATCH', 1, 'alumni_crossover')
        """,
        (pid,),
    )

    # Insert a second person so shrinking from 2 -> 1 exercises partial drift & allow_shrink
    pid_two = bus.canonical_person_id("Dom Gabriel", "Dom")
    bus.upsert_person(conn, pid_two, "Dom Gabriel", "Dom", 30, "THE_MOLE")
    bus.upsert_appearance(
        conn,
        person_id=pid_two,
        franchise="THE_MOLE",
        season=6,
        role_or_wave="Contestant",
        outcome_status="Eliminated",
        source_name="wikipedia_contestant_table",
        raw_payload={"season": 6, "full_name": "Dom Gabriel"},
    )
    conn.commit()
    conn.close()

    counts = eud.export_universe_data(db_path=db_file, out_dir=out_dir)
    assert counts["people"] == 2
    assert counts["appearances"] == 3
    assert counts["crossover_links"] == 1
    assert counts["crossover_people"] == 1

    cast = json.loads((out_dir / "cast.json").read_text(encoding="utf-8"))
    by_id = {p["person_id"]: p for p in cast}
    chloe = by_id[pid]
    assert chloe["metrics"]["journey_path"] == "TOO_HOT_TO_HANDLE S1 -> PERFECT_MATCH S1"
    assert chloe["metrics"]["is_crossover"] is True

    # Shrink from 2 people -> 1 person: blocked without allow_shrink, permitted with allow_shrink=True
    conn = sqlite3.connect(db_file)
    conn.execute("DELETE FROM appearances WHERE person_id = ?", (pid_two,))
    conn.execute("DELETE FROM people WHERE person_id = ?", (pid_two,))
    conn.commit()
    conn.close()

    with pytest.raises(eud.UniverseContractError, match="Drift gate failed"):
        eud.export_universe_data(db_path=db_file, out_dir=out_dir, allow_shrink=False)

    shrunk_counts = eud.export_universe_data(db_path=db_file, out_dir=out_dir, allow_shrink=True)
    assert shrunk_counts["people"] == 1


def test_validate_universe_contract_rejects_empty_cast(tmp_path: Path):
    with pytest.raises(eud.UniverseContractError, match="cast_records is empty"):
        eud.validate_universe_contract([], [], tmp_path / "empty_gold", allow_shrink=True)


def test_live_universe_gold_marts_if_present():
    manifest_path = Path("site/data/universe/manifest.json")
    if not manifest_path.exists():
        pytest.skip("No live universe manifest exported yet.")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["medallion_layer"] == "gold"
    assert manifest["scope"] == "reality_universe"
    assert manifest["validation"]["passed"] is True

    cast = json.loads(Path("site/data/universe/cast.json").read_text(encoding="utf-8"))
    assert len(cast) == manifest["row_counts"]["people"]
    for person in cast:
        assert "person_id" in person and person["person_id"]
        assert "metrics" in person
        assert isinstance(person["metrics"]["appearance_count"], int)
        assert isinstance(person["metrics"]["is_crossover"], bool)