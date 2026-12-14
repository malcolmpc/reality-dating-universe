import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
import tempfile

DB_PATH = Path("data/love_island/love_island.sqlite")
OUT_JSON_PATH = Path("site/data/universe/relationship_edges.json")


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


def fetch_relationship_edges(conn: sqlite3.Connection) -> list[dict]:
    has_table = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='relationship_edges'"
    ).fetchone()
    if not has_table:
        return []

    cols = {r[1] for r in conn.execute("PRAGMA table_info(relationship_edges)").fetchall()}
    has_mentions = "mention_count" in cols
    has_details = "details_json" in cols

    select_cols = [
        "edge_id",
        "person_a_id",
        "person_b_id",
        "person_a_raw",
        "person_b_raw",
        "franchise",
        "season",
        "relationship_type",
        "outcome_status",
        "mention_count" if has_mentions else "1 AS mention_count",
        "details_json" if has_details else "NULL AS details_json",
        "source_name",
        "source_heading",
        "source_url",
        "updated_at_utc",
    ]
    rows = conn.execute(
        f"""
        SELECT {", ".join(select_cols)}
        FROM relationship_edges
        ORDER BY franchise ASC, season ASC, mention_count DESC, person_a_id ASC, person_b_id ASC, edge_id ASC
        """
    ).fetchall()

    edges: list[dict] = []
    for r in rows:
        details_obj = None
        if r[10]:
            try:
                details_obj = json.loads(r[10])
            except Exception:
                details_obj = r[10]
        edges.append(
            {
                "edge_id": r[0],
                "person_a_id": r[1],
                "person_b_id": r[2],
                "person_a_raw": r[3],
                "person_b_raw": r[4],
                "franchise": r[5],
                "season": r[6],
                "relationship_type": r[7],
                "outcome_status": r[8],
                "mention_count": int(r[9] or 1),
                "details": details_obj,
                "source_name": r[11],
                "source_heading": r[12],
                "source_url": r[13],
                "updated_at_utc": r[14],
            }
        )
    return edges


def export_relationship_edges(
    db_path: Path = DB_PATH,
    out_path: Path = OUT_JSON_PATH,
) -> dict:
    conn = sqlite3.connect(db_path)
    try:
        edges = fetch_relationship_edges(conn)
    finally:
        conn.close()

    payload = {
        "medallion_layer": "gold",
        "mart": "relationship_edges",
        "exported_at_utc": datetime.now(timezone.utc).isoformat(),
        "edge_count": len(edges),
        "edges": edges,
    }
    atomic_write_json(out_path, payload)
    return {"edge_count": len(edges), "out_path": str(out_path)}


def main() -> None:
    parser = argparse.ArgumentParser(description="Export relationship_edges Gold mart JSON.")
    parser.add_argument("--db-path", type=Path, default=DB_PATH)
    parser.add_argument("--out-path", type=Path, default=OUT_JSON_PATH)
    args = parser.parse_args()

    result = export_relationship_edges(db_path=args.db_path, out_path=args.out_path)
    print(f"[GOLD] Exported {result['edge_count']} relationship edges -> {result['out_path']}")


if __name__ == "__main__":
    main()