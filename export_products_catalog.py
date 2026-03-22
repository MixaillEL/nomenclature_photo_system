import argparse
import csv
import json
from dataclasses import asdict, dataclass
from pathlib import Path

from inspect_excel_structure import (
    detect_header_row,
    iter_excel_files,
    load_sheet_rows,
    make_columns,
    normalize_cell,
)


@dataclass
class ProductRow:
    category: str
    source_file: str
    sheet_name: str
    row_number: int
    product_name: str
    barcode: str
    brand: str
    article: str
    code: str


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Export normalized product rows from Excel files into a single catalog."
    )
    parser.add_argument(
        "--source-root",
        default=r"c:\Фріланс завдання НОМЕНКЛАТУРА",
        help="Root folder with category subfolders and Excel files.",
    )
    parser.add_argument(
        "--output-dir",
        default=str(Path(__file__).resolve().parent / "normalized_output"),
        help="Directory for exported product catalog files.",
    )
    return parser.parse_args()


def find_column_index(columns: list[str], keyword: str) -> int | None:
    keyword = keyword.lower()
    for idx, column in enumerate(columns):
        if keyword in column.lower():
            return idx
    return None


def find_code_column_index(columns: list[str]) -> int | None:
    preferred = {"код", "код товару", "внутрішній код", "sku"}
    for idx, column in enumerate(columns):
        normalized = column.lower().strip()
        if normalized in preferred:
            return idx
    return None


def find_first_column_index(columns: list[str], keywords: list[str]) -> int | None:
    for keyword in keywords:
        idx = find_column_index(columns, keyword)
        if idx is not None:
            return idx
    return None


def is_product_row(values: list[str], name_index: int | None, barcode_index: int | None) -> bool:
    if name_index is None or name_index >= len(values):
        return False

    product_name = values[name_index]
    if not product_name:
        return False

    barcode = values[barcode_index] if barcode_index is not None and barcode_index < len(values) else ""
    non_empty_count = sum(bool(value) for value in values)

    # Group rows in these exports usually contain only one text cell and no barcode.
    if barcode:
        return True
    if non_empty_count <= 1:
        return False
    return True


def extract_products_from_sheet(
    workbook_path: Path, sheet_name: str, rows: list[list[str]], source_root: Path
) -> tuple[list[ProductRow], dict[str, int | str]]:
    header_row_index = detect_header_row(rows)

    if header_row_index is None:
        return [], {
            "source_file": str(workbook_path),
            "sheet_name": sheet_name,
            "total_rows": len(rows),
            "exported_rows": 0,
            "skipped_rows": len(rows),
            "note": "Не знайдено рядок заголовків",
        }

    columns = make_columns(rows[header_row_index])
    name_index = find_column_index(columns, "номенклатура")
    barcode_index = find_column_index(columns, "штрихкод")
    brand_index = find_first_column_index(columns, ["бренд", "торгова марка", "tm", "тм"])
    article_index = find_first_column_index(columns, ["артикул", "арт", "vendor code"])
    code_index = find_code_column_index(columns)

    try:
        relative_path = workbook_path.relative_to(source_root)
    except ValueError:
        relative_path = workbook_path
    category = relative_path.parts[0] if len(relative_path.parts) > 1 else workbook_path.parent.name

    products: list[ProductRow] = []
    skipped_rows = 0

    for offset, row in enumerate(rows[header_row_index + 1 :], start=header_row_index + 2):
        values = [normalize_cell(cell) for cell in row]
        if not any(values):
            skipped_rows += 1
            continue

        if not is_product_row(values, name_index, barcode_index):
            skipped_rows += 1
            continue

        product_name = values[name_index] if name_index is not None and name_index < len(values) else ""
        barcode = values[barcode_index] if barcode_index is not None and barcode_index < len(values) else ""

        products.append(
            ProductRow(
                category=category,
                source_file=str(workbook_path),
                sheet_name=sheet_name,
                row_number=offset,
                product_name=product_name,
                barcode=barcode,
                brand=values[brand_index] if brand_index is not None and brand_index < len(values) else "",
                article=values[article_index] if article_index is not None and article_index < len(values) else "",
                code=values[code_index] if code_index is not None and code_index < len(values) else "",
            )
        )

    summary = {
        "source_file": str(workbook_path),
        "sheet_name": sheet_name,
        "total_rows": len(rows),
        "header_row": header_row_index + 1,
        "exported_rows": len(products),
        "skipped_rows": skipped_rows,
        "columns": " | ".join(columns),
        "note": "",
    }
    return products, summary


def export_catalog(source_root: Path) -> tuple[list[ProductRow], list[dict[str, int | str]]]:
    products: list[ProductRow] = []
    summaries: list[dict[str, int | str]] = []

    for workbook_path in iter_excel_files(source_root):
        print(f"Processing: {workbook_path}")
        try:
            for sheet_name, rows in load_sheet_rows(workbook_path):
                sheet_products, summary = extract_products_from_sheet(
                    workbook_path, sheet_name, rows, source_root
                )
                products.extend(sheet_products)
                summaries.append(summary)
                print(
                    f"  exported={summary['exported_rows']} skipped={summary['skipped_rows']} "
                    f"header_row={summary.get('header_row', '')}"
                )
        except Exception as exc:
            summaries.append(
                {
                    "source_file": str(workbook_path),
                    "sheet_name": "",
                    "total_rows": 0,
                    "header_row": "",
                    "exported_rows": 0,
                    "skipped_rows": 0,
                    "columns": "",
                    "note": f"Помилка читання: {exc}",
                }
            )
            print(f"  ERROR: {exc}")

    return products, summaries


def write_products_csv(products: list[ProductRow], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8-sig") as csv_file:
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
        for product in products:
            writer.writerow(asdict(product))


def write_summary_csv(summaries: list[dict[str, int | str]], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8-sig") as csv_file:
        writer = csv.DictWriter(
            csv_file,
            fieldnames=[
                "source_file",
                "sheet_name",
                "total_rows",
                "header_row",
                "exported_rows",
                "skipped_rows",
                "columns",
                "note",
            ],
        )
        writer.writeheader()
        for summary in summaries:
            writer.writerow(summary)


def write_products_json(products: list[ProductRow], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps([asdict(product) for product in products], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def main() -> None:
    args = parse_args()
    source_root = Path(args.source_root)
    output_dir = Path(args.output_dir)

    if not source_root.exists():
        raise SystemExit(f"Source folder not found: {source_root}")

    products, summaries = export_catalog(source_root)

    products_csv = output_dir / "products_catalog.csv"
    products_json = output_dir / "products_catalog.json"
    summary_csv = output_dir / "products_export_summary.csv"

    write_products_csv(products, products_csv)
    write_products_json(products, products_json)
    write_summary_csv(summaries, summary_csv)

    print("\n=== DONE ===")
    print(f"Products exported: {len(products)}")
    print(f"Products CSV:     {products_csv}")
    print(f"Products JSON:    {products_json}")
    print(f"Summary CSV:      {summary_csv}")


if __name__ == "__main__":
    main()
