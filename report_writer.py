import csv
import json
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any


def _serialize_result(item: Any) -> dict[str, Any]:
    if is_dataclass(item):
        return asdict(item)
    if isinstance(item, dict):
        return item
    return dict(vars(item))


def write_report_csv(results: list[Any], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    rows = [_serialize_result(item) for item in results]
    if not rows:
        rows = [
            {
                "category": "",
                "source_file": "",
                "row_number": "",
                "product_name": "",
                "barcode": "",
                "normalized_name": "",
                "brand_guess": "",
                "source_name": "",
                "source_url": "",
                "output_file": "",
                "status": "",
                "note": "",
                "attempted_sources": "",
                "review_required": "",
            }
        ]

    with output_path.open("w", encoding="utf-8-sig", newline="") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def write_report_json(results: list[Any], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    payload = [_serialize_result(item) for item in results]
    output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def write_review_queue(results: list[Any], output_path: Path) -> None:
    review_items = [_serialize_result(item) for item in results if getattr(item, "review_required", "") == "yes"]
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8-sig", newline="") as csv_file:
        writer = csv.DictWriter(
            csv_file,
            fieldnames=[
                "category",
                "source_file",
                "row_number",
                "product_name",
                "barcode",
                "source_name",
                "source_url",
                "output_file",
                "status",
                "note",
                "attempted_sources",
            ],
        )
        writer.writeheader()
        for item in review_items:
            writer.writerow(
                {
                    "category": item.get("category", ""),
                    "source_file": item.get("source_file", ""),
                    "row_number": item.get("row_number", ""),
                    "product_name": item.get("product_name", ""),
                    "barcode": item.get("barcode", ""),
                    "source_name": item.get("source_name", ""),
                    "source_url": item.get("source_url", ""),
                    "output_file": item.get("output_file", ""),
                    "status": item.get("status", ""),
                    "note": item.get("note", ""),
                    "attempted_sources": item.get("attempted_sources", ""),
                }
            )
