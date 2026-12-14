import json
import re
import sqlite3
from pathlib import Path

DB_PATH = Path("data/love_island/love_island.sqlite")
AU_JSON_PATH = Path("data/love_island/au_s8_wiki_tables.json")

NON_ISLANDER_LABELS = {"", "notes", "walked", "dumped", "ref", "key", "legend"}


def extract_day_num(text: str | None) -> int | None:
    if not text:
        return None
    m = re.search(r"\bDay\s*(\d+)\b", str(text), re.IGNORECASE)
    return int(m.group(1)) if m else None


def normalize_short_name(full_or_grid_name: str) -> str:
    cleaned = re.sub(r"\s*\[[^\]]*\]", "", str(full_or_grid_name)).strip()
    nick = re.search(r'"([^"]+)"', cleaned)
    if nick:
        return nick.group(1).strip()
    return cleaned.split()[0] if cleaned else ""


def clean_status(raw_status: str) -> str:
    return re.sub(r"\[\s*\d+\s*\]", "", str(raw_status or "")).strip()


def load_au_s8(season: int = 8) -> None:
    tables = json.loads(AU_JSON_PATH.read_text(encoding="utf-8"))
    t0_rows = tables[0]["rows"]
    t1_rows = tables[1]["rows"]
    t3_rows = tables[3]["rows"]

    conn = sqlite3.connect(DB_PATH)

    conn.execute("DELETE FROM islanders WHERE franchise = 'AU' AND season = ?", (season,))
    conn.execute("DELETE FROM coupling_events WHERE franchise = 'AU' AND season = ?", (season,))
    conn.execute("DELETE FROM episodes WHERE franchise = 'AU' AND season = ?", (season,))

    # 1. Islanders (Table 0)
    # ['Name', 'Age', 'Hometown', 'Occupation', 'Entered', 'Exited', 'Status', 'Ref']
    known_islanders: set[str] = set()
    for r in t0_rows[1:]:
        # Skip short rowspan continuation rows like ['Day 1', 'Day 13', 'Dumped']
        if len(r) < 5 or not r[0].strip() or r[0].strip().lower().startswith("day "):
            continue

        full_name = re.sub(r"\s*\[[^\]]*\]", "", r[0]).strip()
        short_name = normalize_short_name(full_name)
        known_islanders.add(short_name.lower())

        age = int(r[1]) if r[1].strip().isdigit() else None
        hometown = r[2].strip()
        entered_raw = r[4].strip()

        # Handle TBA rowspan where r[5] is 'Participating' instead of an exit day
        col5 = clean_status(r[5]) if len(r) > 5 else ""
        col6 = clean_status(r[6]) if len(r) > 6 else ""

        if col5.lower() == "participating":
            exited_raw = "TBA"
            status_raw = "Participating"
        else:
            exited_raw = col5
            status_raw = col6

        entry_day = extract_day_num(entered_raw)
        exit_day = None if exited_raw.upper() == "TBA" else extract_day_num(exited_raw)

        conn.execute(
            """
            INSERT INTO islanders (
                season, full_name, short_name, age, hometown,
                entered_raw, exited_raw, entry_day, exit_day, outcome_status, franchise
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'AU')
            """,
            (
                season, full_name, short_name, age, hometown,
                entered_raw, exited_raw, entry_day, exit_day, status_raw,
            ),
        )

    # 2. Coupling & Ceremony Events (Table 1)
    # Row 0: ['', 'Week 1', 'Week 2', 'Week 3', 'Week 4']
    # Row 1: ['Day 1', 'Day 2', ...] -> aligns with data columns 1..N (offset +1 from r[0] Islander name)
    week_row = t1_rows[0] if len(t1_rows) > 0 else []
    day_headers = [h for h in (t1_rows[1] if len(t1_rows) > 1 else []) if extract_day_num(h) is not None]

    week_by_data_col: dict[int, str] = {}
    current_week = "Week 1"
    for data_col in range(1, len(day_headers) + 1):
        if data_col < len(week_row) and week_row[data_col].strip():
            current_week = week_row[data_col].strip()
        week_by_data_col[data_col] = current_week

    for ceremony_order, h_text in enumerate(day_headers, start=1):
        d_num = extract_day_num(h_text)
        data_col = ceremony_order  # column 0 is Islander name; column 1 is Day 1
        week_label = week_by_data_col.get(data_col, "Week 1")

        for r in t1_rows[3:]:
            if not r:
                continue
            raw_name = r[0].strip()
            if raw_name.lower() in NON_ISLANDER_LABELS:
                continue
            isl_short = normalize_short_name(raw_name)
            if known_islanders and isl_short.lower() not in known_islanders:
                continue
            if data_col >= len(r):
                continue

            cell_text = re.sub(r"\s*\[[^\]]*\]", "", r[data_col]).strip()
            if not cell_text:
                continue

            lower = cell_text.lower()
            if "not in villa" in lower:
                state_code = "NOT_IN_VILLA"
                partner_short = None
            elif "vulnerable" in lower:
                state_code = "VULNERABLE"
                partner_short = None
            elif "dumped" in lower:
                state_code = "DUMPED"
                partner_short = None
            elif "walked" in lower:
                state_code = "WALKED"
                partner_short = None
            else:
                state_code = "COUPLED"
                cand = normalize_short_name(cell_text)
                partner_short = None if cand.lower() == isl_short.lower() else cand

            conn.execute(
                """
                INSERT INTO coupling_events (
                    season, ceremony_order, week_label, day_label, event_day,
                    islander_short_name, partner_short_name, state_code, raw_cell_text, franchise
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'AU')
                """,
                (
                    season, ceremony_order, week_label, h_text.strip(), d_num,
                    isl_short, partner_short, state_code, cell_text,
                ),
            )

    # 3. Episodes (Table 3)
    current_week = "1"
    for r in t3_rows[1:]:
        if not r:
            continue
        if len(r) >= 5:
            current_week = r[0].strip() or current_week
            ep_raw = r[1].strip()
            airdate = r[2].strip()
            days_str = r[4].strip()
        elif len(r) == 4:
            ep_raw = r[0].strip()
            airdate = r[1].strip()
            days_str = r[3].strip()
        else:
            continue

        m = re.search(r"\d+", ep_raw)
        if not m:
            continue
        ep_num = int(m.group(0))
        week_match = re.search(r"\d+", current_week)
        week_num = int(week_match.group(0)) if week_match else None
        summary_text = f"Week {week_num} | {days_str}".strip(" |") if week_num else days_str

        conn.execute(
            """
            INSERT INTO episodes (
                season, episode_number, airdate, title, summary, franchise
            ) VALUES (?, ?, ?, ?, ?, 'AU')
            """,
            (season, ep_num, airdate, "", summary_text),
        )

    conn.commit()
    isl_cnt = conn.execute(
        "SELECT COUNT(*) FROM islanders WHERE franchise='AU' AND season=?", (season,)
    ).fetchone()[0]
    evt_cnt = conn.execute(
        "SELECT COUNT(*) FROM coupling_events WHERE franchise='AU' AND season=?", (season,)
    ).fetchone()[0]
    ep_cnt = conn.execute(
        "SELECT COUNT(*) FROM episodes WHERE franchise='AU' AND season=?", (season,)
    ).fetchone()[0]
    conn.close()
    print(f"Loaded AU S{season}: {isl_cnt} islanders, {evt_cnt} coupling_events, {ep_cnt} episodes")


if __name__ == "__main__":
    load_au_s8()