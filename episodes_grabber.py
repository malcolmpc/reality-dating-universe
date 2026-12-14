import json
from pathlib import Path
import requests

OUT_DIR = Path("data/love_island")
OUT_DIR.mkdir(parents=True, exist_ok=True)


def fetch_love_island(query: str = "Love Island USA") -> dict:
    # 1. Search for the exact show ID
    search = requests.get(
        "https://api.tvmaze.com/search/shows",
        params={"q": query},
        timeout=20,
    ).json()

    if not search:
        raise ValueError(f"No show found for {query}")

    show = search[0]["show"]
    show_id = show["id"]

    # 2. Fetch all episodes (including specials like Aftersun)
    episodes = requests.get(
        f"https://api.tvmaze.com/shows/{show_id}/episodes",
        params={"specials": 1},
        timeout=20,
    ).json()

    payload = {
        "show_id": show_id,
        "name": show["name"],
        "network": (show.get("network") or show.get("webChannel") or {}).get("name"),
        "episode_count": len(episodes),
        "episodes": episodes,
    }
    slug = query.lower().replace(" ", "_")
    out_file = OUT_DIR / f"{slug}_episodes.json"
    out_file.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"Saved {len(episodes)} episodes for {show['name']} -> {out_file}")
    return payload


if __name__ == "__main__":
    fetch_love_island("Love Island USA")
    fetch_love_island("Love Island")