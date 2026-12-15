import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import time
from urllib.parse import quote
from urllib.request import Request, urlopen

CAST_PATH = Path("site/data/universe/cast.json")
OUT_META_PATH = Path("data/universe/universe_photos.json")
UNIVERSE_ASSETS_DIR = Path("site/assets/universe")
FANDOM_PHOTO_FILES = (
    Path("data/love_island/fandom_us_s8_photos.json"),
    Path("data/love_island/fandom_au_s8_photos.json"),
)

# Show-specific Fandom wikis checked first (in priority order per franchise)
FRANCHISE_WIKIS: dict[str, list[str]] = {
    "LOVE_ISLAND": ["loveisland", "love-island-itv"],
    "LOVE_ISLAND_US": ["loveisland", "love-island-itv"],
    "LOVE_ISLAND_UK": ["love-island-itv", "loveisland"],
    "LOVE_ISLAND_AU": ["loveisland", "love-island-itv"],
    "LOVE_IS_BLIND": ["loveisblind", "netflix"],
    "LOVE_IS_BLIND_UK": ["loveisblind", "netflix"],
    "LOVE_IS_BLIND_US": ["loveisblind", "netflix"],
    "TOO_HOT_TO_HANDLE": ["toohottohandle", "netflix"],
    "THE_ULTIMATUM": ["netflix", "loveisblind", "toohottohandle"],
    "PERFECT_MATCH": ["perfectmatch", "netflix", "loveisblind", "toohottohandle"],
    "TEMPTATION_ISLAND": ["temptationisland", "netflix"],
}

BAD_IMAGE_TOKENS = (
    "logo",
    "banner",
    "icon",
    "map",
    "flag",
    "stub",
    "poster",
    "title_card",
    "wordmark",
    "emblem",
)

USER_AGENT = "RealityUniversePipeline/1.0 (local-dev@localhost)"


def slug(value: object) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(value or "").strip().lower()).strip("-")


def normalize_web_path(local_path: str) -> str:
    cleaned = local_path.strip().replace("\\", "/")
    if cleaned.startswith("./"):
        return cleaned
    if cleaned.startswith("site/"):
        return "./" + cleaned.removeprefix("site/")
    return "./" + cleaned.lstrip("/")


def is_junk_image_url(url: str | None, rejected_url: str | None = None) -> bool:
    if not url:
        return True
    cleaned = url.strip()
    if rejected_url and cleaned == rejected_url.strip():
        return True
    lower = cleaned.lower()
    if lower.endswith(".svg") or ".svg?" in lower or "/svg/" in lower:
        return True
    return any(tok in lower for tok in BAD_IMAGE_TOKENS)


def get_r2_config() -> tuple[object | None, str | None, str | None]:
    bucket = (os.environ.get("R2_BUCKET") or "").strip()
    endpoint = (os.environ.get("R2_ENDPOINT_URL") or "").strip()
    access_key = (os.environ.get("R2_ACCESS_KEY_ID") or "").strip()
    secret_key = (os.environ.get("R2_SECRET_ACCESS_KEY") or "").strip()
    public_base = (os.environ.get("R2_PUBLIC_BASE_URL") or "").strip().rstrip("/")

    if not all([bucket, endpoint, access_key, secret_key]):
        return None, None, public_base or None

    try:
        import boto3  # type: ignore
    except ImportError as exc:
        raise RuntimeError(
            "R2 environment variables are set, but 'boto3' is not installed. Run: pip install boto3"
        ) from exc

    client = boto3.client(
        "s3",
        endpoint_url=endpoint,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        region_name="auto",
    )
    return client, bucket, public_base or None


def upload_file_to_r2(
    r2_client: object | None,
    bucket: str | None,
    public_base: str | None,
    local_file: Path,
    object_key: str,
    content_type: str,
) -> tuple[str | None, str | None]:
    if r2_client is None or not bucket:
        return None, None

    r2_client.upload_file(  # type: ignore[attr-defined]
        str(local_file),
        bucket,
        object_key,
        ExtraArgs={"ContentType": content_type},
    )
    r2_url = f"{public_base}/{object_key}" if public_base else None
    return r2_url, object_key


def build_fandom_indexes() -> tuple[dict[str, dict], dict[str, list[dict]]]:
    by_full: dict[str, dict] = {}
    by_short: dict[str, list[dict]] = {}

    for path in FANDOM_PHOTO_FILES:
        if not path.exists():
            continue
        items = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict):
                continue
            lp = item.get("local_path")
            if not lp:
                continue
            disk = Path(lp)
            if not disk.exists() or disk.stat().st_size == 0:
                continue

            full_key = slug(item.get("full_name"))
            if full_key and full_key not in by_full:
                by_full[full_key] = item

            short_key = slug(item.get("short_name"))
            if short_key:
                by_short.setdefault(short_key, []).append(item)

    return by_full, by_short


def pick_best_short_candidate(person: dict, candidates: list[dict]) -> dict | None:
    if not candidates:
        return None
    seen_franchises = {
        str(f).upper()
        for f in ((person.get("metrics") or {}).get("franchises_seen") or [])
        if f
    }
    origin = str(person.get("origin_franchise") or "").upper()
    if origin:
        seen_franchises.add(origin)

    person_tokens = {t for t in slug(person.get("full_name")).split("-") if len(t) > 2}

    best_score = -1
    best_item: dict | None = None
    for cand in candidates:
        score = 0
        cand_fr = str(cand.get("franchise") or "").upper()
        if cand_fr and cand_fr in seen_franchises:
            score += 2
        cand_tokens = {t for t in slug(cand.get("full_name")).split("-") if len(t) > 2}
        if person_tokens and person_tokens & cand_tokens:
            score += 1
        if score > best_score:
            best_score = score
            best_item = cand

    return best_item if best_score > 0 else candidates[0]


def candidate_wikis_for_person(person: dict) -> list[str]:
    ordered: list[str] = []
    franchises = list((person.get("metrics") or {}).get("franchises_seen") or [])
    origin = person.get("origin_franchise")
    if origin and origin not in franchises:
        franchises.insert(0, origin)

    for franchise in franchises:
        f_upper = str(franchise).upper()
        for wiki in FRANCHISE_WIKIS.get(f_upper, []):
            if wiki not in ordered:
                ordered.append(wiki)
        # Also try prefix match for variant franchise strings like LOVE_ISLAND_US_S8
        for key, wikis in FRANCHISE_WIKIS.items():
            if f_upper.startswith(key + "_"):
                for wiki in wikis:
                    if wiki not in ordered:
                        ordered.append(wiki)

    for fallback_wiki in ("loveisblind", "toohottohandle", "perfectmatch", "netflix"):
        if fallback_wiki not in ordered:
            ordered.append(fallback_wiki)

    return ordered


def _fetch_wiki_summary_by_title(
    page_title: str, rejected_url: str | None = None
) -> tuple[str | None, str | None]:
    encoded = quote(page_title.strip().replace(" ", "_"))
    url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{encoded}"
    req = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None, None

    if data.get("type") == "https://mediawiki.org/wiki/HyperSwitch/errors/not_found":
        return None, None

    thumb = (data.get("thumbnail") or {}).get("source")
    if is_junk_image_url(thumb, rejected_url):
        return None, None

    page_url = ((data.get("content_urls") or {}).get("desktop") or {}).get("page")
    return thumb, page_url


def fetch_wikipedia_thumbnail(
    full_name: str, rejected_url: str | None = None
) -> tuple[str | None, str | None, str]:
    clean_full = (full_name or "").strip()
    if clean_full:
        thumb, page_url = _fetch_wiki_summary_by_title(clean_full, rejected_url)
        if thumb:
            return thumb, page_url, "wikipedia_exact_fetch"

        search_url = (
            "https://en.wikipedia.org/w/api.php"
            f"?action=opensearch&search={quote(clean_full + ' reality TV')}&limit=2&namespace=0&format=json"
        )
        req = Request(search_url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
        try:
            with urlopen(req, timeout=10) as resp:
                results = json.loads(resp.read().decode("utf-8"))
            titles = results[1] if isinstance(results, list) and len(results) > 1 else []
            for title in titles:
                thumb, page_url = _fetch_wiki_summary_by_title(str(title), rejected_url)
                if thumb:
                    return thumb, page_url, "wikipedia_search_fetch"
        except Exception:
            pass

    return None, None, "none"


def _fandom_pageimage_for_title(
    title: str, wiki_slug: str, rejected_url: str | None = None
) -> tuple[str | None, str | None]:
    api_url = (
        f"https://{wiki_slug}.fandom.com/api.php"
        f"?action=query&format=json&prop=pageimages&piprop=thumbnail|original"
        f"&pithumbsize=600&titles={quote(title.strip())}"
    )
    req = Request(api_url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None, None

    pages = ((data.get("query") or {}).get("pages") or {})
    for page_id, page in pages.items():
        if str(page_id) == "-1":
            continue
        thumb = (page.get("thumbnail") or {}).get("source")
        orig = (page.get("original") or {}).get("source")
        img_url = thumb or orig
        if img_url and not is_junk_image_url(img_url, rejected_url):
            page_title = str(page.get("title") or title).replace(" ", "_")
            page_url = f"https://{wiki_slug}.fandom.com/wiki/{quote(page_title)}"
            return img_url, page_url
    return None, None


def fetch_fandom_wiki_image(
    full_name: str, short_name: str, wiki_slug: str, rejected_url: str | None = None
) -> tuple[str | None, str | None, str]:
    for candidate in (full_name.strip(), short_name.strip()):
        if not candidate:
            continue
        img_url, page_url = _fandom_pageimage_for_title(candidate, wiki_slug, rejected_url)
        if img_url:
            return img_url, page_url, "fandom_wiki_fetch"

    if full_name.strip():
        search_url = (
            f"https://{wiki_slug}.fandom.com/api.php"
            f"?action=query&list=search&srsearch={quote(full_name.strip())}&srlimit=2&format=json"
        )
        req = Request(search_url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
        try:
            with urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            hits = ((data.get("query") or {}).get("search") or [])
            for hit in hits:
                title = str(hit.get("title") or "").strip()
                if not title:
                    continue
                img_url, page_url = _fandom_pageimage_for_title(title, wiki_slug, rejected_url)
                if img_url:
                    return img_url, page_url, "fandom_search_fetch"
        except Exception:
            pass

    return None, None, "none"


def find_external_image(
    person: dict, rejected_url: str | None = None
) -> tuple[str | None, str | None, str | None, str | None]:
    name = person.get("full_name") or ""
    short = person.get("short_name") or ""

    # 1. Fandom wikis first (prioritized by show/franchise)
    for wiki_slug in candidate_wikis_for_person(person):
        img_url, wiki_page_url, fandom_match_type = fetch_fandom_wiki_image(
            name, short, wiki_slug, rejected_url=rejected_url
        )
        if img_url:
            return img_url, wiki_page_url, f"fandom_{wiki_slug}", fandom_match_type
        time.sleep(0.15)

    # 2. Wikipedia exact full_name / reality TV search fallback
    thumb_url, page_url, wiki_match_type = fetch_wikipedia_thumbnail(
        name, rejected_url=rejected_url
    )
    if thumb_url:
        return thumb_url, page_url, "wikipedia_thumbnail", wiki_match_type

    return None, None, None, None


def download_image(url: str, dest_base: Path) -> tuple[Path | None, str]:
    req = Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urlopen(req, timeout=15) as resp:
            content_type = (resp.headers.get("Content-Type") or "").lower()
            raw = resp.read()
    except Exception:
        return None, "image/jpeg"

    if "svg" in content_type or url.lower().endswith(".svg"):
        return None, "image/jpeg"

    if not raw or len(raw) < 256:
        return None, "image/jpeg"

    ext = ".jpg"
    mime = "image/jpeg"
    if "png" in content_type or url.lower().endswith(".png"):
        ext = ".png"
        mime = "image/png"
    elif "webp" in content_type or url.lower().endswith(".webp"):
        ext = ".webp"
        mime = "image/webp"

    dest = dest_base.with_suffix(ext)
    dest.write_bytes(raw)
    return dest, mime


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch and cache Reality Universe cast portraits.")
    parser.add_argument(
        "--retry-missing",
        action="store_true",
        help="Re-attempt external lookups for entries previously marked missing or flagged_bad_match.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="Max number of new external portraits to fetch in this run (0 = unlimited).",
    )
    args = parser.parse_args()

    if not CAST_PATH.exists():
        raise SystemExit(f"Missing {CAST_PATH}; run export_universe_data.py first.")

    UNIVERSE_ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    OUT_META_PATH.parent.mkdir(parents=True, exist_ok=True)

    r2_client, r2_bucket, r2_public_base = get_r2_config()
    if r2_client:
        print(f"[PHOTOS] R2 upload enabled -> bucket={r2_bucket} public_base={r2_public_base or '(none)'}")

    cast = json.loads(CAST_PATH.read_text(encoding="utf-8"))
    by_full, by_short = build_fandom_indexes()

    existing_meta: dict[str, dict] = {}
    if OUT_META_PATH.exists():
        try:
            existing_meta = json.loads(OUT_META_PATH.read_text(encoding="utf-8")).get("people", {})
        except Exception:
            existing_meta = {}

    now_iso = datetime.now(timezone.utc).isoformat()
    people_out: dict[str, dict] = {}
    stats = {
        "reused_exact": 0,
        "reused_short_fallback": 0,
        "fetched": 0,
        "uploaded_r2": 0,
        "cached": 0,
        "missing": 0,
    }
    external_fetches_done = 0

    for person in cast:
        pid = person["person_id"]
        name = person["full_name"]
        short = person.get("short_name", "")
        prev = existing_meta.get(pid)
        is_flagged = bool(prev and prev.get("status") == "flagged_bad_match")
        rejected_url = str(prev.get("previous_photo_url") or prev.get("photo_url") or "") if is_flagged else None

        if not is_flagged:
            exact_match = by_full.get(slug(name))
            if exact_match:
                people_out[pid] = {
                    "person_id": pid,
                    "full_name": name,
                    "photo_url": normalize_web_path(exact_match["local_path"]),
                    "source": "fandom_s8_cache",
                    "match_type": "exact_full_name",
                    "status": "reused_islanders",
                    "updated_at_utc": now_iso,
                }
                stats["reused_exact"] += 1
                continue

            short_candidates = by_short.get(slug(short), []) if slug(short) else []
            chosen = pick_best_short_candidate(person, short_candidates)
            if chosen:
                people_out[pid] = {
                    "person_id": pid,
                    "full_name": name,
                    "photo_url": normalize_web_path(chosen["local_path"]),
                    "source": "fandom_s8_cache",
                    "match_type": "short_name_fallback",
                    "candidate_count": len(short_candidates),
                    "status": "reused_islanders",
                    "updated_at_utc": now_iso,
                }
                stats["reused_short_fallback"] += 1
                continue

            if prev and prev.get("status") in {"fetched", "cached"}:
                prev_url = str(prev.get("photo_url") or "")
                has_r2 = bool(prev.get("r2_key")) or prev_url.startswith(("http://", "https://"))
                disk_file = Path("site") / prev_url.lstrip("./") if prev_url else None
                has_local = bool(disk_file and disk_file.exists() and disk_file.stat().st_size > 0)
                if has_r2 or has_local:
                    people_out[pid] = {**prev, "status": "cached"}
                    stats["cached"] += 1
                    continue

        if is_flagged and not args.retry_missing:
            people_out[pid] = {**prev, "updated_at_utc": now_iso}
            stats["missing"] += 1
            continue

        if prev and prev.get("status") == "missing" and not args.retry_missing:
            people_out[pid] = {**prev, "updated_at_utc": now_iso}
            stats["missing"] += 1
            continue

        if args.limit > 0 and external_fetches_done >= args.limit:
            if prev:
                people_out[pid] = {**prev, "updated_at_utc": now_iso}
                if prev.get("status") in {"missing", "flagged_bad_match"}:
                    stats["missing"] += 1
                elif prev.get("status") in {"fetched", "cached"}:
                    stats["cached"] += 1
            continue

        external_fetches_done += 1
        img_url, page_url, source_name, match_type = find_external_image(
            person, rejected_url=rejected_url
        )
        saved_file, mime = download_image(img_url, UNIVERSE_ASSETS_DIR / pid) if img_url else (None, "image/jpeg")
        if saved_file:
            object_key = f"universe/{saved_file.name}"
            r2_url, uploaded_key = upload_file_to_r2(
                r2_client, r2_bucket, r2_public_base, saved_file, object_key, mime
            )
            if uploaded_key:
                stats["uploaded_r2"] += 1

            entry: dict = {
                "person_id": pid,
                "full_name": name,
                "photo_url": r2_url or normalize_web_path(saved_file.as_posix()),
                "local_path": normalize_web_path(saved_file.as_posix()),
                "source_url": page_url or img_url,
                "source": source_name,
                "match_type": match_type,
                "status": "fetched",
                "updated_at_utc": now_iso,
            }
            if uploaded_key:
                entry["r2_key"] = uploaded_key
            people_out[pid] = entry
            stats["fetched"] += 1
        else:
            people_out[pid] = {
                "person_id": pid,
                "full_name": name,
                "photo_url": None,
                "source": None,
                "match_type": "none",
                "status": "missing",
                "updated_at_utc": now_iso,
            }
            stats["missing"] += 1

        time.sleep(0.25)

    payload = {
        "generated_at_utc": now_iso,
        "total_people": len(cast),
        "stats": stats,
        "people": people_out,
    }
    OUT_META_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[PHOTOS] Wrote {OUT_META_PATH}: {stats}")


if __name__ == "__main__":
    main()