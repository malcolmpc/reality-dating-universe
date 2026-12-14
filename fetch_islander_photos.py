import argparse
import json
import re
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

FANDOM_API = "https://loveisland.fandom.com/api.php"
DATA_DIR = Path("data/love_island")
WEB_DATA_ROOT = Path("site/data")
ASSETS_ROOT = Path("site/assets/islanders")

SEASON_GALLERY_TITLES = {
    ("US", 8): "Love_Island_USA_(Season_8)/Gallery",
    ("AU", 8): "Love_Island_Australia_(Season_8)/Gallery",
}


def api_get(params: dict) -> dict:
    url = f"{FANDOM_API}?{urlencode({**params, 'format': 'json'})}"
    req = Request(url, headers={"User-Agent": "CavinOpsLoveIslandTracker/1.0 (local dev)"})
    with urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def clean_fandom_cdn_url(url: str | None) -> str | None:
    if not url:
        return None
    return re.sub(r"/revision/latest.*$", "", url)


def fetch_gallery_images(page_title: str) -> list[dict]:
    data = api_get({
        "action": "parse",
        "page": page_title,
        "prop": "images",
    })
    image_files = data.get("parse", {}).get("images", [])
    if not image_files:
        return []

    results: list[dict] = []
    for i in range(0, len(image_files), 50):
        batch = [f"File:{name}" for name in image_files[i : i + 50]]
        info = api_get({
            "action": "query",
            "titles": "|".join(batch),
            "prop": "imageinfo",
            "iiprop": "url|size",
        })
        pages = info.get("query", {}).get("pages", {})
        for page in pages.values():
            ii = (page.get("imageinfo") or [{}])[0]
            raw_url = ii.get("url")
            if raw_url:
                results.append({
                    "file_title": page.get("title", ""),
                    "url": clean_fandom_cdn_url(raw_url),
                    "width": ii.get("width"),
                    "height": ii.get("height"),
                })
    return results


def get_pageimage_for_title(title: str) -> str | None:
    data = api_get({
        "action": "query",
        "titles": title,
        "redirects": 1,
        "prop": "pageimages",
        "piprop": "original|thumbnail",
        "pithumbsize": 600,
    })
    pages = data.get("query", {}).get("pages", {})
    for page in pages.values():
        if "missing" in page:
            continue
        orig = (page.get("original") or {}).get("source")
        thumb = (page.get("thumbnail") or {}).get("source")
        return clean_fandom_cdn_url(orig or thumb)
    return None


def fetch_islander_pageimage(full_name: str, short_name: str = "") -> str | None:
    cleaned_full = re.sub(r"\s*\[[^\]]*\]", "", re.sub(r'"[^"]*"', " ", full_name)).strip()
    cleaned_full = re.sub(r"\s+", " ", cleaned_full)

    # 1. Direct title lookup
    if cleaned_full:
        url = get_pageimage_for_title(re.sub(r"\s+", "_", cleaned_full))
        if url:
            return url

    # 2. Opensearch fallback for dropped middle names or disambiguated titles
    for query in (cleaned_full, f"{short_name} Love Island".strip()):
        if not query:
            continue
        search_res = api_get({"action": "opensearch", "search": query, "limit": 3})
        titles = search_res[1] if isinstance(search_res, list) and len(search_res) > 1 else []
        for candidate in titles:
            url = get_pageimage_for_title(candidate)
            if url:
                return url

    return None


def extract_name_parts(islander: dict) -> dict:
    full = re.sub(r"\s*\[[^\]]*\]", "", str(islander.get("full_name", ""))).strip()
    short = re.sub(r"\s*\[[^\]]*\]", "", str(islander.get("short_name", ""))).strip()

    nick_match = re.search(r'"([^"]+)"', full)
    nickname = nick_match.group(1).strip() if nick_match else ""

    no_nick = re.sub(r'"[^"]*"', " ", full)
    words = [w.strip(".,()'") for w in re.split(r"\s+", no_nick) if w.strip(".,()'")]

    formal_first = words[0] if words else ""
    last_name = words[-1] if len(words) >= 2 else ""

    return {
        "short": short.lower(),
        "nickname": nickname.lower(),
        "formal_first": formal_first.lower(),
        "last_name": last_name.lower(),
    }


def match_gallery_to_islander(islander: dict, gallery: list[dict]) -> str | None:
    parts = extract_name_parts(islander)
    last = parts["last_name"]
    first_candidates = {
        p for p in (parts["formal_first"], parts["short"], parts["nickname"]) if len(p) > 1
    }

    skip_words = ("logo", "banner", "title", "villa", "host", "couple", "group")

    if last and len(last) > 1:
        for item in gallery:
            fname = item["file_title"].lower()
            if any(sw in fname for sw in skip_words):
                continue
            if re.search(rf"(?<![a-z]){re.escape(last)}(?![a-z])", fname):
                if any(re.search(rf"(?<![a-z]){re.escape(fc)}(?![a-z])", fname) for fc in first_candidates):
                    return item["url"]

    for item in gallery:
        fname = item["file_title"].lower()
        if any(sw in fname for sw in skip_words):
            continue
        for fc in (parts["short"], parts["nickname"]):
            if fc and len(fc) > 2 and re.search(rf"(?<![a-z]){re.escape(fc)}(?![a-z])", fname):
                return item["url"]

    return None


def run_for_franchise(franchise: str, season: int, download: bool) -> None:
    fr = franchise.upper()
    isl_path = WEB_DATA_ROOT / fr.lower() / "islanders.json"
    if not isl_path.exists():
        print(f"Missing {isl_path}; run export_web_data.py first.")
        return

    islanders = json.loads(isl_path.read_text(encoding="utf-8"))
    gallery_title = SEASON_GALLERY_TITLES.get((fr, season))
    gallery = fetch_gallery_images(gallery_title) if gallery_title else []
    print(f"{fr} S{season}: fetched {len(gallery)} gallery files from {gallery_title}")

    asset_dir = ASSETS_ROOT / fr.lower()
    if download:
        asset_dir.mkdir(parents=True, exist_ok=True)

    output: list[dict] = []
    matched = 0
    for isl in islanders:
        url = match_gallery_to_islander(isl, gallery)
        source = "gallery" if url else None

        if not url and isl.get("full_name"):
            url = fetch_islander_pageimage(isl["full_name"], isl.get("short_name", ""))
            if url:
                source = "pageimage"

        local_path = None
        if url and download:
            ext = Path(url.split("?")[0]).suffix or ".jpg"
            slug = re.sub(r"[^a-z0-9]+", "_", isl["short_name"].lower()).strip("_")
            dest = asset_dir / f"s{season}_{slug}{ext}"
            req = Request(url, headers={"User-Agent": "CavinOpsLoveIslandTracker/1.0 (local dev)"})
            dest.write_bytes(urlopen(req, timeout=20).read())
            local_path = str(dest)

        if url:
            matched += 1

        output.append({
            "islander_id": isl.get("islander_id"),
            "short_name": isl.get("short_name"),
            "full_name": isl.get("full_name"),
            "photo_url": url,
            "local_path": local_path,
            "source": source,
        })

    out_path = DATA_DIR / f"fandom_{fr.lower()}_s{season}_photos.json"
    out_path.write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(f"{fr} S{season}: matched {matched}/{len(islanders)} islander photos -> {out_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch Love Island cast photos from Fandom MediaWiki API.")
    parser.add_argument("--franchise", choices=["US", "AU", "ALL"], default="ALL")
    parser.add_argument("--season", type=int, default=8)
    parser.add_argument("--download", action="store_true", help="Download images locally into site/assets/islanders/")
    args = parser.parse_args()

    targets = ["US", "AU"] if args.franchise == "ALL" else [args.franchise]
    for fr in targets:
        run_for_franchise(fr, args.season, args.download)


if __name__ == "__main__":
    main()