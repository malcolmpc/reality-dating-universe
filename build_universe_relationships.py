from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sqlite3
import unicodedata

DB_PATH = Path("data/love_island/love_island.sqlite")
BRONZE_TABLES_PATH = Path("data/universe/bronze_universe_tables.json")
OUT_JSON_PATH = Path("data/universe/silver_relationship_edges.json")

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
    "engaged",
    "married",
    "split",
    "together",
    "ultimatum",
    "temp partner",
    "trial marriage",
    "dated",
    "related",
    "episode",
    "finalist",
    "finalists",
    "filming",
    "after filming",
    "unknown",
    "other",
    "status",
    "result",
}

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
    "ollie sutherland": "ollie-sutherland",
    "freddie powell": "freddie-powell",
    "sophie willett": "sophie-willett",
    "jake cunningham": "jake-cunningham",
    "sandy gallagher": "sandy-gallagher",
    "cameron hamilton": "cameron-hamilton",
    "lauren speed": "lauren-speed",
    "lauren speed-hamilton": "lauren-speed",
    "matthew barnett": "matt-barnett",
    "amber pike": "amber-pike",
    "dom gabriel": "dom-gabriel",
    "georgia hassarati": "georgia-hassarati",
}


def _strip_accents(text: str) -> str:
    return "".join(
        ch for ch in unicodedata.normalize("NFKD", text) if not unicodedata.combining(ch)
    )


def is_non_person_label(raw_name: str) -> bool:
    cleaned = re.sub(r"\s+", " ", _strip_accents(raw_name).strip().lower())
    if not cleaned or cleaned in NON_PERSON_TOKENS:
        return True
    if re.fullmatch(r"[\d\W_]+", cleaned):
        return True
    return False


def clean_person_name(raw: str) -> str:
    no_paren = re.sub(r"\[[^\]]*\]|\([^)]*\)", "", raw).strip()
    trimmed = re.sub(r"^[^A-Za-zÀ-ÖØ-öø-ÿ]+|[^A-Za-zÀ-ÖØ-öø-ÿ.\-'\s]+$", "", no_paren).strip()
    return re.sub(r"\s+", " ", trimmed)


def canonical_person_id(raw_name: str, known_names: dict[str, str] | None = None) -> str:
    cleaned_space = re.sub(
        r"\s+", " ", re.sub(r"\[[^\]]*\]|\([^)]*\)", "", _strip_accents(raw_name))
    ).strip().lower()
    if cleaned_space in PERSON_ALIASES:
        return PERSON_ALIASES[cleaned_space]
    if known_names and cleaned_space in known_names:
        return known_names[cleaned_space]
    slug = re.sub(r"[^a-z0-9]+", "-", cleaned_space).strip("-")
    if slug in PERSON_ALIASES:
        return PERSON_ALIASES[slug]
    if known_names and slug in known_names:
        return known_names[slug]
    return slug


def extract_names_from_cell(cell_text: str) -> list[str]:
    if not cell_text or len(cell_text) > 260:
        return []
    parts = re.split(r"\s*(?:\band\b|&|/|with|,|\+|→|->|;|\n)\s*", cell_text, flags=re.I)
    names: list[str] = []
    for part in parts:
        cleaned = clean_person_name(part)
        if not cleaned or is_non_person_label(cleaned):
            continue
        words = cleaned.split()
        if 1 <= len(words) <= 4 and cleaned not in names:
            names.append(cleaned)
    return names


def normalize_franchise(raw: str | None) -> str:
    val = (raw or "").strip().upper().replace(" ", "_")
    mapping = {
        "US": "LOVE_ISLAND_US",
        "LOVE_ISLAND_US": "LOVE_ISLAND_US",
        "LOVE_ISLAND_USA": "LOVE_ISLAND_US",
        "AU": "LOVE_ISLAND_AU",
        "LOVE_ISLAND_AU": "LOVE_ISLAND_AU",
        "UK": "LOVE_ISLAND_UK",
        "LOVE_ISLAND_UK": "LOVE_ISLAND_UK",
        "THE_ULTIMATUM:_MARRY_OR_MOVE_ON": "THE_ULTIMATUM",
        "THE_ULTIMATUM:_QUEER_LOVE": "THE_ULTIMATUM",
        "ULTIMATUM": "THE_ULTIMATUM",
        "ULTIMATUM_US": "THE_ULTIMATUM",
    }
    return mapping.get(val, val or "UNKNOWN")


def load_known_names(conn: sqlite3.Connection) -> tuple[dict[str, str], set[str]]:
    lookup: dict[str, str] = {}
    valid_person_ids: set[str] = set()
    has_people = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='people'"
    ).fetchone()
    if not has_people:
        return lookup, valid_person_ids

    first_name_candidates: dict[str, set[str]] = {}
    for person_id, full_name, short_name in conn.execute(
        "SELECT person_id, full_name, short_name FROM people"
    ).fetchall():
        if not person_id:
            continue
        pid = str(person_id).strip()
        valid_person_ids.add(pid)
        for label in (full_name, short_name):
            if label:
                key = re.sub(r"\s+", " ", _strip_accents(str(label)).strip().lower())
                if key not in lookup:
                    lookup[key] = pid
        if full_name:
            first_tok = re.sub(
                r"[^a-z0-9]+", "", _strip_accents(str(full_name)).strip().lower().split()[0]
            )
            if first_tok:
                first_name_candidates.setdefault(first_tok, set()).add(pid)

    for first_tok, pids in first_name_candidates.items():
        if len(pids) == 1 and first_tok not in lookup:
            lookup[first_tok] = next(iter(pids))

    return lookup, valid_person_ids


def is_valid_person_pair(
    id_a: str | None,
    id_b: str | None,
    name_a: str,
    name_b: str,
    valid_person_ids: set[str],
) -> bool:
    if not id_a or not id_b or id_a == id_b:
        return False
    if is_non_person_label(name_a) or is_non_person_label(name_b):
        return False
    if id_a.lower() in NON_PERSON_TOKENS or id_b.lower() in NON_PERSON_TOKENS:
        return False
    if valid_person_ids:
        return id_a in valid_person_ids and id_b in valid_person_ids
    return True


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


def add_mention(
    bucket: dict[tuple[str, str, str, int], dict],
    *,
    name_a: str,
    name_b: str,
    known_names: dict[str, str],
    valid_person_ids: set[str],
    franchise: str,
    season: int,
    relationship_type: str,
    source_name: str,
    status_note: str | None = None,
    heading: str | None = None,
    source_url: str | None = None,
    extra_context: str | None = None,
    count_increment: int = 1,
) -> None:
    id_a = canonical_person_id(name_a, known_names)
    id_b = canonical_person_id(name_b, known_names)
    if not is_valid_person_pair(id_a, id_b, name_a, name_b, valid_person_ids):
        return

    left_id, right_id = sorted([id_a, id_b])
    key = (left_id, right_id, franchise, season)

    inc = max(1, int(count_increment or 1))
    if key not in bucket:
        bucket[key] = {
            "person_a_id": left_id,
            "person_b_id": right_id,
            "person_a_raw": name_a,
            "person_b_raw": name_b,
            "franchise": franchise,
            "season": season,
            "relationship_type": relationship_type,
            "relationship_types": [relationship_type],
            "sources": [source_name],
            "mention_count": inc,
            "statuses": [],
            "contexts": [],
            "headings": [],
            "source_name": source_name,
            "source_heading": heading,
            "source_url": source_url,
        }
    else:
        entry = bucket[key]
        entry["mention_count"] += inc
        _append_unique(entry["relationship_types"], relationship_type)
        _append_unique(entry["sources"], source_name)
        if relationship_type != "co_mentioned_pair" and entry["relationship_type"] in {
            "co_mentioned_pair",
            "paired_mention",
        }:
            entry["relationship_type"] = relationship_type

    entry = bucket[key]
    _append_unique(entry["statuses"], status_note)
    _append_unique(entry["contexts"], extra_context)
    _append_unique(entry["headings"], heading)
    if not entry.get("source_url") and source_url:
        entry["source_url"] = source_url


def collect_from_bronze_tables(
    bronze_path: Path,
    known_names: dict[str, str],
    valid_person_ids: set[str],
    bucket: dict[tuple[str, str, str, int], dict],
) -> None:
    if not bronze_path.exists():
        return
    doc = json.loads(bronze_path.read_text(encoding="utf-8"))
    tables = doc.get("tables", []) if isinstance(doc, dict) else []

    for tbl in tables:
        if not isinstance(tbl, dict):
            continue
        franchise = normalize_franchise(tbl.get("franchise"))
        season = int(tbl.get("season") or 0)
        headers = [str(h).strip() for h in tbl.get("headers", [])]
        lower_h = [h.lower() for h in headers]
        heading = tbl.get("preceding_heading")
        source_url = tbl.get("source_url")

        rel_type = (
            "trial_marriage"
            if "trial" in (heading or "").lower()
            else ("show_match" if franchise == "PERFECT_MATCH" else "relationship")
        )

        for row in tbl.get("rows", []):
            if not isinstance(row, list) or len(row) < 2:
                continue

            cell_names: list[str] = []
            row_notes: list[str] = []

            for idx, cell in enumerate(row):
                if cell is None:
                    continue
                text = str(cell).strip()
                if not text:
                    continue
                hdr = lower_h[idx] if idx < len(lower_h) else f"col_{idx}"
                extracted = extract_names_from_cell(text)
                if extracted:
                    for nm in extracted:
                        if nm not in cell_names:
                            cell_names.append(nm)
                elif len(text) <= 140:
                    row_notes.append(f"{hdr}: {text}")

            if len(cell_names) < 2:
                continue

            status_summary = " | ".join(row_notes) if row_notes else None
            row_context = f"{heading or 'table'}: {' & '.join(cell_names)}"

            for i in range(len(cell_names)):
                for j in range(i + 1, len(cell_names)):
                    add_mention(
                        bucket,
                        name_a=cell_names[i],
                        name_b=cell_names[j],
                        known_names=known_names,
                        valid_person_ids=valid_person_ids,
                        franchise=franchise,
                        season=season,
                        relationship_type=rel_type,
                        source_name="bronze_universe_tables",
                        status_note=status_summary,
                        heading=heading,
                        source_url=source_url,
                        extra_context=row_context,
                    )


def collect_from_appearances_partners(
    conn: sqlite3.Connection,
    known_names: dict[str, str],
    valid_person_ids: set[str],
    bucket: dict[tuple[str, str, str, int], dict],
) -> None:
    has_apps = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='appearances'"
    ).fetchone()
    if not has_apps:
        return

    rows = conn.execute(
        """
        SELECT p.full_name, a.franchise, a.season, a.role_or_wave, a.outcome_status, a.source_name, a.raw_payload_json
        FROM appearances a
        LEFT JOIN people p ON p.person_id = a.person_id
        WHERE a.franchise LIKE '%ULTIMATUM%' OR a.role_or_wave LIKE '%partner%' OR a.raw_payload_json LIKE '%partner%'
        """
    ).fetchall()

    partner_keys = ("original_partner", "partner", "trial_partner", "temp_partner", "match")
    for full_name, franchise, season, role_or_wave, outcome_status, source_name, raw_json in rows:
        if not full_name:
            continue
        f_norm = normalize_franchise(franchise)
        s_int = int(season or 0)
        payload = {}
        if raw_json:
            try:
                payload = json.loads(raw_json)
            except Exception:
                payload = {}

        candidates: list[str] = []
        for k in partner_keys:
            val = payload.get(k)
            if isinstance(val, str) and val.strip():
                candidates.extend(extract_names_from_cell(val))

        if role_or_wave and "partner:" in str(role_or_wave).lower():
            after = str(role_or_wave).split(":", 1)[1]
            candidates.extend(extract_names_from_cell(after))

        for partner_name in candidates:
            add_mention(
                bucket,
                name_a=str(full_name),
                name_b=partner_name,
                known_names=known_names,
                valid_person_ids=valid_person_ids,
                franchise=f_norm,
                season=s_int,
                relationship_type="ultimatum_pairing" if "ULTIMATUM" in f_norm else "relationship",
                source_name=str(source_name or "appearances_payload"),
                status_note=outcome_status,
                heading="cast_partner_metadata",
                extra_context=str(role_or_wave) if role_or_wave else None,
            )


def collect_from_coupling_events(
    conn: sqlite3.Connection,
    known_names: dict[str, str],
    valid_person_ids: set[str],
    bucket: dict[tuple[str, str, str, int], dict],
) -> None:
    has_events = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='coupling_events'"
    ).fetchone()
    if not has_events:
        return

    rows = conn.execute(
        """
        SELECT season, ceremony_order, week_label, day_label, event_day,
               islander_short_name, partner_short_name, state_code, raw_cell_text, franchise
        FROM coupling_events
        WHERE partner_short_name IS NOT NULL AND TRIM(partner_short_name) != ''
        """
    ).fetchall()

    for season, ceremony_order, week_label, day_label, event_day, isl_short, ptr_short, state_code, raw_cell, franchise in rows:
        if not isl_short or not ptr_short:
            continue
        name_a = clean_person_name(str(isl_short))
        name_b = clean_person_name(str(ptr_short))
        if is_non_person_label(name_a) or is_non_person_label(name_b):
            continue

        f_norm = normalize_franchise(franchise)
        s_int = int(season or 0)
        day_str = f"Day {event_day}" if event_day is not None else (str(day_label) if day_label else None)
        ctx = " / ".join([x for x in (week_label, day_str, f"state={state_code}" if state_code else None) if x])
        note = str(raw_cell).strip() if raw_cell else (str(state_code).strip() if state_code else None)

        add_mention(
            bucket,
            name_a=name_a,
            name_b=name_b,
            known_names=known_names,
            valid_person_ids=valid_person_ids,
            franchise=f_norm,
            season=s_int,
            relationship_type="couple_pairing",
            source_name="sqlite_coupling_events",
            status_note=note,
            heading="coupling_events",
            extra_context=ctx or None,
        )


def finalize_edges(bucket: dict[tuple[str, str, str, int], dict]) -> list[dict]:
    edges: list[dict] = []
    for entry in bucket.values():
        statuses = entry["statuses"]
        contexts = entry["contexts"]
        headings = entry["headings"]
        mentions = entry["mention_count"]

        summary_bits = [f"mentions={mentions}"]
        if statuses:
            summary_bits.append(" ; ".join(statuses[:5]))
        if contexts:
            summary_bits.append(f"seen_in=[{' | '.join(contexts[:5])}]")

        edges.append(
            {
                "person_a_id": entry["person_a_id"],
                "person_b_id": entry["person_b_id"],
                "person_a_raw": entry["person_a_raw"],
                "person_b_raw": entry["person_b_raw"],
                "franchise": entry["franchise"],
                "season": entry["season"],
                "relationship_type": entry["relationship_type"],
                "outcome_status": " || ".join(summary_bits),
                "mention_count": mentions,
                "details_json": json.dumps(
                    {
                        "mention_count": mentions,
                        "relationship_types": entry["relationship_types"],
                        "sources": entry["sources"],
                        "statuses": statuses,
                        "contexts": contexts,
                        "headings": headings,
                    },
                    ensure_ascii=False,
                ),
                "source_name": ", ".join(entry["sources"]),
                "source_heading": entry["source_heading"],
                "source_url": entry["source_url"],
            }
        )
    return edges


def upsert_edges(
    conn: sqlite3.Connection,
    edges: list[dict],
    valid_person_ids: set[str],
) -> int:
    conn.execute("DELETE FROM relationship_edges")

    inserted = 0
    for edge in edges:
        if not is_valid_person_pair(
            edge.get("person_a_id"),
            edge.get("person_b_id"),
            str(edge.get("person_a_raw") or ""),
            str(edge.get("person_b_raw") or ""),
            valid_person_ids,
        ):
            continue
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
        inserted += 1

    conn.commit()
    return inserted


def main() -> None:
    conn = sqlite3.connect(DB_PATH)
    ensure_relationships_table(conn)
    known_names, valid_person_ids = load_known_names(conn)

    bucket: dict[tuple[str, str, str, int], dict] = {}
    collect_from_bronze_tables(BRONZE_TABLES_PATH, known_names, valid_person_ids, bucket)
    collect_from_appearances_partners(conn, known_names, valid_person_ids, bucket)
    collect_from_coupling_events(conn, known_names, valid_person_ids, bucket)

    edges = [
        e
        for e in finalize_edges(bucket)
        if is_valid_person_pair(
            e.get("person_a_id"),
            e.get("person_b_id"),
            str(e.get("person_a_raw") or ""),
            str(e.get("person_b_raw") or ""),
            valid_person_ids,
        )
    ]
    upserted = upsert_edges(conn, edges, valid_person_ids)
    total = conn.execute("SELECT COUNT(*) FROM relationship_edges").fetchone()[0]
    conn.close()

    OUT_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON_PATH.write_text(
        json.dumps(
            {
                "medallion_layer": "silver",
                "table_name": "relationship_edges",
                "generated_at_utc": datetime.now(timezone.utc).isoformat(),
                "edge_count": total,
                "edges": edges,
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"[SILVER] Upserted {upserted} edges into {DB_PATH} (total rows: {total}).")


if __name__ == "__main__":
    main()