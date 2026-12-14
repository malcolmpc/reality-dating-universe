import json
from pathlib import Path
import re
import sqlite3

DB_PATH = Path("data/love_island/love_island.sqlite")
CAST_FILES = [
    Path("data/universe/bronze_ultimatum_cast.json"),
    Path("data/universe/bronze_ultimatum_queer_love_cast.json"),
]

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
}


def norm_key(name: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"\[[^\]]*\]", "", name or "").strip().lower())


def canonical_person_id(full_name: str) -> str:
    key = norm_key(full_name)
    if key in PERSON_ALIASES:
        return PERSON_ALIASES[key]
    return re.sub(r"[^a-z0-9]+", "-", key).strip("-") or "unknown"


def main() -> None:
    conn = sqlite3.connect(DB_PATH)

    # Clear stale THE_ULTIMATUM rows so old S1 records don't linger
    conn.execute("DELETE FROM appearances WHERE UPPER(franchise) = 'THE_ULTIMATUM'")

    count = 0
    for path in CAST_FILES:
        if not path.exists():
            continue
        payload = json.loads(path.read_text(encoding="utf-8"))
        source_name = payload.get("source_name") or "wikipedia_contestants_table"

        for rec in payload.get("records") or []:
            full_name = (rec.get("full_name") or "").strip()
            if not full_name:
                continue

            season = int(rec.get("season") or 1)
            edition = (rec.get("edition") or "US").strip()
            pid = canonical_person_id(full_name)
            age = rec.get("age")
            age_int = int(age) if isinstance(age, (int, float)) or (isinstance(age, str) and age.isdigit()) else None

            conn.execute(
                """
                INSERT INTO people (person_id, full_name, short_name, latest_age, origin_franchise)
                VALUES (?, ?, ?, ?, 'THE_ULTIMATUM')
                ON CONFLICT(person_id) DO UPDATE SET
                    full_name = COALESCE(excluded.full_name, people.full_name),
                    latest_age = COALESCE(excluded.latest_age, people.latest_age),
                    updated_at_utc = datetime('now')
                """,
                (pid, full_name, full_name.split()[0], age_int),
            )

            role = rec.get("role") or ""
            orig_partner = rec.get("original_partner") or ""
            role_or_wave = f"{role} (orig: {orig_partner})" if orig_partner else role
            outcome = rec.get("result") or rec.get("status")
            edition_slug = re.sub(r"[^a-z0-9]+", "-", edition.lower()).strip("-") or "us"
            app_id = f"the_ultimatum-{edition_slug}-s{season}-{pid}-{source_name}"

            conn.execute(
                """
                INSERT INTO appearances (
                    appearance_id, person_id, franchise, season, role_or_wave,
                    outcome_status, source_name, raw_payload_json
                )
                VALUES (?, ?, 'THE_ULTIMATUM', ?, ?, ?, ?, ?)
                ON CONFLICT(appearance_id) DO UPDATE SET
                    season = excluded.season,
                    role_or_wave = COALESCE(excluded.role_or_wave, appearances.role_or_wave),
                    outcome_status = COALESCE(excluded.outcome_status, appearances.outcome_status),
                    raw_payload_json = excluded.raw_payload_json
                """,
                (app_id, pid, season, role_or_wave, outcome, source_name, json.dumps(rec, ensure_ascii=False)),
            )
            count += 1

    conn.commit()
    conn.close()
    print(f"Loaded {count} THE_ULTIMATUM contestant appearances into Silver.")


if __name__ == "__main__":
    main()