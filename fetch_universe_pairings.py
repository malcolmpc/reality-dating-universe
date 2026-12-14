from datetime import datetime, timezone
import hashlib
import html
import json
from pathlib import Path
import re
import time
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

OUT_BRONZE_PATH = Path("data/universe/bronze_universe_tables.json")
CACHE_DIR = Path("data/universe/.cache/wiki_html")
USER_AGENT = "RealityUniverseRawTableScraper/1.2 (https://github.com/local-dev/love-island; contact@localhost)"

TARGETS: list[dict[str, object]] = [
    # Love Is Blind
    {"franchise": "LOVE_IS_BLIND", "season": 1, "page_title": "Love_Is_Blind_season_1"},
    {"franchise": "LOVE_IS_BLIND", "season": 2, "page_title": "Love_Is_Blind_season_2"},
    {"franchise": "LOVE_IS_BLIND", "season": 3, "page_title": "Love_Is_Blind_season_3"},
    {"franchise": "LOVE_IS_BLIND", "season": 4, "page_title": "Love_Is_Blind_season_4"},
    {"franchise": "LOVE_IS_BLIND", "season": 5, "page_title": "Love_Is_Blind_season_5"},
    {"franchise": "LOVE_IS_BLIND", "season": 6, "page_title": "Love_Is_Blind_season_6"},
    {"franchise": "LOVE_IS_BLIND", "season": 7, "page_title": "Love_Is_Blind_season_7"},
    # The Ultimatum: Marry or Move On
    {"franchise": "THE_ULTIMATUM", "season": 1, "page_title": "The_Ultimatum:_Marry_or_Move_On", "section_season": 1},
    {"franchise": "THE_ULTIMATUM", "season": 2, "page_title": "The_Ultimatum:_Marry_or_Move_On", "section_season": 2},
    {"franchise": "THE_ULTIMATUM", "season": 3, "page_title": "The_Ultimatum:_Marry_or_Move_On", "section_season": 3},
    # The Ultimatum: Queer Love
    {"franchise": "THE_ULTIMATUM", "season": 1, "page_title": "The_Ultimatum:_Queer_Love", "section_season": 1},
    {"franchise": "THE_ULTIMATUM", "season": 2, "page_title": "The_Ultimatum:_Queer_Love", "section_season": 2},
    # Perfect Match
    {"franchise": "PERFECT_MATCH", "season": 1, "page_title": "Perfect_Match_season_1"},
    {"franchise": "PERFECT_MATCH", "season": 2, "page_title": "Perfect_Match_season_2"},
    {"franchise": "PERFECT_MATCH", "season": 3, "page_title": "Perfect_Match_(American_TV_series)", "section_season": 3},
    {"franchise": "PERFECT_MATCH", "season": 4, "page_title": "Perfect_Match_(American_TV_series)", "section_season": 4},
]


def clean_wiki_text(raw_html: str) -> str:
    no_refs = re.sub(r"<sup[^>]*>.*?</sup>|\[[^\]]*\]", "", raw_html, flags=re.S | re.I)
    no_tags = re.sub(r"<[^>]+>", " ", no_refs)
    unescaped = html.unescape(no_tags)
    return re.sub(r"\s+", " ", unescaped).strip()


def slice_season_section(page_html: str, season: int) -> str:
    heading_re = re.compile(
        rf"<h([234])\b[^>]*>.*?Season\s+{season}\b.*?</h\1>",
        flags=re.S | re.I,
    )
    match = heading_re.search(page_html)
    if not match:
        return page_html

    level = int(match.group(1))
    start_idx = match.end()
    next_re = re.compile(r"<h([234])\b[^>]*>", flags=re.I)
    for m in next_re.finditer(page_html, pos=start_idx):
        if int(m.group(1)) <= level:
            return page_html[start_idx : m.start()]
    return page_html[start_idx:]


def cache_path_for_title(page_title: str) -> Path:
    digest = hashlib.sha256(page_title.encode("utf-8")).hexdigest()[:16]
    return CACHE_DIR / f"{digest}.html"


def fetch_parsed_html(page_title: str, max_retries: int = 5) -> tuple[str | None, bool]:
    """Returns (html_text, from_cache)."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_file = cache_path_for_title(page_title)
    if cache_file.exists():
        return cache_file.read_text(encoding="utf-8"), True

    url = (
        "https://en.wikipedia.org/w/api.php"
        f"?action=parse&page={quote(page_title)}&prop=text&format=json&formatversion=2"
    )
    req = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})

    backoff = 2.5
    for attempt in range(max_retries + 1):
        try:
            with urlopen(req, timeout=20) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            html_text = ((payload.get("parse") or {}).get("text")) or None
            if html_text:
                cache_file.write_text(html_text, encoding="utf-8")
            return html_text, False
        except HTTPError as exc:
            if exc.code == 429 and attempt < max_retries:
                retry_after = exc.headers.get("Retry-After") if exc.headers else None
                try:
                    sleep_for = float(retry_after) if retry_after else backoff * (2**attempt)
                except ValueError:
                    sleep_for = backoff * (2**attempt)
                print(f"[INFO] 429 on {page_title}; sleeping {sleep_for:.1f}s (attempt {attempt + 1}/{max_retries})")
                time.sleep(sleep_for)
                continue
            print(f"[WARN] HTTP {exc.code} fetching {page_title}: {exc.reason}")
            return None, False
        except Exception as exc:
            if attempt < max_retries:
                sleep_for = 1.5 * (attempt + 1)
                print(f"[INFO] Retrying {page_title} in {sleep_for:.1f}s ({exc})")
                time.sleep(sleep_for)
                continue
            print(f"[WARN] Failed to fetch {page_title}: {exc}")
            return None, False

    return None, False


def find_preceding_heading(html_fragment: str, table_start_pos: int) -> str | None:
    prefix = html_fragment[:table_start_pos]
    headings = list(re.finditer(r"<h([234])\b[^>]*>(.*?)</h\1>", prefix, flags=re.S | re.I))
    if not headings:
        return None
    return clean_wiki_text(headings[-1].group(2)) or None


def parse_raw_table(table_html: str) -> dict:
    caption_match = re.search(r"<caption[^>]*>(.*?)</caption>", table_html, flags=re.S | re.I)
    caption = clean_wiki_text(caption_match.group(1)) if caption_match else None

    raw_rows = re.findall(r"<tr[^>]*>(.*?)</tr>", table_html, flags=re.S | re.I)
    headers: list[str] = []
    rows_out: list[list[str]] = []

    for row in raw_rows:
        cells_raw = re.findall(r"<(t[dh])\b[^>]*>(.*?)</\1>", row, flags=re.S | re.I)
        if not cells_raw:
            continue
        row_values = [clean_wiki_text(content) for _, content in cells_raw]
        tag_types = [tag.lower() for tag, _ in cells_raw]

        if all(t == "th" for t in tag_types) and not rows_out:
            for val in row_values:
                if val and val not in headers:
                    headers.append(val)
            continue

        if any(row_values):
            rows_out.append(row_values)

    return {
        "caption": caption,
        "headers": headers,
        "row_count": len(rows_out),
        "rows": rows_out,
    }


def main() -> None:
    OUT_BRONZE_PATH.parent.mkdir(parents=True, exist_ok=True)

    unique_titles: list[str] = []
    for target in TARGETS:
        title = str(target["page_title"])
        if title not in unique_titles:
            unique_titles.append(title)

    html_by_title: dict[str, str] = {}
    for title in unique_titles:
        page_html, from_cache = fetch_parsed_html(title)
        if page_html:
            html_by_title[title] = page_html
        if not from_cache:
            time.sleep(1.5)

    tables_out: list[dict] = []
    for target in TARGETS:
        franchise = str(target["franchise"])
        season = int(target["season"])
        page_title = str(target["page_title"])
        source_url = f"https://en.wikipedia.org/wiki/{quote(page_title)}"

        page_html = html_by_title.get(page_title)
        if not page_html:
            continue

        section_season = target.get("section_season")
        scoped_html = (
            slice_season_section(page_html, int(section_season))
            if section_season is not None
            else page_html
        )

        for idx, match in enumerate(re.finditer(r"<table\b[^>]*>.*?</table>", scoped_html, flags=re.S | re.I)):
            parsed = parse_raw_table(match.group(0))
            heading = find_preceding_heading(scoped_html, match.start())
            tables_out.append(
                {
                    "franchise": franchise,
                    "season": season,
                    "page_title": page_title,
                    "source_url": source_url,
                    "table_index": idx,
                    "preceding_heading": heading,
                    "caption": parsed["caption"],
                    "headers": parsed["headers"],
                    "row_count": parsed["row_count"],
                    "rows": parsed["rows"],
                }
            )

    now_iso = datetime.now(timezone.utc).isoformat()
    bronze_doc = {
        "medallion_layer": "bronze",
        "source_name": "wikipedia_raw_tables_scraper",
        "show_key": "UNIVERSE_TABLES",
        "captured_at_utc": now_iso,
        "table_count": len(tables_out),
        "tables": tables_out,
    }
    OUT_BRONZE_PATH.write_text(json.dumps(bronze_doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[TABLES] Wrote {OUT_BRONZE_PATH} with {len(tables_out)} raw tables.")


if __name__ == "__main__":
    main()