import argparse
import csv
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import xlrd

try:
    from openpyxl import load_workbook
except ImportError:
    load_workbook = None


SUPPORTED_EXTENSIONS = {".xls", ".xlsx", ".xlsm"}


@dataclass
class SheetInspection:
    category: str
    source_file: str
    sheet_name: str
    header_row_index: int | None
    columns: list[str]
    sample_rows: list[dict[str, str]]
    row_count: int
    column_count: int
    note: str = ""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Diagnostic scan of Excel files and their column structure."
    )
    parser.add_argument(
        "--source-root",
        default=r"c:\Фріланс завдання НОМЕНКЛАТУРА",
        help="Root folder with category subfolders and Excel files.",
    )
    parser.add_argument(
        "--output-dir",
        default=str(Path(__file__).resolve().parent / "diagnostics_output"),
        help="Directory for generated CSV and JSON reports.",
    )
    parser.add_argument(
        "--sample-rows",
        type=int,
        default=3,
        help="How many sample data rows to capture from each sheet.",
    )
    return parser.parse_args()


def normalize_cell(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    return " ".join(text.split())


def iter_excel_files(source_root: Path) -> list[Path]:
    return sorted(
        path
        for path in source_root.rglob("*")
        if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS
    )


def load_sheet_rows(workbook_path: Path) -> list[tuple[str, list[list[Any]]]]:
    suffix = workbook_path.suffix.lower()
    if suffix == ".xls":
        workbook = xlrd.open_workbook(workbook_path)
        return [
            (sheet.name, [sheet.row_values(row_idx) for row_idx in range(sheet.nrows)])
            for sheet in workbook.sheets()
        ]

    if suffix in {".xlsx", ".xlsm"}:
        if load_workbook is None:
            raise RuntimeError(
                "Для читання .xlsx/.xlsm потрібен пакет openpyxl: python -m pip install openpyxl"
            )

        workbook = load_workbook(filename=workbook_path, read_only=True, data_only=True)
        sheet_rows: list[tuple[str, list[list[Any]]]] = []
        for sheet in workbook.worksheets:
            rows = [list(row) for row in sheet.iter_rows(values_only=True)]
            sheet_rows.append((sheet.title, rows))
        workbook.close()
        return sheet_rows

    raise RuntimeError(f"Unsupported Excel extension: {suffix}")


def detect_header_row(rows: list[list[Any]], max_scan_rows: int = 15) -> int | None:
    preferred_keywords = {"номенклатура", "штрихкод", "артикул", "код", "бренд", "назва"}
    best_index = None
    best_score = -1
    scan_limit = min(len(rows), max_scan_rows)

    for idx in range(scan_limit):
        normalized = [normalize_cell(cell) for cell in rows[idx]]
        non_empty = [cell for cell in normalized if cell]
        if not non_empty:
            continue

        lowered = [cell.lower() for cell in non_empty]
        keyword_hits = sum(
            any(keyword in cell for keyword in preferred_keywords) for cell in lowered
        )
        unique_count = len(set(non_empty))
        alpha_count = sum(any(ch.isalpha() for ch in cell) for cell in non_empty)
        score = len(non_empty) * 10 + unique_count * 2 + alpha_count + keyword_hits * 50

        if score > best_score:
            best_score = score
            best_index = idx

    return best_index


def make_columns(header_row: list[Any]) -> list[str]:
    columns: list[str] = []
    for idx, cell in enumerate(header_row, start=1):
        value = normalize_cell(cell)
        columns.append(value or f"unnamed_{idx}")
    return columns


def build_sample_rows(
    rows: list[list[Any]], header_row_index: int | None, columns: list[str], limit: int
) -> list[dict[str, str]]:
    if header_row_index is None:
        return []

    sample_rows: list[dict[str, str]] = []
    barcode_index = next(
        (idx for idx, column in enumerate(columns) if "штрихкод" in column.lower()), None
    )

    for row in rows[header_row_index + 1 :]:
        normalized = [normalize_cell(cell) for cell in row]
        if not any(normalized):
            continue

        non_empty_count = sum(bool(value) for value in normalized)
        barcode_value = (
            normalized[barcode_index] if barcode_index is not None and barcode_index < len(normalized) else ""
        )
        if non_empty_count < 2 and not barcode_value:
            continue

        row_dict: dict[str, str] = {}
        for idx, column in enumerate(columns):
            row_dict[column] = normalized[idx] if idx < len(normalized) else ""

        sample_rows.append(row_dict)
        if len(sample_rows) >= limit:
            break

    return sample_rows


def inspect_sheet_rows(
    workbook_path: Path,
    sheet_name: str,
    rows: list[list[Any]],
    source_root: Path,
    sample_rows_limit: int,
) -> SheetInspection:
    row_count = len(rows)
    column_count = max((len(row) for row in rows), default=0)
    header_row_index = detect_header_row(rows)

    columns: list[str] = []
    sample_rows: list[dict[str, str]] = []
    note = ""

    if header_row_index is None:
        note = "Не знайдено рядок заголовків"
    else:
        columns = make_columns(rows[header_row_index])
        sample_rows = build_sample_rows(rows, header_row_index, columns, sample_rows_limit)

    try:
        relative_path = workbook_path.relative_to(source_root)
    except ValueError:
        relative_path = workbook_path

    category = relative_path.parts[0] if len(relative_path.parts) > 1 else ""

    return SheetInspection(
        category=category,
        source_file=str(workbook_path),
        sheet_name=sheet_name,
        header_row_index=(header_row_index + 1) if header_row_index is not None else None,
        columns=columns,
        sample_rows=sample_rows,
        row_count=row_count,
        column_count=column_count,
        note=note,
    )


def inspect_workbooks(
    excel_files: list[Path], source_root: Path, sample_rows_limit: int
) -> list[SheetInspection]:
    inspections: list[SheetInspection] = []

    for workbook_path in excel_files:
        print(f"\n=== FILE: {workbook_path} ===")
        try:
            for sheet_name, rows in load_sheet_rows(workbook_path):
                inspection = inspect_sheet_rows(
                    workbook_path, sheet_name, rows, source_root, sample_rows_limit
                )
                inspections.append(inspection)
                print_sheet_summary(inspection)
        except Exception as exc:
            inspections.append(
                SheetInspection(
                    category=workbook_path.parent.name,
                    source_file=str(workbook_path),
                    sheet_name="",
                    header_row_index=None,
                    columns=[],
                    sample_rows=[],
                    row_count=0,
                    column_count=0,
                    note=f"Помилка читання: {exc}",
                )
            )
            print(f"ERROR: {exc}")

    return inspections


def print_sheet_summary(inspection: SheetInspection) -> None:
    print(f"Sheet: {inspection.sheet_name}")
    print(f"Rows x Cols: {inspection.row_count} x {inspection.column_count}")
    print(f"Header row: {inspection.header_row_index}")
    if inspection.columns:
        print("Columns:")
        for column in inspection.columns:
            print(f"  - {column}")
    else:
        print("Columns: not detected")

    if inspection.sample_rows:
        print("Sample rows:")
        for row in inspection.sample_rows:
            compact = ", ".join(f"{key}={value}" for key, value in row.items() if value)
            print(f"  * {compact}")

    if inspection.note:
        print(f"Note: {inspection.note}")


def write_csv_report(inspections: list[SheetInspection], csv_path: Path) -> None:
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", newline="", encoding="utf-8-sig") as csv_file:
        writer = csv.DictWriter(
            csv_file,
            fieldnames=[
                "category",
                "source_file",
                "sheet_name",
                "header_row_index",
                "row_count",
                "column_count",
                "columns",
                "sample_rows",
                "note",
            ],
        )
        writer.writeheader()
        for item in inspections:
            writer.writerow(
                {
                    "category": item.category,
                    "source_file": item.source_file,
                    "sheet_name": item.sheet_name,
                    "header_row_index": item.header_row_index or "",
                    "row_count": item.row_count,
                    "column_count": item.column_count,
                    "columns": " | ".join(item.columns),
                    "sample_rows": json.dumps(item.sample_rows, ensure_ascii=False),
                    "note": item.note,
                }
            )


def write_json_report(inspections: list[SheetInspection], json_path: Path) -> None:
    json_path.parent.mkdir(parents=True, exist_ok=True)
    data = [
        {
            "category": item.category,
            "source_file": item.source_file,
            "sheet_name": item.sheet_name,
            "header_row_index": item.header_row_index,
            "row_count": item.row_count,
            "column_count": item.column_count,
            "columns": item.columns,
            "sample_rows": item.sample_rows,
            "note": item.note,
        }
        for item in inspections
    ]
    json_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> None:
    args = parse_args()
    source_root = Path(args.source_root)
    output_dir = Path(args.output_dir)

    if not source_root.exists():
        raise SystemExit(f"Source folder not found: {source_root}")

    excel_files = iter_excel_files(source_root)
    if not excel_files:
        raise SystemExit(f"No Excel files found under: {source_root}")

    print(f"Source root: {source_root}")
    print(f"Excel files found: {len(excel_files)}")

    inspections = inspect_workbooks(excel_files, source_root, args.sample_rows)

    csv_path = output_dir / "excel_structure_report.csv"
    json_path = output_dir / "excel_structure_report.json"
    write_csv_report(inspections, csv_path)
    write_json_report(inspections, json_path)

    print("\n=== DONE ===")
    print(f"CSV report:  {csv_path}")
    print(f"JSON report: {json_path}")


if __name__ == "__main__":
    main()
