import argparse
import csv
from collections import defaultdict
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build control reports to verify category and product-name extraction."
    )
    parser.add_argument(
        "--input-csv",
        default=str(Path(__file__).resolve().parent / "normalized_output" / "products_catalog.csv"),
        help="Unified product catalog CSV.",
    )
    parser.add_argument(
        "--output-dir",
        default=str(Path(__file__).resolve().parent / "diagnostics_output"),
        help="Directory for category verification reports.",
    )
    parser.add_argument(
        "--sample-size",
        type=int,
        default=5,
        help="How many sample products to keep per category/file pair.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    input_csv = Path(args.input_csv)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    if not input_csv.exists():
        raise SystemExit(f"Input CSV not found: {input_csv}")

    groups: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    with input_csv.open(encoding="utf-8-sig", newline="") as csv_file:
        for row in csv.DictReader(csv_file):
            key = (row.get("category", ""), row.get("source_file", ""))
            groups[key].append(row)

    summary_path = output_dir / "category_check_report.csv"
    samples_path = output_dir / "category_check_samples.csv"

    with summary_path.open("w", encoding="utf-8-sig", newline="") as csv_file:
        writer = csv.DictWriter(
            csv_file,
            fieldnames=["category", "source_file", "items_count", "first_row_number", "last_row_number"],
        )
        writer.writeheader()
        for (category, source_file), items in sorted(groups.items()):
            writer.writerow(
                {
                    "category": category,
                    "source_file": source_file,
                    "items_count": len(items),
                    "first_row_number": items[0].get("row_number", ""),
                    "last_row_number": items[-1].get("row_number", ""),
                }
            )

    with samples_path.open("w", encoding="utf-8-sig", newline="") as csv_file:
        writer = csv.DictWriter(
            csv_file,
            fieldnames=[
                "category",
                "source_file",
                "sheet_name",
                "row_number",
                "product_name",
                "barcode",
                "brand",
                "article",
                "code",
            ],
        )
        writer.writeheader()
        for (_, _), items in sorted(groups.items()):
            for item in items[: args.sample_size]:
                writer.writerow(item)

    print(f"Category summary: {summary_path}")
    print(f"Category samples: {samples_path}")
    print(f"Groups exported: {len(groups)}")


if __name__ == "__main__":
    main()
