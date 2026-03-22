import argparse
import subprocess
import sys
from pathlib import Path

from config import get_config


PROJECT_ROOT = Path(__file__).resolve().parent


def parse_args() -> argparse.Namespace:
    config = get_config()
    fetcher = config.fetcher

    parser = argparse.ArgumentParser(
        description="Run the full product-photo pipeline from category folders to saved photos."
    )
    parser.add_argument(
        "--source-root",
        default=str(config.source_root),
        help="Root folder with category folders and Excel files.",
    )
    parser.add_argument(
        "--inspect-first",
        action="store_true",
        help="Run the diagnostic Excel structure scan before exporting the catalog.",
    )
    parser.add_argument(
        "--clean-output",
        action="store_true",
        help="Clean photo output artifacts before starting a fresh fetch run.",
    )
    parser.add_argument(
        "--inspect-sample-rows",
        type=int,
        default=2,
        help="How many sample rows to include in the optional diagnostics run.",
    )
    parser.add_argument(
        "--success-limit",
        type=int,
        default=fetcher.success_limit,
        help="Stop the photo stage after this many successful images.",
    )
    parser.add_argument(
        "--max-items",
        type=int,
        default=fetcher.max_items,
        help="Maximum number of catalog rows to inspect during the photo stage.",
    )
    parser.add_argument(
        "--start-index",
        type=int,
        default=fetcher.start_index,
        help="Zero-based row offset for the photo stage.",
    )
    parser.add_argument(
        "--sleep-seconds",
        type=float,
        default=fetcher.sleep_seconds,
        help="Delay between external requests in the photo stage.",
    )
    parser.add_argument(
        "--skip-existing",
        action="store_true",
        default=fetcher.skip_existing,
        help="Skip already saved JPG files during the photo stage.",
    )
    parser.add_argument(
        "--recheck-existing",
        action="store_true",
        default=fetcher.recheck_existing,
        help="Recheck and replace existing JPG files during the photo stage.",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Resume the photo stage from the saved checkpoint.",
    )
    parser.add_argument(
        "--reset-checkpoint",
        action="store_true",
        help="Reset the photo checkpoint before the fetch stage.",
    )
    parser.add_argument(
        "--wave1-only",
        action="store_true",
        help="Restrict the fetch stage to the Wave-1 production categories.",
    )
    return parser.parse_args()


def run_stage(stage_name: str, script_name: str, stage_args: list[str]) -> None:
    script_path = PROJECT_ROOT / script_name
    if not script_path.exists():
        raise SystemExit(f"Stage script not found: {script_path}")

    print(f"\n=== {stage_name} ===")
    subprocess.run(
        [sys.executable, str(script_path), *stage_args],
        check=True,
        cwd=PROJECT_ROOT,
    )


def main() -> None:
    args = parse_args()
    config = get_config()

    if args.clean_output:
        run_stage(
            "Clean Photo Output",
            "clean_photo_output.py",
            [
                "--output-dir",
                str(config.photo_output_dir),
            ],
        )

    if args.inspect_first:
        run_stage(
            "Inspect Excel Structure",
            "inspect_excel_structure.py",
            [
                "--source-root",
                args.source_root,
                "--output-dir",
                str(config.diagnostics_dir),
                "--sample-rows",
                str(args.inspect_sample_rows),
            ],
        )

    run_stage(
        "Export Product Catalog",
        "export_products_catalog.py",
        [
            "--source-root",
            args.source_root,
            "--output-dir",
            str(config.normalized_dir),
        ],
    )

    run_stage(
        "Prepare Search Queries",
        "prepare_search_queries.py",
        [
            "--input-csv",
            str(config.normalized_dir / "products_catalog.csv"),
            "--output-dir",
            str(config.search_ready_dir),
        ],
    )

    fetch_input_csv = config.search_ready_dir / "products_search_ready.csv"
    if args.wave1_only:
        run_stage(
            "Build Wave-1 Search Subset",
            "build_wave1_search_ready.py",
            [
                "--input-csv",
                str(config.search_ready_dir / "products_search_ready.csv"),
                "--scope-csv",
                str(config.diagnostics_dir / "production_scope_wave1.csv"),
                "--output-dir",
                str(config.search_ready_dir),
            ],
        )
        fetch_input_csv = config.search_ready_dir / "products_search_ready_wave1.csv"

    fetch_stage_args = [
        "--input-csv",
        str(fetch_input_csv),
        "--output-dir",
        str(config.photo_output_dir),
        "--checkpoint-path",
        str(config.fetcher.checkpoint_path),
        "--final-state-path",
        str(config.fetcher.final_state_path),
        "--success-limit",
        str(args.success_limit),
        "--max-items",
        str(args.max_items),
        "--start-index",
        str(args.start_index),
        "--sleep-seconds",
        str(args.sleep_seconds),
    ]
    if args.skip_existing:
        fetch_stage_args.append("--skip-existing")
    if args.recheck_existing:
        fetch_stage_args.append("--recheck-existing")
    if args.resume:
        fetch_stage_args.append("--resume")
    if args.reset_checkpoint:
        fetch_stage_args.append("--reset-checkpoint")

    run_stage(
        "Fetch Product Photos",
        "fetch_product_photos_mvp.py",
        fetch_stage_args,
    )


if __name__ == "__main__":
    main()
