import argparse
import csv
import json
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build a category-only subset from a search-ready CSV."
    )
    parser.add_argument(
        "--input-csv",
        default=str(
            Path(__file__).resolve().parent / "search_ready_output" / "products_search_ready_wave1.csv"
        ),
        help="Input search-ready CSV.",
    )
    parser.add_argument(
        "--category",
        required=True,
        help="Category name to keep, for example: Вода",
    )
    parser.add_argument(
        "--output-dir",
        default=str(Path(__file__).resolve().parent / "search_ready_output"),
        help="Directory for filtered subset files.",
    )
    parser.add_argument(
        "--slug",
        default="",
        help="Optional ASCII slug for output filename. Defaults to a sanitized category token.",
    )
    return parser.parse_args()


def sanitize_slug(value: str) -> str:
    slug = "".join(ch.lower() if ch.isalnum() else "_" for ch in value.strip())
    while "__" in slug:
        slug = slug.replace("__", "_")
    return slug.strip("_") or "category"


def main() -> None:
    args = parse_args()
    input_csv = Path(args.input_csv)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    if not input_csv.exists():
        raise SystemExit(f"Input CSV not found: {input_csv}")

    with input_csv.open(encoding="utf-8-sig", newline="") as csv_file:
        rows = list(csv.DictReader(csv_file))

    filtered_rows = [row for row in rows if row.get("category", "").strip() == args.category.strip()]
    if not filtered_rows:
        raise SystemExit(f"No rows found for category: {args.category}")

    slug = args.slug.strip() or sanitize_slug(args.category)
    output_csv = output_dir / f"products_search_ready_{slug}.csv"
    output_json = output_dir / f"products_search_ready_{slug}.json"

    with output_csv.open("w", encoding="utf-8-sig", newline="") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=list(filtered_rows[0].keys()))
        writer.writeheader()
        writer.writerows(filtered_rows)

    output_json.write_text(
        json.dumps(filtered_rows, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print(f"Category:                {args.category}")
    print(f"Rows exported:           {len(filtered_rows)}")
    print(f"Subset CSV:              {output_csv}")
    print(f"Subset JSON:             {output_json}")


if __name__ == "__main__":
    main()
