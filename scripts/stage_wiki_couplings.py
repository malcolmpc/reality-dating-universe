import json
import re
import sqlite3
import time
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen
from bs4 import BeautifulSoup

DB_PATH = Path("data/love_island/love_island.sqlite")
HTML_CACHE_DIR = Path("data/universe/.cache/love_island_wiki")
TABLES_DIR = Path("data/universe/.cache/love_island_wiki_tables")
QUARANTINE_PATH = Path("data/universe/quarantine_love_island_labels.json")

SEASONS: list[tuple[str, str, int, str]] = [
    *[(f"Love_Island_Australia_season_{s}", "LOVE_ISLAND_AU", s, "AU") for s in range(1, 5)],
    ("Love_Island_Australia_season_5", "LOVE_ISLAND_AU", 5, "AU"),
    *[(f"Love_Island_Australia_season_{s}", "LOVE_ISLAND_AU", s, "AU") for s in range(6, 8)],
    *[(f"Love_Island_(series_{s})", "LOVE_ISLAND_UK", s, "UK") for s in range(1, 6)],
    *[(f"Love_Island_(2015_TV_series)_series_{s}", "LOVE_ISLAND_UK", s, "UK") for s in range(6, 14)],
    *[(f"Love_Island_(American_TV_series)_season_{s}", "LOVE_ISLAND_US", s, "US") for s in range(1, 8)],
    *[(f"Love_Island:_All_Stars_series_{s}", "LOVE_ISLAND_ALL_STARS", s, "ALL_STARS") for s in range(1, 4)],
]

JUNK_RE = re.compile(
    r"^(?:notes?|ref|key|legend|finalist|winner|runner-up|immune|exempt|safe|vulnerable|not in villa|split the .+|.+ to dump.+|.+ to save.+|day\s*\d+|week\s*\d+|final|\d+)$",
    re.I,
)


def fetch_html(title: str) -> str | None:
    HTML_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^A-Za-z0-9_-]+", "_", title)
    cache_file = HTML_CACHE_DIR / f"{safe}.html"
    if cache_file.exists() and cache_file.stat().st_size > 1000:
        return cache_file.read_text(encoding="utf-8", errors="ignore")

    url = f"https://en.wikipedia.org/wiki/{quote(title)}"
    req = Request(url, headers={"User-Agent": "Mozilla/5.0 (LoveIslandPipeline/1.0)"})
    try:
        html = urlopen(req, timeout=20).read().decode("utf-8", errors="ignore")
    except Exception as exc:
        print(f"[SKIP] {title}: {exc}")
        return None
    cache_file.write_text(html, encoding="utf-8")
    time.sleep(0.25)
    return html


def extract_tables_json(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    out = []
    for idx, table in enumerate(soup.select("table.wikitable")):
        rows = []
        for tr in table.find_all("tr"):
            cells = [" ".join(c.get_text(" ", strip=True).split()) for c in tr.find_all(["th", "td"])]
            if cells:
                rows.append(cells)
        out.append({"index": idx, "rows": rows})
    return out


def clean_name(raw: str) -> str:
    txt = re.sub(r"\[[^\]]*\]|\([^)]*\)", "", str(raw or "")).strip()
    return " ".join(txt.split())


def find_cast_and_matrix(tables: list[dict]) -> tuple[dict | None, dict | None]:
    cast_tbl = None
    matrix_tbl = None
    for t in tables:
        rows = t.get("rows") or []
        if len(rows) < 3:
            continue
        hdr = " ".join(rows[0]).lower()
        if cast_tbl is None and ("age" in hdr and ("entered" in hdr or "status" in hdr or "hometown" in hdr)):
            cast_tbl = t
            continue
        if matrix_tbl is None and ("week " in hdr or "day " in hdr or "final" in hdr or "recoupl" in hdr or " era" in f" {hdr}"):
            if "millions" not in hdr and "viewer" not in hdr:
                matrix_tbl = t
    return cast_tbl, matrix_tbl


def main() -> None:
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute("DELETE FROM coupling_events WHERE week_label = 'wiki_scrape'")

    quarantine: list[dict] = []
    inserted = 0

    for title, franchise_gold, season, short_fr in SEASONS:
        html = fetch_html(title)
        if not html:
            continue
        tables = extract_tables_json(html)
        (TABLES_DIR / f"{short_fr.lower()}_s{season}.json").write_text(
            json.dumps(tables, ensure_ascii=False, indent=2), encoding="utf-8"
        )

        cast_tbl, matrix_tbl = find_cast_and_matrix(tables)
        if not matrix_tbl:
            print(f"[WARN] {short_fr} S{season}: no coupling matrix table found ({len(tables)} wikitables)")
            continue

        known_firsts: set[str] = set()
        if cast_tbl:
            for r in cast_tbl["rows"][1:]:
                nm = clean_name(r[0]) if r else ""
                if nm and not JUNK_RE.match(nm):
                    known_firsts.add(nm.split()[0].lower())

        m_rows = matrix_tbl["rows"]
        cols_hdr = m_rows[0]
        seen_pairs: set[tuple[int, str, str]] = set()
        seen_db_keys: set[tuple[str, int, int, str]] = set()

        for r_idx, r in enumerate(m_rows[1:], start=1):
            if len(r) < 2:
                continue
            islander = clean_name(r[0])
            if not islander or JUNK_RE.match(islander):
                continue

            for c_idx, cell in enumerate(r[1:], start=1):
                raw_cell = cell.strip()
                if not raw_cell or raw_cell in {"—", "-", "N/A"}:
                    continue
                col_lbl = cols_hdr[c_idx] if c_idx < len(cols_hdr) else f"Col {c_idx}"
                partner = clean_name(re.split(r"\s*(?:&|/|\band\b)\s*", raw_cell, maxsplit=1, flags=re.I)[0])

                if not partner or JUNK_RE.match(partner) or partner.lower() == islander.lower():
                    quarantine.append(
                        {
                            "franchise": short_fr,
                            "season": season,
                            "column": col_lbl,
                            "islander": islander,
                            "raw_cell": raw_cell,
                        }
                    )
                    continue

                if known_firsts and partner.split()[0].lower() not in known_firsts and len(partner.split()) == 1:
                    quarantine.append(
                        {
                            "franchise": short_fr,
                            "season": season,
                            "column": col_lbl,
                            "islander": islander,
                            "raw_cell": raw_cell,
                        }
                    )
                    continue

                key = (c_idx * 10000 + r_idx, islander, partner)
                if key in seen_pairs:
                    continue
                seen_pairs.add(key)

                db_key = (short_fr, season, c_idx * 10000 + r_idx, islander)
                if db_key in seen_db_keys:
                    continue
                seen_db_keys.add(db_key)
                conn.execute(
                    """
                    INSERT OR IGNORE INTO coupling_events (
                        franchise, season, ceremony_order,
                        day_label, event_day, week_label,
                        islander_short_name, partner_short_name, state_code, raw_cell_text
                    ) VALUES (?, ?, ?, 'wiki_scrape', 0, 'wiki_scrape', ?, ?, 'COUPLED', ?)
                    """,
                    (short_fr, season, c_idx * 10000 + r_idx, islander, partner, raw_cell),
                )
                inserted += 1

        print(f"[OK] {short_fr} S{season}: cast={bool(cast_tbl)} matrix_idx={matrix_tbl['index']}")

    conn.commit()
    conn.close()
    QUARANTINE_PATH.write_text(json.dumps(quarantine, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Inserted {inserted} wiki_scrape coupling rows; quarantined {len(quarantine)} non-person cells.")


if __name__ == "__main__":
    main()
