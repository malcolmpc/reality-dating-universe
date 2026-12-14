from __future__ import annotations

import hashlib
import json
import re
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent
OUT_PATH = ROOT / "data" / "universe" / "bronze_love_island_cast.json"

SOURCES = [
    {
        "edition": "UK",
        "franchise": "LOVE_ISLAND",
        "title": "List of Love Island (2015 TV series) contestants",
        "url": "https://en.wikipedia.org/wiki/List_of_Love_Island_(2015_TV_series)_contestants",
    },
    {
        "edition": "US",
        "franchise": "LOVE_IS_BLIND" if False else "LOVE_ISLAND",
        "title": "List of Love Island USA contestants",
        "url": "https://en.wikipedia.org/wiki/List_of_Love_Island_USA_contestants",
    },
    {
        "edition": "AU",
        "franchise": "LOVE_ISLAND",
        "title": "List of Love Island Australia contestants",
        "url": "https://en.wikipedia.org/wiki/List_of_Love_Island_Australia_contestants",
    },
    {
        "edition": "ALL_STARS",
        "franchise": "LOVE_ISLAND",
        "title": "List of Love Island: All Stars contestants",
        "url": "https://en.wikipedia.org/wiki/List_of_Love_Island:_All_Stars_contestants",
    },
]


def clean_cell_text(cell) -> str:
    # Remove bracketed citations like [1] or [a]
    for sup in cell.find_all("sup"):
        sup.decompose()
    text = cell.get_text(" ", strip=True)
    return re.sub(r"\s+", " ", text).strip()


def parse_season_number(raw: str | None) -> int | None:
    if not raw:
        return None
    match = re.search(r"\b(\d+)\b", raw)
    return int(match.group(1)) if match else None


def fetch_html(url: str) -> str:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "RealityUniverseScraper/1.0 (local research pipeline)",
            "Accept": "text/html,application/xhtml+xml",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8", errors="replace")


def parse_contestant_tables(html: str, source: dict) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    tables = soup.select("table.wikitable")
    records: list[dict] = []

    for table_idx, table in enumerate(tables):
        header_row = table.find("tr")
        if not header_row:
            continue
        headers = [clean_cell_text(th).lower() for th in header_row.find_all(["th", "td"])]
        if "name" not in headers:
            continue

        # Track active rowspans per column index: col_idx -> [remaining_rows, value]
        active_spans: dict[int, list] = {}

        for row_idx, tr in enumerate(table.find_all("tr")[1:]):
            raw_cells = tr.find_all(["th", "td"])
            if not raw_cells:
                continue

            row_dict: dict[str, str | None] = {}
            cell_iter = iter(raw_cells)
            col_idx = 0

            while col_idx < len(headers):
                header = headers[col_idx] or f"col_{col_idx}"

                if col_idx in active_spans:
                    rem, span_val = active_spans[col_idx]
                    row_dict[header] = span_val
                    if rem - 1 <= 0:
                        del active_spans[col_idx]
                    else:
                        active_spans[col_idx][0] = rem - 1
                    col_idx += 1
                    continue

                cell = next(cell_iter, None)
                if cell is None:
                    row_dict[header] = None
                    col_idx += 1
                    continue

                val = clean_cell_text(cell) or None
                rowspan = int(cell.get("rowspan", "1") or "1")
                colspan = int(cell.get("colspan", "1") or "1")

                for offset in range(colspan):
                    target_col = col_idx + offset
                    if target_col >= len(headers):
                        break
                    target_header = headers[target_col] or f"col_{target_col}"
                    row_dict[target_header] = val
                    if rowspan > 1:
                        active_spans[target_col] = [rowspan - 1, val]

                col_idx += colspan

            name = row_dict.get("name")
            if not name or name.lower() in {"name", "contestant", "islander"}:
                continue

            season_raw = (
                row_dict.get("season")
                or row_dict.get("series")
                or ""
            )
            season_num = parse_season_number(season_raw)

            age_raw = row_dict.get("age")
            age_num = int(re.search(r"\d+", age_raw).group(0)) if age_raw and re.search(r"\d+", age_raw) else None

            row_hash = hashlib.sha1(
                f"{source['edition']}|{table_idx}|{row_idx}|{name}|{season_raw}".encode("utf-8")
            ).hexdigest()[:12]

            records.append(
                {
                    "bronze_id": f"li-{source['edition'].lower()}-{row_hash}",
                    "franchise": source["franchise"],
                    "edition": source["edition"],
                    "season": season_num,
                    "season_raw": season_raw or None,
                    "name": name,
                    "age": age_num,
                    "hometown": row_dict.get("hometown"),
                    "occupation": row_dict.get("occupation"),
                    "original_series": row_dict.get("original series(s)") or row_dict.get("original series"),
                    "status": row_dict.get("status"),
                    "raw_columns": row_dict,
                    "source_title": source["title"],
                    "source_url": source["url"],
                    "table_index": table_idx,
                    "row_index": row_idx,
                }
            )

    return records


def main() -> None:
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    all_records: list[dict] = []
    errors: list[dict[str, str]] = []
    by_edition_counts: dict[str, int] = {}

    for src in SOURCES:
        try:
            html = fetch_html(src["url"])
            rows = parse_contestant_tables(html, src)
            all_records.extend(rows)
            by_edition_counts[src["edition"]] = len(rows)
            print(f"[{src['edition']}] Scraped {len(rows)} contestant rows from {src['title']}")
        except Exception as exc:
            errors.append({"edition": src["edition"], "url": src["url"], "error": str(exc)})
            print(f"[{src['edition']}] ERROR: {exc}")

    payload = {
        "scraped_at_utc": datetime.now(timezone.utc).isoformat(),
        "total_records": len(all_records),
        "counts_by_edition": by_edition_counts,
        "errors": errors,
        "records": all_records,
    }

    OUT_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {len(all_records)} Bronze records to {OUT_PATH}")


if __name__ == "__main__":
    main()