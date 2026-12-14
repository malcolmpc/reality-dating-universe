#!/usr/bin/env python3
"""Scrape Too Hot to Handle season cast tables from Wikipedia into Bronze JSON."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from bs4 import BeautifulSoup

WIKI_API = "https://en.wikipedia.org/w/api.php"
USER_AGENT = "RealityUniverseTracker/1.0 (local research script)"
SOURCE_NAME = "wikipedia_thth_cast"
SHOW_KEY = "TOO_HOT_TO_HANDLE"
OUT_PATH = Path("data/universe/bronze_thth_cast.json")

SEASON_PAGES = [
    (1, "Too_Hot_to_Handle_(TV_series)"),
    (2, "Too_Hot_to_Handle_season_2"),
    (3, "Too_Hot_to_Handle_season_3"),
    (4, "Too_Hot_to_Handle_season_4"),
    (5, "Too_Hot_to_Handle_season_5"),
    (6, "Too_Hot_to_Handle_season_6"),
]


def fetch_page_html(page_title: str) -> str:
    params = urlencode(
        {
            "action": "parse",
            "page": page_title,
            "prop": "text",
            "format": "json",
            "redirects": "1",
        }
    )
    req = Request(f"{WIKI_API}?{params}", headers={"User-Agent": USER_AGENT})
    with urlopen(req, timeout=30) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    if "error" in payload:
        raise RuntimeError(f"Wikipedia API error for {page_title}: {payload['error']}")
    return payload["parse"]["text"]["*"]


def clean_text(el) -> str:
    if el is None:
        return ""
    for sup in el.find_all("sup"):
        sup.decompose()
    return re.sub(r"\s+", " ", el.get_text(" ", strip=True)).strip()


def parse_age(raw: str) -> int | None:
    m = re.search(r"\b(\d{2})\b", raw or "")
    return int(m.group(1)) if m else None


def find_season_for_table(table, default_season: int | None) -> int | None:
    for heading in reversed(table.find_all_previous(["h2", "h3", "h4"])):
        txt = clean_text(heading)
        m = re.search(r"\bSeason\s+(\d+)\b", txt, re.IGNORECASE)
        if m:
            return int(m.group(1))
    return default_season


def parse_thth_tables(html: str, default_season: int | None, source_url: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    records: list[dict] = []

    for table in soup.find_all("table", class_="wikitable"):
        rows = table.find_all("tr")
        if not rows:
            continue

        headers = [clean_text(th).lower() for th in rows[0].find_all(["th", "td"])]
        if not any("cast member" in h or "contestant" in h or "name" in h for h in headers):
            continue
        if not any(
            k in h
            for h in headers
            for k in ("age", "residence", "entered", "exited", "status", "result", "outcome")
        ):
            continue

        season = find_season_for_table(table, default_season)
        name_idx = next(
            (i for i, h in enumerate(headers) if "cast member" in h or "contestant" in h or "name" in h),
            0,
        )
        age_idx = next((i for i, h in enumerate(headers) if "age" in h), None)
        res_idx = next((i for i, h in enumerate(headers) if "residence" in h or "hometown" in h or "from" in h), None)
        ent_idx = next((i for i, h in enumerate(headers) if "entered" in h or "arrived" in h), None)
        ext_idx = next((i for i, h in enumerate(headers) if "exited" in h or "left" in h), None)
        stat_idx = next((i for i, h in enumerate(headers) if "status" in h or "result" in h or "outcome" in h), None)

        for tr in rows[1:]:
            cells = [clean_text(c) for c in tr.find_all(["th", "td"])]
            if not cells or name_idx >= len(cells):
                continue

            raw_name = cells[name_idx]
            if not raw_name or raw_name.lower() in {"cast member", "contestant", "name"}:
                continue

            nick_match = re.search(r'["“]([^"”]+)["”]', raw_name)
            short_name = nick_match.group(1).strip() if nick_match else raw_name.split()[0]
            full_name = re.sub(r'\s*["“][^"”]+["”]\s*', " ", raw_name).strip()
            full_name = re.sub(r"\s+", " ", full_name)

            age = parse_age(cells[age_idx]) if age_idx is not None and age_idx < len(cells) else None
            residence = cells[res_idx] if res_idx is not None and res_idx < len(cells) else None
            entered = cells[ent_idx] if ent_idx is not None and ent_idx < len(cells) else None
            exited = cells[ext_idx] if ext_idx is not None and ext_idx < len(cells) else None
            status = cells[stat_idx] if stat_idx is not None and stat_idx < len(cells) else None

            records.append(
                {
                    "season": season,
                    "full_name": full_name,
                    "short_name": short_name,
                    "age": age,
                    "residence": residence or None,
                    "entered": entered or None,
                    "exited": exited or None,
                    "status": status or None,
                    "source_url": source_url,
                }
            )

    return records


def main() -> None:
    all_records: list[dict] = []
    for season_num, page_title in SEASON_PAGES:
        url = f"https://en.wikipedia.org/wiki/{page_title}"
        try:
            html = fetch_page_html(page_title)
            recs = parse_thth_tables(html, season_num, url)
            all_records.extend(recs)
            print(f"[OK] S{season_num} ({page_title}): {len(recs)} records")
        except Exception as exc:
            print(f"[WARN] S{season_num} ({page_title}) failed: {exc}")

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "medallion_layer": "bronze",
        "source_name": SOURCE_NAME,
        "show_key": SHOW_KEY,
        "captured_at_utc": datetime.now(timezone.utc).isoformat(),
        "record_count": len(all_records),
        "records": all_records,
    }
    OUT_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Saved {len(all_records)} Bronze records -> {OUT_PATH}")


if __name__ == "__main__":
    main()