import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(".")
DATA_DIR = ROOT / "data" / "love_island"
SITE_DATA = ROOT / "site" / "data"
ASSETS_DIR = ROOT / "site" / "assets" / "islanders"


def load_json(path: Path, default=None):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def norm_date(val: str | None) -> str | None:
    if not val:
        return None
    s = str(val).strip()
    for fmt in ("%Y-%m-%d", "%d %B %Y", "%d %b %Y", "%B %d, %Y", "%b %d, %Y"):
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return s


def summarize_franchise(fr_code: str, season: int) -> dict:
    fr = fr_code.lower()
    ep_rows = load_json(SITE_DATA / fr / "episodes.json", []) or []
    tv_payload = load_json(DATA_DIR / f"tvmaze_{fr}_s{season}_episodes.json", {}) or {}
    tv_rows = tv_payload.get("episodes", tv_payload) if isinstance(tv_payload, dict) else (tv_payload or [])
    photo_rows = load_json(DATA_DIR / f"fandom_{fr}_s{season}_photos.json", []) or []

    wiki_dates = {norm_date(e.get("airdate")) for e in ep_rows if norm_date(e.get("airdate"))}
    tv_dates = {norm_date(e.get("airdate")) for e in tv_rows if norm_date(e.get("airdate"))}
    matched_dates = sorted(wiki_dates & tv_dates)
    wiki_only = sorted(wiki_dates - tv_dates)
    tv_only = sorted(tv_dates - wiki_dates)

    photos_ok = sum(
        1
        for r in photo_rows
        if r.get("photo_url")
        and (not r.get("local_path") or (ROOT / r["local_path"]).exists())
    )

    return {
        "wiki_episodes": len(ep_rows),
        "tvmaze_episodes": len(tv_rows),
        "matched_dates": len(matched_dates),
        "wiki_only_dates": wiki_only,
        "tvmaze_only_dates": tv_only,
        "photos_total": len(photo_rows),
        "photos_ok": photos_ok,
    }


def main() -> None:
    us = summarize_franchise("US", 8)
    au = summarize_franchise("AU", 8)
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    md = f"""# Love Island (US & AU) Tracker — Project State

* **Last generated:** {now_str}
* **Workspace:** `~/small-company/apps/love-island` (Python `.venv`)
* **Scope:** Multi-franchise *Love Island* (US & AU, currently Season 8) web data tracker combining SQLite core data and static JSON exports under `site/data/`.

---

## 1. Current Execution State (Ground Truth)

| Franchise / Season | Wiki Episodes | TVMaze Episodes | Normalized Date Matches | Unmatched Dates | Cast Photos Cached |
| :--- | :---: | :---: | :---: | :--- | :---: |
| **US Season 8** | {us["wiki_episodes"]} | {us["tvmaze_episodes"]} | {us["matched_dates"]}/{us["wiki_episodes"]} | Wiki-only: {us["wiki_only_dates"] or "none"} / TVMaze-only: {us["tvmaze_only_dates"] or "none"} | {us["photos_ok"]}/{us["photos_total"]} |
| **AU Season 8** | {au["wiki_episodes"]} | {au["tvmaze_episodes"]} | {au["matched_dates"]}/{au["wiki_episodes"]} | Wiki-only: {au["wiki_only_dates"] or "none"} / TVMaze-only: {au["tvmaze_only_dates"] or "none"} | {au["photos_ok"]}/{au["photos_total"]} |

### Key State Notes
* **Date formats differ between sources:** Wiki episode JSONs store human-readable dates (e.g., `"26 October 2026"`), while TVMaze uses ISO `YYYY-MM-DD` (`"2026-10-26"`). Always normalize both sides to `YYYY-MM-DD` before comparing or joining.
* **Cast photo matching fixes applied:** `fetch_islander_photos.py` extracts formal given name, quoted nickname, `short_name`, and last name to match season gallery files, and falls back to MediaWiki `pageimages` + `opensearch` (resolving cases like `Ryan Ten Hulscher` -> `Ryan Hulscher`). Local images live under `site/assets/islanders/{{us,au}}/`.
* **Pending export/merge step:** `export_web_data.py` has not yet been re-run to merge normalized TVMaze episode metadata (`airdate_iso`, `tvmaze` object) or photo paths into `site/data/*/episodes.json` and `site/data/*/islanders.json`.

---

## 2. Pipeline Architecture & Key Files

* **TVMaze Fetcher:** Fetches episode lists, synopses, runtimes, `airstamp` values, and images into `data/love_island/tvmaze_{{us,au}}_s8_episodes.json`.
* **Cast Photo Fetcher (`fetch_islander_photos.py`):** Pulls Fandom season gallery files and individual page images, writes `data/love_island/fandom_{{us,au}}_s8_photos.json`, and downloads local images with `--download`.
* **Web Exporter (`export_web_data.py`):** Exports SQLite + extended Fandom/wiki data to static JSON files in `site/data/{{us,au}}/`.
* **Progress Tracker (`data/love_island/data_pipeline_tracker.json`):** JSON record of the 4 data categories and their artifacts.

---

## 3. Four Data Categories Roadmap

1. **Extended Wiki Data (Done for S8):** Storylines, final couples, and Fandom cast photos (`fandom_storylines.json`, `fandom_final_couples.json`, `storylines.json`, `fandom_*_s8_photos.json`).
2. **TV Metadata & Episode APIs (Fetched; Merge Pending):** TVMaze episode metadata (`tvmaze_*_s8_episodes.json`); next step is normalizing dates and merging into `episodes.json` exports.
3. **Community Datasets (Not Started):** Historical multi-season CSVs/tables (cast demographics, couple histories, public votes) normalized to `short_name` and `season` keys.
4. **Social & Transcript Signals (Not Started):** Episode discussion threads, sentiment/topic shifts, mention counts, or transcripts anchored to `airdate_iso` + 24–48h windows in isolated JSON files.
"""

    out_path = ROOT / "PROJECT_STATE.md"
    out_path.write_text(md, encoding="utf-8")
    print("Wrote", out_path)


if __name__ == "__main__":
    main()