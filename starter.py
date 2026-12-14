import json
from pathlib import Path
from bs4 import BeautifulSoup
import requests

URL = "https://en.wikipedia.org/wiki/Love_Island_USA_season_8"
OUT_PATH = Path("data/love_island/us_s8_wiki_tables.json")
OUT_PATH.parent.mkdir(parents=True, exist_ok=True)


def extract_season8_tables(url: str = URL) -> list[dict]:
    resp = requests.get(
        url,
        headers={"User-Agent": "Mozilla/5.0 (compatible; Season8Pipeline/1.0)"},
        timeout=20,
    )
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    results = []
    for idx, table in enumerate(soup.select("table.wikitable")):
        grid: dict[tuple[int, int], str] = {}
        max_row = 0
        max_col = 0

        for r_idx, tr in enumerate(table.find_all("tr")):
            cells = tr.find_all(["th", "td"])
            c_idx = 0
            for cell in cells:
                while (r_idx, c_idx) in grid:
                    c_idx += 1

                text = " ".join(cell.get_text(" ", strip=True).split())
                rowspan = int(cell.get("rowspan", 1))
                colspan = int(cell.get("colspan", 1))

                for dr in range(rowspan):
                    for dc in range(colspan):
                        grid[(r_idx + dr, c_idx + dc)] = text
                        max_row = max(max_row, r_idx + dr)
                        max_col = max(max_col, c_idx + dc)

                c_idx += colspan

        rows = [
            [grid.get((r, c), "") for c in range(max_col + 1)]
            for r in range(max_row + 1)
        ]
        results.append({"table_index": idx, "row_count": len(rows), "rows": rows})

    OUT_PATH.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"Saved {len(results)} wikitables -> {OUT_PATH}")
    return results


if __name__ == "__main__":
    extract_season8_tables()