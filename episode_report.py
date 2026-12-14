import csv
import json
import re
import sqlite3
from pathlib import Path

DATA_DIR = Path("data/love_island")
DB_PATH = DATA_DIR / "love_island.sqlite"
WIKI_PATH = DATA_DIR / "us_s8_wiki_tables.json"
CSV_OUT = DATA_DIR / "s8_episode_report.csv"


def load_wiki_episode_days(wiki_path: Path = WIKI_PATH) -> dict[int, str]:
    """Pulls episode_number -> Day(s) string from Table 3 if available."""
    if not wiki_path.exists():
        return {}
    tables = json.loads(wiki_path.read_text(encoding="utf-8"))
    if len(tables) <= 3 or not tables[3].get("rows"):
        return {}

    rows = tables[3]["rows"]
    header = [c.strip().lower() for c in rows[0]]
    ep_idx = next((i for i, h in enumerate(header) if "no. in season" in h or "episode" in h), 1)
    day_idx = next((i for i, h in enumerate(header) if "day" in h), None)
    if day_idx is None:
        return {}

    mapping: dict[int, str] = {}
    for r in rows[1:]:
        if max(ep_idx, day_idx) >= len(r):
            continue
        m = re.search(r"\d+", r[ep_idx])
        if m:
            mapping[int(m.group(0))] = " ".join(r[day_idx].split())
    return mapping


def expand_day_range(day_text: str) -> list[int]:
    """Expands strings like 'Day 1', 'Days 2–3', or '1, 4' into villa day ints."""
    days: set[int] = set()
    for start_s, end_s in re.findall(r"(\d+)\s*[–-]\s*(\d+)", day_text):
        start_d, end_d = int(start_s), int(end_s)
        if start_d <= end_d:
            days.update(range(start_d, end_d + 1))
    for single_s in re.findall(r"\b(\d+)\b", day_text):
        days.add(int(single_s))
    return sorted(days)


def count_active_islanders(
    islanders: list[tuple],
    matched_days: list[int],
    strict_end_of_day: bool = True,
) -> int:
    """Counts distinct islanders active on at least one matched day."""
    if not matched_days:
        return 0
    active_names: set[str] = set()
    for name, entry_day, exit_day in islanders:
        start = entry_day if entry_day is not None else 1
        end = exit_day if exit_day is not None else 999
        for d in matched_days:
            if strict_end_of_day:
                if start <= d < end:
                    active_names.add(name)
                    break
            else:
                if start <= d <= end:
                    active_names.add(name)
                    break
    return len(active_names)


def build_report(conn: sqlite3.Connection, season: int = 8) -> list[dict]:
    wiki_days = load_wiki_episode_days()

    events = conn.execute(
        """
        SELECT event_day, state_code, COUNT(DISTINCT islander_short_name)
        FROM coupling_events
        WHERE season = ? AND event_day IS NOT NULL
        GROUP BY event_day, state_code
        """,
        (season,),
    ).fetchall()

    by_day: dict[int, dict[str, int]] = {}
    for ev_day, state, cnt in events:
        bucket = by_day.setdefault(ev_day, {})
        bucket[state] = cnt

    islanders = conn.execute(
        """
        SELECT short_name, entry_day, exit_day
        FROM islanders
        WHERE season = ?
        """,
        (season,),
    ).fetchall()

    episodes = conn.execute(
        """
        SELECT episode_number, airdate, title, summary
        FROM episodes
        WHERE season = ?
        ORDER BY episode_number
        """,
        (season,),
    ).fetchall()

    claimed_days: set[int] = set()
    report_rows: list[dict] = []

    for ep_num, airdate, title, summary in episodes:
        ep_key = ep_num or 0
        day_source = wiki_days.get(ep_key) or f"{title or ''} {summary or ''}"
        matched_days = expand_day_range(day_source)
        unique_days = [d for d in matched_days if d not in claimed_days]
        claimed_days.update(unique_days)

        coupled = votes = dumped = 0
        for d in unique_days:
            b = by_day.get(d, {})
            coupled += b.get("COUPLED", 0)
            votes += b.get("VOTE_ACTION", 0)
            dumped += b.get("DUMPED", 0)

        report_rows.append(
            {
                "episode": ep_key,
                "airdate": airdate or "",
                "days": ",".join(str(d) for d in matched_days),
                "active_islanders": count_active_islanders(islanders, matched_days),
                "coupled": coupled,
                "votes": votes,
                "dumped": dumped,
                "title": title or "",
            }
        )

    return report_rows


def write_csv(rows: list[dict], out_path: Path = CSV_OUT) -> None:
    if not rows:
        return
    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    conn = sqlite3.connect(DB_PATH)
    rows = build_report(conn, season=8)
    write_csv(rows)

    print(f"{'Ep':>3} {'Airdate':<10} {'Days':<10} {'Active':>6} {'Coupled':>7} {'Votes':>6} {'Dumped':>7} {'Title'}")
    print("-" * 90)
    for r in rows:
        print(
            f"{r['episode']:>3} {r['airdate']:<10} {r['days'] or '-':<10} "
            f"{r['active_islanders']:>6} {r['coupled']:>7} {r['votes']:>6} {r['dumped']:>7} {r['title']}"
        )
    print(f"\nExported CSV -> {CSV_OUT}")


if __name__ == "__main__":
    main()