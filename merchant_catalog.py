import csv
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable
from urllib.parse import urljoin

import requests


@dataclass(frozen=True)
class MerchantCatalogEntry:
    source_name: str
    barcode: str
    volume_ml: str
    brand: str
    product_name: str
    product_page_url: str
    image_url: str
    note: str


META_IMAGE_PATTERNS = (
    re.compile(
        r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']',
        re.IGNORECASE,
    ),
    re.compile(
        r'<meta[^>]+name=["\']twitter:image["\'][^>]+content=["\']([^"\']+)["\']',
        re.IGNORECASE,
    ),
    re.compile(
        r'<meta[^>]+itemprop=["\']image["\'][^>]+content=["\']([^"\']+)["\']',
        re.IGNORECASE,
    ),
)


def load_merchant_catalog(path: Path) -> list[MerchantCatalogEntry]:
    if not path.exists():
        return []

    with path.open(encoding="utf-8-sig", newline="") as csv_file:
        rows = list(csv.DictReader(csv_file))

    entries: list[MerchantCatalogEntry] = []
    for row in rows:
        entries.append(
            MerchantCatalogEntry(
                source_name=str(row.get("source_name", "")).strip() or "merchant_catalog",
                barcode=str(row.get("barcode", "")).strip(),
                volume_ml=str(row.get("volume_ml", "")).strip(),
                brand=str(row.get("brand", "")).strip(),
                product_name=str(row.get("product_name", "")).strip(),
                product_page_url=str(row.get("product_page_url", "")).strip(),
                image_url=str(row.get("image_url", "")).strip(),
                note=str(row.get("note", "")).strip(),
            )
        )
    return entries


def _normalized_token_text(value: str) -> str:
    return " ".join((value or "").strip().lower().split())


def iter_matching_catalog_candidates(
    row: dict[str, str], entries: list[MerchantCatalogEntry]
) -> Iterable[MerchantCatalogEntry]:
    barcode = str(row.get("barcode", "")).strip()
    volume_ml = str(row.get("volume_ml", "")).strip()
    brand_guess = _normalized_token_text(str(row.get("brand_guess", "") or row.get("brand", "")))
    normalized_name = _normalized_token_text(str(row.get("normalized_name", "") or row.get("product_name", "")))

    for entry in entries:
        if not entry.image_url:
            continue
        if barcode and entry.barcode and entry.barcode != barcode:
            continue
        if volume_ml and entry.volume_ml and entry.volume_ml != volume_ml:
            continue

        if brand_guess and entry.brand:
            entry_brand = _normalized_token_text(entry.brand)
            brand_tokens = [token for token in brand_guess.split() if len(token) >= 3]
            if brand_tokens and not any(token in entry_brand for token in brand_tokens):
                continue

        if normalized_name and entry.product_name:
            entry_name = _normalized_token_text(entry.product_name)
            name_tokens = [token for token in normalized_name.split() if len(token) >= 4]
            matched_tokens = [token for token in name_tokens if token in entry_name]
            if name_tokens and len(matched_tokens) < min(2, len(name_tokens)):
                continue

        yield entry


def resolve_catalog_candidate_urls(
    session: requests.Session, entries: Iterable[MerchantCatalogEntry], timeout: int = 20
) -> list[tuple[str, str]]:
    resolved: list[tuple[str, str]] = []

    for entry in entries:
        if entry.image_url:
            resolved.append((entry.source_name, entry.image_url))
            continue

        if not entry.product_page_url:
            continue

        try:
            response = session.get(entry.product_page_url, timeout=timeout)
            response.raise_for_status()
        except Exception:
            continue

        html_text = response.text
        for pattern in META_IMAGE_PATTERNS:
            match = pattern.search(html_text)
            if not match:
                continue
            image_url = match.group(1).strip()
            if not image_url:
                continue
            resolved.append((entry.source_name, urljoin(entry.product_page_url, image_url)))
            break

    return resolved
