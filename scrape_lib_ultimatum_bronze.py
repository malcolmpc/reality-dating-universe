from datetime import datetime, timezone
import json
from pathlib import Path
import re
from typing import Any

from bs4 import BeautifulSoup
import requests

BRONZE_DIR = Path("data/universe")
WIKI_BASE = "https://en.wikipedia.org"

HEADERS = {
    "User-Agent": "RealityUniverseScraper/1.0 (local research pipeline)",
}

TARGETS: list[dict[str, Any]] = [
    {
        "filename": "bronze_lib_uk_cast.json",
        "source_name": "wikipedia_participants_table",
        "show_key": "LOVE_IS_BLIND",
        "edition": "UK",
        "urls": [
            f"{WIKI_BASE}/wiki/List_of_Love_Is_Blind:_UK_participants",
            f"{WIKI_BASE}/wiki/Love_Is_Blind:_UK_season_1",
            f"{WIKI_BASE}/wiki/Love_Is_Blind:_UK_season_2",
        ],
    },
    {
        "filename": "bronze_ultimatum_cast.json",
        "source_name": "wikipedia_contestants_table",
        "show_key": "THE_ULTIMATUM",
        "edition": "US",
        "urls": [
            f"{WIKI_BASE}/wiki/The_Ultimatum:_Marry_or_Move_On",
        ],
    },
    {
        "filename": "bronze_ultimatum_queer_love_cast.json",
        "source_name": "wikipedia_contestants_table",
        "show_key": "THE_ULTIMATUM",
        "edition": "Queer Love",
        "urls": [
            f"{WIKI_BASE}/wiki/The_Ultimatum:_Queer_Love",
        ],
    },
]


def clean_text(raw: str) -> str:
    text = re.sub(r"\[[^\]]*\]", "", raw)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def parse_name_and_short(raw_name: str) -> tuple[str, str | None]:
    cleaned = clean_text(raw_name)
    match = re.search(r'"([^"]+)"', cleaned)
    short_name = match.group(1).strip() if match else None
    full_name = re.sub(r'\s*"[^"]+"\s*', " ", cleaned)
    full_name = re.sub(r"\s+", " ", full_name).strip()
    return full_name, short_name


def parse_int_or_none(val: str) -> int | None:
    if not re.fullmatch(r"\s*\d{1,3}\s*", val):
        return None
    return int(val.strip())


def write_bronze_snapshot(
    filename: str,
    source_name: str,
    show_key: str,
    records: list[dict[str, Any]],
) -> Path:
    BRONZE_DIR.mkdir(parents=True, exist_ok=True)
    out = BRONZE_DIR / filename
    payload = {
        "medallion_layer": "bronze",
        "source_name": source_name,
        "show_key": show_key,
        "captured_at_utc": datetime.now(timezone.utc).isoformat(),
        "record_count": len(records),
        "records": records,
    }
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return out


def fetch_html(url: str) -> str:
    resp = requests.get(url, headers=HEADERS, timeout=20)
    resp.raise_for_status()
    return resp.text


def extract_lib_uk_rows(
    html: str,
    default_season: int | None = None,
    infer_chunk_seasons: bool = False,
) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    records: list[dict[str, Any]] = []
    current_season = default_season

    for elem in soup.find_all(["h2", "h3", "table"]):
        if elem.name in ("h2", "h3"):
            heading_text = clean_text(elem.get_text(" ", strip=True))
            m = re.search(r"(?:Series|Season)\s+(\d+)", heading_text, re.IGNORECASE)
            if m:
                current_season = int(m.group(1))
            continue

        if "wikitable" not in (elem.get("class") or []):
            continue

        header_cells = [clean_text(th.get_text(" ", strip=True)).lower() for th in elem.select("tr th")]
        if not any("name" in h for h in header_cells):
            continue

        for tr in elem.select("tr")[1:]:
            tds = tr.find_all("td")
            ths = tr.find_all("th")

            if ths and not tds:
                banner = clean_text(ths[0].get_text(" ", strip=True))
                m = re.search(r"(?:Series|Season)\s+(\d+)", banner, re.IGNORECASE)
                if m:
                    current_season = int(m.group(1))
                continue

            if not tds:
                continue

            row_cells: list[str] = []
            if ths and len(ths) == 1 and len(tds) >= 2:
                first_th = clean_text(ths[0].get_text(" ", strip=True))
                if parse_int_or_none(first_th) is None:
                    row_cells.append(first_th)
            row_cells.extend(clean_text(td.get_text(" ", strip=True)) for td in tds)

            offset = 0
            row_season = current_season
            if len(header_cells) >= 6 and "season" in header_cells[0]:
                if row_cells and parse_int_or_none(row_cells[0]) is not None:
                    row_season = parse_int_or_none(row_cells[0])
                    offset = 1

            if len(row_cells) < offset + 1:
                continue

            raw_name = row_cells[offset]
            if not raw_name or parse_int_or_none(raw_name) is not None:
                continue

            full_name, short_name = parse_name_and_short(raw_name)
            if not full_name:
                continue

            age = parse_int_or_none(row_cells[offset + 1]) if len(row_cells) > offset + 1 else None
            occupation = row_cells[offset + 2] if len(row_cells) > offset + 2 else None
            hometown = row_cells[offset + 3] if len(row_cells) > offset + 3 else None
            outcome = row_cells[offset + 4] if len(row_cells) > offset + 4 else None

            rec: dict[str, Any] = {
                "edition": "UK",
                "season": row_season,
                "full_name": full_name,
            }
            if short_name:
                rec["short_name"] = short_name
            if age is not None:
                rec["age"] = age
            if occupation:
                rec["occupation"] = occupation
            if hometown:
                rec["hometown"] = hometown
            if outcome:
                rec["result"] = outcome

            records.append(rec)

    if infer_chunk_seasons:
        # Combined participants table lists 30 contestants per UK series (Series 1, 2, 3, ...)
        untagged_idx = 0
        for rec in records:
            if rec.get("season") is None:
                rec["season"] = (untagged_idx // 30) + 1
                untagged_idx += 1

    return records


def extract_ultimatum_rows(html: str, edition: str) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    records: list[dict[str, Any]] = []
    current_season: int | None = 1

    for elem in soup.find_all(["h2", "h3", "table"]):
        if elem.name in ("h2", "h3"):
            heading_text = clean_text(elem.get_text(" ", strip=True))
            m = re.search(r"Season\s+(\d+)", heading_text, re.IGNORECASE)
            if m:
                current_season = int(m.group(1))
            continue

        if "wikitable" not in (elem.get("class") or []):
            continue

        headers = [clean_text(th.get_text(" ", strip=True)).lower() for th in elem.select("tr th")]
        if not any("issuing ultimatum" in h or "partner" in h for h in headers):
            continue

        for tr in elem.select("tr")[1:]:
            cells = [clean_text(td.get_text(" ", strip=True)) for td in tr.find_all(["th", "td"])]
            if len(cells) < 4:
                continue

            giver_name, giver_short = parse_name_and_short(cells[0])
            giver_age = parse_int_or_none(cells[1])
            partner_name, partner_short = parse_name_and_short(cells[2])
            partner_age = parse_int_or_none(cells[3])

            if giver_name and parse_int_or_none(giver_name) is None:
                r1: dict[str, Any] = {
                    "edition": edition,
                    "season": current_season,
                    "full_name": giver_name,
                    "role": "issuing_ultimatum",
                    "original_partner": partner_name or None,
                }
                if giver_short:
                    r1["short_name"] = giver_short
                if giver_age is not None:
                    r1["age"] = giver_age
                records.append(r1)

            if partner_name and parse_int_or_none(partner_name) is None:
                r2: dict[str, Any] = {
                    "edition": edition,
                    "season": current_season,
                    "full_name": partner_name,
                    "role": "partner",
                    "original_partner": giver_name or None,
                }
                if partner_short:
                    r2["short_name"] = partner_short
                if partner_age is not None:
                    r2["age"] = partner_age
                records.append(r2)

    return records


def deduplicate_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    # Prefer records that already have an explicit season before falling back to inferred ones
    ordered = sorted(records, key=lambda r: (0 if r.get("season") is not None else 1))
    seen: set[tuple[Any, ...]] = set()
    deduped: list[dict[str, Any]] = []
    for rec in ordered:
        key = (
            rec.get("edition"),
            rec.get("season"),
            rec.get("full_name", "").lower(),
            rec.get("role", ""),
        )
        if key not in seen:
            seen.add(key)
            deduped.append(rec)
    return deduped


def main() -> None:
    for target in TARGETS:
        collected: list[dict[str, Any]] = []
        for url in target["urls"]:
            try:
                html = fetch_html(url)
                if target["show_key"] == "LOVE_IS_BLIND":
                    season_hint = None
                    infer_chunks = False
                    if "season_1" in url:
                        season_hint = 1
                    elif "season_2" in url:
                        season_hint = 2
                    elif "List_of_Love_Is_Blind:_UK_participants" in url:
                        infer_chunks = True
                    collected.extend(
                        extract_lib_uk_rows(
                            html,
                            default_season=season_hint,
                            infer_chunk_seasons=infer_chunks,
                        )
                    )
                elif target["show_key"] == "THE_ULTIMATUM":
                    collected.extend(extract_ultimatum_rows(html, edition=target["edition"]))
            except requests.RequestException as exc:
                print(f"[WARN] Failed fetching {url}: {exc}")

        final_records = deduplicate_records(collected)
        out_path = write_bronze_snapshot(
            filename=target["filename"],
            source_name=target["source_name"],
            show_key=target["show_key"],
            records=final_records,
        )
        print(f"[BRONZE] Wrote {out_path} ({len(final_records)} records)")


if __name__ == "__main__":
    main()