import argparse
import csv
import json
from pathlib import Path


DEFAULT_WAVE_ORDER = [
    "Алкоголь",
    "Вода",
    "Пиво",
    "Енергетичні напої",
    "Соки",
    "Бакалія",
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build a production scope file for the first-wave categories."
    )
    parser.add_argument(
        "--audit-csv",
        default=str(
            Path(__file__).resolve().parent
            / "diagnostics_output"
            / "category_feasibility_audit.csv"
        ),
        help="Category feasibility audit CSV.",
    )
    parser.add_argument(
        "--output-dir",
        default=str(Path(__file__).resolve().parent / "diagnostics_output"),
        help="Directory for production scope files.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    audit_csv = Path(args.audit_csv)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    if not audit_csv.exists():
        raise SystemExit(f"Audit CSV not found: {audit_csv}")

    with audit_csv.open(encoding="utf-8-sig", newline="") as csv_file:
        rows = list(csv.DictReader(csv_file))

    by_category = {row["category"]: row for row in rows}

    scope_rows: list[dict[str, str]] = []
    running_total = 0
    for priority_order, category in enumerate(DEFAULT_WAVE_ORDER, start=1):
        row = by_category.get(category)
        if not row:
            continue

        sku_count = int(row["sku_count"])
        running_total += sku_count

        scope_rows.append(
            {
                "wave": "1",
                "launch_order": str(priority_order),
                "category": category,
                "priority": row["priority"],
                "readiness_score": row["readiness_score"],
                "sku_count": row["sku_count"],
                "running_total_sku": str(running_total),
                "barcode_fill_rate": row["barcode_fill_rate"],
                "brand_fill_rate": row["brand_fill_rate"],
                "volume_fill_rate": row["volume_fill_rate"],
                "exact_key_rate": row["exact_key_rate"],
                "top_brands": row["top_brands"],
                "launch_note": "First-wave production category for scaling toward 1000 photos",
            }
        )

    scope_csv = output_dir / "production_scope_wave1.csv"
    scope_json = output_dir / "production_scope_wave1.json"

    with scope_csv.open("w", encoding="utf-8-sig", newline="") as csv_file:
        writer = csv.DictWriter(
            csv_file,
            fieldnames=[
                "wave",
                "launch_order",
                "category",
                "priority",
                "readiness_score",
                "sku_count",
                "running_total_sku",
                "barcode_fill_rate",
                "brand_fill_rate",
                "volume_fill_rate",
                "exact_key_rate",
                "top_brands",
                "launch_note",
            ],
        )
        writer.writeheader()
        writer.writerows(scope_rows)

    scope_json.write_text(
        json.dumps(scope_rows, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print(f"Wave-1 categories:         {len(scope_rows)}")
    print(f"Wave-1 total SKU:          {running_total}")
    print(f"Production scope CSV:      {scope_csv}")
    print(f"Production scope JSON:     {scope_json}")


if __name__ == "__main__":
    main()
