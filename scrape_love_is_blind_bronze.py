#!/usr/bin/env python3
"""Scrape Love Is Blind cast tables from Wikipedia into Bronze JSON."""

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

SOURCES = [
    {
        "franchise": "LOVE_IS_BLIND",
        "edition": "US",
        "page": "List_of_Love_Is_Blind_(American_TV_series)_participants",
        "source_name": "wikipedia_love_is_blind_us_participants",
    },
    {
        "franchise": "LOVE_IS_BLIND_UK",
        "edition": "UK",
        "page": "Love_Is_Blind:_UK",
        "source_name": "wikipedia_love_is_blind_uk",
    },
]

OUT_PATH = Path("data/universe/bronze_love_is_blind_cast.json")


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


def split_name(raw_name: str) -> tuple[str, str | None]:
    # Extract quoted nickname like Lauren "LC" Chamblin -> ("Lauren Chamblin", "LC")
    nick_match = re.search(r'["“]([^"”]+)["”]', raw_name)
    short_name = nick_match.group(1).strip() if nick_match else None
    full_name = re.sub(r'\s*["“][^"”]+["”]\s*', " ", raw_name).strip()
    full_name = re.sub(r"\s+", " ", full_name)
    return full_name, short_name


def parse_age(raw_age: str) -> int | None:
    m = re.search(r"\b(\d{2})\b", raw_age or "")
    return int(m.group(1)) if m else None


def parse_season(raw_season: str) -> int | None:
    m = re.search(r"\b(\d+)\b", raw_season or "")
    return int(m.group(1)) if m else None


def parse_participants_tables(html: str, meta: dict) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    records: list[dict] = []

    for table in soup.find_all("table", class_="wikitable"):
        rows = table.find_all("tr")
        if not rows:
            continue

        headers = [clean_text(th).lower() for th in rows[0].find_all(["th", "td"])]
        if not any("name" in h or "contestant" in h or "participant" in h for h in headers):
            continue
        if not any("age" in h or "occupation" in h or "result" in h or "status" in h for h in headers):
            continue

        col_idx = {h: i for i, h in enumerate(headers)}
        season_col = next((i for h, i in col_idx.items() if "season" in h or "series" in h), None)
        name_col = next((i for h, i in col_idx.items() if "name" in h or "contestant" in h or "participant" in h), None)
        age_col = next((i for h, i in col_idx.items() if "age" in h), None)
        occ_col = next((i for h, i in col_idx.items() if "occupation" in h or "job" in h or "profession" in h), None)
        res_col = next((i for h, i in col_idx.items() if "result" in h or "status" in h or "outcome" in h), None)

        if name_col is None:
            continue

        # Handle rowspan on Season column
        active_season: int | None = None
        season_rowspan_left = 0

        for tr in rows[1:]:
            cells = tr.find_all(["th", "td"])
            if not cells:
                continue

            # Map cells accounting for active rowspan in column 0 (Season)
            expanded: list = []
            cell_iter = iter(cells)
            for idx in range(len(headers)):
                if idx == season_col and season_rowspan_left > 0:
                    expanded.append(None)
                    season_rowspan_left -= 1
                else:
                    cell = next(cell_iter, None)
                    expanded.append(cell)
                    if idx == season_col and cell is not None and cell.has_attr("rowspan"):
                        try:
                            span = int(cell["rowspan"])
                            if span > 1:
                                season_rowspan_left = span - 1
                        except ValueError:
                            pass

            if season_col is not None and expanded[season_col] is not None:
                parsed_s = parse_season(clean_text(expanded[season_col]))
                if parsed_s is not None:
                    active_season = parsed_s

            raw_name = clean_text(expanded[name_col]) if name_col < len(expanded) else ""
            if not raw_name or raw_name.lower() in {"name", "contestant", "participant"}:
                continue

            full_name, short_name = split_name(raw_name)
            raw_age = clean_text(expanded[age_col]) if age_col is not None and age_col < len(expanded) else ""
            occupation = clean_text(expanded[occ_col]) if occ_col is not None and occ_col < len(expanded) else ""
            outcome = clean_text(expanded[res_col]) if res_col is not None and res_col < len(expanded) else ""

            records.append(
                {
                    "franchise": meta["franchise"],
                    "edition": meta["edition"],
                    "season": active_season,
                    "full_name": full_name,
                    "short_name": short_name,
                    "age": parse_age(raw_age),
                    "occupation": occupation or None,
                    "outcome_status": outcome or None,
                    "role_or_wave": "Pod Cast",
                    "source_name": meta["source_name"],
                    "source_url": f"https://en.wikipedia.org/wiki/{meta['page']}",
                    "raw_payload": {
                        "raw_name": raw_name,
                        "age": raw_age or None,
                        "occupation": occupation or None,
                        "result": outcome or None,
                        "edition": meta["edition"],
                    },
                }
            )

    return records


def main() -> None:
    all_records: list[dict] = []
    counts_by_source: dict[str, int] = {}

    for src in SOURCES:
        try:
            html = fetch_page_html(src["page"])
            parsed = parse_participants_tables(html, src)
            all_records.extend(parsed)
            counts_by_source[src["source_name"]] = len(parsed)
            print(f"[OK] {src['source_name']}: {len(parsed)} records")
        except Exception as exc:
            counts_by_source[src["source_name"]] = 0
            print(f"[WARN] {src['source_name']} failed: {exc}")

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "scraped_at_utc": datetime.now(timezone.utc).isoformat(),
        "total_records": len(all_records),
        "counts_by_source": counts_by_source,
        "records": all_records,
    }
    OUT_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved {len(all_records)} Bronze records -> {OUT_PATH}")


if __name__ == "__main__":
    main()