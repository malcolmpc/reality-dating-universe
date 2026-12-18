from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sqlite3
import unicodedata

DB_PATH = Path("data/love_island/love_island.sqlite")
OUT_JSON_PATH = Path("data/universe/silver_love_island_edges.json")
EXTRA_JSON_CANDIDATES = [
    Path("data/love_island/fandom_final_couples.json"),
    Path("data/love_island/final_couples.json"),
    Path("data/love_island/events.json"),
    Path("data/universe/bronze_universe_tables.json"),
]

NON_PERSON_TOKENS = {
    "safe",
    "single",
    "none",
    "null",
    "n/a",
    "na",
    "tba",
    "tbd",
    "dumped",
    "walked",
    "eliminated",
    "withdrew",
    "withdrawn",
    "not in villa",
    "casa amor",
    "hideaway",
    "winner",
    "winners",
    "runner-up",
    "runner up",
    "yes",
    "no",
    "unknown",
    "other",
}

PERSON_ALIASES: dict[str, str] = {
    "justine joy ndiba": "justine-joy-ndiba",
    "justine": "justine-joy-ndiba",
}


def _strip_accents(text: str) -> str:
    return "".join(
        ch for ch in unicodedata.normalize("NFKD", text) if not unicodedata.combining(ch)
    )


def _norm_key(text: str) -> str:
    cleaned = re.sub(r"\[[^\]]*\]|\([^)]*\)", "", _strip_accents(text)).strip().lower()
    return re.sub(r"\s+", " ", cleaned)


def _first_token(name: str) -> str:
    parts = _norm_key(name).split()
    if not parts:
        return ""
    return re.sub(r"[^a-z0-9]+", "", parts[0])


def clean_person_name(raw: str) -> str:
    no_paren = re.sub(r"\[[^\]]*\]|\([^)]*\)", "", raw).strip()
    trimmed = re.sub(
        r"^[^A-Za-zÀ-ÖØ-öø-ÿ]+|[^A-Za-zÀ-ÖØ-öø-ÿ.\-'\s]+$", "", no_paren
    ).strip()
    return re.sub(r"\s+", " ", trimmed)


def is_non_person_label(raw_name: str) -> bool:
    cleaned = _norm_key(raw_name)
    if not cleaned or cleaned in NON_PERSON_TOKENS:
        return True
    if re.fullmatch(r"[\d\W_]+", cleaned):
        return True
    return False


def normalize_love_island_franchise(raw: str | None) -> str:
    val = (raw or "").strip().upper().replace(" ", "_")
    mapping = {
        "": "LOVE_ISLAND_US",
        "US": "LOVE_ISLAND_US",
        "USA": "LOVE_ISLAND_US",
        "LOVE_ISLAND_US": "LOVE_ISLAND_US",
        "LOVE_ISLAND_USA": "LOVE_ISLAND_US",
        "AU": "LOVE_ISLAND_AU",
        "LOVE_ISLAND_AU": "LOVE_ISLAND_AU",
        "UK": "LOVE_ISLAND_UK",
        "LOVE_ISLAND_UK": "LOVE_ISLAND_UK",
        "ALL_STARS": "LOVE_ISLAND_ALL_STARS",
        "LOVE_ISLAND_ALL_STARS": "LOVE_ISLAND_ALL_STARS",
        "LOVE_ISLAND": "LOVE_ISLAND_US",
    }
    return mapping.get(val, val if val.startswith("LOVE_ISLAND") else f"LOVE_ISLAND_{val}")


def _split_pair_text(text: str) -> tuple[str, str] | None:
    parts = re.split(r"\s*(?:&|and|\+|/|with|-|–|—)\s*", text.strip(), maxsplit=1, flags=re.IGNORECASE)
    if len(parts) != 2:
        return None
    a = clean_person_name(parts[0])
    b = clean_person_name(parts[1])
    if not a or not b or is_non_person_label(a) or is_non_person_label(b):
        return None
    return a, b


class LoveIslandResolver:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.people_ids: set[str] = set()
        self.display_names: dict[str, str] = {}
        self.season_exact: dict[tuple[str, int], dict[str, str]] = {}
        self.season_first: dict[tuple[str, int, str], set[str]] = {}
        self.franchise_exact: dict[str, dict[str, str]] = {}
        self.global_exact: dict[str, str] = {}
        self.global_first: dict[str, set[str]] = {}
        self._load(conn)

    def _register_person(
        self,
        pid: str,
        display_name: str,
        aliases: list[str],
        franchise: str | None = None,
        season: int | None = None,
    ) -> None:
        pid_s = pid.strip()
        if not pid_s:
            return
        self.people_ids.add(pid_s)
        self.display_names.setdefault(pid_s, display_name.strip() or pid_s)

        for lbl in aliases:
            if not lbl:
                continue
            nk = _norm_key(str(lbl))
            if nk:
                self.global_exact.setdefault(nk, pid_s)
            ftok = _first_token(str(lbl))
            if ftok:
                self.global_first.setdefault(ftok, set()).add(pid_s)

            if franchise is not None and season is not None:
                fr = normalize_love_island_franchise(franchise)
                sea = int(season or 0)
                self.season_exact.setdefault((fr, sea), {}).setdefault(nk, pid_s)
                if ftok:
                    self.season_first.setdefault((fr, sea, ftok), set()).add(pid_s)
            if franchise is not None:
                fr = normalize_love_island_franchise(franchise)
                self.franchise_exact.setdefault(fr, {}).setdefault(nk, pid_s)

    def _load(self, conn: sqlite3.Connection) -> None:
        if conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='people'").fetchone():
            for pid, full_name, short_name in conn.execute("SELECT person_id, full_name, short_name FROM people").fetchall():
                if pid:
                    self._register_person(
                        str(pid),
                        str(full_name or short_name or pid),
                        [str(full_name or ""), str(short_name or "")],
                    )

        if conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='appearances'").fetchone():
            for pid, fr, sea in conn.execute(
                """
                SELECT DISTINCT person_id, franchise, season
                FROM appearances
                WHERE person_id IS NOT NULL AND UPPER(franchise) LIKE '%LOVE_ISLAND%'
                """
            ).fetchall():
                pid_s = str(pid)
                dname = self.display_names.get(pid_s, pid_s)
                self._register_person(pid_s, dname, [dname], franchise=fr, season=sea)

        if conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='islanders'").fetchone():
            cols = {r[1] for r in conn.execute("PRAGMA table_info(islanders)").fetchall()}
            fr_col = "franchise" if "franchise" in cols else "'US' AS franchise"
            for full_name, short_name, fr, sea in conn.execute(
                f"SELECT full_name, short_name, {fr_col}, season FROM islanders"
            ).fetchall():
                base_slug = re.sub(r"[^a-z0-9]+", "-", _norm_key(str(full_name or short_name or ""))).strip("-")
                if not base_slug:
                    continue
                matched_id = (
                    self.global_exact.get(_norm_key(str(full_name or "")))
                    or self.global_exact.get(_norm_key(str(short_name or "")))
                    or base_slug
                )
                self._register_person(
                    matched_id,
                    str(full_name or short_name or matched_id),
                    [str(full_name or ""), str(short_name or "")],
                    franchise=fr,
                    season=sea,
                )

    def resolve(self, raw_name: str, franchise: str, season: int) -> tuple[str | None, str | None]:
        if is_non_person_label(raw_name):
            return None, None
        nk = _norm_key(raw_name)
        if not nk:
            return None, None

        if nk in PERSON_ALIASES:
            pid = PERSON_ALIASES[nk]
            return pid, self.display_names.get(pid, raw_name)

        fr = normalize_love_island_franchise(franchise)
        sea = int(season or 0)

        s_map = self.season_exact.get((fr, sea), {})
        if nk in s_map:
            pid = s_map[nk]
            return pid, self.display_names.get(pid, raw_name)

        ftok = _first_token(raw_name)
        if ftok:
            s_cands = self.season_first.get((fr, sea, ftok), set())
            if len(s_cands) == 1:
                pid = next(iter(s_cands))
                return pid, self.display_names.get(pid, raw_name)

        f_map = self.franchise_exact.get(fr, {})
        if nk in f_map:
            pid = f_map[nk]
            return pid, self.display_names.get(pid, raw_name)

        if nk in self.global_exact:
            pid = self.global_exact[nk]
            return pid, self.display_names.get(pid, raw_name)

        if ftok and len(nk.split()) == 1:
            g_cands = self.global_first.get(ftok, set())
            if len(g_cands) == 1:
                pid = next(iter(g_cands))
                return pid, self.display_names.get(pid, raw_name)

        return None, None


def ensure_relationships_table(conn: sqlite3.Connection) -> None:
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
            updated_at_utc TEXT DEFAULT (datetime('now')),
            UNIQUE(person_a_id, person_b_id, franchise, season, relationship_type, source_name)
        );
        """
    )
    cols = {r[1] for r in conn.execute("PRAGMA table_info(relationship_edges)").fetchall()}
    if "mention_count" not in cols:
        conn.execute("ALTER TABLE relationship_edges ADD COLUMN mention_count INTEGER NOT NULL DEFAULT 1")
    if "details_json" not in cols:
        conn.execute("ALTER TABLE relationship_edges ADD COLUMN details_json TEXT")


def _append_unique(target: list[str], value: str | None) -> None:
    if value:
        v = str(value).strip()
        if v and v not in target:
            target.append(v)


UK_S4_ALIASES = {'alex g': 'person-alex-george-f0303a', 'alex m': 'alex-henderson', 'charlie b': 'person-charlie-brake-19d0af', 'charlie f': 'person-charlie-frederick-f4b63b', 'charlie w': 'charlie-mawson', 'ellie b': 'person-ellie-brown-6371a7', 'ellie j': 'person-ellie-jones-6a2ba7', 'jack fi': 'person-jack-fincham-b5f78d', 'jack fo': 'person-jack-fowler-195c42', 'josh d': 'josh-denzel-80c543', 'josh m': 'josh-mair-08d284', 'laura a': 'person-laura-anderson-f778fb', 'laura c': 'person-laura-crane-e2bd77'}

def _fallback_person_id(raw_name: str, franchise: str, season: int) -> str | None:
    cleaned = clean_person_name(raw_name)
    if not cleaned or is_non_person_label(cleaned):
        return None
    slug = re.sub(r'[^a-z0-9]+', '-', _norm_key(cleaned)).strip('-')
    if not slug or slug.isdigit():
        return None
    fr = normalize_love_island_franchise(franchise).lower()
    return f'li-{fr}-s{int(season or 0)}-{slug}'

def _add_pair_event(
    pair_buckets: dict[tuple[str, str, str, int], dict],
    unresolved: list[str],
    resolver: LoveIslandResolver,
    raw_a: str,
    raw_b: str,
    franchise: str,
    season: int,
    rel_type: str = "couple_pairing",
    ceremony_order: int = 0,
    day_int: int | None = None,
    day_label: str | None = None,
    week_label: str | None = None,
    state_code: str | None = None,
    note: str | None = None,
    seen_event_keys: set[tuple[str, int, int, int | None, str, str]] | None = None,
) -> None:
    name_a = clean_person_name(raw_a)
    name_b = clean_person_name(raw_b)
    if is_non_person_label(name_a) or is_non_person_label(name_b):
        return

    f_norm = normalize_love_island_franchise(franchise)
    s_int = int(season or 0)
    id_a, canon_a = resolver.resolve(name_a, f_norm, s_int)
    id_b, canon_b = resolver.resolve(name_b, f_norm, s_int)
    if f_norm == "LOVE_ISLAND_UK" and s_int == 4:
        if not id_a:
            id_a = UK_S4_ALIASES.get(_norm_key(name_a))
        if not id_b:
            id_b = UK_S4_ALIASES.get(_norm_key(name_b))

    if not id_a:
        _append_unique(unresolved, f"{f_norm} S{s_int}: {name_a}")
    if not id_b:
        _append_unique(unresolved, f"{f_norm} S{s_int}: {name_b}")
    if not id_a:
        id_a = _fallback_person_id(name_a, f_norm, s_int)
        canon_a = canon_a or name_a
    if not id_b:
        id_b = _fallback_person_id(name_b, f_norm, s_int)
        canon_b = canon_b or name_b
    if not id_a or not id_b or id_a == id_b:
        return

    if id_a <= id_b:
        left_id, right_id = id_a, id_b
        left_raw, right_raw = canon_a or name_a, canon_b or name_b
    else:
        left_id, right_id = id_b, id_a
        left_raw, right_raw = canon_b or name_b, canon_a or name_a

    if seen_event_keys is not None:
        ev_key = (f_norm, s_int, int(ceremony_order or 0), day_int, left_id, right_id)
        if ev_key in seen_event_keys:
            return
        seen_event_keys.add(ev_key)

    pair_key = (left_id, right_id, f_norm, s_int)
    day_str = f"Day {day_int}" if day_int is not None else (str(day_label) if day_label else None)
    ctx = " / ".join(
        [
            x
            for x in (
                f"ceremony={ceremony_order}" if ceremony_order else None,
                str(week_label).strip() if week_label else None,
                day_str,
                f"state={state_code}" if state_code else None,
            )
            if x
        ]
    )

    if pair_key not in pair_buckets:
        pair_buckets[pair_key] = {
            "person_a_id": left_id,
            "person_b_id": right_id,
            "person_a_raw": left_raw,
            "person_b_raw": right_raw,
            "franchise": f_norm,
            "season": s_int,
            "relationship_type": rel_type,
            "mention_count": 1,
            "days": [day_int] if day_int is not None else [],
            "states": [],
            "statuses": [],
            "contexts": [],
        }
    else:
        pair_buckets[pair_key]["mention_count"] += 1
        if day_int is not None:
            pair_buckets[pair_key]["days"].append(day_int)

    entry = pair_buckets[pair_key]
    _append_unique(entry["states"], str(state_code) if state_code else None)
    _append_unique(entry["statuses"], note)
    _append_unique(entry["contexts"], ctx or None)


def _ingest_extra_json_sources(
    pair_buckets: dict[tuple[str, str, str, int], dict],
    unresolved: list[str],
    resolver: LoveIslandResolver,
) -> None:
    for p in EXTRA_JSON_CANDIDATES:
        if not p.exists():
            continue
        try:
            payload = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        rows = payload if isinstance(payload, list) else payload.get("records") or payload.get("couples") or payload.get("events") or []
        if not isinstance(rows, list):
            continue
        for r in rows:
            if not isinstance(r, dict):
                continue
            fr_raw = str(r.get("franchise") or r.get("show_key") or r.get("country") or "")
            if "LOVE_ISLAND" not in fr_raw.upper() and fr_raw.upper() not in {"US", "USA", "AU", "UK", "ALL_STARS", ""}:
                continue
            season = int(r.get("season") or 0)
            status = str(r.get("status") or r.get("outcome_status") or "").strip() or None
            day_val = r.get("event_day") or r.get("day")
            day_int = int(day_val) if str(day_val or "").isdigit() else None

            isl_list = r.get("islanders")
            if isinstance(isl_list, list) and len(isl_list) >= 2:
                _add_pair_event(
                    pair_buckets, unresolved, resolver,
                    str(isl_list[0]), str(isl_list[1]), fr_raw, season,
                    day_int=day_int, state_code=status, note=status or str(r.get("couple") or ""),
                )
                continue

            for k_a, k_b in [("islander_short_name", "partner_short_name"), ("person_a", "person_b")]:
                if r.get(k_a) and r.get(k_b):
                    _add_pair_event(
                        pair_buckets, unresolved, resolver,
                        str(r[k_a]), str(r[k_b]), fr_raw, season,
                        day_int=day_int, state_code=status, note=status,
                    )
                    break
            else:
                couple_str = str(r.get("couple") or "")
                split_pair = _split_pair_text(couple_str) if couple_str else None
                if split_pair:
                    _add_pair_event(
                        pair_buckets, unresolved, resolver,
                        split_pair[0], split_pair[1], fr_raw, season,
                        day_int=day_int, state_code=status, note=status or couple_str,
                    )


def build_love_island_edges(conn: sqlite3.Connection) -> tuple[list[dict], list[str]]:
    resolver = LoveIslandResolver(conn)
    seen_event_keys: set[tuple[str, int, int, int | None, str, str]] = set()
    pair_buckets: dict[tuple[str, str, str, int], dict] = {}
    unresolved: list[str] = []

    if conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='coupling_events'").fetchone():
        cols = {r[1] for r in conn.execute("PRAGMA table_info(coupling_events)").fetchall()}
        fr_expr = "franchise" if "franchise" in cols else "'US' AS franchise"
        week_expr = "week_label" if "week_label" in cols else "NULL AS week_label"
        day_lbl_expr = "day_label" if "day_label" in cols else "NULL AS day_label"
        day_num_expr = "event_day" if "event_day" in cols else "NULL AS event_day"
        state_expr = "state_code" if "state_code" in cols else "NULL AS state_code"
        raw_expr = "raw_cell_text" if "raw_cell_text" in cols else "NULL AS raw_cell_text"
        cer_expr = "ceremony_order" if "ceremony_order" in cols else "0 AS ceremony_order"

        rows = conn.execute(
            f"""
            SELECT season, {cer_expr}, {week_expr}, {day_lbl_expr}, {day_num_expr},
                   islander_short_name, partner_short_name, {state_expr}, {raw_expr}, {fr_expr}
            FROM coupling_events
            WHERE partner_short_name IS NOT NULL AND TRIM(partner_short_name) != ''
            ORDER BY season ASC, ceremony_order ASC, event_day ASC
            """
        ).fetchall()

        for season, ceremony_order, week_label, day_label, event_day, isl_short, ptr_short, state_code, raw_cell, franchise in rows:
            day_int = int(event_day) if event_day is not None else None
            note = str(raw_cell).strip() if raw_cell else (str(state_code).strip() if state_code else None)
            _add_pair_event(
                pair_buckets, unresolved, resolver,
                str(isl_short or ""), str(ptr_short or ""), str(franchise or ""), int(season or 0),
                ceremony_order=int(ceremony_order or 0),
                day_int=day_int,
                day_label=str(day_label) if day_label else None,
                week_label=str(week_label) if week_label else None,
                state_code=str(state_code) if state_code else None,
                note=note,
                seen_event_keys=seen_event_keys,
            )

    _ingest_extra_json_sources(pair_buckets, unresolved, resolver)

    edges: list[dict] = []
    for entry in pair_buckets.values():
        mentions = entry["mention_count"]
        days_sorted = sorted(set(entry["days"]))
        day_span = (
            f"days={days_sorted[0]}..{days_sorted[-1]}"
            if len(days_sorted) > 1
            else (f"day={days_sorted[0]}" if days_sorted else None)
        )

        summary_parts = [f"events={mentions}"]
        if day_span:
            summary_parts.append(day_span)
        if entry["states"]:
            summary_parts.append(f"states={','.join(entry['states'])}")
        if entry["statuses"]:
            summary_parts.append(entry["statuses"][-1])

        edges.append(
            {
                "person_a_id": entry["person_a_id"],
                "person_b_id": entry["person_b_id"],
                "person_a_raw": entry["person_a_raw"],
                "person_b_raw": entry["person_b_raw"],
                "franchise": entry["franchise"],
                "season": entry["season"],
                "relationship_type": entry["relationship_type"],
                "outcome_status": " | ".join(summary_parts),
                "mention_count": mentions,
                "details_json": json.dumps(
                    {
                        "mention_count": mentions,
                        "days": days_sorted,
                        "states": entry["states"],
                        "statuses": entry["statuses"],
                        "contexts": entry["contexts"],
                    },
                    ensure_ascii=False,
                ),
                "source_name": "sqlite_coupling_events",
                "source_heading": "coupling_events",
                "source_url": None,
            }
        )

    edges.sort(
        key=lambda e: (
            e["franchise"],
            e["season"],
            -e["mention_count"],
            e["person_a_id"],
            e["person_b_id"],
        )
    )
    return edges, unresolved


def write_love_island_silver(
    conn: sqlite3.Connection,
    edges: list[dict],
    out_json_path: Path = OUT_JSON_PATH,
) -> int:
    ensure_relationships_table(conn)
    conn.execute("DELETE FROM relationship_edges WHERE UPPER(franchise) LIKE 'LOVE_ISLAND%'")

    for edge in edges:
        conn.execute(
            """
            INSERT INTO relationship_edges (
                person_a_id, person_b_id, person_a_raw, person_b_raw,
                franchise, season, relationship_type, outcome_status,
                mention_count, details_json, source_name, source_heading, source_url
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
            ),
        )
    conn.commit()

    out_json_path.parent.mkdir(parents=True, exist_ok=True)
    out_json_path.write_text(
        json.dumps(
            {
                "medallion_layer": "silver",
                "scope": "love_island",
                "table_name": "relationship_edges",
                "generated_at_utc": datetime.now(timezone.utc).isoformat(),
                "edge_count": len(edges),
                "edges": edges,
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    return len(edges)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Silver relationship_edges for Love Island.")
    parser.add_argument("--db-path", type=Path, default=DB_PATH)
    parser.add_argument("--out-json", type=Path, default=OUT_JSON_PATH)
    args = parser.parse_args()

    conn = sqlite3.connect(args.db_path)
    try:
        edges, unresolved = build_love_island_edges(conn)
        count = write_love_island_silver(conn, edges, args.out_json)
    finally:
        conn.close()

    print(f"[SILVER:LOVE_ISLAND] Wrote {count} edges to {args.db_path} and {args.out_json}.")
    if unresolved:
        print(f"[AUDIT] {len(unresolved)} unresolved Love Island names:")
        for item in unresolved[:30]:
            print(f"  - {item}")


if __name__ == "__main__":
    main()
