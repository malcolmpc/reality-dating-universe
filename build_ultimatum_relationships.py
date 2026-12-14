from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sqlite3

DB_PATH = Path("data/love_island/love_island.sqlite")
TABLES_FILE = Path("data/universe/bronze_ultimatum_tables.json")
CAST_FILES = [
    Path("data/universe/bronze_ultimatum_cast.json"),
    Path("data/universe/bronze_ultimatum_queer_love_cast.json"),
]
EDGES_OUT = Path("data/universe/silver_ultimatum_edges.json")
FRANCHISE = "THE_ULTIMATUM"
SOURCE_NAME = "bronze_ultimatum_tables"

PERSON_ALIASES: dict[str, str] = {
    "lauren chamblin": "lauren-chamblin",
    "lc": "lauren-chamblin",
    "amber desiree smith": "amber-desiree-smith",
    "ad": "amber-desiree-smith",
    "james miller": "james-joey-miller",
    "joey miller": "james-joey-miller",
    "justine joy ndiba": "justine-joy-ndiba",
    "justine": "justine-joy-ndiba",
    "brianna balram": "brianna-balram",
    "bri": "brianna-balram",
    "j.r.": "j-r",
    "jr": "j-r",
}

NON_PERSON_TOKENS = {
    "single",
    "safe",
    "dumped",
    "walked",
    "eliminated",
    "married",
    "engaged",
    "split",
    "relationship",
    "original couple",
    "trial marriage",
    "couple",
    "partners",
    "result",
    "status",
    "episode",
    "dated",
}


def clean_cell(val: object) -> str:
    text = str(val or "")
    text = re.sub(r"\[[^\]]*\]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def norm_key(name: str) -> str:
    cleaned = re.sub(r"\([^)]*\)", "", clean_cell(name))
    cleaned = re.sub(r"[^a-z0-9\s.'-]", " ", cleaned.lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def split_couple_pair(raw_cell: str) -> tuple[str, str] | None:
    cleaned = clean_cell(raw_cell)
    if not cleaned:
        return None
    parts = re.split(r"\s+(?:and|&|/|\+|with)\s+", cleaned, maxsplit=1, flags=re.I)
    if len(parts) != 2:
        return None
    left = re.sub(r"^[^A-Za-z0-9.]+|[^A-Za-z0-9.]+$", "", parts[0]).strip()
    right = re.sub(r"^[^A-Za-z0-9.]+|[^A-Za-z0-9.]+$", "", parts[1]).strip()
    if not left or not right:
        return None
    if norm_key(left) in NON_PERSON_TOKENS or norm_key(right) in NON_PERSON_TOKENS:
        return None
    return left, right


def ensure_relationship_edges_table(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS relationship_edges (
            edge_id INTEGER PRIMARY KEY AUTOINCREMENT,
            person_a_id TEXT NOT NULL,
            person_b_id TEXT NOT NULL,
            person_a_raw TEXT NOT NULL,
            person_b_raw TEXT NOT NULL,
            franchise TEXT NOT NULL,
            season INTEGER NOT NULL,
            relationship_type TEXT NOT NULL,
            outcome_status TEXT,
            mention_count INTEGER NOT NULL DEFAULT 1,
            details_json TEXT,
            source_name TEXT NOT NULL,
            source_heading TEXT,
            source_url TEXT,
            updated_at_utc TEXT DEFAULT (datetime('now'))
        );

        CREATE INDEX IF NOT EXISTS idx_relationship_edges_pair
            ON relationship_edges (franchise, season, person_a_id, person_b_id);
        """
    )


def load_person_lookups(conn: sqlite3.Connection) -> tuple[
    dict[str, tuple[str, str]],
    dict[tuple[int, str], tuple[str, str]],
    dict[tuple[int, str], list[tuple[str, str]]],
    dict[str, tuple[str, str]],
]:
    people_by_id: dict[str, tuple[str, str]] = {}
    global_name_map: dict[str, tuple[str, str]] = {}
    season_exact_map: dict[tuple[int, str], tuple[str, str]] = {}
    season_first_map: dict[tuple[int, str], list[tuple[str, str]]] = {}

    for pid, full_name, short_name in conn.execute(
        "SELECT person_id, full_name, short_name FROM people"
    ).fetchall():
        display = (full_name or short_name or pid).strip()
        people_by_id[pid] = (pid, display)
        for candidate in (full_name, short_name):
            k = norm_key(candidate or "")
            if k and k not in global_name_map:
                global_name_map[k] = (pid, display)

    for pid, season, raw_json in conn.execute(
        "SELECT person_id, season, raw_payload_json FROM appearances WHERE franchise = ?",
        (FRANCHISE,),
    ).fetchall():
        if pid not in people_by_id:
            continue
        _, display = people_by_id[pid]
        s_int = int(season)
        payload = {}
        if raw_json:
            try:
                payload = json.loads(raw_json)
            except json.JSONDecodeError:
                payload = {}

        for cand in (display, payload.get("full_name"), payload.get("short_name")):
            k = norm_key(str(cand or ""))
            if k:
                season_exact_map[(s_int, k)] = (pid, display)
                first_tok = k.split()[0]
                bucket = season_first_map.setdefault((s_int, first_tok), [])
                if (pid, display) not in bucket:
                    bucket.append((pid, display))

    for cast_path in CAST_FILES:
        if not cast_path.exists():
            continue
        doc = json.loads(cast_path.read_text(encoding="utf-8"))
        for rec in doc.get("records") or []:
            full_name = (rec.get("full_name") or "").strip()
            if not full_name:
                continue
            s_int = int(rec.get("season") or 1)
            k = norm_key(full_name)
            matched = season_exact_map.get((s_int, k)) or global_name_map.get(k)
            if matched and (s_int, k) not in season_exact_map:
                season_exact_map[(s_int, k)] = matched

    return people_by_id, season_exact_map, season_first_map, global_name_map


def resolve_candidate(
    raw_name: str,
    season: int,
    people_by_id: dict[str, tuple[str, str]],
    season_exact_map: dict[tuple[int, str], tuple[str, str]],
    season_first_map: dict[tuple[int, str], list[tuple[str, str]]],
    global_name_map: dict[str, tuple[str, str]],
) -> tuple[str, str] | None:
    key = norm_key(raw_name)
    if not key or key in NON_PERSON_TOKENS:
        return None

    if key in PERSON_ALIASES:
        aliased_id = PERSON_ALIASES[key]
        if aliased_id in people_by_id:
            return people_by_id[aliased_id]

    if (season, key) in season_exact_map:
        return season_exact_map[(season, key)]

    first_token = key.split()[0]
    season_matches = season_first_map.get((season, first_token)) or []
    if len(season_matches) == 1:
        return season_matches[0]

    if key in global_name_map:
        return global_name_map[key]

    return None


def map_table_role_to_edge_type(table_role: str | None) -> str | None:
    role = (table_role or "").strip().lower()
    if role in ("trial_marriages", "trial_marriage"):
        return "trial_marriage"
    if role in ("original_couples", "original_couple"):
        return "original_couple"
    return None


def extract_row_fields(headers: list[str], row: list[object], rel_type: str) -> dict:
    cleaned_headers = [clean_cell(h) for h in (headers or [])]
    cleaned_cells = [clean_cell(c) for c in row]

    result_val = ""
    status_val = ""
    extra_cols: dict[str, str] = {}

    if rel_type == "original_couple":
        # Overview table structure: ['Original couple', 'Result', 'Status', ...]
        result_val = cleaned_cells[1] if len(cleaned_cells) > 1 else ""
        status_val = cleaned_cells[2] if len(cleaned_cells) > 2 else ""
        for idx in range(3, len(cleaned_cells)):
            if cleaned_cells[idx]:
                col_name = cleaned_headers[idx] if idx < len(cleaned_headers) and cleaned_headers[idx] else f"col_{idx}"
                extra_cols[col_name] = cleaned_cells[idx]
    else:
        # Trial marriages table structure: ['Contestants', 'Result', ...]
        result_val = cleaned_cells[1] if len(cleaned_cells) > 1 else ""
        for idx in range(2, len(cleaned_cells)):
            if cleaned_cells[idx]:
                col_name = cleaned_headers[idx] if idx < len(cleaned_headers) and cleaned_headers[idx] else f"col_{idx}"
                extra_cols[col_name] = cleaned_cells[idx]

    return {
        "result": result_val or None,
        "status": status_val or None,
        "extra_columns": extra_cols,
        "raw_cells": cleaned_cells,
    }


def build_edges(
    tables_doc: dict,
    people_by_id: dict[str, tuple[str, str]],
    season_exact_map: dict[tuple[int, str], tuple[str, str]],
    season_first_map: dict[tuple[int, str], list[tuple[str, str]]],
    global_name_map: dict[str, tuple[str, str]],
) -> tuple[list[dict], list[dict]]:
    aggregated: dict[tuple[str, str, int, str], dict] = {}
    unresolved: list[dict] = []

    for tbl in tables_doc.get("tables") or []:
        rel_type = map_table_role_to_edge_type(tbl.get("table_role"))
        if not rel_type:
            continue

        season = int(tbl.get("season") or 1)
        edition = clean_cell(tbl.get("edition")) or None
        heading = clean_cell(tbl.get("preceding_heading")) or None
        source_url = clean_cell(tbl.get("source_url")) or None
        headers = tbl.get("headers") or []
        rows = tbl.get("rows") or []

        for row in rows:
            if not row or not isinstance(row, list):
                continue
            first_cell = clean_cell(row[0])
            pair = split_couple_pair(first_cell)
            if not pair:
                continue

            left_raw, right_raw = pair
            res_left = resolve_candidate(
                left_raw, season, people_by_id, season_exact_map, season_first_map, global_name_map
            )
            res_right = resolve_candidate(
                right_raw, season, people_by_id, season_exact_map, season_first_map, global_name_map
            )

            if not res_left or not res_right:
                unresolved.append(
                    {
                        "season": season,
                        "edition": edition,
                        "relationship_type": rel_type,
                        "pair_raw": first_cell,
                        "unresolved_left": left_raw if not res_left else None,
                        "unresolved_right": right_raw if not res_right else None,
                        "heading": heading,
                    }
                )
                continue

            if res_left[0] == res_right[0]:
                continue

            if res_left[0] <= res_right[0]:
                pa_id, pa_disp, pa_raw = res_left[0], res_left[1], left_raw
                pb_id, pb_disp, pb_raw = res_right[0], res_right[1], right_raw
            else:
                pa_id, pa_disp, pa_raw = res_right[0], res_right[1], right_raw
                pb_id, pb_disp, pb_raw = res_left[0], res_left[1], left_raw

            info = extract_row_fields(headers, row, rel_type)
            parts = [p for p in (info["result"], info["status"]) if p and p != "-"]
            if info["extra_columns"]:
                parts.append(", ".join(f"{k}: {v}" for k, v in info["extra_columns"].items()))
            row_outcome = " / ".join(dict.fromkeys(parts)) if parts else None

            agg_key = (pa_id, pb_id, season, rel_type)
            bucket = aggregated.setdefault(
                agg_key,
                {
                    "person_a_id": pa_id,
                    "person_b_id": pb_id,
                    "person_a_raw": pa_disp,
                    "person_b_raw": pb_disp,
                    "franchise": FRANCHISE,
                    "season": season,
                    "relationship_type": rel_type,
                    "outcome_status": None,
                    "mention_count": 0,
                    "source_name": SOURCE_NAME,
                    "source_heading": heading,
                    "source_url": source_url,
                    "_statuses": [],
                    "_events": [],
                },
            )

            bucket["mention_count"] += 1
            if heading and not bucket["source_heading"]:
                bucket["source_heading"] = heading
            if source_url and not bucket["source_url"]:
                bucket["source_url"] = source_url
            if row_outcome:
                bucket["_statuses"].append(row_outcome)

            bucket["_events"].append(
                {
                    "edition": edition,
                    "table_role": tbl.get("table_role"),
                    "pair_raw": f"{pa_raw} & {pb_raw}",
                    "result": info["result"],
                    "status": info["status"],
                    "extra_columns": info["extra_columns"],
                    "raw_cells": info["raw_cells"],
                    "heading": heading,
                    "source_url": source_url,
                }
            )

    final_edges: list[dict] = []
    for bucket in aggregated.values():
        statuses = bucket.pop("_statuses")
        events = bucket.pop("_events")
        latest_status = statuses[-1] if statuses else None
        count = bucket["mention_count"]
        if latest_status and count > 1:
            bucket["outcome_status"] = f"{latest_status} ({count} mentions)"
        elif latest_status:
            bucket["outcome_status"] = latest_status
        else:
            bucket["outcome_status"] = f"{count} mention{'s' if count != 1 else ''}"

        bucket["details_json"] = json.dumps(
            {
                "relationship_types": [bucket["relationship_type"]],
                "sources": [SOURCE_NAME],
                "editions": [e for e in {ev.get("edition") for ev in events} if e],
                "statuses": statuses,
                "headings": [h for h in {ev.get("heading") for ev in events} if h],
                "events": events,
            },
            ensure_ascii=False,
        )
        final_edges.append(bucket)

    final_edges.sort(
        key=lambda e: (
            e["season"],
            e["relationship_type"],
            e["person_a_id"],
            e["person_b_id"],
        )
    )
    return final_edges, unresolved


def main() -> None:
    if not TABLES_FILE.exists():
        raise FileNotFoundError(f"Missing Bronze tables file: {TABLES_FILE}")

    tables_doc = json.loads(TABLES_FILE.read_text(encoding="utf-8"))
    conn = sqlite3.connect(DB_PATH)
    ensure_relationship_edges_table(conn)

    people_by_id, season_exact_map, season_first_map, global_name_map = load_person_lookups(conn)
    edges, unresolved = build_edges(
        tables_doc, people_by_id, season_exact_map, season_first_map, global_name_map
    )

    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with conn:
        conn.execute(
            "DELETE FROM relationship_edges WHERE UPPER(franchise) = ? AND source_name = ?",
            (FRANCHISE, SOURCE_NAME),
        )
        for edge in edges:
            conn.execute(
                """
                INSERT INTO relationship_edges (
                    person_a_id, person_b_id, person_a_raw, person_b_raw,
                    franchise, season, relationship_type, outcome_status,
                    mention_count, details_json, source_name, source_heading,
                    source_url, updated_at_utc
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    edge["person_a_id"],
                    edge["person_b_id"],
                    edge["person_a_raw"],
                    edge["person_b_raw"],
                    edge["franchise"],
                    edge["season"],
                    edge["relationship_type"],
                    edge["outcome_status"],
                    edge["mention_count"],
                    edge["details_json"],
                    edge["source_name"],
                    edge["source_heading"],
                    edge["source_url"],
                    now_utc,
                ),
            )
    conn.close()

    EDGES_OUT.parent.mkdir(parents=True, exist_ok=True)
    EDGES_OUT.write_text(
        json.dumps(
            {
                "medallion_layer": "silver",
                "scope": "the_ultimatum",
                "table_name": "relationship_edges",
                "generated_at_utc": now_utc,
                "edge_count": len(edges),
                "unresolved_count": len(unresolved),
                "edges": edges,
                "unresolved_pairs": unresolved,
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    print(f"Inserted {len(edges)} THE_ULTIMATUM relationship edges into {DB_PATH}.")
    print(f"Wrote Silver snapshot to {EDGES_OUT} ({len(unresolved)} unresolved pairs logged).")


if __name__ == "__main__":
    main()