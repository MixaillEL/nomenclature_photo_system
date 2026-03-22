import argparse
import subprocess
import sys
from pathlib import Path

from config import get_config


PROJECT_ROOT = Path(__file__).resolve().parent

COMMAND_TO_SCRIPT = {
    "audit-categories": "build_category_feasibility_audit.py",
    "build-merchant-template": "build_merchant_catalog_template.py",
    "build-production-scope": "build_production_scope.py",
    "build-category-search": "build_category_search_subset.py",
    "build-wave1-backlog": "build_wave1_merchant_backlog.py",
    "build-wave1-search": "build_wave1_search_ready.py",
    "clean-output": "clean_photo_output.py",
    "inspect": "inspect_excel_structure.py",
    "export-catalog": "export_products_catalog.py",
    "prepare-search": "prepare_search_queries.py",
    "fetch-photos": "fetch_product_photos_mvp.py",
    "review-queue": "review_queue_processor.py",
    "run-pipeline": "pipeline_runner.py",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Unified entrypoint for the nomenclature photo pipeline."
    )
    parser.add_argument(
        "command",
        choices=list(COMMAND_TO_SCRIPT.keys()),
        help="Pipeline stage to run.",
    )
    parser.add_argument(
        "args",
        nargs=argparse.REMAINDER,
        help="Additional arguments passed through to the selected stage.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    config = get_config()
    script_name = COMMAND_TO_SCRIPT[args.command]
    script_path = PROJECT_ROOT / script_name

    if not script_path.exists():
        raise SystemExit(f"Script not found: {script_path}")

    print("Pipeline root:", PROJECT_ROOT)
    print("Source root:", config.source_root)
    print("Stage:", args.command)

    subprocess.run(
        [sys.executable, str(script_path), *args.args],
        check=True,
        cwd=PROJECT_ROOT,
    )


if __name__ == "__main__":
    main()
