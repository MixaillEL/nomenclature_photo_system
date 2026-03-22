import argparse
import csv
from pathlib import Path

from config import get_config


def parse_args() -> argparse.Namespace:
    config = get_config()
    parser = argparse.ArgumentParser(
        description="Build a merchant catalog template for exact product-page photo sources."
    )
    parser.add_argument(
        "--input-csv",
        default=str(config.search_ready_dir / "products_search_ready.csv"),
        help="Search-ready CSV used as the source of product rows.",
    )
    parser.add_argument(
        "--output-csv",
        default=str(config.merchant_catalog_path),
        help="CSV template to fill with exact merchant product/image URLs.",
    )
    parser.add_argument(
        "--max-items",
        type=int,
        default=200,
        help="Maximum number of rows to include in the template.",
    )
    parser.add_argument(
        "--start-index",
        type=int,
        default=0,
        help="Zero-based start offset in the search-ready CSV.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    input_csv = Path(args.input_csv)
    output_csv = Path(args.output_csv)

    if not input_csv.exists():
        raise SystemExit(f"Input CSV not found: {input_csv}")

    with input_csv.open(encoding="utf-8-sig", newline="") as csv_file:
        rows = list(csv.DictReader(csv_file))

    selected = rows[args.start_index : args.start_index + args.max_items]
    output_csv.parent.mkdir(parents=True, exist_ok=True)

    fieldnames = [
        "source_name",
        "barcode",
        "volume_ml",
        "brand",
        "product_name",
        "product_page_url",
        "image_url",
        "note",
    ]
    with output_csv.open("w", encoding="utf-8-sig", newline="") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=fieldnames)
        writer.writeheader()
        for row in selected:
            writer.writerow(
                {
                    "source_name": "",
                    "barcode": row.get("barcode", ""),
                    "volume_ml": row.get("volume_ml", ""),
                    "brand": row.get("brand_guess", "") or row.get("brand", ""),
                    "product_name": row.get("product_name", ""),
                    "product_page_url": "",
                    "image_url": "",
                    "note": "",
                }
            )

    print(f"Merchant catalog template rows: {len(selected)}")
    print(f"Template written to: {output_csv}")


if __name__ == "__main__":
    main()
