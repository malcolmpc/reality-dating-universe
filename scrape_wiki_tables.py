import argparse
import json
import re
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from bs4 import BeautifulSoup

OUT_DIR = Path("data/love_island")


def clean_text(el) -> str:
    text = el.get_text(" ", strip=True)
    text = re.sub(r"\s*\[[^\]]*\]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def extract_tables(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    extracted = []

    for idx, table in enumerate(soup.select("table.wikitable, table.article-table")):
        rows_out = []
        for tr in table.find_all("tr"):
            cells = tr.find_all(["th", "td"], recursive=False)
            if not cells:
                continue
            row_vals = [clean_text(c) for c in cells]
            if any(row_vals):
                rows_out.append(row_vals)
        if rows_out:
            extracted.append({
                "table_index": idx,
                "row_count": len(rows_out),
                "headers": rows_out[0],
                "rows": rows_out,
            })

    return extracted


def fetch_html(url: str) -> str:
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }
    try:
        req = Request(url, headers=headers)
        return urlopen(req, timeout=30).read().decode("utf-8", errors="replace")
    except Exception as exc:
        parsed = urlparse(url)
        if "fandom.com" in parsed.netloc and "/wiki/" in parsed.path:
            page_title = parsed.path.split("/wiki/", 1)[1]
            api_url = (
                f"{parsed.scheme}://{parsed.netloc}/api.php"
                f"?action=parse&page={page_title}&prop=text&format=json"
            )
            api_req = Request(api_url, headers={"User-Agent": headers["User-Agent"]})
            payload = json.loads(urlopen(api_req, timeout=30).read().decode("utf-8"))
            html = payload.get("parse", {}).get("text", {}).get("*", "")
            if html:
                return html
        raise exc


def main() -> None:
    parser = argparse.ArgumentParser(description="Scrape wikitable data from URL or saved HTML.")
    parser.add_argument("--url", help="Target Wikipedia or Fandom page URL")
    parser.add_argument("--html-file", help="Path to a locally saved HTML file")
    parser.add_argument("--source", required=True, help="Source tag, e.g. wiki or fandom")
    parser.add_argument("--franchise", required=True, help="Franchise code, e.g. US or AU")
    parser.add_argument("--season", type=int, required=True, help="Season number, e.g. 8")
    args = parser.parse_args()

    if not args.url and not args.html_file:
        raise SystemExit("Provide either --url or --html-file.")

    if args.html_file:
        html = Path(args.html_file).read_text(encoding="utf-8", errors="replace")
    else:
        html = fetch_html(args.url)

    tables = extract_tables(html)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUT_DIR / f"{args.source.lower()}_{args.franchise.lower()}_s{args.season}_tables.json"
    out_path.write_text(json.dumps(tables, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"Saved {len(tables)} tables -> {out_path}")
    for t in tables:
        print(f"  [{t['table_index']}] rows={t['row_count']} headers={t['headers'][:6]}")


if __name__ == "__main__":
    main()