import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
import re
import sqlite3
import sys
import tempfile
from pathlib import Path

DB_PATH = Path("data/love_island/love_island.sqlite")
DATA_DIR = Path("data/love_island")
WEB_DATA_ROOT = Path("site/data")
SITE_ROOT = Path("site")
SITE_ASSETS_ROOT = Path("site/assets/islanders")
AU_S8_TABLES_PATH = Path("data/love_island/au_s8_wiki_tables.json")
FANDOM_US_S8_TABLES_PATH = Path("data/love_island/fandom_us_s8_tables.json")

DATE_FORMATS = ("%Y-%m-%d", "%d %B %Y", "%B %d, %Y", "%b %d, %Y", "%d %b %Y")
ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
NON_PARTNER_TOKENS = {"single", "safe", "none", "n/a", "na", "-"}

FANDOM_US_STORYLINE_TABLES = {
    2: "Coupling",
    3: "Challenges",
    4: "Dates",
    5: "Exits",
}


class DataContractError(RuntimeError):
    """Raised when a Gold export fails schema, referential, asset, or drift gates."""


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


def normalize_iso_date(value: str | None) -> str | None:
    if not value:
        return None
    s = str(value).strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return s[:10] if len(s) >= 10 and ISO_DATE_RE.match(s[:10]) else None


def slugify_short_name(name: str | None) -> str:
    cleaned = re.sub(r"\s*\[[^\]]*\]", "", str(name or "")).strip().lower()
    return re.sub(r"[^a-z0-9]+", "_", cleaned).strip("_")


def parse_day_span(summary: str | None) -> list[int]:
    if not summary:
        return []
    m = re.search(r"\bDays?\s+(\d+)(?:\s*[–-]\s*(\d+))?\b", summary, re.IGNORECASE)
    if not m:
        return []
    start = int(m.group(1))
    end = int(m.group(2)) if m.group(2) else start
    return list(range(start, end + 1))


def extract_days(text: str) -> list[int]:
    return sorted({int(m) for m in re.findall(r"\bDay\s+(\d+)\b", text, re.IGNORECASE)})


def parse_week_number(week_label: str) -> int:
    match = re.search(r"(\d+)", week_label)
    return int(match.group(1)) if match else 0


def normalize_short_name(full_or_grid_name: str) -> str:
    cleaned = re.sub(r"\s*\[[^\]]*\]", "", str(full_or_grid_name)).strip()
    nick = re.search(r'"([^"]+)"', cleaned)
    if nick:
        return nick.group(1).strip()
    return cleaned.split()[0] if cleaned else ""


def load_au_s8_occupations() -> dict[str, str]:
    if not AU_S8_TABLES_PATH.exists():
        return {}
    tables = json.loads(AU_S8_TABLES_PATH.read_text(encoding="utf-8"))
    if not tables or not tables[0].get("rows"):
        return {}

    occ_map: dict[str, str] = {}
    for r in tables[0]["rows"][1:]:
        if len(r) < 5 or not r[0].strip() or r[0].strip().lower().startswith("day "):
            continue
        short_name = normalize_short_name(r[0])
        occupation = re.sub(r"\s*\[[^\]]*\]", "", r[3]).strip() if len(r) > 3 else ""
        if short_name and occupation:
            occ_map[short_name.lower()] = occupation
    return occ_map


def merge_tvmaze_episodes(episodes: list[dict], fr_code: str, season: int) -> list[dict]:
    tv_path = DATA_DIR / f"tvmaze_{fr_code.lower()}_s{season}_episodes.json"
    if not tv_path.exists():
        for ep in episodes:
            ep["airdate_iso"] = normalize_iso_date(ep.get("airdate"))
            ep["tvmaze"] = None
            ep["tvmaze_pending"] = True
        return episodes

    payload = json.loads(tv_path.read_text(encoding="utf-8"))
    tv_rows = payload.get("episodes", []) if isinstance(payload, dict) else payload

    by_num = {
        ep.get("episode_number"): ep
        for ep in tv_rows
        if isinstance(ep, dict) and ep.get("episode_number") is not None
    }
    by_date = {
        normalize_iso_date(ep.get("airdate")): ep
        for ep in tv_rows
        if isinstance(ep, dict) and normalize_iso_date(ep.get("airdate"))
    }

    for ep in episodes:
        iso_date = normalize_iso_date(ep.get("airdate"))
        ep["airdate_iso"] = iso_date
        match = by_num.get(ep.get("episode_number")) or (by_date.get(iso_date) if iso_date else None)
        if match:
            ep["tvmaze"] = {
                "tvmaze_id": match.get("tvmaze_id") or match.get("id"),
                "tvmaze_show_id": match.get("tvmaze_show_id"),
                "airdate_iso": normalize_iso_date(match.get("airdate")),
                "title": match.get("title") or match.get("name"),
                "summary": match.get("summary"),
                "url": match.get("tvmaze_url") or match.get("url"),
            }
            ep["tvmaze_pending"] = False
        else:
            ep["tvmaze"] = None
            ep["tvmaze_pending"] = True

    return episodes


def attach_islander_portraits(islanders: list[dict], fr_code: str, season: int) -> list[dict]:
    fr_l = fr_code.lower()
    photo_path = DATA_DIR / f"fandom_{fr_l}_s{season}_photos.json"
    by_short: dict[str, dict] = {}

    if photo_path.exists():
        rows = json.loads(photo_path.read_text(encoding="utf-8"))
        if isinstance(rows, list):
            for r in rows:
                key = str(r.get("short_name", "")).strip().lower()
                if key:
                    by_short[key] = r

    for isl in islanders:
        short = str(isl.get("short_name", "")).strip()
        slug = slugify_short_name(short)
        rel_asset = f"./assets/islanders/{fr_l}/s8_{slug}.jpg"
        disk_asset = SITE_ASSETS_ROOT / fr_l / f"s8_{slug}.jpg"
        photo_meta = by_short.get(short.lower(), {})

        if disk_asset.exists():
            isl["portrait_path"] = rel_asset
        elif photo_meta.get("local_path"):
            lp = str(photo_meta["local_path"]).lstrip("/")
            isl["portrait_path"] = f"./{lp[5:]}" if lp.startswith("site/") else f"./{lp}"
        else:
            isl["portrait_path"] = None

        isl["photo_url"] = photo_meta.get("photo_url")

    return islanders


def classify_entry_wave(entry_day: int | None, entered_raw: str | None) -> str:
    raw = str(entered_raw or "").lower()
    if "casa" in raw:
        return "Casa Amor"
    if entry_day == 1:
        return "OG"
    if entry_day is not None:
        return "Bombshell"
    return "Unknown"


def enrich_islander_analytics(
    islanders: list[dict],
    events: list[dict],
    episodes: list[dict],
) -> tuple[list[dict], dict]:
    ep_days = [d for ep in episodes for d in ep.get("days", []) if isinstance(d, int)]
    ev_days = [int(ev["event_day"]) for ev in events if ev.get("event_day") is not None]
    exit_days = [int(i["exit_day"]) for i in islanders if i.get("exit_day") is not None]
    max_observed_day = max(ep_days + ev_days + exit_days) if (ep_days or ev_days or exit_days) else None

    sorted_events = sorted(
        events,
        key=lambda e: (
            e.get("event_day") if e.get("event_day") is not None else 9999,
            e.get("ceremony_order") if e.get("ceremony_order") is not None else 9999,
            e.get("event_id") if e.get("event_id") is not None else 9999,
        ),
    )

    events_by_isl: dict[str, list[dict]] = {}
    for ev in sorted_events:
        key = str(ev.get("islander_short_name") or "").strip().lower()
        if key:
            events_by_isl.setdefault(key, []).append(ev)

    transition_counter: Counter[tuple[str, str]] = Counter()
    pair_ceremony_counter: Counter[tuple[str, str]] = Counter()

    for isl in islanders:
        short = str(isl.get("short_name") or "").strip()
        isl_events = events_by_isl.get(short.lower(), [])

        entry_day = isl.get("entry_day")
        exit_day = isl.get("exit_day")
        if entry_day is not None and exit_day is not None:
            days_in_villa = max(0, int(exit_day) - int(entry_day))
            is_active_span = False
        elif entry_day is not None and max_observed_day is not None:
            days_in_villa = max(0, int(max_observed_day) - int(entry_day))
            is_active_span = True
        else:
            days_in_villa = None
            is_active_span = exit_day is None

        coupled_partners: list[str] = []
        longest_streak = 0
        current_streak = 0
        vulnerability_count = 0

        for ev in isl_events:
            state = str(ev.get("state_code") or "").upper()
            raw_partner = str(ev.get("partner_short_name") or "").strip()
            partner = (
                raw_partner
                if state == "COUPLED" and raw_partner and raw_partner.lower() not in NON_PARTNER_TOKENS
                else ""
            )

            if state == "COUPLED" and partner:
                current_streak += 1
                longest_streak = max(longest_streak, current_streak)
                coupled_partners.append(partner)
                pair_key = tuple(sorted((short, partner)))
                pair_ceremony_counter[pair_key] += 1
            elif state not in {"NOT_IN_VILLA"}:
                current_streak = 0

            if state in {"SINGLE", "VOTE_ACTION", "DUMPED", "REMOVED"}:
                vulnerability_count += 1

        unique_partners: list[str] = []
        partner_switches = 0
        prev_partner: str | None = None
        for p in coupled_partners:
            if p not in unique_partners:
                unique_partners.append(p)
            if prev_partner is not None and p != prev_partner:
                partner_switches += 1
                transition_counter[(prev_partner, p)] += 1
            prev_partner = p

        isl["metrics"] = {
            "entry_wave": classify_entry_wave(entry_day, isl.get("entered_raw")),
            "days_in_villa": days_in_villa,
            "is_active_span": is_active_span,
            "current_partner": coupled_partners[-1] if coupled_partners else None,
            "first_partner": coupled_partners[0] if coupled_partners else None,
            "unique_partners": unique_partners,
            "unique_partner_count": len(unique_partners),
            "coupled_ceremony_count": len(coupled_partners),
            "longest_coupled_streak": longest_streak,
            "partner_switches": partner_switches,
            "vulnerability_count": vulnerability_count,
            "total_event_count": len(isl_events),
        }

    coupling_graph = {
        "max_observed_day": max_observed_day,
        "pair_ceremonies": [
            {"islander_a": a, "islander_b": b, "ceremony_count": cnt}
            for (a, b), cnt in pair_ceremony_counter.most_common()
        ],
        "partner_transitions": [
            {"from_partner": src, "to_partner": dst, "switch_count": cnt}
            for (src, dst), cnt in transition_counter.most_common()
        ],
    }

    return islanders, coupling_graph


def validate_gold_contract(
    fr_code: str,
    season: int,
    episodes: list[dict],
    islanders: list[dict],
    events: list[dict],
    out_dir: Path,
    allow_shrink: bool = False,
) -> dict:
    errors: list[str] = []
    warnings: list[str] = []

    if not episodes:
        errors.append(f"[{fr_code}] episodes is empty.")
    if not islanders:
        errors.append(f"[{fr_code}] islanders is empty.")

    known_short_names: set[str] = set()
    for isl in islanders:
        short = str(isl.get("short_name") or "").strip()
        if not short:
            errors.append(f"[{fr_code}] Islander missing short_name: {isl}")
            continue
        if short.lower() in known_short_names:
            errors.append(f"[{fr_code}] Duplicate short_name in islanders: {short}")
        known_short_names.add(short.lower())

        for day_field in ("entry_day", "exit_day"):
            val = isl.get(day_field)
            if val is not None and not isinstance(val, int):
                errors.append(f"[{fr_code}] {short}.{day_field} must be int or None, got {val!r}")

        p_path = isl.get("portrait_path")
        if p_path:
            disk_file = SITE_ROOT / str(p_path).lstrip("./")
            if not disk_file.exists() or disk_file.stat().st_size == 0:
                errors.append(f"[{fr_code}] Broken or empty portrait_path for {short}: {p_path}")

    for ep in episodes:
        ep_num = ep.get("episode_number")
        if not isinstance(ep_num, int):
            errors.append(f"[{fr_code}] Invalid episode_number: {ep_num!r}")
        iso_dt = ep.get("airdate_iso")
        if iso_dt is not None and not ISO_DATE_RE.match(str(iso_dt)):
            errors.append(f"[{fr_code}] Ep {ep_num} has non-ISO airdate_iso: {iso_dt!r}")

    for ev in events:
        subj = str(ev.get("islander_short_name") or "").strip()
        partner = str(ev.get("partner_short_name") or "").strip()
        state = str(ev.get("state_code") or "").strip().upper()
        if not state:
            errors.append(f"[{fr_code}] Event {ev.get('event_id')} missing state_code.")
        if subj and subj.lower() not in known_short_names:
            errors.append(f"[{fr_code}] Orphan event islander_short_name={subj!r}")
        if (
            state == "COUPLED"
            and partner
            and partner.lower() not in NON_PARTNER_TOKENS
            and partner.lower() not in known_short_names
        ):
            warnings.append(f"[{fr_code}] Unmatched partner_short_name={partner!r} in event {ev.get('event_id')}")

    prev_manifest_path = out_dir / "manifest.json"
    if prev_manifest_path.exists() and not allow_shrink:
        try:
            prev = json.loads(prev_manifest_path.read_text(encoding="utf-8"))
            prev_counts = prev.get("row_counts", {})
            if len(episodes) < prev_counts.get("episodes", 0):
                errors.append(
                    f"[{fr_code}] Drift gate failed: episodes shrank ({len(episodes)} < {prev_counts['episodes']})"
                )
            if len(islanders) < prev_counts.get("islanders", 0):
                errors.append(
                    f"[{fr_code}] Drift gate failed: islanders shrank ({len(islanders)} < {prev_counts['islanders']})"
                )
        except Exception as exc:
            warnings.append(f"[{fr_code}] Could not parse prior manifest.json: {exc}")

    if errors:
        raise DataContractError("\n".join(errors))

    return {
        "passed": True,
        "warnings": warnings,
        "null_rates": {
            "episodes_airdate_iso_nulls": sum(1 for e in episodes if not e.get("airdate_iso")),
            "episodes_tvmaze_pending": sum(1 for e in episodes if e.get("tvmaze_pending")),
            "islanders_portrait_nulls": sum(1 for i in islanders if not i.get("portrait_path")),
            "islanders_occupation_nulls": sum(1 for i in islanders if not i.get("occupation")),
        },
    }


def parse_storylines(franchise: str, season: int) -> list[dict]:
    if franchise.upper() != "AU" or season != 8 or not AU_S8_TABLES_PATH.exists():
        return []

    tables = json.loads(AU_S8_TABLES_PATH.read_text(encoding="utf-8"))
    if len(tables) <= 2:
        return []

    t2_rows = tables[2].get("rows", [])
    current_week_num = 1
    current_week_label = "Week 1"
    storylines: list[dict] = []

    for idx, r in enumerate(t2_rows):
        if not r:
            continue
        first_cell = r[0].strip() if len(r) > 0 else ""
        week_match = re.fullmatch(r"Week\s+(\d+)", first_cell, re.IGNORECASE)

        if week_match:
            current_week_num = int(week_match.group(1))
            current_week_label = f"Week {current_week_num}"
            category = r[1].strip() if len(r) > 1 else ""
            text = r[2].strip() if len(r) > 2 else ""
        else:
            category = first_cell
            text = r[1].strip() if len(r) > 1 else ""

        if not text:
            continue

        cleaned_text = re.sub(r"\bDat\s+(\d+)\b", r"Day \1", text)
        days = extract_days(cleaned_text)

        storylines.append({
            "id": len(storylines) + 1,
            "franchise": "AU",
            "season": season,
            "source": "wikipedia",
            "week_number": current_week_num,
            "week_label": current_week_label,
            "category": category,
            "summary": cleaned_text,
            "days": days,
            "source_row": idx,
        })

    return storylines


def parse_fandom_extended(franchise: str, season: int) -> tuple[list[dict], list[dict]]:
    fr_code = franchise.strip().upper()
    if fr_code != "US" or season != 8 or not FANDOM_US_S8_TABLES_PATH.exists():
        return [], []

    tables = json.loads(FANDOM_US_S8_TABLES_PATH.read_text(encoding="utf-8"))
    by_idx = {t.get("table_index"): t for t in tables}

    fandom_storylines: list[dict] = []
    for tbl_idx, category in FANDOM_US_STORYLINE_TABLES.items():
        tbl = by_idx.get(tbl_idx)
        if not tbl:
            continue
        for row_idx, row in enumerate(tbl.get("rows", [])):
            if len(row) < 2:
                continue
            week_label = row[0].strip()
            summary = " ".join(cell.strip() for cell in row[1:] if cell and cell.strip())
            if not summary:
                continue

            fandom_storylines.append({
                "id": len(fandom_storylines) + 1,
                "franchise": fr_code,
                "season": season,
                "source": "fandom",
                "week_number": parse_week_number(week_label),
                "week_label": week_label,
                "category": category,
                "summary": summary,
                "days": extract_days(summary),
                "table_index": tbl_idx,
                "source_row": row_idx,
            })

    fandom_final_couples: list[dict] = []
    final_tbl = by_idx.get(6)
    if final_tbl:
        for row in final_tbl.get("rows", [])[1:]:
            if len(row) < 2:
                continue
            couple = row[0].strip()
            status = row[1].strip()
            if not couple:
                continue
            members = [part.strip() for part in re.split(r"\s+and\s+", couple, maxsplit=1)]
            fandom_final_couples.append({
                "id": len(fandom_final_couples) + 1,
                "franchise": fr_code,
                "season": season,
                "source": "fandom",
                "couple": couple,
                "islanders": members if len(members) == 2 else [couple],
                "status": status,
            })

    return fandom_storylines, fandom_final_couples


def export_franchise_data(
    franchise: str,
    season: int = 8,
    allow_shrink: bool = False,
) -> dict[str, int]:
    fr_code = franchise.strip().upper()
    fr_l = fr_code.lower()
    out_dir = WEB_DATA_ROOT / fr_l
    out_dir.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    ep_rows = conn.execute(
        """
        SELECT episode_id, season, episode_number, airdate, title, summary, franchise
        FROM episodes
        WHERE franchise = ? AND season = ?
        ORDER BY episode_number ASC
        """,
        (fr_code, season),
    ).fetchall()

    episodes = []
    for r in ep_rows:
        item = dict(r)
        item["days"] = parse_day_span(item.get("summary"))
        episodes.append(item)

    isl_cols = [col[1] for col in conn.execute("PRAGMA table_info(islanders)").fetchall()]
    has_occ_col = "occupation" in isl_cols
    occ_select = ", occupation" if has_occ_col else ""

    raw_islanders = conn.execute(
        f"""
        SELECT islander_id, season, full_name, short_name, age, hometown{occ_select},
               entered_raw, exited_raw, entry_day, exit_day, outcome_status, franchise
        FROM islanders
        WHERE franchise = ? AND season = ?
        ORDER BY COALESCE(entry_day, 999), short_name ASC
        """,
        (fr_code, season),
    ).fetchall()

    au_occ_map = load_au_s8_occupations() if (fr_code == "AU" and season == 8) else {}
    islanders = []
    for r in raw_islanders:
        item = dict(r)
        if "occupation" not in item or not item["occupation"]:
            item["occupation"] = au_occ_map.get(str(item.get("short_name", "")).lower())
        islanders.append(item)

    events = [
        dict(r)
        for r in conn.execute(
            """
            SELECT event_id, season, ceremony_order, week_label, day_label, event_day,
                   islander_short_name, partner_short_name, state_code, raw_cell_text, franchise
            FROM coupling_events
            WHERE franchise = ? AND season = ?
            ORDER BY ceremony_order ASC, event_id ASC
            """,
            (fr_code, season),
        ).fetchall()
    ]
    conn.close()

    episodes = merge_tvmaze_episodes(episodes, fr_code, season)
    islanders = attach_islander_portraits(islanders, fr_code, season)
    islanders, coupling_graph = enrich_islander_analytics(islanders, events, episodes)

    storylines = parse_storylines(fr_code, season)
    fandom_storylines, fandom_final_couples = parse_fandom_extended(fr_code, season)

    validation = validate_gold_contract(
        fr_code=fr_code,
        season=season,
        episodes=episodes,
        islanders=islanders,
        events=events,
        out_dir=out_dir,
        allow_shrink=allow_shrink,
    )

    row_counts = {
        "episodes": len(episodes),
        "islanders": len(islanders),
        "events": len(events),
        "storylines": len(storylines),
        "fandom_storylines": len(fandom_storylines),
        "fandom_final_couples": len(fandom_final_couples),
        "coupling_pairs": len(coupling_graph["pair_ceremonies"]),
        "partner_transitions": len(coupling_graph["partner_transitions"]),
    }

    upstream_sources = {
        "sqlite_db": {"path": str(DB_PATH), "sha256": sha256_file(DB_PATH)},
        "tvmaze_episodes": {
            "path": str(DATA_DIR / f"tvmaze_{fr_l}_s{season}_episodes.json"),
            "sha256": sha256_file(DATA_DIR / f"tvmaze_{fr_l}_s{season}_episodes.json"),
        },
        "fandom_photos": {
            "path": str(DATA_DIR / f"fandom_{fr_l}_s{season}_photos.json"),
            "sha256": sha256_file(DATA_DIR / f"fandom_{fr_l}_s{season}_photos.json"),
        },
        "wiki_or_fandom_tables": {
            "path": str(AU_S8_TABLES_PATH if fr_code == "AU" else FANDOM_US_S8_TABLES_PATH),
            "sha256": sha256_file(AU_S8_TABLES_PATH if fr_code == "AU" else FANDOM_US_S8_TABLES_PATH),
        },
    }

    manifest = {
        "medallion_layer": "gold",
        "franchise": fr_code,
        "season": season,
        "built_at_utc": datetime.now(timezone.utc).isoformat(),
        "row_counts": row_counts,
        "validation": validation,
        "upstream_lineage": upstream_sources,
    }

    atomic_write_json(out_dir / "episodes.json", episodes)
    atomic_write_json(out_dir / "islanders.json", islanders)
    atomic_write_json(out_dir / "events.json", events)
    atomic_write_json(out_dir / "coupling_graph.json", coupling_graph)
    atomic_write_json(out_dir / "storylines.json", storylines)
    atomic_write_json(out_dir / "fandom_storylines.json", fandom_storylines)
    atomic_write_json(out_dir / "fandom_final_couples.json", fandom_final_couples)
    atomic_write_json(out_dir / "manifest.json", manifest)

    return row_counts


def main() -> None:
    parser = argparse.ArgumentParser(description="Export Love Island SQLite data to validated Gold JSON marts.")
    parser.add_argument("--franchise", choices=["US", "AU", "ALL"], default="ALL")
    parser.add_argument("--season", type=int, default=8)
    parser.add_argument("--allow-shrink", action="store_true", help="Bypass row-count shrink protection.")
    args = parser.parse_args()

    targets = ["US", "AU"] if args.franchise == "ALL" else [args.franchise]
    try:
        for fr in targets:
            counts = export_franchise_data(fr, season=args.season, allow_shrink=args.allow_shrink)
            print(f"[PASS] Gold export {fr} S{args.season} -> site/data/{fr.lower()}/: {counts}")
    except DataContractError as exc:
        print(f"[FAIL] Data contract violation:\n{exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()