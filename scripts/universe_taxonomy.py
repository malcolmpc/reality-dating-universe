from __future__ import annotations

import re
from typing import Any

EXACT_SHOW_MAP: dict[str, str] = {
    "LOVE_ISLAND": "LOVE_ISLAND_US",
    "LOVE_ISLAND_US": "LOVE_ISLAND_US",
    "LOVE_ISLAND_USA": "LOVE_ISLAND_US",
    "LOVE ISLAND (US)": "LOVE_ISLAND_US",
    "LOVE_ISLAND_UK": "LOVE_ISLAND_UK",
    "LOVE ISLAND (UK)": "LOVE_ISLAND_UK",
    "LOVE_ISLAND_AU": "LOVE_ISLAND_AU",
    "LOVE ISLAND (AU)": "LOVE_ISLAND_AU",
    "LOVE ISLAND: ALL STARS": "LOVE_ISLAND_ALL_STARS",
    "LOVE_IS_BLIND": "LOVE_IS_BLIND_US",
    "LOVE_IS_BLIND:_UK": "LOVE_IS_BLIND_UK",
    "THE_ULTIMATUM": "THE_ULTIMATUM",
    "THE_ULTIMATUM:_MARRY_OR_MOVE_ON": "THE_ULTIMATUM",
    "THE_CIRCLE": "THE_CIRCLE_US",
    "THE_CIRCLE_FRANCE": "THE_CIRCLE_FR",
    "SQUID_GAME:_THE_CHALLENGE": "SQUID_GAME_THE_CHALLENGE",
    "THE_TRUST:_A_GAME_OF_GREED": "THE_TRUST_A_GAME_OF_GREED",
}

DISPLAY_LABELS: dict[str, str] = {
    "LOVE_ISLAND_US": "Love Island USA",
    "LOVE_ISLAND_UK": "Love Island UK",
    "LOVE_ISLAND_AU": "Love Island Australia",
    "LOVE_ISLAND_ALL_STARS": "Love Island: All Stars",
    "LOVE_IS_BLIND_US": "Love Is Blind USA",
    "LOVE_IS_BLIND_UK": "Love Is Blind UK",
    "THE_ULTIMATUM": "The Ultimatum",
    "THE_CIRCLE_US": "The Circle USA",
    "THE_CIRCLE_FR": "The Circle France",
    "TOO_HOT_TO_HANDLE": "Too Hot to Handle",
    "PERFECT_MATCH": "Perfect Match",
    "TEMPTATION_ISLAND": "Temptation Island",
    "THE_MOLE": "The Mole",
    "BUILDING_THE_BAND": "Building the Band",
    "DATED_AND_RELATED": "Dated and Related",
    "MARRIED_AT_FIRST_SIGHT_AUSTRALIA": "Married at First Sight Australia",
    "SELLING_TAMPA": "Selling Tampa",
    "SEXY_BEASTS": "Sexy Beasts",
    "SIESTA_KEY": "Siesta Key",
    "SOCIAL_MEDIA_PERSONALITY": "Social Media Personality",
    "SQUID_GAME_THE_CHALLENGE": "Squid Game: The Challenge",
    "SURVIVING_PARADISE": "Surviving Paradise",
    "THE_BACHELOR": "The Bachelor",
    "THE_BACHELORETTE": "The Bachelorette",
    "THE_TRUST_A_GAME_OF_GREED": "The Trust: A Game of Greed",
    "TWENTYSOMETHINGS_AUSTIN": "Twentysomethings: Austin",
    "VANDERPUMP_RULES": "Vanderpump Rules",
}


def normalize_show(raw: str | None) -> str:
    if not raw:
        return "UNKNOWN_SHOW"
    text = str(raw).strip()
    if text in EXACT_SHOW_MAP:
        return EXACT_SHOW_MAP[text]
    upper = text.upper()
    if upper in EXACT_SHOW_MAP:
        return EXACT_SHOW_MAP[upper]
    slug = re.sub(r"[^A-Za-z0-9]+", "_", upper).strip("_")
    return EXACT_SHOW_MAP.get(slug, slug or "UNKNOWN_SHOW")


def normalize_season(raw: Any) -> int | None:
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, int):
        return raw if raw > 0 else None
    match = re.search(r"(\d+)", str(raw))
    if not match:
        return None
    val = int(match.group(1))
    return val if val > 0 else None


def format_show(code: str | None) -> str:
    if not code or code == "ALL":
        return "All Shows"
    norm = normalize_show(code)
    if norm in DISPLAY_LABELS:
        return DISPLAY_LABELS[norm]
    return " ".join(
        part if part in {"US", "UK", "AU", "FR"} else part.capitalize()
        for part in norm.split("_")
        if part
    )


def format_show_season(code: str | None, season: Any) -> str:
    label = format_show(code)
    s_num = normalize_season(season)
    return f"{label} · S{s_num}" if s_num is not None else label


def attach_show_season_to_person(person: dict[str, Any]) -> dict[str, Any]:
    apps = list(person.get("appearances") or [])
    normalized_apps: list[dict[str, Any]] = []
    for app in apps:
        if not isinstance(app, dict):
            continue
        copy_app = dict(app)
        copy_app["franchise"] = normalize_show(copy_app.get("franchise") or person.get("origin_franchise"))
        s_num = normalize_season(copy_app.get("season"))
        if s_num is not None:
            copy_app["season"] = s_num
        copy_app["season_code"] = f"S{s_num}" if s_num is not None else None
        normalized_apps.append(copy_app)

    origin_franchise = normalize_show(
        person.get("origin_franchise")
        or (normalized_apps[0]["franchise"] if normalized_apps else None)
    )
    origin_season = normalize_season(person.get("origin_season"))
    if origin_season is None:
        matching_seasons = [
            a["season"] for a in normalized_apps if a.get("franchise") == origin_franchise and isinstance(a.get("season"), int)
        ]
        all_seasons = [a["season"] for a in normalized_apps if isinstance(a.get("season"), int)]
        if matching_seasons:
            origin_season = min(matching_seasons)
        elif all_seasons:
            origin_season = min(all_seasons)

    person["origin_franchise"] = origin_franchise
    person["origin_season"] = origin_season
    person["origin_label"] = format_show_season(origin_franchise, origin_season)
    person["appearances"] = normalized_apps
    return person
