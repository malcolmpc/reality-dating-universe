#!/usr/bin/env python3
"""Audit Silver (SQLite) and Gold (cast.json) contestant completeness."""

from __future__ import annotations

import csv
import json
import sqlite3
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path("data/love_island/love_island.sqlite")
GOLD_CAST_PATH = Path("site/data/universe/cast.json")
OUT_JSON_PATH = Path("site/data/universe/completeness_audit.json")
OUT_CSV_PATH = Path("data/universe/completeness_by_franchise.csv")

BIO_EXTRA_FIELDS = ("hometown", "occupation", "height_raw", "weight_raw")


def _clean_str(val: object) -> str | None:
    if val is None:
        return None
    s = str(val).strip()
    return s if s else None


def _get_people_columns(conn: sqlite3.Connection) -> set[str]:
    return {r[1] for r in conn.execute("PRAGMA table_info(people)").fetchall()}


def _parse_payload_dict(raw_json: object) -> dict:
    if isinstance(raw_json, dict):
        return raw_json
    if isinstance(raw_json, str) and raw_json.strip():
        try:
            parsed = json.loads(raw_json)
            return parsed if isinstance(parsed, dict) else {}
        except Exception:
            return {}
    return {}


def resolve_bio_fields(
    direct_values: dict[str, object],
    payloads: list[dict],
) -> dict[str, str | None]:
    """Resolve hometown, occupation, height_raw, and weight_raw with raw_payload fallback."""
    resolved: dict[str, str | None] = {}
    for field in BIO_EXTRA_FIELDS:
        short_key = field.replace("_raw", "")
        val = _clean_str(direct_values.get(field)) or _clean_str(direct_values.get(short_key))
        if val is None:
            for payload in payloads:
                nested = payload.get("raw_payload") if isinstance(payload.get("raw_payload"), dict) else {}
                val = (
                    _clean_str(payload.get(field))
                    or _clean_str(payload.get(short_key))
                    or _clean_str(nested.get(field))
                    or _clean_str(nested.get(short_key))
                )
                if val is not None:
                    break
        resolved[field] = val
    return resolved


def classify_gold_person(person: dict, relationship_people: set[str]) -> dict:
    appearances = person.get("appearances") or []
    metrics = person.get("metrics") or {}
    pid = person.get("person_id")
    full_name = person.get("full_name")
    origin = person.get("origin_franchise")

    has_valid_app = any(
        a.get("franchise") and a.get("season") is not None and a.get("outcome_status")
        for a in appearances
    )
    core_ok = bool(pid and full_name and origin and len(appearances) >= 1 and has_valid_app)

    has_role_or_occ = any(
        a.get("role_or_wave") or a.get("occupation")
        for a in appearances
    ) or bool(_clean_str(person.get("occupation")))
    bio_ok = bool(
        core_ok
        and person.get("latest_age") is not None
        and has_role_or_occ
        and person.get("photo_url")
    )

    has_graph = bool(
        metrics.get("is_crossover")
        or (person.get("crossover_links") and len(person["crossover_links"]) > 0)
        or (pid and pid in relationship_people)
    )
    graph_ok = bool(bio_ok and has_graph)

    if graph_ok:
        tier = "graph_complete"
    elif bio_ok:
        tier = "bio_complete"
    elif core_ok:
        tier = "core_complete"
    else:
        tier = "incomplete"

    missing_core = []
    if not pid:
        missing_core.append("person_id")
    if not full_name:
        missing_core.append("full_name")
    if not origin:
        missing_core.append("origin_franchise")
    if not appearances:
        missing_core.append("appearances")
    elif not has_valid_app:
        missing_core.append("appearance_fields(franchise/season/outcome_status)")

    missing_bio = []
    if person.get("latest_age") is None:
        missing_bio.append("latest_age")
    if not has_role_or_occ:
        missing_bio.append("role_or_wave_or_occupation")
    if not person.get("photo_url"):
        missing_bio.append("photo_url")

    return {
        "tier": tier,
        "core_ok": core_ok,
        "bio_ok": bio_ok,
        "graph_ok": graph_ok,
        "missing_core": missing_core,
        "missing_bio": missing_bio,
        "missing_graph": [] if has_graph else ["relationship_or_crossover_link"],
    }


def audit_silver(conn: sqlite3.Connection) -> dict:
    people_cols = _get_people_columns(conn)
    select_cols = ["person_id", "full_name", "short_name", "latest_age", "origin_franchise"]
    for col in BIO_EXTRA_FIELDS:
        if col in people_cols:
            select_cols.append(col)

    people_rows = conn.execute(f"SELECT {', '.join(select_cols)} FROM people").fetchall()
    app_rows = conn.execute(
        """
        SELECT person_id, franchise, season, role_or_wave, outcome_status, source_name, raw_payload_json
        FROM appearances
        """
    ).fetchall()

    has_cross = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='crossover_links'"
    ).fetchone()
    crossover_people = set()
    if has_cross:
        crossover_people = {
            r[0] for r in conn.execute("SELECT DISTINCT person_id FROM crossover_links").fetchall()
        }

    apps_by_person: dict[str, list[dict]] = defaultdict(list)
    payloads_by_person: dict[str, list[dict]] = defaultdict(list)
    for pid, fr, sea, role, status, src, raw_json in app_rows:
        apps_by_person[pid].append(
            {
                "franchise": fr,
                "season": sea,
                "role_or_wave": role,
                "outcome_status": status,
                "source_name": src,
            }
        )
        payloads_by_person[pid].append(_parse_payload_dict(raw_json))

    tier_counts = defaultdict(int)
    missing_field_counts = defaultdict(int)
    by_franchise = defaultdict(
        lambda: {
            "total_people": 0,
            "core_complete": 0,
            "bio_complete": 0,
            "graph_complete": 0,
            "incomplete": 0,
            "missing_age": 0,
            "missing_outcome": 0,
            "missing_role_or_wave": 0,
            "missing_hometown": 0,
            "missing_occupation": 0,
            "missing_height_raw": 0,
            "missing_weight_raw": 0,
        }
    )

    col_index = {name: idx for idx, name in enumerate(select_cols)}

    for row_vals in people_rows:
        pid = row_vals[col_index["person_id"]]
        full_name = row_vals[col_index["full_name"]]
        short_name = row_vals[col_index["short_name"]]
        age = row_vals[col_index["latest_age"]]
        origin = row_vals[col_index["origin_franchise"]]

        direct_bio = {f: row_vals[col_index[f]] if f in col_index else None for f in BIO_EXTRA_FIELDS}
        bio_fields = resolve_bio_fields(direct_bio, payloads_by_person.get(pid, []))

        apps = apps_by_person.get(pid, [])
        has_valid_app = any(a["franchise"] and a["season"] is not None and a["outcome_status"] for a in apps)
        core_ok = bool(pid and full_name and origin and len(apps) >= 1 and has_valid_app)
        has_role = any(a["role_or_wave"] for a in apps) or bool(bio_fields.get("occupation"))
        silver_bio_ok = bool(core_ok and age is not None and has_role)
        has_graph = bool(pid in crossover_people or len({a["franchise"] for a in apps if a["franchise"]}) > 1)
        graph_ok = bool(silver_bio_ok and has_graph)

        if graph_ok:
            tier = "graph_complete"
        elif silver_bio_ok:
            tier = "bio_complete"
        elif core_ok:
            tier = "core_complete"
        else:
            tier = "incomplete"

        tier_counts[tier] += 1
        if not core_ok:
            missing_field_counts["core_incomplete"] += 1
        if age is None:
            missing_field_counts["latest_age"] += 1
        if not has_role:
            missing_field_counts["role_or_wave"] += 1
        if any(not a["outcome_status"] for a in apps):
            missing_field_counts["outcome_status"] += 1
        if not has_graph:
            missing_field_counts["graph_link"] += 1

        primary_fr = origin or (apps[0]["franchise"] if apps else "UNKNOWN")
        fr_row = by_franchise[primary_fr]
        fr_row["total_people"] += 1
        fr_row[tier] += 1
        if age is None:
            fr_row["missing_age"] += 1
        if any(not a["outcome_status"] for a in apps):
            fr_row["missing_outcome"] += 1
        if not has_role:
            fr_row["missing_role_or_wave"] += 1

        for field in BIO_EXTRA_FIELDS:
            if bio_fields.get(field) is None:
                missing_field_counts[field] += 1
                fr_row[f"missing_{field}"] += 1

    total_people = len(people_rows)
    bio_field_coverage_pct = {
        field: round(((total_people - missing_field_counts[field]) / total_people) * 100.0, 2)
        if total_people
        else 0.0
        for field in BIO_EXTRA_FIELDS
    }

    return {
        "total_people": total_people,
        "total_appearances": len(app_rows),
        "tiers": dict(tier_counts),
        "missing_field_counts": dict(missing_field_counts),
        "bio_field_coverage_pct": bio_field_coverage_pct,
        "by_franchise": dict(sorted(by_franchise.items())),
    }


def audit_gold(cast_data: list[dict]) -> dict:
    rel_path = Path("site/data/universe/relationships.json")
    relationship_people: set[str] = set()
    if rel_path.exists():
        try:
            rel_raw = json.loads(rel_path.read_text(encoding="utf-8"))
            edges = rel_raw.get("edges", rel_raw) if isinstance(rel_raw, dict) else rel_raw
            if isinstance(edges, list):
                for e in edges:
                    for key in ("person_a_id", "person_b_id", "person_1_id", "person_2_id"):
                        if e.get(key):
                            relationship_people.add(e[key])
        except Exception:
            pass

    tier_counts = defaultdict(int)
    missing_field_counts = defaultdict(int)
    by_franchise = defaultdict(
        lambda: {
            "total_people": 0,
            "core_complete": 0,
            "bio_complete": 0,
            "graph_complete": 0,
            "incomplete": 0,
            "missing_photo_url": 0,
            "missing_age": 0,
            "missing_outcome": 0,
            "missing_hometown": 0,
            "missing_occupation": 0,
            "missing_height_raw": 0,
            "missing_weight_raw": 0,
        }
    )

    for person in cast_data:
        res = classify_gold_person(person, relationship_people)
        tier = res["tier"]
        tier_counts[tier] += 1

        for f in res["missing_core"] + res["missing_bio"] + res["missing_graph"]:
            missing_field_counts[f] += 1

        apps = person.get("appearances") or []
        payloads = [_parse_payload_dict(a.get("raw_payload")) for a in apps if isinstance(a, dict)]
        bio_fields = resolve_bio_fields(person, payloads)

        fr = person.get("origin_franchise") or (apps[0].get("franchise") if apps else "UNKNOWN")
        fr_row = by_franchise[fr]
        fr_row["total_people"] += 1
        fr_row[tier] += 1
        if not person.get("photo_url"):
            fr_row["missing_photo_url"] += 1
        if person.get("latest_age") is None:
            fr_row["missing_age"] += 1
        if any(not a.get("outcome_status") for a in apps) or not apps:
            fr_row["missing_outcome"] += 1

        for field in BIO_EXTRA_FIELDS:
            if bio_fields.get(field) is None:
                missing_field_counts[field] += 1
                fr_row[f"missing_{field}"] += 1

    total_people = len(cast_data)
    bio_field_coverage_pct = {
        field: round(((total_people - missing_field_counts[field]) / total_people) * 100.0, 2)
        if total_people
        else 0.0
        for field in BIO_EXTRA_FIELDS
    }

    return {
        "total_people": total_people,
        "tiers": dict(tier_counts),
        "missing_field_counts": dict(missing_field_counts),
        "bio_field_coverage_pct": bio_field_coverage_pct,
        "by_franchise": dict(sorted(by_franchise.items())),
    }


def write_csv(gold_by_fr: dict, silver_by_fr: dict, out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    all_shows = sorted(set(gold_by_fr.keys()) | set(silver_by_fr.keys()))
    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "franchise",
                "gold_people",
                "gold_core_complete",
                "gold_bio_complete",
                "gold_graph_complete",
                "gold_incomplete",
                "gold_missing_photo_url",
                "gold_missing_hometown",
                "gold_missing_occupation",
                "gold_missing_height_raw",
                "gold_missing_weight_raw",
                "silver_people",
                "silver_missing_age",
                "silver_missing_outcome",
                "silver_missing_hometown",
                "silver_missing_occupation",
                "silver_missing_height_raw",
                "silver_missing_weight_raw",
            ]
        )
        for fr in all_shows:
            g = gold_by_fr.get(fr, {})
            s = silver_by_fr.get(fr, {})
            writer.writerow(
                [
                    fr,
                    g.get("total_people", 0),
                    g.get("core_complete", 0),
                    g.get("bio_complete", 0),
                    g.get("graph_complete", 0),
                    g.get("incomplete", 0),
                    g.get("missing_photo_url", 0),
                    g.get("missing_hometown", 0),
                    g.get("missing_occupation", 0),
                    g.get("missing_height_raw", 0),
                    g.get("missing_weight_raw", 0),
                    s.get("total_people", 0),
                    s.get("missing_age", 0),
                    s.get("missing_outcome", 0),
                    s.get("missing_hometown", 0),
                    s.get("missing_occupation", 0),
                    s.get("missing_height_raw", 0),
                    s.get("missing_weight_raw", 0),
                ]
            )


def main() -> None:
    conn = sqlite3.connect(DB_PATH)
    silver_summary = audit_silver(conn)
    conn.close()

    gold_cast = json.loads(GOLD_CAST_PATH.read_text(encoding="utf-8")) if GOLD_CAST_PATH.exists() else []
    gold_summary = audit_gold(gold_cast)

    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "silver": silver_summary,
        "gold": gold_summary,
    }

    OUT_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    write_csv(gold_summary["by_franchise"], silver_summary["by_franchise"], OUT_CSV_PATH)

    print(f"[AUDIT] Silver people: {silver_summary['total_people']} | Tiers: {silver_summary['tiers']}")
    print(f"[AUDIT] Silver bio coverage %: {silver_summary['bio_field_coverage_pct']}")
    print(f"[AUDIT] Gold people:   {gold_summary['total_people']} | Tiers: {gold_summary['tiers']}")
    print(f"[AUDIT] Gold bio coverage %:   {gold_summary['bio_field_coverage_pct']}")
    print(f"[AUDIT] Wrote {OUT_JSON_PATH} and {OUT_CSV_PATH}")


if __name__ == "__main__":
    main()