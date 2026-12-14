import json
from pathlib import Path
import re
import sqlite3

DB_PATH = Path("data/love_island/love_island.sqlite")
BRONZE_DIR = Path("data/universe")

# Explicit overrides for multi-show cast where nicknames, middle names, or variants differ
PERSON_ALIASES = {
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
}

PERSON_EXTRA_COLUMNS = {
    "hometown": "TEXT",
    "occupation": "TEXT",
    "height_raw": "TEXT",
    "weight_raw": "TEXT",
}


def canonical_person_id(full_name: str, short_name: str | None = None) -> str:
    for candidate in (full_name, short_name):
        if candidate:
            key = re.sub(r"\s+", " ", candidate.strip().lower())
            if key in PERSON_ALIASES:
                return PERSON_ALIASES[key]
    slug = re.sub(r"[^a-z0-9]+", "-", full_name.strip().lower()).strip("-")
    return slug


def ensure_person_columns(conn: sqlite3.Connection) -> None:
    existing = {
        row[1] for row in conn.execute("PRAGMA table_info(people)").fetchall()
    }
    for col, col_type in PERSON_EXTRA_COLUMNS.items():
        if col not in existing:
            conn.execute(f"ALTER TABLE people ADD COLUMN {col} {col_type}")


def ensure_silver_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS people (
            person_id TEXT PRIMARY KEY,
            full_name TEXT NOT NULL,
            short_name TEXT,
            latest_age INTEGER,
            origin_franchise TEXT,
            hometown TEXT,
            occupation TEXT,
            height_raw TEXT,
            weight_raw TEXT,
            updated_at_utc TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS appearances (
            appearance_id TEXT PRIMARY KEY,
            person_id TEXT NOT NULL REFERENCES people(person_id),
            franchise TEXT NOT NULL,
            season INTEGER NOT NULL,
            role_or_wave TEXT,
            outcome_status TEXT,
            source_name TEXT NOT NULL,
            raw_payload_json TEXT NOT NULL,
            UNIQUE(person_id, franchise, season, source_name, role_or_wave)
        );

        CREATE TABLE IF NOT EXISTS crossover_links (
            link_id INTEGER PRIMARY KEY AUTOINCREMENT,
            person_id TEXT NOT NULL REFERENCES people(person_id),
            from_franchise TEXT NOT NULL,
            from_season INTEGER,
            to_franchise TEXT NOT NULL,
            to_season INTEGER NOT NULL,
            link_type TEXT NOT NULL,
            UNIQUE(person_id, from_franchise, from_season, to_franchise, to_season, link_type)
        );
        """
    )
    ensure_person_columns(conn)


def _clean_optional_text(val: object) -> str | None:
    if val is None:
        return None
    text = str(val).strip()
    return text if text else None


def extract_person_bio_fields(rec: dict) -> tuple[str | None, str | None, str | None, str | None]:
    """Extract (hometown, occupation, height_raw, weight_raw) from top-level or nested raw_payload."""
    nested = rec.get("raw_payload") if isinstance(rec.get("raw_payload"), dict) else {}

    def pick(*keys: str) -> str | None:
        for k in keys:
            if k in rec and _clean_optional_text(rec[k]) is not None:
                return _clean_optional_text(rec[k])
            if k in nested and _clean_optional_text(nested[k]) is not None:
                return _clean_optional_text(nested[k])
        return None

    hometown = pick("hometown", "residence", "location", "from")
    occupation = pick("occupation", "job", "profession", "role_occupation")
    height_raw = pick("height_raw", "height")
    weight_raw = pick("weight_raw", "weight")
    return hometown, occupation, height_raw, weight_raw


def upsert_person(
    conn: sqlite3.Connection,
    person_id: str,
    full_name: str,
    short_name: str | None,
    age: int | None,
    origin_franchise: str | None,
    hometown: str | None = None,
    occupation: str | None = None,
    height_raw: str | None = None,
    weight_raw: str | None = None,
) -> None:
    conn.execute(
        """
        INSERT INTO people (
            person_id, full_name, short_name, latest_age, origin_franchise,
            hometown, occupation, height_raw, weight_raw
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(person_id) DO UPDATE SET
            full_name = COALESCE(excluded.full_name, people.full_name),
            short_name = COALESCE(excluded.short_name, people.short_name),
            latest_age = COALESCE(excluded.latest_age, people.latest_age),
            origin_franchise = COALESCE(excluded.origin_franchise, people.origin_franchise),
            hometown = COALESCE(excluded.hometown, people.hometown),
            occupation = COALESCE(excluded.occupation, people.occupation),
            height_raw = COALESCE(excluded.height_raw, people.height_raw),
            weight_raw = COALESCE(excluded.weight_raw, people.weight_raw),
            updated_at_utc = datetime('now')
        """,
        (
            person_id,
            full_name,
            short_name,
            age,
            origin_franchise,
            _clean_optional_text(hometown),
            _clean_optional_text(occupation),
            _clean_optional_text(height_raw),
            _clean_optional_text(weight_raw),
        ),
    )


def upsert_appearance(
    conn: sqlite3.Connection,
    person_id: str,
    franchise: str,
    season: int,
    role_or_wave: str | None,
    outcome_status: str | None,
    source_name: str,
    raw_payload: dict,
) -> None:
    app_id = f"{franchise.lower()}-s{season}-{person_id}-{source_name}"
    conn.execute(
        """
        INSERT INTO appearances (
            appearance_id, person_id, franchise, season, role_or_wave,
            outcome_status, source_name, raw_payload_json
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(appearance_id) DO UPDATE SET
            role_or_wave = COALESCE(excluded.role_or_wave, appearances.role_or_wave),
            outcome_status = COALESCE(excluded.outcome_status, appearances.outcome_status),
            raw_payload_json = excluded.raw_payload_json
        """,
        (
            app_id,
            person_id,
            franchise,
            season,
            role_or_wave,
            outcome_status,
            source_name,
            json.dumps(raw_payload, ensure_ascii=False),
        ),
    )


def upsert_appearance_v2(
    conn: sqlite3.Connection,
    person_id: str,
    franchise: str,
    season: int,
    role_or_wave: str | None,
    outcome_status: str | None,
    source_name: str,
    raw_payload: dict,
    edition: str | None = None,
) -> None:
    edition_slug = re.sub(r"[^a-z0-9]+", "-", (edition or "").strip().lower()).strip("-")
    app_id = (
        f"{franchise.lower()}-{edition_slug}-s{season}-{person_id}-{source_name}"
        if edition_slug
        else f"{franchise.lower()}-s{season}-{person_id}-{source_name}"
    )
    conn.execute(
        """
        INSERT INTO appearances (
            appearance_id, person_id, franchise, season, role_or_wave,
            outcome_status, source_name, raw_payload_json
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(appearance_id) DO UPDATE SET
            role_or_wave = COALESCE(excluded.role_or_wave, appearances.role_or_wave),
            outcome_status = COALESCE(excluded.outcome_status, appearances.outcome_status),
            raw_payload_json = excluded.raw_payload_json
        """,
        (
            app_id,
            person_id,
            franchise,
            season,
            role_or_wave,
            outcome_status,
            source_name,
            json.dumps(raw_payload, ensure_ascii=False),
        ),
    )


def load_bronze_file(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def ingest_new_bronze_batches(conn: sqlite3.Connection) -> None:
    # Love Is Blind UK
    lib_uk_path = BRONZE_DIR / "bronze_lib_uk_cast.json"
    if lib_uk_path.exists():
        b = load_bronze_file(lib_uk_path)
        for rec in b.get("records", []):
            if rec.get("season") is None:
                continue
            short_n = rec.get("short_name") or rec["full_name"].split()[0]
            pid = canonical_person_id(rec["full_name"], short_n)
            edition = rec.get("edition") or "UK"
            hometown, occupation, height_raw, weight_raw = extract_person_bio_fields(rec)
            upsert_person(
                conn,
                pid,
                rec["full_name"],
                short_n,
                rec.get("age"),
                "LOVE_IS_BLIND",
                hometown=hometown,
                occupation=occupation,
                height_raw=height_raw,
                weight_raw=weight_raw,
            )
            upsert_appearance_v2(
                conn,
                person_id=pid,
                franchise="LOVE_IS_BLIND",
                season=int(rec["season"]),
                role_or_wave=rec.get("occupation"),
                outcome_status=rec.get("result"),
                source_name=b["source_name"],
                raw_payload=rec,
                edition=edition,
            )

    # The Ultimatum (US & Queer Love)
    for ult_path in (
        BRONZE_DIR / "bronze_ultimatum_cast.json",
        BRONZE_DIR / "bronze_ultimatum_queer_love_cast.json",
    ):
        if ult_path.exists():
            b = load_bronze_file(ult_path)
            for rec in b.get("records", []):
                if rec.get("season") is None:
                    continue
                short_n = rec.get("short_name") or rec["full_name"].split()[0]
                pid = canonical_person_id(rec["full_name"], short_n)
                edition = rec.get("edition") or "US"
                partner = rec.get("original_partner")
                role = rec.get("role")
                role_label = f"{role} (partner: {partner})" if role and partner else (role or partner)
                hometown, occupation, height_raw, weight_raw = extract_person_bio_fields(rec)
                upsert_person(
                    conn,
                    pid,
                    rec["full_name"],
                    short_n,
                    rec.get("age"),
                    "THE_ULTIMATUM",
                    hometown=hometown,
                    occupation=occupation,
                    height_raw=height_raw,
                    weight_raw=weight_raw,
                )
                upsert_appearance_v2(
                    conn,
                    person_id=pid,
                    franchise="THE_ULTIMATUM",
                    season=int(rec["season"]),
                    role_or_wave=role_label,
                    outcome_status=rec.get("result") or rec.get("status"),
                    source_name=b["source_name"],
                    raw_payload=rec,
                    edition=edition,
                )


def ingest_silver(conn: sqlite3.Connection) -> dict[str, int]:
    ensure_silver_schema(conn)

    # 1. Seed existing Love Island islanders if present
    has_islanders = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='islanders'"
    ).fetchone()
    if has_islanders:
        li_rows = conn.execute(
            """
            SELECT franchise, season, full_name, short_name, age, entered_raw, outcome_status
            FROM islanders
            """
        ).fetchall()
        for fr, sea, full_n, short_n, age, entered_raw, status in li_rows:
            fr_code = f"LOVE_ISLAND_{str(fr or 'US').upper()}"
            pid = canonical_person_id(full_n or short_n or "unknown", short_n)
            raw_li = {
                "franchise": fr,
                "season": sea,
                "full_name": full_n,
                "short_name": short_n,
                "entered_raw": entered_raw,
                "outcome_status": status,
            }
            hometown, occupation, height_raw, weight_raw = extract_person_bio_fields(raw_li)
            upsert_person(
                conn,
                pid,
                full_n or short_n,
                short_n,
                age,
                fr_code,
                hometown=hometown,
                occupation=occupation,
                height_raw=height_raw,
                weight_raw=weight_raw,
            )
            upsert_appearance(
                conn,
                person_id=pid,
                franchise=fr_code,
                season=int(sea or 8),
                role_or_wave=entered_raw,
                outcome_status=status,
                source_name="love_island_sqlite",
                raw_payload=raw_li,
            )

    # 2. Ingest Too Hot to Handle (S1 + multi-season batch)
    for thth_path in (
        BRONZE_DIR / "bronze_thth_s1_cast.json",
        BRONZE_DIR / "bronze_thth_cast.json",
    ):
        if thth_path.exists():
            b = load_bronze_file(thth_path)
            source_name = b.get("source_name") or "wikipedia_thth_cast"
            for rec in b.get("records", []):
                full_name = (rec.get("full_name") or "").strip()
                if not full_name or rec.get("season") is None:
                    continue
                short_n = rec.get("short_name") or full_name.split()[0]
                pid = canonical_person_id(full_name, short_n)
                hometown, occupation, height_raw, weight_raw = extract_person_bio_fields(rec)
                upsert_person(
                    conn,
                    pid,
                    full_name,
                    short_n,
                    rec.get("age"),
                    "TOO_HOT_TO_HANDLE",
                    hometown=hometown,
                    occupation=occupation,
                    height_raw=height_raw,
                    weight_raw=weight_raw,
                )
                upsert_appearance(
                    conn,
                    person_id=pid,
                    franchise="TOO_HOT_TO_HANDLE",
                    season=int(rec["season"]),
                    role_or_wave=rec.get("entered"),
                    outcome_status=rec.get("status"),
                    source_name=rec.get("source_name") or source_name,
                    raw_payload=rec,
                )

    # 3. Ingest Love Is Blind US
    lib_path = BRONZE_DIR / "bronze_love_is_blind_cast.json"
    if lib_path.exists():
        b = load_bronze_file(lib_path)
        source_name = b.get("source_name") or "wikipedia_love_is_blind_us_participants"
        for rec in b.get("records", []):
            full_name = (rec.get("full_name") or "").strip()
            if not full_name or rec.get("season") is None:
                continue
            short_n = rec.get("short_name") or full_name.split()[0]
            pid = canonical_person_id(full_name, short_n)
            hometown, occupation, height_raw, weight_raw = extract_person_bio_fields(rec)
            upsert_person(
                conn,
                pid,
                full_name,
                short_n,
                rec.get("age"),
                "LOVE_IS_BLIND",
                hometown=hometown,
                occupation=occupation,
                height_raw=height_raw,
                weight_raw=weight_raw,
            )
            upsert_appearance_v2(
                conn,
                person_id=pid,
                franchise="LOVE_IS_BLIND",
                season=int(rec["season"]),
                role_or_wave=rec.get("occupation"),
                outcome_status=rec.get("outcome_status") or rec.get("result"),
                source_name=source_name,
                raw_payload=rec,
                edition=rec.get("edition") or "US",
            )

    # 4. Ingest Love Is Blind UK and The Ultimatum batches
    ingest_new_bronze_batches(conn)

    # 5. Ingest Perfect Match S1-S4 & derive crossover_links
    pm_path = BRONZE_DIR / "bronze_perfect_match_cast.json"
    if pm_path.exists():
        b = load_bronze_file(pm_path)
        for rec in b.get("records", []):
            short_n = rec.get("short_name") or rec["full_name"].split()[0]
            pid = canonical_person_id(rec["full_name"], short_n)
            origin_show = str(rec.get("origin_show") or "").upper().replace(" ", "_")
            origin_season = rec.get("origin_season")
            hometown, occupation, height_raw, weight_raw = extract_person_bio_fields(rec)

            upsert_person(
                conn,
                person_id=pid,
                full_name=rec["full_name"],
                short_name=short_n,
                age=rec.get("age"),
                origin_franchise=origin_show or None,
                hometown=hometown,
                occupation=occupation,
                height_raw=height_raw,
                weight_raw=weight_raw,
            )
            upsert_appearance(
                conn,
                person_id=pid,
                franchise="PERFECT_MATCH",
                season=int(rec["season"]),
                role_or_wave=f"Origin: {rec.get('origin_show')} S{origin_season or '?'}",
                outcome_status=rec.get("status"),
                source_name=b["source_name"],
                raw_payload=rec,
            )

            if origin_show:
                conn.execute(
                    """
                    INSERT INTO crossover_links (
                        person_id, from_franchise, from_season, to_franchise, to_season, link_type
                    )
                    VALUES (?, ?, ?, 'PERFECT_MATCH', ?, 'alumni_crossover')
                    ON CONFLICT(person_id, from_franchise, from_season, to_franchise, to_season, link_type)
                    DO NOTHING
                    """,
                    (pid, origin_show, origin_season, int(rec["season"])),
                )

    # 6. Ingest Temptation Island cast
    ti_path = BRONZE_DIR / "bronze_temptation_island_cast.json"
    if ti_path.exists():
        b = load_bronze_file(ti_path)
        source_name = b.get("source_name") or "wikipedia_temptation_island"
        for rec in b.get("records", []):
            full_name = (rec.get("full_name") or "").strip()
            if not full_name or rec.get("season") is None:
                continue
            short_n = rec.get("short_name") or full_name.split()[0]
            pid = canonical_person_id(full_name, short_n)
            hometown, occupation, height_raw, weight_raw = extract_person_bio_fields(rec)
            upsert_person(
                conn,
                person_id=pid,
                full_name=full_name,
                short_name=short_n,
                age=rec.get("age"),
                origin_franchise="TEMPTATION_ISLAND",
                hometown=hometown,
                occupation=occupation,
                height_raw=height_raw,
                weight_raw=weight_raw,
            )
            upsert_appearance_v2(
                conn,
                person_id=pid,
                franchise="TEMPTATION_ISLAND",
                season=int(rec["season"]),
                role_or_wave=rec.get("role_or_wave") or rec.get("occupation"),
                outcome_status=rec.get("outcome_status") or rec.get("status"),
                source_name=rec.get("source_name") or source_name,
                raw_payload=rec,
                edition=rec.get("edition") or "US",
            )

    conn.commit()
    return {
        "people": conn.execute("SELECT COUNT(*) FROM people").fetchone()[0],
        "appearances": conn.execute("SELECT COUNT(*) FROM appearances").fetchone()[0],
        "crossover_links": conn.execute("SELECT COUNT(*) FROM crossover_links").fetchone()[0],
    }


def main() -> None:
    conn = sqlite3.connect(DB_PATH)
    counts = ingest_silver(conn)
    conn.close()
    print(f"[SILVER] Upserted into {DB_PATH}: {counts}")


if __name__ == "__main__":
    main()