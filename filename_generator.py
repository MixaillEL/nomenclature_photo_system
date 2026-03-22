import re
import unicodedata

from image_search import normalize_text


TRANSLIT_MAP = {
    "а": "a",
    "б": "b",
    "в": "v",
    "г": "h",
    "ґ": "g",
    "д": "d",
    "е": "e",
    "є": "ye",
    "ж": "zh",
    "з": "z",
    "и": "y",
    "і": "i",
    "ї": "yi",
    "й": "y",
    "к": "k",
    "л": "l",
    "м": "m",
    "н": "n",
    "о": "o",
    "п": "p",
    "р": "r",
    "с": "s",
    "т": "t",
    "у": "u",
    "ф": "f",
    "х": "kh",
    "ц": "ts",
    "ч": "ch",
    "ш": "sh",
    "щ": "shch",
    "ь": "",
    "ю": "yu",
    "я": "ya",
}


def slugify(value: str) -> str:
    chars: list[str] = []
    for char in normalize_text(value).lower():
        if char in TRANSLIT_MAP:
            chars.append(TRANSLIT_MAP[char])
            continue
        normalized = unicodedata.normalize("NFKD", char)
        ascii_only = normalized.encode("ascii", "ignore").decode("ascii")
        chars.append(ascii_only if ascii_only else char)

    text = "".join(chars)
    text = re.sub(r"[^a-z0-9]+", "_", text)
    return text.strip("_")


def build_output_name(row: dict[str, str]) -> str:
    candidates = [
        row.get("normalized_name", ""),
        row.get("product_name", ""),
        row.get("brand_guess", ""),
    ]
    base = ""
    for candidate in candidates:
        slug = slugify(candidate)
        if slug:
            base = slug
            break

    if not base:
        base = "product"

    # Add barcode only when the derived title is too weak to be descriptive.
    barcode = slugify(row.get("barcode", ""))
    if barcode and (base == "product" or len(base) < 10):
        base = f"{base}_{barcode}"

    return f"{base[:120]}.jpg"


def build_collision_safe_output_name(
    row: dict[str, str],
    existing_names: set[str] | None = None,
) -> str:
    existing_names = existing_names or set()
    base_name = build_output_name(row)
    if base_name not in existing_names:
        return base_name

    stem = base_name[:-4] if base_name.lower().endswith(".jpg") else base_name
    barcode = slugify(row.get("barcode", ""))
    row_number = slugify(str(row.get("row_number", "")))

    if barcode:
        candidate = f"{stem[:100]}_{barcode}.jpg"
        if candidate not in existing_names:
            return candidate

    if row_number:
        candidate = f"{stem[:100]}_row_{row_number}.jpg"
        if candidate not in existing_names:
            return candidate

    suffix = 2
    while True:
        candidate = f"{stem[:100]}_{suffix}.jpg"
        if candidate not in existing_names:
            return candidate
        suffix += 1
