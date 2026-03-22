from PIL import Image, ImageStat

from image_search import SourceRules, get_domain, score_candidate


REJECT_URL_KEYWORDS = (
    "cocktail",
    "spritz",
    "martini-recipe",
    "recipe",
    "glass",
    "glasses",
    "wedding",
    "party",
    "dessert",
    "box",
    "gift",
    "set",
    "promo",
    "poster",
    "banner",
    "background",
)

REJECT_PRODUCT_KEYWORDS = (
    "набір",
    "подарунков",
    "келих",
    "коктейл",
    "коктейль",
    "спріц",
    "spritz",
)

MIN_IMAGE_SIDE = 350
CORNER_BRIGHTNESS_MIN = 215
CORNER_COLOR_SPREAD_MAX = 32
EDGE_BRIGHT_RATIO_MIN = 0.72
LIGHT_PIXEL_MIN = 225


def _mean_rgb(image: Image.Image) -> tuple[float, float, float]:
    stat = ImageStat.Stat(image.convert("RGB"))
    mean = stat.mean
    return float(mean[0]), float(mean[1]), float(mean[2])


def _color_spread(rgb: tuple[float, float, float]) -> float:
    return max(rgb) - min(rgb)


def validate_candidate_image(image: Image.Image) -> tuple[bool, str]:
    rgb = image.convert("RGB")
    width, height = rgb.size

    if min(width, height) < MIN_IMAGE_SIDE:
        return False, f"candidate rejected: source image too small ({width}x{height})"

    sample = max(12, min(width, height) // 12)
    corners = [
        rgb.crop((0, 0, sample, sample)),
        rgb.crop((width - sample, 0, width, sample)),
        rgb.crop((0, height - sample, sample, height)),
        rgb.crop((width - sample, height - sample, width, height)),
    ]

    good_corners = 0
    for corner in corners:
        mean_rgb = _mean_rgb(corner)
        brightness = sum(mean_rgb) / 3
        if brightness >= CORNER_BRIGHTNESS_MIN and _color_spread(mean_rgb) <= CORNER_COLOR_SPREAD_MAX:
            good_corners += 1

    if good_corners < 3:
        return False, "candidate rejected: background is not clean enough for product card"

    edge = max(8, min(width, height) // 25)
    strips = [
        rgb.crop((0, 0, width, edge)),
        rgb.crop((0, height - edge, width, height)),
        rgb.crop((0, 0, edge, height)),
        rgb.crop((width - edge, 0, width, height)),
    ]
    light_pixels = 0
    total_pixels = 0
    for strip in strips:
        for red, green, blue in strip.getdata():
            total_pixels += 1
            if red >= LIGHT_PIXEL_MIN and green >= LIGHT_PIXEL_MIN and blue >= LIGHT_PIXEL_MIN:
                light_pixels += 1

    light_ratio = light_pixels / total_pixels if total_pixels else 0.0
    if light_ratio < EDGE_BRIGHT_RATIO_MIN:
        return False, "candidate rejected: image edges are too dark or noisy"

    return True, ""


def is_candidate_relevant(
    row: dict[str, str], source_name: str, source_url: str, rules: SourceRules
) -> tuple[bool, str]:
    domain = get_domain(source_url)
    if domain in rules.blacklisted_domains:
        return False, f"candidate rejected: blacklisted domain {domain}"

    url_norm = source_url.lower()
    product_norm = " ".join(
        [
            str(row.get("product_name", "")).lower(),
            str(row.get("normalized_name", "")).lower(),
        ]
    )

    if any(keyword in url_norm for keyword in REJECT_URL_KEYWORDS):
        return False, "candidate rejected: lifestyle or promo url pattern"

    if any(keyword in product_norm for keyword in REJECT_PRODUCT_KEYWORDS):
        return False, "candidate rejected: set or cocktail-like product naming"

    if source_name.startswith("merchant_catalog"):
        return True, ""

    if source_name.startswith("open_food_facts"):
        return True, ""

    score, reasons = score_candidate(row, source_name, source_url, rules)
    if source_name == "bing_images":
        return False, f"candidate deferred: bing manual review only (score {score})"

    if score >= 85:
        return True, ""

    if score >= 65 and "preferred_domain" in reasons and "token_match:" in " ".join(reasons):
        return True, ""

    return False, f"candidate rejected: low score {score}"


def should_review_result(
    row: dict[str, str], source_name: str, source_url: str, rules: SourceRules
) -> tuple[bool, str]:
    if not source_url:
        return False, ""

    score, reasons = score_candidate(row, source_name, source_url, rules)
    domain = get_domain(source_url)

    if source_name == "bing_images":
        return True, f"bing candidate requires manual review (score {score})"

    if source_name.startswith("open_food_facts") and "image_front" not in source_url and "products" not in source_url:
        return True, "non-standard Open Food Facts image URL"

    if not domain:
        return True, "missing source domain"

    return False, ""
