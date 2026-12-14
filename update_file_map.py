import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(".")
STATE_FILE = ROOT / "PROJECT_STATE.md"
MAP_JSON = ROOT / "data" / "love_island" / "file_map.json"

SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", ".pytest_cache", "node_modules"}
SECTION_START = "<!-- FILE_MAP_START -->"
SECTION_END = "<!-- FILE_MAP_END -->"


def classify_path(rel_parts: list[str], is_dir: bool) -> str:
    top = rel_parts[0] if rel_parts else ""
    rel_str = "/".join(rel_parts)
    if is_dir:
        return "Directory"
    if top == "data":
        return "Staging / Raw Data"
    if rel_str.startswith("site/data/"):
        return "Web JSON Export"
    if rel_str.startswith("site/assets/"):
        return "Cached Media Asset"
    if top == "site":
        return "Frontend / Site File"
    if rel_parts[-1].endswith(".py"):
        return "Python Script"
    if rel_parts[-1].endswith(".md"):
        return "Documentation"
    if rel_parts[-1].endswith((".db", ".sqlite", ".sqlite3")):
        return "SQLite Database"
    return "Config / Other"


def scan_repo(root: Path) -> list[dict]:
    entries: list[dict] = []
    for p in sorted(root.rglob("*")):
        rel_parts = p.relative_to(root).parts
        if any(part in SKIP_DIRS or (part.startswith(".") and part != ".") for part in rel_parts):
            continue
        is_dir = p.is_dir()
        size_bytes = None if is_dir else p.stat().st_size
        entries.append({
            "path": "/".join(rel_parts),
            "type": classify_path(list(rel_parts), is_dir),
            "size_bytes": size_bytes,
        })
    return entries


def build_markdown_block(entries: list[dict]) -> str:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    files_only = [e for e in entries if e["type"] != "Directory"]
    dirs_only = [e for e in entries if e["type"] == "Directory"]

    lines = [
        SECTION_START,
        "## 4. Complete Repository File Map",
        "",
        f"* **Scanned:** {now}",
        f"* **Tracked entries:** {len(files_only)} files across {len(dirs_only)} directories (excluding `.venv` and `.git`)",
        "",
        "| Path | Role | Size (bytes) |",
        "| :--- | :--- | ---: |",
    ]
    for e in entries:
        sz = "—" if e["size_bytes"] is None else str(e["size_bytes"])
        lines.append(f"| `{e['path']}` | {e['type']} | {sz} |")
    lines.append(SECTION_END)
    return "\n".join(lines)


def main() -> None:
    entries = scan_repo(ROOT)
    MAP_JSON.parent.mkdir(parents=True, exist_ok=True)
    MAP_JSON.write_text(json.dumps({"scanned_at": datetime.now(timezone.utc).isoformat(), "entries": entries}, indent=2), encoding="utf-8")

    block = build_markdown_block(entries)
    if STATE_FILE.exists():
        content = STATE_FILE.read_text(encoding="utf-8")
        if SECTION_START in content and SECTION_END in content:
            prefix = content.split(SECTION_START)[0]
            suffix = content.split(SECTION_END)[1]
            updated = f"{prefix}{block}{suffix}"
        else:
            updated = content.rstrip() + "\n\n---\n\n" + block + "\n"
    else:
        updated = "# Love Island (US & AU) Tracker — Project State\n\n" + block + "\n"

    STATE_FILE.write_text(updated, encoding="utf-8")
    print(f"Updated {STATE_FILE} with {len(entries)} entries and wrote {MAP_JSON}")


if __name__ == "__main__":
    main()