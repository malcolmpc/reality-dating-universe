from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BRONZE_PATH = ROOT / "data" / "universe" / "bronze_love_island_cast.json"
DB_PATH = ROOT / "data" / "love_island" / "love_island.sqlite"

NON_CONTESTANT_EXACT = {
    "name",
    "contestant",
    "islander",
    "notes",
    "note",
    "total",
    "average",
    "winner",
    "runner-up",
    "runner up",
}


def normalize_key(name: str) -> str:
    cleaned = re.sub(r"\([^)]*\)", " ", name or "")
    cleaned = re.sub(r"[\"“”'].*?[\"“”']", " ", cleaned)
    cleaned = re.sub(r"[^a-zA-Z0-9\s-]", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip().lower()


def extract_short_name(raw_name: str) -> str | None:
    quoted = re.findall(r"[\"“”']([^\"“”']+)[\"“”']", raw_name or "")
    if quoted:
        return quoted[0].strip()
    parts = normalize_key(raw_name).split()
    return parts[0].title() if parts else None


def clean_display_name(raw_name: str) -> str:
    return re.sub(r"\s+", " ", (raw_name or "").strip())


def is_valid_contestant_name(name: str | None) -> bool:
    if not name:
        return False
    low = name.strip().lower()
    if low in NON_CONTESTANT_EXACT or len(low) < 2:
        return False
    if low.startswith(("series ", "season ", "note ", "reference")):
        return False
    return True


def table_columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}


def ensure_tables(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS people (
            person_id TEXT PRIMARY KEY,
            full_name TEXT NOT NULL,
            short_name TEXT,
            latest_age INTEGER,
            origin_franchise TEXT
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS appearances (
            appearance_id TEXT PRIMARY KEY,
            person_id TEXT NOT NULL,
            franchise TEXT NOT NULL,
            season INTEGER,
            role_or_wave TEXT,
            outcome_status TEXT,
            source_name TEXT,
            raw_payload_json TEXT,
            UNIQUE(person_id, franchise, season, source_name, role_or_wave)
        )
        """
    )


def upsert_person(
    conn: sqlite3.Connection,
    person_id: str,
    full_name: str,
    short_name: str | None,
    age: int | None,
    origin_franchise: str,
) -> None:
    cols = table_columns(conn, "people")
    values: dict[str, object] = {}
    if "person_id" in cols:
        values["person_id"] = person_id
    if "full_name" in cols:
        values["full_name"] = full_name
    elif "name" in cols:
        values["name"] = full_name
    if "short_name" in cols:
        values["short_name"] = short_name
    if "latest_age" in cols and age is not None:
        values["latest_age"] = age
    elif "age" in cols and age is not None:
        values["age"] = age
    if "origin_franchise" in cols:
        values["origin_franchise"] = origin_franchise

    insert_cols = list(values.keys())
    placeholders = ", ".join(["?"] * len(insert_cols))
    col_sql = ", ".join(insert_cols)

    update_assignments = []
    for col in insert_cols:
        if col == "person_id":
            continue
        if col in {"latest_age", "age"}:
            update_assignments.append(f"{col} = COALESCE(?, {col})")
        elif col == "short_name":
            update_assignments.append(f"{col} = COALESCE({col}, ?)")
        elif col == "origin_franchise":
            update_assignments.append(f"{col} = COALESCE({col}, ?)")
        else:
            update_assignments.append(f"{col} = ?")

    update_sql = ", ".join(update_assignments)
    params = list(values.values()) + [
        values[c] for c in insert_cols if c != "person_id"
    ]

    conn.execute(
        f"""
        INSERT INTO people ({col_sql})
        VALUES ({placeholders})
        ON CONFLICT(person_id) DO UPDATE SET {update_sql}
        """,
        params,
    )


def upsert_appearance(
    conn: sqlite3.Connection,
    appearance_id: str,
    person_id: str,
    franchise_label: str,
    season: int | None,
    role_or_wave: str | None,
    outcome_status: str | None,
    source_name: str,
    raw_payload_json: str,
) -> None:
    cols = table_columns(conn, "appearances")
    values: dict[str, object] = {}
    if "appearance_id" in cols:
        values["appearance_id"] = appearance_id
    if "person_id" in cols:
        values["person_id"] = person_id
    if "franchise" in cols:
        values["franchise"] = franchise_label
    if "season" in cols:
        values["season"] = season
    if "role_or_wave" in cols:
        values["role_or_wave"] = role_or_wave or ""
    if "outcome_status" in cols:
        values["outcome_status"] = outcome_status
    if "source_name" in cols:
        values["source_name"] = source_name or ""
    if "raw_payload_json" in cols:
        values["raw_payload_json"] = raw_payload_json

    insert_cols = list(values.keys())
    placeholders = ", ".join(["?"] * len(insert_cols))
    col_sql = ", ".join(insert_cols)
    conflict_cols = [
        c
        for c in ("person_id", "franchise", "season", "source_name", "role_or_wave")
        if c in cols
    ]
    update_cols = [
        c for c in insert_cols if c not in conflict_cols and c != "appearance_id"
    ]

    if conflict_cols and update_cols:
        conflict_target = ", ".join(conflict_cols)
        update_sql = ", ".join(f"{c} = excluded.{c}" for c in update_cols)
        conn.execute(
            f"""
            INSERT INTO appearances ({col_sql})
            VALUES ({placeholders})
            ON CONFLICT({conflict_target}) DO UPDATE SET {update_sql}
            """,
            list(values.values()),
        )
    elif conflict_cols:
        conflict_target = ", ".join(conflict_cols)
        conn.execute(
            f"""
            INSERT INTO appearances ({col_sql})
            VALUES ({placeholders})
            ON CONFLICT({conflict_target}) DO NOTHING
            """,
            list(values.values()),
        )
    else:
        conn.execute(
            f"""
            INSERT OR REPLACE INTO appearances ({col_sql})
            VALUES ({placeholders})
            """,
            list(values.values()),
        )


def main() -> None:
    if not BRONZE_PATH.exists():
        raise FileNotFoundError(f"Missing bronze file: {BRONZE_PATH}")

    bronze = json.loads(BRONZE_PATH.read_text(encoding="utf-8"))
    records = bronze.get("records", [])

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)

    try:
        ensure_tables(conn)
        p_cols = table_columns(conn, "people")
        id_col = "person_id" if "person_id" in p_cols else "id"
        name_col = "full_name" if "full_name" in p_cols else "name"

        existing_by_norm: dict[str, str] = {}
        for pid, pname in conn.execute(
            f"SELECT {id_col}, {name_col} FROM people WHERE {name_col} IS NOT NULL"
        ):
            norm = normalize_key(str(pname))
            if norm and norm not in existing_by_norm:
                existing_by_norm[norm] = str(pid)

        people_upserted = 0
        appearances_upserted = 0
        skipped_rows = 0

        for rec in records:
            raw_name = clean_display_name(rec.get("name") or "")
            if not is_valid_contestant_name(raw_name):
                skipped_rows += 1
                continue

            norm_key = normalize_key(raw_name)
            if not norm_key:
                skipped_rows += 1
                continue

            edition = (rec.get("edition") or "UK").upper()
            season = rec.get("season")
            franchise_label = (
                f"Love Island ({edition})"
                if edition != "ALL_STARS"
                else "Love Island: All Stars"
            )

            if norm_key in existing_by_norm:
                person_id = existing_by_norm[norm_key]
            else:
                slug = re.sub(r"[^a-z0-9]+", "-", norm_key).strip("-")
                digest = hashlib.sha1(norm_key.encode("utf-8")).hexdigest()[:6]
                person_id = f"person-{slug}-{digest}"
                existing_by_norm[norm_key] = person_id

            short_name = extract_short_name(raw_name)
            age = rec.get("age")
            status = rec.get("status")
            role_or_wave = (
                rec.get("raw_columns", {}).get("role")
                or rec.get("raw_columns", {}).get("entry")
                or rec.get("raw_columns", {}).get("status")
                or ""
            )

            upsert_person(
                conn=conn,
                person_id=person_id,
                full_name=raw_name,
                short_name=short_name,
                age=age if isinstance(age, int) else None,
                origin_franchise=franchise_label,
            )
            people_upserted += 1

            app_hash = hashlib.sha1(
                f"{person_id}|{edition}|{season}|{raw_name}|{rec.get('bronze_id')}".encode(
                    "utf-8"
                )
            ).hexdigest()[:12]
            appearance_id = f"app-li-{edition.lower()}-s{season or 'x'}-{app_hash}"

            upsert_appearance(
                conn=conn,
                appearance_id=appearance_id,
                person_id=person_id,
                franchise_label=franchise_label,
                season=season if isinstance(season, int) else None,
                role_or_wave=str(role_or_wave),
                outcome_status=str(status) if status else None,
                source_name=rec.get("source_title")
                or "Wikipedia Love Island Contestants",
                raw_payload_json=json.dumps(rec, ensure_ascii=False),
            )
            appearances_upserted += 1

        conn.commit()

        total_people = conn.execute("SELECT COUNT(*) FROM people").fetchone()[0]
        total_appearances = conn.execute("SELECT COUNT(*) FROM appearances").fetchone()[0]
        print(
            f"Ingested at {datetime.now(timezone.utc).isoformat()} | "
            f"processed={people_upserted}, appearances_upserted={appearances_upserted}, "
            f"skipped={skipped_rows} | DB totals: people={total_people}, appearances={total_appearances}"
        )
    finally:
        conn.close()


if __name__ == "__main__":
    main()