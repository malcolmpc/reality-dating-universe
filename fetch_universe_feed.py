from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB_PATH = ROOT / "data" / "love_island" / "love_island.sqlite"
STATE_PATH = ROOT / "data" / "universe" / "feed_state.json"
OUT_PATH = ROOT / "site" / "data" / "universe" / "feed.json"

RSS_FEEDS = [
    {"name": "Reality Tea", "url": "https://www.realitytea.com/feed/"},
    {"name": "Reality Blurb", "url": "https://realityblurb.com/feed/"},
    {"name": "Page Six Reality", "url": "https://pagesix.com/tag/reality-tv/feed/"},
    {"name": "Proper Chat", "url": "https://feeds.acast.com/public/shows/673fe878a04cbcac1ffaa83b"},
    {"name": "Reality Alert", "url": "https://rss.pdrl.fm/041b16/feeds.simplecast.com/7lkidYS0"},
]

FRANCHISE_PATTERNS = {
    "LOVE_ISLAND": (r"\blove island\b", "Love Island"),
    "THE_ULTIMATUM": (r"\bthe ultimatum\b|\bqueer love\b", "The Ultimatum"),
    "LOVE_IS_BLIND": (r"\blove is blind\b", "Love Is Blind"),
    "PERFECT_MATCH": (r"\bperfect match\b", "Perfect Match"),
    "TOO_HOT_TO_HANDLE": (r"\btoo hot to handle\b", "Too Hot to Handle"),
}

CATEGORY_RULES = [
    ("cast_reveal", r"\b(cast|lineup|bombshell|bombshells|original cast|announced)\b"),
    ("new_season", r"\b(season \d+|premiere|premiering|renewed|returning)\b"),
    ("relationship_update", r"\b(engaged|engagement|married|marriage|split|breakup|broke up|reunion|still together|dating)\b"),
    ("episode_drop", r"\b(episode|recap|recoupling|dumping|dumped|trial marriage|finale)\b"),
]


def load_known_people(db_path: Path) -> list[dict[str, str]]:
    if not db_path.exists():
        return []
    conn = sqlite3.connect(db_path)
    try:
        has_people = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='people'"
        ).fetchone()
        if not has_people:
            return []
        cols = {row[1] for row in conn.execute("PRAGMA table_info(people)")}
        id_col = "person_id" if "person_id" in cols else "id" if "id" in cols else None
        name_col = "full_name" if "full_name" in cols else "name" if "name" in cols else None
        if not id_col or not name_col:
            return []
        rows = conn.execute(
            f"SELECT {id_col}, {name_col} FROM people WHERE {name_col} IS NOT NULL"
        ).fetchall()
        people = []
        for person_id, name in rows:
            clean_name = str(name).strip()
            if len(clean_name) >= 4:
                people.append({"person_id": str(person_id), "name": clean_name})
        return people
    finally:
        conn.close()


def fetch_xml(url: str) -> str:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (RealityUniverseFeedBot/1.0)"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read().decode("utf-8", errors="replace")


def strip_html(raw: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", raw or "")).strip()


def classify_event(text: str) -> str:
    lowered = text.lower()
    for category, pattern in CATEGORY_RULES:
        if re.search(pattern, lowered):
            return category
    return "episode_drop"


def detect_franchises(text: str) -> list[tuple[str, str]]:
    lowered = text.lower()
    matches = []
    for code, (pattern, label) in FRANCHISE_PATTERNS.items():
        if re.search(pattern, lowered):
            matches.append((code, label))
    return matches


def match_people(text: str, people: list[dict[str, str]]) -> list[dict[str, str]]:
    lowered = text.lower()
    found = []
    for person in people:
        if re.search(r"\b" + re.escape(person["name"].lower()) + r"\b", lowered):
            found.append(person)
    return found[:8]


def parse_feed_items(xml_text: str, source_name: str, people: list[dict[str, str]]) -> list[dict]:
    root = ET.fromstring(xml_text)
    entries = root.findall(".//item") or root.findall(".//{http://www.w3.org/2005/Atom}entry")
    items = []

    for entry in entries:
        title = strip_html(entry.findtext("title") or entry.findtext("{http://www.w3.org/2005/Atom}title") or "")
        desc = strip_html(
            entry.findtext("description")
            or entry.findtext("{http://www.w3.org/2005/Atom}summary")
            or ""
        )
        link = (entry.findtext("link") or "").strip()
        if not link:
            atom_link = entry.find("{http://www.w3.org/2005/Atom}link")
            if atom_link is not None:
                link = (atom_link.attrib.get("href") or "").strip()

        pub_date = (
            entry.findtext("pubDate")
            or entry.findtext("{http://www.w3.org/2005/Atom}updated")
            or ""
        ).strip()

        combined = f"{title} {desc}"
        franchises = detect_franchises(combined)
        if not franchises:
            continue

        matched_people = match_people(combined, people)
        category = "crossover_alert" if len(franchises) > 1 and matched_people else classify_event(combined)
        franchise_code, franchise_label = franchises[0]

        season_match = re.search(r"\bseason\s+(\d+)\b", combined.lower())
        season = int(season_match.group(1)) if season_match else None

        item_id = hashlib.sha1(f"{franchise_code}|{title}|{link}".encode("utf-8")).hexdigest()[:12]
        needs_scrape = category in {"cast_reveal", "new_season"}

        items.append(
            {
                "id": f"feed-{item_id}",
                "published_raw": pub_date,
                "detected_at_utc": datetime.now(timezone.utc).isoformat(),
                "category": category,
                "franchise": franchise_code,
                "franchise_label": franchise_label,
                "season": season,
                "headline": title,
                "summary": desc[:280],
                "people": matched_people,
                "source_label": source_name,
                "source_url": link,
                "ingestion_status": "needs_scrape" if needs_scrape else "synced",
            }
        )

    return items


def main() -> None:
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)

    people = load_known_people(DB_PATH)
    seen_ids: set[str] = set()
    existing_items: list[dict] = []

    if STATE_PATH.exists():
        state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        seen_ids = set(state.get("seen_ids", []))
    if OUT_PATH.exists():
        existing_items = json.loads(OUT_PATH.read_text(encoding="utf-8")).get("items", [])

    collected: list[dict] = []
    source_errors: list[dict[str, str]] = []

    for feed in RSS_FEEDS:
        try:
            xml_text = fetch_xml(feed["url"])
            collected.extend(parse_feed_items(xml_text, feed["name"], people))
        except Exception as exc:
            source_errors.append({"source": feed["name"], "error": str(exc)})

    by_id = {item["id"]: item for item in existing_items}
    new_count = 0
    for item in collected:
        if item["id"] not in by_id:
            new_count += 1
        by_id[item["id"]] = item
        seen_ids.add(item["id"])

    merged_items = list(by_id.values())[:250]
    payload = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "new_items_this_run": new_count,
        "source_errors": source_errors,
        "items": merged_items,
    }

    OUT_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    STATE_PATH.write_text(
        json.dumps(
            {
                "updated_at_utc": payload["generated_at_utc"],
                "seen_ids": sorted(seen_ids),
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"Wrote {len(merged_items)} feed items ({new_count} new) to {OUT_PATH}")


if __name__ == "__main__":
    main()