import json
import re
import sqlite3
from pathlib import Path

DATA_DIR = Path("data/love_island")
WIKI_PATH = DATA_DIR / "us_s8_wiki_tables.json"
EPISODES_PATH = DATA_DIR / "love_island_usa_episodes.json"
DB_PATH = DATA_DIR / "love_island.sqlite"

FOOTER_LABELS = {"removed", "dumped", "notes", "references", ""}

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS islanders (
    islander_id INTEGER PRIMARY KEY AUTOINCREMENT,
    season INTEGER NOT NULL,
    full_name TEXT NOT NULL,
    short_name TEXT NOT NULL,
    age INTEGER,
    hometown TEXT,
    entered_raw TEXT,
    exited_raw TEXT,
    entry_day INTEGER,
    exit_day INTEGER,
    outcome_status TEXT,
    UNIQUE(season, full_name)
);

CREATE TABLE IF NOT EXISTS coupling_events (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    season INTEGER NOT NULL,
    ceremony_order INTEGER NOT NULL,
    week_label TEXT NOT NULL,
    day_label TEXT NOT NULL,
    event_day INTEGER,
    islander_short_name TEXT NOT NULL,
    partner_short_name TEXT,
    state_code TEXT NOT NULL, -- COUPLED, SAFE_HOLD, SINGLE, VOTE_ACTION, FINALIST, DUMPED, REMOVED, NOT_IN_VILLA
    raw_cell_text TEXT NOT NULL,
    UNIQUE(season, ceremony_order, islander_short_name)
);

CREATE TABLE IF NOT EXISTS episodes (
    episode_id INTEGER PRIMARY KEY,
    season INTEGER NOT NULL,
    episode_number INTEGER,
    airdate TEXT,
    title TEXT,
    summary TEXT
);
"""


def clean_text(val: str) -> str:
    val = re.sub(r"\[[^\]]*\]", "", val)
    return re.sub(r"\s+", " ", val).strip()


def extract_day_num(text: str) -> int | None:
    m = re.search(r"Day\s+(\d+)", text, flags=re.IGNORECASE)
    return int(m.group(1)) if m else None


def classify_cell(raw_val: str) -> tuple[str, str | None, str]:
    """
    Returns (state_code, partner_short_name, outcome_tag).
    """
    val = clean_text(raw_val)
    low = val.lower()

    # 1. Explicit finale placements
    if "winner" in low:
        return ("FINALIST", None, "WINNER")
    if "runner-up" in low:
        return ("FINALIST", None, "RUNNER_UP")
    if "third place" in low or "3rd place" in low:
        return ("FINALIST", None, "THIRD_PLACE")
    if "fourth place" in low or "4th place" in low:
        return ("FINALIST", None, "FOURTH_PLACE")
    if low == "finalist":
        return ("FINALIST", None, "FINALIST")

    # 2. Voting actions MUST be checked before "dump"
    if " to dump" in low or " to save" in low:
        return ("VOTE_ACTION", None, "")

    # 3. Explicit exits / removals
    if "removed" in low or "ejected" in low or "walked" in low:
        return ("REMOVED", None, "REMOVED")
    if "re-dumped" in low or "dump" in low or "eliminat" in low:
        return ("DUMPED", None, "DUMPED")

    # 4. Non-coupled villa states
    if not val or low in {"—", "-", "n/a", "not in villa", "not yet in villa"}:
        return ("NOT_IN_VILLA", None, "")
    if low in {"single", "unpaired"}:
        return ("SINGLE", None, "")
    if low in {"safe", "vulnerable"}:
        return ("SAFE_HOLD", None, "")

    # 5. Partner name
    partner = re.sub(r"\s*\([^)]*\)", "", val).strip()
    return ("COUPLED", partner, "")

def load_episodes(conn: sqlite3.Connection, season: int = 8) -> int:
    if not EPISODES_PATH.exists():
        return 0
    payload = json.loads(EPISODES_PATH.read_text(encoding="utf-8"))
    count = 0
    for ep in payload.get("episodes", []):
        if ep.get("season") != season:
            continue
        conn.execute(
            """
            INSERT OR REPLACE INTO episodes
                (episode_id, season, episode_number, airdate, title, summary)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                ep.get("id"),
                season,
                ep.get("number"),
                ep.get("airdate"),
                ep.get("name"),
                clean_text(re.sub(r"<[^>]+>", "", ep.get("summary") or "")),
            ),
        )
        count += 1
    return count


def load_islanders(conn: sqlite3.Connection, table0_rows: list[list[str]], season: int = 8) -> int:
    count = 0
    for row in table0_rows[1:]:
        if len(row) < 6:
            continue
        full_name = clean_text(row[0])
        if not full_name or full_name.lower() in FOOTER_LABELS:
            continue

        short_name = full_name.split()[0]
        age_match = re.search(r"\d+", row[1])
        age = int(age_match.group(0)) if age_match else None
        hometown = clean_text(row[2])
        entered_raw = clean_text(row[3])
        exited_raw = clean_text(row[4])
        status = clean_text(row[5])

        conn.execute(
            """
            INSERT OR REPLACE INTO islanders
                (season, full_name, short_name, age, hometown,
                 entered_raw, exited_raw, entry_day, exit_day, outcome_status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                season,
                full_name,
                short_name,
                age,
                hometown,
                entered_raw,
                exited_raw,
                extract_day_num(entered_raw),
                extract_day_num(exited_raw),
                status,
            ),
        )
        count += 1
    return count


def load_coupling_grid(conn: sqlite3.Connection, table1_rows: list[list[str]], season: int = 8) -> int:
    weeks = [clean_text(c) for c in table1_rows[0]]
    days = [clean_text(c) for c in table1_rows[1]]

    col_meta = []
    for c_idx in range(1, len(days)):
        w_label = weeks[c_idx] if c_idx < len(weeks) else ""
        d_label = days[c_idx]
        if not d_label and not w_label:
            continue
        col_meta.append((c_idx, w_label, d_label, extract_day_num(d_label)))

    inserted = 0
    for row in table1_rows[2:]:
        islander = clean_text(row[0])
        if islander.lower() in FOOTER_LABELS:
            break

        last_outcome = ""
        for order_idx, (c_idx, w_label, d_label, ev_day) in enumerate(col_meta, start=1):
            raw_cell = row[c_idx] if c_idx < len(row) else ""
            cleaned_cell = clean_text(raw_cell)
            state_code, partner, outcome_tag = classify_cell(cleaned_cell)

            effective_day = ev_day
            if state_code in {"DUMPED", "REMOVED"}:
                cell_day = extract_day_num(cleaned_cell)
                if cell_day is not None:
                    effective_day = cell_day

            if outcome_tag:
                last_outcome = outcome_tag
            elif state_code in {"DUMPED", "REMOVED"}:
                last_outcome = state_code

            conn.execute(
                """
                INSERT OR REPLACE INTO coupling_events
                    (season, ceremony_order, week_label, day_label, event_day,
                     islander_short_name, partner_short_name, state_code, raw_cell_text)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    season,
                    order_idx,
                    w_label,
                    d_label,
                    effective_day,
                    islander,
                    partner,
                    state_code,
                    cleaned_cell,
                ),
            )
            inserted += 1

        if last_outcome:
            conn.execute(
                """
                UPDATE islanders
                SET outcome_status = ?
                WHERE season = ? AND short_name = ?
                """,
                (last_outcome, season, islander),
            )
    return inserted


def print_report(conn: sqlite3.Connection, season: int = 8) -> None:
    outcomes = dict(
        conn.execute(
            "SELECT short_name, COALESCE(outcome_status, '') FROM islanders WHERE season = ?",
            (season,),
        ).fetchall()
    )
    rows = conn.execute(
        """
        SELECT islander_short_name, ceremony_order, day_label, partner_short_name, state_code
        FROM coupling_events
        WHERE season = ?
        ORDER BY islander_short_name, ceremony_order
        """,
        (season,),
    ).fetchall()

    by_person: dict[str, list[tuple]] = {}
    for r in rows:
        by_person.setdefault(r[0], []).append(r)

    print(f"\n{'Islander':<12} {'Coupled':>7} {'Safe':>5} {'Single':>6} {'Switches':>8} {'Outcome':<14}")
    print("-" * 62)
    for name, events in sorted(by_person.items()):
        partners = []
        coupled = safe = single = 0
        for _, _, _, partner, state in events:
            if state == "COUPLED" and partner:
                coupled += 1
                if not partners or partners[-1] != partner:
                    partners.append(partner)
            elif state == "SAFE_HOLD":
                safe += 1
            elif state == "SINGLE":
                single += 1
        switches = max(0, len(partners) - 1)
        outcome = outcomes.get(name) or events[-1][4]
        print(f"{name:<12} {coupled:>7} {safe:>5} {single:>6} {switches:>8} {outcome:<14}")


def main() -> None:
    tables = json.loads(WIKI_PATH.read_text(encoding="utf-8"))
    if DB_PATH.exists():
        DB_PATH.unlink()

    conn = sqlite3.connect(DB_PATH)
    conn.executescript(SCHEMA_SQL)

    ep_n = load_episodes(conn, season=8)
    isl_n = load_islanders(conn, tables[0]["rows"], season=8)
    ev_n = load_coupling_grid(conn, tables[1]["rows"], season=8)
    conn.commit()

    print(f"Loaded: {ep_n} episodes | {isl_n} islanders | {ev_n} coupling_events -> {DB_PATH}")
    print_report(conn, season=8)


if __name__ == "__main__":
    main()