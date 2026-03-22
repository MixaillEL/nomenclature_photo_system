import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable
from urllib.parse import quote_plus, urlparse

import requests


REQUEST_TIMEOUT = 20
OPEN_FOOD_FACTS_PRODUCT = "https://world.openfoodfacts.org/api/v2/product/{barcode}.json"
HTTP_URL_PATTERN = re.compile(r"^https?://", re.IGNORECASE)
PRODUCT_EXTENSIONS_PATTERN = re.compile(r"\.(?:jpg|jpeg|png|webp)(?:$|[?&#])", re.IGNORECASE)
VOLUME_PATTERN = re.compile(r"(\d+(?:[.,]\d+)?)\s*(l|ml|л|мл)\b", re.IGNORECASE)

DEFAULT_BLACKLISTED_DOMAINS = {
    "chieseromaniche.it",
    "pinterest.com",
    "www.pinterest.com",
    "facebook.com",
    "www.facebook.com",
    "instagram.com",
    "www.instagram.com",
    "youtube.com",
    "www.youtube.com",
    "tiktok.com",
    "www.tiktok.com",
}

DEFAULT_PREFERRED_DOMAIN_KEYWORDS = (
    "rozetka",
    "silpo",
    "metro",
    "auchan",
    "novus",
    "maudau",
    "zakaz",
    "fozzy",
    "atbmarket",
    "varus",
    "winetime",
    "goodwine",
    "shop",
    "market",
    "store",
)

STRICT_PREFERRED_DOMAIN_KEYWORDS = (
    "rozetka",
    "silpo",
    "metro",
    "auchan",
    "novus",
    "maudau",
    "zakaz",
    "fozzy",
    "atbmarket",
    "varus",
    "winetime",
    "goodwine",
)


@dataclass(frozen=True)
class SourceRules:
    blacklisted_domains: set[str]
    preferred_domain_keywords: tuple[str, ...]


def load_source_rules(rules_path: Path) -> SourceRules:
    blacklisted_domains = set(DEFAULT_BLACKLISTED_DOMAINS)
    preferred_domain_keywords = tuple(DEFAULT_PREFERRED_DOMAIN_KEYWORDS)

    if not rules_path.exists():
        return SourceRules(
            blacklisted_domains=blacklisted_domains,
            preferred_domain_keywords=preferred_domain_keywords,
        )

    try:
        payload = json.loads(rules_path.read_text(encoding="utf-8"))
    except Exception:
        return SourceRules(
            blacklisted_domains=blacklisted_domains,
            preferred_domain_keywords=preferred_domain_keywords,
        )

    blacklisted = payload.get("blacklisted_domains", [])
    preferred = payload.get("preferred_domain_keywords", [])

    if isinstance(blacklisted, list):
        blacklisted_domains = {str(item).strip().lower() for item in blacklisted if str(item).strip()}
    if isinstance(preferred, list):
        preferred_domain_keywords = tuple(
            str(item).strip().lower() for item in preferred if str(item).strip()
        )

    return SourceRules(
        blacklisted_domains=blacklisted_domains,
        preferred_domain_keywords=preferred_domain_keywords,
    )


def normalize_text(value: str) -> str:
    return " ".join((value or "").split())


def normalize_for_match(value: str) -> str:
    text = normalize_text(value).lower()
    text = text.replace("’", "'").replace("`", "'")
    text = unicodedata.normalize("NFKD", text)
    text = text.encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return " ".join(text.split())


def get_domain(url: str) -> str:
    try:
        return (urlparse(url).netloc or "").lower()
    except Exception:
        return ""


def build_expected_tokens(row: dict[str, str]) -> set[str]:
    candidates = [
        row.get("brand_guess", ""),
        row.get("normalized_name", ""),
        row.get("product_name", ""),
    ]
    tokens: set[str] = set()
    for candidate in candidates:
        normalized = normalize_for_match(candidate)
        for token in normalized.split():
            if len(token) >= 4 and not token.isdigit():
                tokens.add(token)
    return tokens


def extract_volume_ml(text: str) -> int | None:
    match = VOLUME_PATTERN.search(normalize_text(text))
    if not match:
        return None

    raw_value = match.group(1).replace(",", ".")
    unit = match.group(2).lower()
    try:
        numeric = float(raw_value)
    except ValueError:
        return None

    if unit in {"l", "л"}:
        numeric *= 1000

    return int(round(numeric))


def product_volume_matches(row: dict[str, str], product: dict) -> bool:
    expected_volume = extract_volume_ml(row.get("product_name", "")) or (
        int(row.get("volume_ml", "")) if str(row.get("volume_ml", "")).isdigit() else None
    )
    if expected_volume is None:
        return True

    candidates = [
        str(product.get("quantity", "")),
        str(product.get("product_name", "")),
        str(product.get("product_name_en", "")),
        str(product.get("product_name_it", "")),
        str(product.get("generic_name", "")),
    ]
    detected = [extract_volume_ml(candidate) for candidate in candidates]
    detected = [item for item in detected if item is not None]
    if not detected:
        return False

    return any(abs(item - expected_volume) <= 30 for item in detected)


def product_brand_matches(row: dict[str, str], product: dict) -> bool:
    expected_brand = normalize_for_match(row.get("brand_guess", "") or row.get("brand", ""))
    if not expected_brand:
        return True

    product_brands = normalize_for_match(
        " ".join(
            [
                str(product.get("brands", "")),
                str(product.get("brand_owner", "")),
                str(product.get("product_name", "")),
            ]
        )
    )
    if not product_brands:
        return False

    expected_tokens = [token for token in expected_brand.split() if len(token) >= 3]
    if not expected_tokens:
        return True

    return any(token in product_brands for token in expected_tokens)


def product_identity_matches(row: dict[str, str], product: dict) -> bool:
    return product_volume_matches(row, product) and product_brand_matches(row, product)


def score_candidate(
    row: dict[str, str], source_name: str, source_url: str, rules: SourceRules
) -> tuple[int, list[str]]:
    score = 0
    reasons: list[str] = []
    domain = get_domain(source_url)
    url_norm = normalize_for_match(source_url)
    expected_tokens = build_expected_tokens(row)
    barcode = normalize_text(row.get("barcode", ""))

    if source_name.startswith("merchant_catalog"):
        score += 160
        reasons.append("merchant_catalog_exact_source")
    elif source_name == "open_food_facts_barcode":
        score += 120
        reasons.append("trusted_barcode_source")

    if barcode and barcode in source_url:
        score += 80
        reasons.append("barcode_in_url")

    token_matches = [token for token in expected_tokens if token in url_norm]
    if token_matches:
        score += min(60, len(token_matches) * 20)
        reasons.append(f"token_match:{','.join(token_matches[:3])}")

    if PRODUCT_EXTENSIONS_PATTERN.search(source_url):
        score += 10
        reasons.append("direct_image_url")

    if any(keyword in domain for keyword in rules.preferred_domain_keywords):
        score += 25
        reasons.append("preferred_domain")

    if any(keyword in domain for keyword in STRICT_PREFERRED_DOMAIN_KEYWORDS):
        score += 20
        reasons.append("strict_preferred_domain")

    return score, reasons


def iter_open_food_facts_candidates(
    session: requests.Session, row: dict[str, str]
) -> Iterable[tuple[str, str]]:
    barcode = normalize_text(row.get("barcode", ""))
    if barcode:
        try:
            response = session.get(
                OPEN_FOOD_FACTS_PRODUCT.format(barcode=quote_plus(barcode)),
                timeout=REQUEST_TIMEOUT,
            )
            response.raise_for_status()
            payload = response.json()
            if payload.get("status") == 1:
                product = payload.get("product", {})
                if not product_identity_matches(row, product):
                    return
                for key in (
                    "image_front_url",
                    "image_front_small_url",
                    "image_url",
                    "image_small_url",
                ):
                    url = normalize_text(str(product.get(key, "")))
                    if HTTP_URL_PATTERN.match(url):
                        yield ("open_food_facts_barcode", url)
        except Exception:
            pass


def fetch_candidates(
    session: requests.Session,
    row: dict[str, str],
    rules: SourceRules,
    merchant_candidates: Iterable[tuple[str, str]] = (),
) -> Iterable[tuple[str, str]]:
    seen_urls: set[str] = set()
    ranked: list[tuple[int, str, str]] = []
    for source_name, url in merchant_candidates:
        if url not in seen_urls:
            seen_urls.add(url)
            score, _ = score_candidate(row, source_name, url, rules)
            ranked.append((score, source_name, url))
    for source_name, url in iter_open_food_facts_candidates(session, row):
        if url not in seen_urls:
            seen_urls.add(url)
            score, _ = score_candidate(row, source_name, url, rules)
            ranked.append((score, source_name, url))

    ranked.sort(key=lambda item: item[0], reverse=True)
    for _, source_name, url in ranked:
        yield source_name, url
