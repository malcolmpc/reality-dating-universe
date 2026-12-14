import argparse
from datetime import datetime, timezone
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import urllib.request

PAGES = [
    {
        "edition": "US",
        "url": "https://en.wikipedia.org/wiki/The_Ultimatum:_Marry_or_Move_On",
        "cast_out": Path("data/universe/bronze_ultimatum_cast.json"),
        "show_key": "ultimatum_us",
    },
    {
        "edition": "Queer Love",
        "url": "https://en.wikipedia.org/wiki/The_Ultimatum:_Queer_Love",
        "cast_out": Path("data/universe/bronze_ultimatum_queer_love_cast.json"),
        "show_key": "ultimatum_queer_love",
    },
]

TABLES_OUT = Path("data/universe/bronze_ultimatum_tables.json")


def clean_text(raw: str) -> str:
    no_ref = re.sub(r"\[[^\]]*\]", "", raw)
    return re.sub(r"\s+", " ", no_ref).strip()


def split_couple(raw_pair: str) -> tuple[str, str] | None:
    cleaned = clean_text(raw_pair)
    parts = re.split(r"\s+(?:and|&)\s+", cleaned, maxsplit=1, flags=re.I)
    if len(parts) != 2:
        return None
    a, b = parts[0].strip(), parts[1].strip()
    return (a, b) if a and b else None


def parse_season_num(heading: str) -> int | None:
    m = re.search(r"\bSeason\s+(\d+)\b", heading, flags=re.I)
    return int(m.group(1)) if m else None


class UltimatumWikiParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.tables: list[dict] = []
        self.rows: list[list[str]] = []
        self.cells: list[str] = []
        self.in_table = False
        self.in_cell = False
        self.buf: list[str] = []
        self.collecting_heading = False
        self.heading_buf = ""
        self.current_section = ""
        self.current_season_heading = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_d = dict(attrs)
        if tag in ("h2", "h3", "h4"):
            self.collecting_heading = True
            self.heading_buf = ""
        elif tag == "table" and "wikitable" in (attrs_d.get("class") or ""):
            self.in_table = True
            self.rows = []
        elif tag == "tr" and self.in_table:
            self.cells = []
        elif tag in ("th", "td") and self.in_table:
            self.in_cell = True
            self.buf = []

    def handle_data(self, data: str) -> None:
        if self.in_cell:
            self.buf.append(data)
        elif self.collecting_heading:
            self.heading_buf += data

    def handle_endtag(self, tag: str) -> None:
        if tag in ("h2", "h3", "h4"):
            self.collecting_heading = False
            heading = clean_text(self.heading_buf)
            if heading:
                self.current_section = heading
                if parse_season_num(heading) is not None:
                    self.current_season_heading = heading
        elif tag in ("th", "td") and self.in_cell:
            self.cells.append(clean_text("".join(self.buf)))
            self.in_cell = False
        elif tag == "tr" and self.in_table and any(self.cells):
            self.rows.append(self.cells)
        elif tag == "table" and self.in_table:
            self.tables.append(
                {
                    "section": self.current_section,
                    "season_heading": self.current_season_heading,
                    "rows": self.rows,
                }
            )
            self.in_table = False


def classify_table(headers: list[str]) -> str | None:
    hdrs = [h.lower() for h in headers]
    if len(hdrs) >= 3 and "issuing ultimatum" in hdrs[0] and "partner" in hdrs[2]:
        return "contestants"
    if len(hdrs) >= 2 and hdrs[0] == "contestants" and "result" in hdrs[1]:
        return "trial_marriages"
    if len(hdrs) >= 3 and "original couple" in hdrs[0] and "result" in hdrs[1] and "status" in hdrs[2]:
        return "original_couples"
    return None


def scrape_edition(edition_cfg: dict) -> tuple[list[dict], list[dict]]:
    req = urllib.request.Request(
        edition_cfg["url"],
        headers={"User-Agent": "Mozilla/5.0 (compatible; RealityUniverseBot/1.0)"},
    )
    html = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "ignore")

    parser = UltimatumWikiParser()
    parser.feed(html)

    extracted_tables: list[dict] = []
    contestant_table_ordinal = 0

    for idx, raw_tbl in enumerate(parser.tables):
        rows = raw_tbl["rows"]
        if len(rows) < 2:
            continue
        headers = rows[0]
        role = classify_table(headers)
        if not role:
            continue

        season = parse_season_num(raw_tbl["section"]) or parse_season_num(raw_tbl["season_heading"])
        if role == "contestants":
            contestant_table_ordinal += 1
            if season is None or raw_tbl["section"].lower().startswith("contestant"):
                season = contestant_table_ordinal

        if season is None:
            continue

        extracted_tables.append(
            {
                "franchise": "THE_ULTIMATUM",
                "edition": edition_cfg["edition"],
                "season": season,
                "table_role": role,
                "table_index": idx,
                "preceding_heading": raw_tbl["section"] or None,
                "source_url": edition_cfg["url"],
                "headers": headers,
                "row_count": len(rows) - 1,
                "rows": rows[1:],
            }
        )

    # Map original couple outcomes (season, person_lower) -> (result, status)
    outcome_lookup: dict[tuple[int, str], tuple[str, str]] = {}
    for tbl in extracted_tables:
        if tbl["table_role"] != "original_couples":
            continue
        season = tbl["season"]
        for row in tbl["rows"]:
            if len(row) < 3:
                continue
            pair = split_couple(row[0])
            if not pair:
                continue
            result_val, status_val = row[1].strip(), row[2].strip()
            for person in pair:
                outcome_lookup[(season, person.lower())] = (result_val, status_val)

    # Build flat contestant records with true season + original couple outcomes
    cast_records: list[dict] = []
    for tbl in extracted_tables:
        if tbl["table_role"] != "contestants":
            continue
        season = tbl["season"]
        for row in tbl["rows"]:
            if len(row) < 4:
                continue
            issuer, issuer_age, partner, partner_age = row[0], row[1], row[2], row[3]
            for person, other, role_name, age_raw in (
                (issuer, partner, "issuing_ultimatum", issuer_age),
                (partner, issuer, "partner", partner_age),
            ):
                if not person:
                    continue
                res_stat = outcome_lookup.get((season, person.lower()))
                if not res_stat:
                    first = person.split()[0].lower()
                    matches = [
                        v for (s, k), v in outcome_lookup.items()
                        if s == season and k.split()[0] == first
                    ]
                    if len(matches) == 1:
                        res_stat = matches[0]

                rec = {
                    "edition": edition_cfg["edition"],
                    "season": season,
                    "full_name": person,
                    "role": role_name,
                    "original_partner": other,
                    "age": int(age_raw) if age_raw.isdigit() else None,
                }
                if res_stat:
                    rec["result"], rec["status"] = res_stat
                cast_records.append(rec)

    return extracted_tables, cast_records


def main() -> None:
    parser = argparse.ArgumentParser(description="Scrape The Ultimatum Wikipedia tables to Bronze.")
    parser.add_argument("--tables-out", type=Path, default=TABLES_OUT)
    args = parser.parse_args()

    now_utc = datetime.now(timezone.utc).isoformat()
    all_tables: list[dict] = []

    for cfg in PAGES:
        tables, records = scrape_edition(cfg)
        all_tables.extend(tables)

        cfg["cast_out"].parent.mkdir(parents=True, exist_ok=True)
        cfg["cast_out"].write_text(
            json.dumps(
                {
                    "medallion_layer": "bronze",
                    "source_name": "wikipedia_contestants_table",
                    "show_key": cfg["show_key"],
                    "captured_at_utc": now_utc,
                    "record_count": len(records),
                    "records": records,
                },
                indent=2,
                ensure_ascii=False,
            )
            + "\n",
            encoding="utf-8",
        )
        print(f"[BRONZE:{cfg['edition']}] Wrote {len(records)} cast records to {cfg['cast_out']}")

    args.tables_out.parent.mkdir(parents=True, exist_ok=True)
    args.tables_out.write_text(
        json.dumps(
            {
                "medallion_layer": "bronze",
                "source_name": "wikipedia_ultimatum_tables",
                "show_key": "the_ultimatum",
                "captured_at_utc": now_utc,
                "table_count": len(all_tables),
                "tables": all_tables,
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"[BRONZE:TABLES] Wrote {len(all_tables)} tables to {args.tables_out}")


if __name__ == "__main__":
    main()