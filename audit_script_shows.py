import json
import sqlite3
from pathlib import Path

BRONZE_DIR = Path("data/universe")
DB_PATH = Path("data/love_island/love_island.sqlite")
ASSET_DIRS = [Path("site/assets/islanders"), Path("site/assets/universe")]

print("=== BRONZE SNAPSHOTS ===")
for p in sorted(BRONZE_DIR.glob("bronze_*.json")):
    payload = json.loads(p.read_text(encoding="utf-8"))
    recs = payload.get("records", [])
    seasons = sorted({r.get("season") for r in recs if r.get("season") is not None})
    editions = sorted({r.get("edition") for r in recs if r.get("edition")})
    print(f"{p.name}: records={len(recs)} | show_key={payload.get('show_key')} | editions={editions} | seasons={seasons}")

print("\n=== SILVER SQLITE ===")
if DB_PATH.exists():
    conn = sqlite3.connect(DB_PATH)
    people_cnt = conn.execute("SELECT COUNT(*) FROM people").fetchone()[0]
    app_cnt = conn.execute("SELECT COUNT(*) FROM appearances").fetchone()[0]
    link_cnt = conn.execute("SELECT COUNT(*) FROM crossover_links").fetchone()[0]
    print(f"people={people_cnt}, appearances={app_cnt}, crossover_links={link_cnt}")
    for fr, sea, cnt in conn.execute(
        "SELECT franchise, season, COUNT(*) FROM appearances GROUP BY franchise, season ORDER BY franchise, season"
    ):
        print(f"  {fr} S{sea}: {cnt}")
    conn.close()

print("\n=== PHOTO ASSETS ===")
for d in ASSET_DIRS:
    files = list(d.rglob("*")) if d.exists() else []
    imgs = [f for f in files if f.is_file() and f.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}]
    print(f"{d}: {len(imgs)} image files")