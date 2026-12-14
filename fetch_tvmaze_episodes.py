import argparse
import json
import re
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

DATA_DIR = Path("data/love_island")
WEB_DATA_ROOT = Path("site/data")

SHOW_QUERIES = {
    "US": "Love Island USA",
    "AU": "Love Island Australia",
}


def api_get_json(url: str) -> object:
    req = Request(
        url,
        headers={"User-Agent": "CavinOpsLoveIslandTracker/1.0 (local dev)"},
    )
    with urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def strip_html(html_str: str | None) -> str:
    if not html_str:
        return ""
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html_str)).strip()


def fetch_season_episodes(franchise: str, season: int) -> tuple[dict, list[dict]]:
    fr = franchise.strip().upper()
    query = SHOW_QUERIES.get(fr)
    if not query:
        raise ValueError(f"Unsupported franchise: {fr}")

    show = api_get_json(f"https://api.tvmaze.com/singlesearch/shows?q={quote(query)}")
    if not isinstance(show, dict) or "id" not in show:
        raise RuntimeError(f"Could not find TVMaze show for {query}")

    raw_eps = api_get_json(f"https://api.tvmaze.com/shows/{show['id']}/episodes")
    if not isinstance(raw_eps, list):
        raise RuntimeError(f"Unexpected episodes payload for show {show['id']}")

    season_eps = [
        {
            "tvmaze_id": ep.get("id"),
            "season": ep.get("season"),
            "episode_number": ep.get("number"),
            "title": ep.get("name"),
            "airdate": ep.get("airdate"),
            "airtime": ep.get("airtime"),
            "airstamp": ep.get("airstamp"),
            "runtime": ep.get("runtime"),
            "summary": strip_html(ep.get("summary")),
            "image_medium": (ep.get("image") or {}).get("medium"),
            "image_original": (ep.get("image") or {}).get("original"),
            "tvmaze_url": ep.get("url"),
        }
        for ep in raw_eps
        if ep.get("season") == season
    ]

    show_meta = {
        "franchise": fr,
        "tvmaze_show_id": show.get("id"),
        "show_name": show.get("name"),
        "network": ((show.get("network") or show.get("webChannel")) or {}).get("name"),
        "premiered": show.get("premiered"),
        "url": show.get("url"),
    }
    return show_meta, season_eps


def compare_with_wiki_episodes(franchise: str, season: int, tv_eps: list[dict]) -> None:
    wiki_path = WEB_DATA_ROOT / franchise.lower() / "episodes.json"
    if not wiki_path.exists():
        print(f"  No local {wiki_path} found for comparison.")
        return

    wiki_eps = json.loads(wiki_path.read_text(encoding="utf-8"))
    wiki_dates = {ep.get("airdate") for ep in wiki_eps if ep.get("airdate")}
    tv_dates = {ep.get("airdate") for ep in tv_eps if ep.get("airdate")}

    print(
        f"  Wiki episodes: {len(wiki_eps)} (unique airdates: {len(wiki_dates)}) | "
        f"TVMaze S{season}: {len(tv_eps)} (unique airdates: {len(tv_dates)})"
    )
    print(f"  Matched airdates: {len(wiki_dates & tv_dates)}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch TVMaze episode metadata for Love Island.")
    parser.add_argument("--franchise", choices=["US", "AU", "ALL"], default="ALL")
    parser.add_argument("--season", type=int, default=8)
    args = parser.parse_args()

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    targets = ["US", "AU"] if args.franchise == "ALL" else [args.franchise]

    for fr in targets:
        show_meta, eps = fetch_season_episodes(fr, args.season)
        out_path = DATA_DIR / f"tvmaze_{fr.lower()}_s{args.season}_episodes.json"
        payload = {"show": show_meta, "episodes": eps}
        out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"{fr} S{args.season}: {show_meta['show_name']} (id={show_meta['tvmaze_show_id']}) -> {out_path}")
        compare_with_wiki_episodes(fr, args.season, eps)


if __name__ == "__main__":
    main()