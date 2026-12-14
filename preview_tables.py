import json
from pathlib import Path

IN_PATH = Path("data/love_island/us_s8_wiki_tables.json")
OUT_MD = Path("data/love_island/us_s8_tables_preview.md")


def esc(val: str) -> str:
    return val.replace("|", "\\|").replace("\n", " ").strip()


def main() -> None:
    tables = json.loads(IN_PATH.read_text(encoding="utf-8"))
    lines = ["# Season 8 Flattened Wiki Tables Preview\n"]

    for t in tables:
        idx = t["table_index"]
        rows = t["rows"]
        if not rows:
            continue

        lines.append(f"## Table {idx} ({len(rows)} rows x {len(rows[0])} cols)\n")
        # Show first 25 rows so huge grids don't freeze the preview
        preview_rows = rows[:25]
        header = preview_rows[0]
        lines.append("| " + " | ".join(esc(c) for c in header) + " |")
        lines.append("| " + " | ".join("---" for _ in header) + " |")

        for r in preview_rows[1:]:
            lines.append("| " + " | ".join(esc(c) for c in r) + " |")

        if len(rows) > 25:
            lines.append(f"\n*... {len(rows) - 25} more rows truncated in preview ...*\n")
        lines.append("\n---\n")

    OUT_MD.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote preview -> {OUT_MD}")


if __name__ == "__main__":
    main()