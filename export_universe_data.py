import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile

DB_PATH = Path("data/love_island/love_island.sqlite")
BRONZE_DIR = Path("data/universe")
WEB_UNIVERSE_DIR = Path("site/data/universe")
UNIVERSE_PHOTOS_PATH = BRONZE_DIR / "universe_photos.json"

BRONZE_SOURCES = {
    "perfect_match_cast": BRONZE_DIR / "bronze_perfect_match_cast.json",
    "thth_s1_cast": BRONZE_DIR / "bronze_thth_s1_cast.json",
    "lib_us_cast": BRONZE_DIR / "bronze_lib_us_cast.json",
    "lib_uk_cast": BRONZE_DIR / "bronze_lib_uk_cast.json",
    "ultimatum_cast": BRONZE_DIR / "bronze_ultimatum_cast.json",
    "ultimatum_queer_love_cast": BRONZE_DIR / "bronze_ultimatum_queer_love_cast.json",
}

# Order origin/feeder shows before crossover hubs when tie-breaking same-year seasons
FRANCHISE_CHRONO_RANK = {
    "LOVE_IS_BLIND": 1,
    "TOO_HOT_TO_HANDLE": 2,
    "THE_ULTIMATUM": 3,
    "TEMPTATION_ISLAND": 4,
    "LOVE_IS_BLIND_UK": 5,
    "LOVE_IS_BLIND_SWEDEN": 6,
    "LOVE_IS_BLIND_MEXICO": 7,
    "LOVE_IS_BLIND_HABIBI": 8,
    "LOVE_IS_BLIND_FRANCE": 9,
    "LOVE_IS_BLIND_SOUTH_AFRICA": 10,
    "THE_CIRCLE": 11,
    "THE_CIRCLE_FRANCE": 12,
    "THE_MOLE": 13,
    "SQUID_GAME_THE_CHALLENGE": 14,
    "LOVE_ISLAND_US": 15,
    "LOVE_ISLAND_AU": 16,
    "LOVE_ISLAND_UK": 17,
    "BATTLE_CAMP": 90,
    "PERFECT_MATCH": 99,
}


class UniverseContractError(RuntimeError):
    """Raised when a Gold Reality Universe export fails contract or drift gates."""


def sha256_file(path: Path) -> str | None:
    if not path.exists() or not path.is_file():
        return None
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def atomic_write_json(target: Path, payload: object) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    serialized = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=f".{target.name}.", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(serialized)
        os.replace(tmp_name, target)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def appearance_sort_key(app: dict) -> tuple[int, int, str]:
    fr = str(app.get("franchise") or "").upper()
    rank = FRANCHISE_CHRONO_RANK.get(fr, 50)
    season = app.get("season")
    season_num = int(season) if isinstance(season, int) else 999
    return (rank, season_num, fr)


def load_universe_photo_lookup(photos_path: Path = UNIVERSE_PHOTOS_PATH) -> dict[str, dict]:
    if not photos_path.exists() or not photos_path.is_file():
        return {}
    try:
        payload = json.loads(photos_path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    people_map = payload.get("people") if isinstance(payload, dict) else {}
    if not isinstance(people_map, dict):
        return {}
    return {
        str(pid): entry
        for pid, entry in people_map.items()
        if isinstance(entry, dict)
    }


def build_universe_payloads(
    conn: sqlite3.Connection,
    photo_lookup: dict[str, dict] | None = None,
) -> tuple[list[dict], list[dict]]:
    photos = photo_lookup or {}

    people_rows = conn.execute(
        """
        SELECT person_id, full_name, short_name, latest_age, origin_franchise, updated_at_utc
        FROM people
        ORDER BY full_name ASC
        """
    ).fetchall()

    app_rows = conn.execute(
        """
        SELECT appearance_id, person_id, franchise, season, role_or_wave,
               outcome_status, source_name, raw_payload_json
        FROM appearances
        ORDER BY appearance_id ASC
        """
    ).fetchall()

    link_rows = conn.execute(
        """
        SELECT link_id, person_id, from_franchise, from_season,
               to_franchise, to_season, link_type
        FROM crossover_links
        ORDER BY link_id ASC
        """
    ).fetchall()

    apps_by_person: dict[str, list[dict]] = {}
    for r in app_rows:
        item = {
            "appearance_id": r[0],
            "person_id": r[1],
            "franchise": r[2],
            "season": r[3],
            "role_or_wave": r[4],
            "outcome_status": r[5],
            "source_name": r[6],
            "raw_payload": json.loads(r[7]) if r[7] else {},
        }
        apps_by_person.setdefault(r[1], []).append(item)

    links_by_person: dict[str, list[dict]] = {}
    crossover_edges: list[dict] = []
    for r in link_rows:
        edge = {
            "link_id": r[0],
            "person_id": r[1],
            "from_franchise": r[2],
            "from_season": r[3],
            "to_franchise": r[4],
            "to_season": r[5],
            "link_type": r[6],
        }
        crossover_edges.append(edge)
        links_by_person.setdefault(r[1], []).append(edge)

    cast_records: list[dict] = []
    for r in people_rows:
        pid = r[0]
        ordered_apps = sorted(apps_by_person.get(pid, []), key=appearance_sort_key)
        franchises_seen: list[str] = []
        for a in ordered_apps:
            fr = a["franchise"]
            if fr and fr not in franchises_seen:
                franchises_seen.append(fr)

        person_links = links_by_person.get(pid, [])
        is_crossover = len(ordered_apps) > 1 or len(franchises_seen) > 1 or len(person_links) > 0
        journey_labels = [f"{a['franchise']} S{a['season']}" for a in ordered_apps]

        photo_entry = photos.get(pid) or {}
        photo_url = photo_entry.get("photo_url") if isinstance(photo_entry.get("photo_url"), str) else None

        cast_records.append(
            {
                "person_id": pid,
                "full_name": r[1],
                "short_name": r[2],
                "latest_age": r[3],
                "origin_franchise": r[4],
                "updated_at_utc": r[5],
                "photo_url": photo_url,
                "photo_meta": {
                    "status": photo_entry.get("status") or ("present" if photo_url else "missing"),
                    "source": photo_entry.get("source"),
                    "match_type": photo_entry.get("match_type"),
                    "source_url": photo_entry.get("source_url"),
                },
                "appearances": ordered_apps,
                "crossover_links": person_links,
                "metrics": {
                    "appearance_count": len(ordered_apps),
                    "franchise_count": len(franchises_seen),
                    "franchises_seen": franchises_seen,
                    "journey_path": " -> ".join(journey_labels),
                    "is_crossover": is_crossover,
                    "crossover_link_count": len(person_links),
                },
            }
        )

    return cast_records, crossover_edges


def validate_universe_contract(
    cast_records: list[dict],
    crossover_edges: list[dict],
    out_dir: Path,
    allow_shrink: bool = False,
) -> dict:
    errors: list[str] = []
    warnings: list[str] = []

    if not cast_records:
        errors.append("[UNIVERSE] cast_records is empty.")

    seen_people: set[str] = set()
    seen_app_keys: set[tuple[str, str, int, str, str]] = set()
    all_appearances: list[dict] = []

    for person in cast_records:
        pid = str(person.get("person_id") or "").strip()
        if not pid:
            errors.append(f"[UNIVERSE] Person missing person_id: {person}")
            continue
        if pid in seen_people:
            errors.append(f"[UNIVERSE] Duplicate person_id: {pid}")
        seen_people.add(pid)

        age = person.get("latest_age")
        if age is not None and (not isinstance(age, int) or age < 0 or age > 110):
            errors.append(f"[UNIVERSE] Invalid age for {pid}: {age!r}")

        for app in person.get("appearances", []):
            app_id = str(app.get("appearance_id") or "").strip()
            fr = str(app.get("franchise") or "").strip()
            sea = app.get("season")
            src = str(app.get("source_name") or "").strip()
            role_or_wave = str(app.get("role_or_wave") or "").strip()
            if not app_id or not fr or not isinstance(sea, int) or not src:
                errors.append(f"[UNIVERSE] Invalid appearance on {pid}: {app}")
                continue
            dedup_key = (pid, fr, sea, src, role_or_wave)
            if dedup_key in seen_app_keys:
                errors.append(f"[UNIVERSE] Duplicate appearance tuple: {dedup_key}")
            seen_app_keys.add(dedup_key)
            all_appearances.append(app)

    for edge in crossover_edges:
        epid = str(edge.get("person_id") or "").strip()
        if epid and epid not in seen_people:
            errors.append(f"[UNIVERSE] Orphan crossover edge for unknown person_id={epid!r}")

    prev_manifest_path = out_dir / "manifest.json"
    if prev_manifest_path.exists() and not allow_shrink:
        try:
            prev = json.loads(prev_manifest_path.read_text(encoding="utf-8"))
            prev_counts = prev.get("row_counts", {})
            if len(cast_records) < prev_counts.get("people", 0):
                errors.append(
                    f"[UNIVERSE] Drift gate failed: people shrank ({len(cast_records)} < {prev_counts['people']})"
                )
            if len(all_appearances) < prev_counts.get("appearances", 0):
                errors.append(
                    f"[UNIVERSE] Drift gate failed: appearances shrank ({len(all_appearances)} < {prev_counts['appearances']})"
                )
        except Exception as exc:
            warnings.append(f"[UNIVERSE] Could not parse prior manifest.json: {exc}")

    if errors:
        raise UniverseContractError("\n".join(errors))

    return {
        "passed": True,
        "warnings": warnings,
        "null_rates": {
            "people_short_name_nulls": sum(1 for p in cast_records if not p.get("short_name")),
            "people_age_nulls": sum(1 for p in cast_records if p.get("latest_age") is None),
            "people_origin_franchise_nulls": sum(1 for p in cast_records if not p.get("origin_franchise")),
            "people_photo_url_nulls": sum(1 for p in cast_records if not p.get("photo_url")),
        },
    }


def export_universe_data(
    db_path: Path = DB_PATH,
    out_dir: Path = WEB_UNIVERSE_DIR,
    photos_path: Path = UNIVERSE_PHOTOS_PATH,
    allow_shrink: bool = False,
) -> dict[str, int]:
    out_dir.mkdir(parents=True, exist_ok=True)
    photo_lookup = load_universe_photo_lookup(photos_path)

    conn = sqlite3.connect(db_path)
    try:
        cast_records, crossover_edges = build_universe_payloads(conn, photo_lookup=photo_lookup)
    finally:
        conn.close()

    validation = validate_universe_contract(
        cast_records=cast_records,
        crossover_edges=crossover_edges,
        out_dir=out_dir,
        allow_shrink=allow_shrink,
    )

    total_appearances = sum(len(p.get("appearances", [])) for p in cast_records)
    crossover_people_count = sum(1 for p in cast_records if p.get("metrics", {}).get("is_crossover"))

    row_counts = {
        "people": len(cast_records),
        "appearances": total_appearances,
        "crossover_links": len(crossover_edges),
        "crossover_people": crossover_people_count,
    }

    upstream_lineage = {
        "sqlite_db": {"path": str(db_path), "sha256": sha256_file(db_path)},
        "universe_photos": {"path": str(photos_path), "sha256": sha256_file(photos_path)},
        **{
            name: {"path": str(path), "sha256": sha256_file(path)}
            for name, path in BRONZE_SOURCES.items()
        },
    }

    manifest = {
        "medallion_layer": "gold",
        "scope": "reality_universe",
        "built_at_utc": datetime.now(timezone.utc).isoformat(),
        "row_counts": row_counts,
        "validation": validation,
        "upstream_lineage": upstream_lineage,
    }

    atomic_write_json(out_dir / "cast.json", cast_records)
    atomic_write_json(out_dir / "crossover_edges.json", crossover_edges)
    atomic_write_json(out_dir / "manifest.json", manifest)

    return row_counts


def main() -> None:
    parser = argparse.ArgumentParser(description="Export canonical Reality Universe Gold marts from SQLite.")
    parser.add_argument("--allow-shrink", action="store_true", help="Bypass row-count shrink protection.")
    args = parser.parse_args()

    try:
        counts = export_universe_data(allow_shrink=args.allow_shrink)
        print(f"[PASS] Gold export UNIVERSE -> {WEB_UNIVERSE_DIR}/: {counts}")
    except UniverseContractError as exc:
        print(f"[FAIL] Universe contract violation:\n{exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()