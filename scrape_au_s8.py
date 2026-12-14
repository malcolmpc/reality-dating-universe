import json
import urllib.request
from pathlib import Path
from bs4 import BeautifulSoup

URL = "https://en.wikipedia.org/wiki/Love_Island_Australia_season_8"
OUT_PATH = Path("data/love_island/au_s8_wiki_tables.json")


def fetch_wiki_tables(url: str = URL, out_path: Path = OUT_PATH) -> None:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (LoveIslandPipeline/1.0)"},
    )
    html = urllib.request.urlopen(req).read().decode("utf-8")
    soup = BeautifulSoup(html, "html.parser")

    tables_data = []
    for idx, table in enumerate(soup.select("table.wikitable")):
        rows = []
        for tr in table.find_all("tr"):
            cells = [
                " ".join(td.get_text(" ", strip=True).split())
                for td in tr.find_all(["th", "td"])
            ]
            if cells:
                rows.append(cells)
        tables_data.append({"index": idx, "rows": rows})

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(tables_data, indent=2), encoding="utf-8")
    print(f"Saved {len(tables_data)} tables -> {out_path}")
    for t in tables_data:
        preview = t["rows"][0][:5] if t["rows"] else []
        print(f"  Table {t['index']}: {len(t['rows'])} rows | Header: {preview}")


if __name__ == "__main__":
    fetch_wiki_tables()