import argparse
import csv
import json
from collections import Counter
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build a merchant-source backlog for Wave-1 categories."
    )
    root = Path(__file__).resolve().parent
    parser.add_argument(
        "--wave1-csv",
        default=str(root / "search_ready_output" / "products_search_ready_wave1.csv"),
        help="Wave-1 search-ready CSV.",
    )
    parser.add_argument(
        "--merchant-csv",
        default=str(root / "merchant_catalog.csv"),
        help="Current merchant catalog CSV.",
    )
    parser.add_argument(
        "--output-dir",
        default=str(root / "diagnostics_output"),
        help="Directory for backlog reports.",
    )
    parser.add_argument(
        "--sample-size",
        type=int,
        default=10,
        help="How many uncovered rows to sample per category.",
    )
    return parser.parse_args()


def load_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as csv_file:
        return list(csv.DictReader(csv_file))


def make_key(row: dict[str, str]) -> tuple[str, str]:
    return (
        str(row.get("barcode", "")).strip(),
        str(row.get("volume_ml", "")).strip(),
    )


def main() -> None:
    args = parse_args()
    wave1_csv = Path(args.wave1_csv)
    merchant_csv = Path(args.merchant_csv)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    if not wave1_csv.exists():
        raise SystemExit(f"Wave-1 CSV not found: {wave1_csv}")
    if not merchant_csv.exists():
        raise SystemExit(f"Merchant CSV not found: {merchant_csv}")

    wave1_rows = load_csv(wave1_csv)
    merchant_rows = load_csv(merchant_csv)

    covered_keys = {
        make_key(row)
        for row in merchant_rows
        if str(row.get("image_url", "")).strip()
    }

    uncovered_rows = [row for row in wave1_rows if make_key(row) not in covered_keys]

    backlog_csv = output_dir / "wave1_merchant_backlog.csv"
    backlog_json = output_dir / "wave1_merchant_backlog.json"
    backlog_summary_csv = output_dir / "wave1_merchant_backlog_summary.csv"

    with backlog_csv.open("w", encoding="utf-8-sig", newline="") as csv_file:
        writer = csv.DictWriter(
            csv_file,
            fieldnames=list(wave1_rows[0].keys()),
        )
        writer.writeheader()
        writer.writerows(uncovered_rows)

    backlog_json.write_text(
        json.dumps(uncovered_rows, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    by_category = Counter(row.get("category", "").strip() for row in uncovered_rows)
    summary_rows: list[dict[str, str]] = []
    for category, count in by_category.most_common():
        sample_names = [
            row.get("product_name", "")
            for row in uncovered_rows
            if row.get("category", "").strip() == category
        ][: args.sample_size]
        summary_rows.append(
            {
                "category": category,
                "uncovered_sku_count": str(count),
                "sample_products": " | ".join(sample_names),
            }
        )

    with backlog_summary_csv.open("w", encoding="utf-8-sig", newline="") as csv_file:
        writer = csv.DictWriter(
            csv_file,
            fieldnames=["category", "uncovered_sku_count", "sample_products"],
        )
        writer.writeheader()
        writer.writerows(summary_rows)

    print(f"Wave-1 rows total:           {len(wave1_rows)}")
    print(f"Wave-1 covered by merchant:  {len(wave1_rows) - len(uncovered_rows)}")
    print(f"Wave-1 uncovered backlog:    {len(uncovered_rows)}")
    print(f"Backlog CSV:                 {backlog_csv}")
    print(f"Backlog JSON:                {backlog_json}")
    print(f"Backlog summary CSV:         {backlog_summary_csv}")


if __name__ == "__main__":
    main()
