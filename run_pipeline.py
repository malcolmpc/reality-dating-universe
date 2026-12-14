import argparse
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent


def run_step(label: str, cmd: list[str], required: bool = True) -> None:
    print(f"==> {label}: {' '.join(cmd)}")
    proc = subprocess.run(cmd, cwd=ROOT)
    if proc.returncode != 0:
        if required:
            print(f"[ERROR] Step failed ({label}) with exit code {proc.returncode}", file=sys.stderr)
            sys.exit(proc.returncode)
        print(f"[WARN] Optional step ({label}) exited with {proc.returncode}; continuing.")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Unified CLI orchestrator for Love Island & Reality Universe Gold exports, tests, and repo state."
    )
    parser.add_argument("--franchise", choices=["US", "AU", "ALL"], default="ALL")
    parser.add_argument("--season", type=int, default=8)
    parser.add_argument("--allow-shrink", action="store_true")
    parser.add_argument("--skip-universe", action="store_true")
    parser.add_argument("--skip-tests", action="store_true")
    parser.add_argument("--skip-state-refresh", action="store_true")
    args = parser.parse_args()

    export_cmd = [
        sys.executable,
        "export_web_data.py",
        "--franchise",
        args.franchise,
        "--season",
        str(args.season),
    ]
    if args.allow_shrink:
        export_cmd.append("--allow-shrink")

    run_step("Gold Mart Export & Contract Gate", export_cmd, required=True)

    if not args.skip_universe:
        silver_script = ROOT / "build_universe_silver.py"
        if silver_script.exists():
            run_step(
                "Silver Universe Upsert",
                [sys.executable, "build_universe_silver.py"],
                required=True,
            )

        universe_gold_script = ROOT / "export_universe_data.py"
        if universe_gold_script.exists():
            universe_cmd = [sys.executable, "export_universe_data.py"]
            if args.allow_shrink:
                universe_cmd.append("--allow-shrink")
            run_step("Gold Universe Mart Export", universe_cmd, required=True)

    if not args.skip_tests and (ROOT / "tests").exists():
        run_step("Pytest Data Contract Suite", [sys.executable, "-m", "pytest", "-q"], required=True)

    if not args.skip_state_refresh:
        for helper in ("update_file_map.py", "generate_project_state.py"):
            if (ROOT / helper).exists():
                run_step(f"Refresh {helper}", [sys.executable, helper], required=False)

    print("[DONE] Pipeline completed cleanly.")


if __name__ == "__main__":
    main()