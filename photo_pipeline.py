import csv
import json
import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from datetime import datetime, UTC

import requests

from filename_generator import build_collision_safe_output_name
from image_processor import open_image_from_response, save_image
from image_search import SourceRules, fetch_candidates, load_source_rules, score_candidate
from image_validator import is_candidate_relevant, should_review_result, validate_candidate_image
from merchant_catalog import (
    iter_matching_catalog_candidates,
    load_merchant_catalog,
    resolve_catalog_candidate_urls,
)
from progress_tracker import ProgressTracker
from report_writer import write_report_csv, write_report_json, write_review_queue


REQUEST_TIMEOUT = 20
LOGGER = logging.getLogger(__name__)


@dataclass
class PhotoResult:
    category: str
    source_file: str
    row_number: str
    product_name: str
    barcode: str
    normalized_name: str
    brand_guess: str
    source_name: str
    source_url: str
    output_file: str
    status: str
    note: str
    attempted_sources: str
    review_required: str


@dataclass
class FetchCheckpoint:
    input_csv: str
    next_index: int
    success_count: int
    last_status: str
    updated_at_utc: str


@dataclass
class FinalFetchState:
    input_csv: str
    success_limit: int
    successful_photos: int
    processed_rows: int
    next_index: int
    completed: bool
    completion_reason: str
    updated_at_utc: str


def load_rows(input_csv: Path) -> list[dict[str, str]]:
    with input_csv.open(encoding="utf-8-sig", newline="") as csv_file:
        return list(csv.DictReader(csv_file))


def load_checkpoint(checkpoint_path: Path) -> FetchCheckpoint | None:
    if not checkpoint_path.exists():
        return None

    try:
        payload = json.loads(checkpoint_path.read_text(encoding="utf-8"))
    except Exception:
        LOGGER.warning("Failed to read checkpoint file: %s", checkpoint_path)
        return None

    try:
        return FetchCheckpoint(
            input_csv=str(payload.get("input_csv", "")),
            next_index=int(payload.get("next_index", 0)),
            success_count=int(payload.get("success_count", 0)),
            last_status=str(payload.get("last_status", "")),
            updated_at_utc=str(payload.get("updated_at_utc", "")),
        )
    except Exception:
        LOGGER.warning("Invalid checkpoint payload in %s", checkpoint_path)
        return None


def save_checkpoint(
    checkpoint_path: Path,
    input_csv: Path,
    next_index: int,
    success_count: int,
    last_status: str,
) -> None:
    checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
    payload = FetchCheckpoint(
        input_csv=str(input_csv),
        next_index=next_index,
        success_count=success_count,
        last_status=last_status,
        updated_at_utc=datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC"),
    )
    checkpoint_path.write_text(
        json.dumps(payload.__dict__, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def save_final_state(
    final_state_path: Path,
    input_csv: Path,
    success_limit: int,
    successful_photos: int,
    processed_rows: int,
    next_index: int,
    completed: bool,
    completion_reason: str,
) -> None:
    final_state_path.parent.mkdir(parents=True, exist_ok=True)
    payload = FinalFetchState(
        input_csv=str(input_csv),
        success_limit=success_limit,
        successful_photos=successful_photos,
        processed_rows=processed_rows,
        next_index=next_index,
        completed=completed,
        completion_reason=completion_reason,
        updated_at_utc=datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC"),
    )
    final_state_path.write_text(
        json.dumps(payload.__dict__, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def resolve_resume_state(
    args: Any, input_csv: Path, checkpoint_path: Path
) -> tuple[int, int]:
    start_index = int(args.start_index)

    if getattr(args, "reset_checkpoint", False) and checkpoint_path.exists():
        checkpoint_path.unlink()
        LOGGER.info("Deleted checkpoint file %s", checkpoint_path)

    if not getattr(args, "resume", False):
        return start_index, 0

    checkpoint = load_checkpoint(checkpoint_path)
    if checkpoint is None:
        LOGGER.info("Resume requested but no checkpoint found. Using start-index=%s", start_index)
        return start_index, 0

    if checkpoint.input_csv and Path(checkpoint.input_csv) != input_csv:
        LOGGER.warning(
            "Checkpoint input mismatch. checkpoint=%s current=%s. Using start-index=%s",
            checkpoint.input_csv,
            input_csv,
            start_index,
        )
        return start_index, 0

    LOGGER.info(
        "Resuming from checkpoint next_index=%s success_count=%s updated_at=%s",
        checkpoint.next_index,
        checkpoint.success_count,
        checkpoint.updated_at_utc,
    )
    return checkpoint.next_index, checkpoint.success_count


def build_empty_result(row: dict[str, str], output_path: Path) -> PhotoResult:
    return PhotoResult(
        category=row.get("category", ""),
        source_file=row.get("source_file", ""),
        row_number=row.get("row_number", ""),
        product_name=row.get("product_name", ""),
        barcode=row.get("barcode", ""),
        normalized_name=row.get("normalized_name", ""),
        brand_guess=row.get("brand_guess", ""),
        source_name="",
        source_url="",
        output_file=str(output_path),
        status="not_found",
        note="No candidate image succeeded",
        attempted_sources="",
        review_required="no",
    )


def try_download_image(
    session: requests.Session, source_name: str, source_url: str
) -> tuple[object | None, str]:
    try:
        response = session.get(source_url, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
        content_type = response.headers.get("Content-Type", "")
        if "image" not in content_type.lower():
            return None, f"non-image content type: {content_type}"
        image = open_image_from_response(response)
        return image, ""
    except Exception as exc:
        LOGGER.warning("Download failed from %s: %s", source_name, exc)
        return None, f"{source_name}: {exc}"


def process_single_row(
    row: dict[str, str],
    session: requests.Session,
    images_dir: Path,
    rules: SourceRules,
    sleep_seconds: float,
    skip_existing: bool,
    recheck_existing: bool,
    reserved_names: set[str],
    merchant_catalog_entries: list[Any],
) -> tuple[PhotoResult, bool]:
    output_name = build_collision_safe_output_name(row, existing_names=reserved_names)
    output_path = images_dir / output_name
    result = build_empty_result(row, output_path)
    reserved_names.add(output_name)

    output_exists = output_path.exists()
    if output_exists and skip_existing and not recheck_existing:
        result.status = "skipped_existing"
        result.note = "Output file already exists"
        LOGGER.info("Skipped existing file for %s", row.get("product_name", ""))
        return result, False

    LOGGER.info("Searching image for %s", row.get("product_name", ""))
    attempts: list[str] = []
    deferred_review_candidate: tuple[str, str, str] | None = None

    merchant_candidates = resolve_catalog_candidate_urls(
        session,
        iter_matching_catalog_candidates(row, merchant_catalog_entries),
        timeout=REQUEST_TIMEOUT,
    )
    for source_name, source_url in fetch_candidates(
        session,
        row,
        rules,
        merchant_candidates=merchant_candidates,
    ):
        score, reasons = score_candidate(row, source_name, source_url, rules)
        attempts.append(f"{source_name}[score={score};{','.join(reasons)}]:{source_url}")
        is_relevant, relevance_note = is_candidate_relevant(row, source_name, source_url, rules)
        if not is_relevant:
            if relevance_note.startswith("candidate deferred: bing manual review only"):
                if deferred_review_candidate is None:
                    deferred_review_candidate = (source_name, source_url, relevance_note)
                LOGGER.info(
                    "Deferred candidate for manual review for %s from %s: %s",
                    row.get("product_name", ""),
                    source_name,
                    relevance_note,
                )
                continue
            result.note = relevance_note
            LOGGER.info(
                "Rejected candidate for %s from %s: %s",
                row.get("product_name", ""),
                source_name,
                relevance_note,
            )
            continue

        image, error_note = try_download_image(session, source_name, source_url)
        time.sleep(sleep_seconds)
        if image is None:
            result.note = error_note
            LOGGER.warning(
                "Image download failed for %s from %s: %s",
                row.get("product_name", ""),
                source_name,
                error_note,
            )
            continue

        is_valid_image, image_note = validate_candidate_image(image)
        if not is_valid_image:
            result.note = image_note
            LOGGER.info(
                "Rejected image content for %s from %s: %s",
                row.get("product_name", ""),
                source_name,
                image_note,
            )
            continue

        try:
            save_image(image, output_path)
            result.source_name = source_name
            result.source_url = source_url
            result.status = "replaced_existing" if output_exists else "saved"
            review_required, review_note = should_review_result(row, source_name, source_url, rules)
            result.review_required = "yes" if review_required else "no"
            result.note = review_note
            result.attempted_sources = " | ".join(attempts)
            LOGGER.info(
                "Saved image for %s status=%s review=%s source=%s",
                row.get("product_name", ""),
                result.status,
                result.review_required,
                source_name,
            )
            return result, True
        except Exception as exc:
            result.note = f"{source_name}: processing failed ({exc})"
            LOGGER.exception(
                "Image processing failed for %s from %s",
                row.get("product_name", ""),
                source_name,
            )

    if not result.attempted_sources:
        result.attempted_sources = " | ".join(attempts)
    if deferred_review_candidate is not None:
        source_name, source_url, review_note = deferred_review_candidate
        result.source_name = source_name
        result.source_url = source_url
        result.status = "manual_review"
        result.review_required = "yes"
        result.note = review_note
        LOGGER.info(
            "Queued manual review for %s from %s",
            row.get("product_name", ""),
            source_name,
        )
        return result, False
    LOGGER.info(
        "No valid image saved for %s. Last note: %s",
        row.get("product_name", ""),
        result.note,
    )
    return result, False


def process_rows(
    args: Any,
    session: requests.Session,
    rules_path: Path,
    merchant_catalog_path: Path | None = None,
    logs_dir: Path | None = None,
) -> tuple[list[PhotoResult], int]:
    input_csv = Path(args.input_csv)
    output_dir = Path(args.output_dir)
    checkpoint_path = Path(args.checkpoint_path)
    final_state_path = Path(args.final_state_path)
    images_dir = output_dir / "images"
    report_path = output_dir / "photo_fetch_report.csv"
    report_json = output_dir / "photo_fetch_report.json"

    if logs_dir is not None:
        logs_dir.mkdir(parents=True, exist_ok=True)

    if not input_csv.exists():
        raise SystemExit(f"Input CSV not found: {input_csv}")

    rows = load_rows(input_csv)
    effective_start_index, resumed_success_count = resolve_resume_state(args, input_csv, checkpoint_path)
    selected_rows = rows[effective_start_index : effective_start_index + args.max_items]
    rules = load_source_rules(rules_path)
    merchant_catalog_entries = (
        load_merchant_catalog(merchant_catalog_path) if merchant_catalog_path is not None else []
    )
    results: list[PhotoResult] = []
    tracker = ProgressTracker(args.success_limit)
    tracker.success_count = resumed_success_count
    reserved_names = {path.name for path in images_dir.glob("*.jpg")} if images_dir.exists() else set()
    LOGGER.info(
        "Processing rows start_index=%s max_items=%s success_limit=%s selected=%s resumed_success=%s",
        effective_start_index,
        args.max_items,
        args.success_limit,
        len(selected_rows),
        resumed_success_count,
    )

    for absolute_index, row in enumerate(selected_rows, start=effective_start_index):
        if tracker.should_stop():
            LOGGER.info("Success limit reached: %s", tracker.success_count)
            break

        result, is_success = process_single_row(
            row=row,
            session=session,
            images_dir=images_dir,
            rules=rules,
            sleep_seconds=args.sleep_seconds,
            skip_existing=args.skip_existing,
            recheck_existing=args.recheck_existing,
            reserved_names=reserved_names,
            merchant_catalog_entries=merchant_catalog_entries,
        )
        if is_success:
            tracker.record_success()
        results.append(result)
        save_checkpoint(
            checkpoint_path=checkpoint_path,
            input_csv=input_csv,
            next_index=absolute_index + 1,
            success_count=tracker.success_count,
            last_status=result.status,
        )

    write_report_csv(results, report_path)
    write_report_json(results, report_json)
    write_review_queue(results, output_dir / "review_queue.csv")
    completed = tracker.success_count >= int(args.success_limit)
    if completed:
        completion_reason = "success_limit_reached"
    elif selected_rows:
        completion_reason = "batch_finished_before_limit"
    else:
        completion_reason = "no_rows_selected"
    next_index = effective_start_index + len(results)
    save_final_state(
        final_state_path=final_state_path,
        input_csv=input_csv,
        success_limit=int(args.success_limit),
        successful_photos=tracker.success_count,
        processed_rows=len(results),
        next_index=next_index,
        completed=completed,
        completion_reason=completion_reason,
    )
    LOGGER.info(
        "Final state written completed=%s successful=%s next_index=%s reason=%s",
        completed,
        tracker.success_count,
        next_index,
        completion_reason,
    )
    LOGGER.info("Reports written to %s", output_dir)
    return results, tracker.success_count
