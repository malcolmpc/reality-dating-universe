#!/usr/bin/env python3
"""Scrape Temptation Island couple/cast tables from Wikipedia into Bronze JSON."""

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
PAGE_TITLE = "Temptation_Island_(TV_series)"
SOURCE_NAME = "wikipedia_temptation_island"
SHOW_KEY = "TEMPTATION_ISLAND"
OUT_PATH = Path("data/universe/bronze_temptation_island_cast.json")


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


def clean_optional(val: str | None) -> str | None:
    if val is None:
        return None
    cleaned = re.sub(r"\s+", " ", str(val)).strip()
    return cleaned if cleaned else None


def parse_age(raw: str | None) -> int | None:
    if not raw:
        return None
    m = re.search(r"\b(\d{2})\b", raw)
    return int(m.group(1)) if m else None


def parse_height_raw(raw: str | None) -> str | None:
    if not raw:
        return None
    # Match imperial (e.g. 5'10" or 5 ft 10 in) or metric (e.g. 178 cm or 1.78 m)
    m_imp = re.search(r"\b([4-7]\s*(?:'|ft\.?)\s*\d{1,2}(?:\s*(?:\"|in\.?))?)\b", raw, re.IGNORECASE)
    if m_imp:
        return clean_optional(m_imp.group(1))
    m_cm = re.search(r"\b(\d{3}\s*cm)\b", raw, re.IGNORECASE)
    if m_cm:
        return clean_optional(m_cm.group(1))
    return None


def parse_weight_raw(raw: str | None) -> str | None:
    if not raw:
        return None
    m_lbs = re.search(r"\b(\d{2,3}\s*(?:lbs?|pounds?))\b", raw, re.IGNORECASE)
    if m_lbs:
        return clean_optional(m_lbs.group(1))
    m_kg = re.search(r"\b(\d{2,3}\s*kg)\b", raw, re.IGNORECASE)
    if m_kg:
        return clean_optional(m_kg.group(1))
    return None


def find_season_for_table(table) -> int | None:
    for heading in reversed(table.find_all_previous(["h2", "h3", "h4"])):
        txt = clean_text(heading)
        m = re.search(r"\bSeason\s+(\d+)\b", txt, re.IGNORECASE)
        if m:
            return int(m.group(1))
    return None


def expand_table_grid(table) -> list[list[str]]:
    """Expand rowspan/colspan cells into a rectangular list of rows."""
    grid: list[list[str]] = []
    active_spans: dict[int, tuple[str, int]] = {}

    for tr in table.find_all("tr"):
        cells = tr.find_all(["th", "td"])
        if not cells:
            continue

        row: list[str] = []
        col_idx = 0
        cell_iter = iter(cells)

        while True:
            if col_idx in active_spans:
                val, rem = active_spans[col_idx]
                row.append(val)
                if rem - 1 > 0:
                    active_spans[col_idx] = (val, rem - 1)
                else:
                    del active_spans[col_idx]
                col_idx += 1
                continue

            try:
                cell = next(cell_iter)
            except StopIteration:
                break

            text = clean_text(cell)
            rowspan = int(cell.get("rowspan", 1) or 1)
            colspan = int(cell.get("colspan", 1) or 1)

            for c_offset in range(colspan):
                target_col = col_idx + c_offset
                row.append(text)
                if rowspan > 1:
                    active_spans[target_col] = (text, rowspan - 1)

            col_idx += colspan

        if row:
            grid.append(row)

    return grid


def parse_temptation_tables(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    records: list[dict] = []
    source_url = f"https://en.wikipedia.org/wiki/{PAGE_TITLE}"
    captured_at = datetime.now(timezone.utc).isoformat()

    for table in soup.find_all("table", class_="wikitable"):
        grid = expand_table_grid(table)
        if len(grid) < 2:
            continue

        headers = [h.lower() for h in grid[0]]
        if not any(h in {"couple", "contestant", "name", "cast member"} or "couple" in h for h in headers):
            continue

        season = find_season_for_table(table)
        name_idx = next(
            (i for i, h in enumerate(headers) if "couple" in h or "contestant" in h or "cast member" in h or h == "name"),
            1 if headers and headers[0] in {"#", "no."} else 0,
        )
        age_idx = next((i for i, h in enumerate(headers) if "age" in h), None)
        occ_idx = next((i for i, h in enumerate(headers) if "occupation" in h or "job" in h or "profession" in h), None)
        home_idx = next((i for i, h in enumerate(headers) if "hometown" in h or "residence" in h or "from" in h), None)
        height_idx = next((i for i, h in enumerate(headers) if "height" in h), None)
        weight_idx = next((i for i, h in enumerate(headers) if "weight" in h), None)
        status_idx = next((i for i, h in enumerate(headers) if "status" in h or "result" in h), None)
        notes_idx = next((i for i, h in enumerate(headers) if "notes" in h), None)

        for row in grid[1:]:
            if name_idx >= len(row):
                continue
            raw_name = row[name_idx].strip()
            if not raw_name or raw_name.lower() in {"couple", "contestant", "name", "cast member", "#"}:
                continue

            parts = [p.strip() for p in re.split(r"\s+(?:&|and)\s+", raw_name) if p.strip()]
            names = parts if len(parts) == 2 and all(len(p.split()) >= 1 for p in parts) else [raw_name]

            joined_row = " | ".join(c for c in row if c)
            age = parse_age(row[age_idx] if age_idx is not None and age_idx < len(row) else joined_row)
            occupation = clean_optional(row[occ_idx] if occ_idx is not None and occ_idx < len(row) else None)
            hometown = clean_optional(row[home_idx] if home_idx is not None and home_idx < len(row) else None)
            height_raw = clean_optional(
                row[height_idx] if height_idx is not None and height_idx < len(row) else parse_height_raw(joined_row)
            )
            weight_raw = clean_optional(
                row[weight_idx] if weight_idx is not None and weight_idx < len(row) else parse_weight_raw(joined_row)
            )
            status = clean_optional(row[status_idx] if status_idx is not None and status_idx < len(row) else None)
            notes = clean_optional(row[notes_idx] if notes_idx is not None and notes_idx < len(row) else None)

            for person_name in names:
                rec = {
                    "franchise": SHOW_KEY,
                    "edition": "US",
                    "season": season,
                    "full_name": person_name,
                    "short_name": person_name.split()[0] if person_name else None,
                    "age": age,
                    "hometown": hometown,
                    "occupation": occupation,
                    "height_raw": height_raw,
                    "weight_raw": weight_raw,
                    "outcome_status": status,
                    "role_or_wave": "Couple",
                    "notes": notes,
                    "source_name": SOURCE_NAME,
                    "source_url": source_url,
                    "captured_at_utc": captured_at,
                }
                rec["raw_payload"] = {
                    **rec,
                    "row": row,
                }
                records.append(rec)

    return records


def main() -> None:
    html = fetch_page_html(PAGE_TITLE)
    records = parse_temptation_tables(html)
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "medallion_layer": "bronze",
        "source_name": SOURCE_NAME,
        "show_key": SHOW_KEY,
        "captured_at_utc": datetime.now(timezone.utc).isoformat(),
        "record_count": len(records),
        "records": records,
    }
    OUT_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Saved {len(records)} Bronze records -> {OUT_PATH}")


if __name__ == "__main__":
    main()