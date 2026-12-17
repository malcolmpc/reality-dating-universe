from __future__ import annotations

import ast
import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_PATH = ROOT / "tools" / "pipeline_lineage.json"

IGNORE_DIRS = {
    ".venv",
    "venv",
    ".git",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    "node_modules",
    ".cache",
    "site/assets",
    "data/universe/.cache",
}

PATH_PATTERNS = [
    re.compile(r"""["']((?:data|site|tools|scripts|src|etl|pipeline|jobs)/[^"' \n\r\t]+)["']"""),
]

SQL_TABLES = ["people", "appearances", "crossover_links", "relationship_edges", "islanders", "couples"]


def is_ignored(path: Path) -> bool:
    rel = path.relative_to(ROOT).as_posix()
    for part in path.parts:
        if part in IGNORE_DIRS:
            return True
    return any(rel == ig or rel.startswith(ig + "/") for ig in IGNORE_DIRS)


def classify_stage(rel_path: str, text: str) -> str:
    low = rel_path.lower()
    if low.startswith(".github/workflows/"):
        return "CI/CD Workflow"
    if "scrape" in low or "bronze" in low or "ingest" in low:
        return "Bronze Ingestion"
    if "silver" in low or "build_" in low:
        return "Silver Transform"
    if "photo" in low or "r2" in low or "enrich" in low or "fetch_" in low:
        return "Media & Enrichment"
    if "export" in low or "gold" in low:
        return "Gold Export"
    if "taxonomy" in low or "normalize" in low or "lineage" in low or "audit" in low or "qa" in low or low.startswith("tools/"):
        return "Taxonomy, Audit & QA"
    if "site/data/" in text:
        return "Gold Export"
    if "sqlite" in text.lower():
        return "Silver Transform"
    return "Utility / Helper"


def analyze_python(path: Path, rel_path: str) -> dict:
    text = path.read_text(encoding="utf-8", errors="replace")
    docstring = ""
    imports: list[str] = []
    local_imports: list[str] = []
    functions: list[str] = []
    cli_flags: list[str] = []
    reads: set[str] = set()
    writes: set[str] = set()
    other_paths: set[str] = set()

    try:
        tree = ast.parse(text, filename=rel_path)
        docstring = (ast.get_docstring(tree) or "").strip()

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.append(alias.name)
                    top = alias.name.split(".")[0]
                    if (ROOT / top).exists() or (ROOT / f"{top}.py").exists():
                        local_imports.append(alias.name)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.append(node.module)
                top = node.module.split(".")[0]
                if (ROOT / top).exists() or (ROOT / f"{top}.py").exists() or (ROOT / "scripts" / f"{top}.py").exists():
                    local_imports.append(node.module)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if not node.name.startswith("_"):
                    functions.append(node.name)
            elif isinstance(node, ast.Call):
                func_name = ""
                if isinstance(node.func, ast.Attribute):
                    func_name = node.func.attr
                elif isinstance(node.func, ast.Name):
                    func_name = node.func.id

                if func_name == "add_argument":
                    for arg in node.args:
                        if isinstance(arg, ast.Constant) and isinstance(arg.value, str) and arg.value.startswith("-"):
                            cli_flags.append(arg.value)
    except SyntaxError:
        pass

    for line in text.splitlines():
        line_paths: list[str] = []
        for pat in PATH_PATTERNS:
            line_paths.extend(pat.findall(line))
        if not line_paths:
            continue
        low_line = line.lower()
        is_write = any(
            tok in low_line
            for tok in ("write_text", "write_bytes", "to_csv", "to_json", "json.dump", '"w"', "'w'", "out_path", "_path =", "output", "save", "upload")
        )
        is_read = any(
            tok in low_line
            for tok in ("read_text", "read_bytes", "read_csv", "read_json", "json.load", '"r"', "'r'", "glob(", "rglob(", "exists()", "open(")
        )
        for p_str in line_paths:
            if p_str == rel_path:
                continue
            if is_write and not is_read:
                writes.add(p_str)
            elif is_read and not is_write:
                reads.add(p_str)
            elif is_write and is_read:
                writes.add(p_str)
            else:
                other_paths.add(p_str)

    for p_str in sorted(other_paths):
        if p_str.startswith("site/data/") and ("export" in rel_path or "gold" in rel_path or "normalize" in rel_path):
            writes.add(p_str)
        else:
            reads.add(p_str)

    if "sqlite3" in text or ".sqlite" in text:
        if any(tok in text.upper() for tok in ("INSERT ", "UPDATE ", "CREATE TABLE", "ALTER TABLE", "DELETE FROM")):
            writes.add("data/love_island/love_island.sqlite")
        else:
            reads.add("data/love_island/love_island.sqlite")

    if "boto3" in text or "R2_BUCKET" in text:
        writes.add("Cloudflare R2 (universe/*)")

    tables_touched = [t for t in SQL_TABLES if re.search(rf"\b{re.escape(t)}\b", text)]
    stage = classify_stage(rel_path, text)

    return {
        "id": rel_path,
        "name": path.name,
        "path": rel_path,
        "kind": "python",
        "stage": stage,
        "line_count": len(text.splitlines()),
        "summary": docstring.splitlines()[0] if docstring else f"{stage} script ({path.name})",
        "docstring": docstring,
        "functions": sorted(set(functions))[:20],
        "local_imports": sorted(set(local_imports)),
        "external_imports": sorted(
            {
                i.split(".")[0]
                for i in imports
                if i.split(".")[0]
                not in {
                    "__future__",
                    "os",
                    "sys",
                    "re",
                    "json",
                    "pathlib",
                    "typing",
                    "datetime",
                    "collections",
                    "argparse",
                    "math",
                    "time",
                }
            }
        ),
        "cli_flags": sorted(set(cli_flags)),
        "tables_touched": tables_touched,
        "reads": sorted(reads),
        "writes": sorted(writes),
    }


def analyze_workflow(path: Path, rel_path: str) -> dict:
    text = path.read_text(encoding="utf-8", errors="replace")
    scripts_called = sorted(set(re.findall(r"(?:python3?|py)\s+([^\s\"']+\.py)", text)))
    data_touched: set[str] = set()
    for pat in PATH_PATTERNS:
        data_touched.update(pat.findall(text))
    if "R2_BUCKET" in text:
        data_touched.add("Cloudflare R2 (universe/*)")

    return {
        "id": rel_path,
        "name": path.name,
        "path": rel_path,
        "kind": "workflow",
        "stage": "CI/CD Workflow",
        "line_count": len(text.splitlines()),
        "summary": f"GitHub Actions workflow executing {', '.join(scripts_called) or 'automation steps'}",
        "docstring": "",
        "functions": [],
        "local_imports": scripts_called,
        "external_imports": ["GitHub Actions"],
        "cli_flags": [],
        "tables_touched": [],
        "reads": sorted(scripts_called),
        "writes": sorted(data_touched),
    }


def build_lineage() -> dict:
    nodes: list[dict] = []
    folder_counts: Counter[str] = Counter()

    for f in sorted(ROOT.rglob("*")):
        if not f.is_file() or is_ignored(f):
            continue
        rel_path = f.relative_to(ROOT).as_posix()
        top_folder = rel_path.split("/")[0] if "/" in rel_path else "(root)"
        if f.suffix == ".py":
            nodes.append(analyze_python(f, rel_path))
            folder_counts[top_folder] += 1
        elif f.suffix in {".yml", ".yaml"} and rel_path.startswith(".github/workflows/"):
            nodes.append(analyze_workflow(f, rel_path))
            folder_counts[".github/workflows"] += 1

    edges: list[dict] = []
    for src_node in nodes:
        src_writes = set(src_node["writes"])
        for dst_node in nodes:
            if src_node["id"] == dst_node["id"]:
                continue
            for art in sorted(src_writes & set(dst_node["reads"])):
                edges.append({
                    "from": src_node["id"],
                    "to": dst_node["id"],
                    "via": art,
                    "type": "artifact",
                })
            mod_stem = Path(src_node["path"]).stem
            if any(mod_stem in imp for imp in dst_node["local_imports"]):
                edges.append({
                    "from": src_node["id"],
                    "to": dst_node["id"],
                    "via": src_node["path"],
                    "type": "import",
                })

    all_artifacts = sorted({a for n in nodes for a in (n["reads"] + n["writes"])})
    artifacts_meta = []
    for art in all_artifacts:
        p = ROOT / art
        exists = p.exists()
        count_info = None
        if exists and p.is_file() and p.suffix == ".json":
            try:
                payload = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(payload, list):
                    count_info = f"{len(payload)} records"
                elif isinstance(payload, dict):
                    count_info = f"{len(payload)} keys"
            except Exception:
                pass
        artifacts_meta.append({
            "path": art,
            "exists": exists,
            "info": count_info,
            "producers": [n["id"] for n in nodes if art in n["writes"]],
            "consumers": [n["id"] for n in nodes if art in n["reads"]],
        })

    print("Discovered scripts/workflows by location:", dict(folder_counts))

    return {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "repo_root": str(ROOT),
        "scripts": nodes,
        "edges": edges,
        "artifacts": artifacts_meta,
    }


def main() -> None:
    lineage = build_lineage()
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(lineage, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {OUT_PATH} ({len(lineage['scripts'])} scripts/workflows, {len(lineage['artifacts'])} data artifacts, {len(lineage['edges'])} lineage edges)")


if __name__ == "__main__":
    main()
