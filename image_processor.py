import io
from pathlib import Path

import requests
from PIL import Image, ImageChops


JPEG_QUALITY = 92
TARGET_SIZE = (600, 600)


def open_image_from_response(response: requests.Response) -> Image.Image:
    image = Image.open(io.BytesIO(response.content))
    image.load()
    return image


def trim_background(image: Image.Image) -> Image.Image:
    rgb = image.convert("RGB")
    background = Image.new("RGB", rgb.size, (255, 255, 255))
    diff = ImageChops.difference(rgb, background)
    bbox = diff.getbbox()
    if not bbox:
        return rgb

    left, top, right, bottom = bbox
    width, height = rgb.size
    pad_x = max(8, int(width * 0.02))
    pad_y = max(8, int(height * 0.02))
    crop_box = (
        max(0, left - pad_x),
        max(0, top - pad_y),
        min(width, right + pad_x),
        min(height, bottom + pad_y),
    )
    return rgb.crop(crop_box)


def standardize_image(image: Image.Image) -> Image.Image:
    trimmed = trim_background(image)
    canvas = Image.new("RGB", TARGET_SIZE, (255, 255, 255))

    width, height = trimmed.size
    if width == 0 or height == 0:
        raise ValueError("Image has invalid dimensions")

    ratio = min(TARGET_SIZE[0] / width, TARGET_SIZE[1] / height)
    resized = trimmed.resize(
        (max(1, int(width * ratio)), max(1, int(height * ratio))),
        Image.Resampling.LANCZOS,
    )

    x = (TARGET_SIZE[0] - resized.width) // 2
    y = (TARGET_SIZE[1] - resized.height) // 2
    canvas.paste(resized, (x, y))
    return canvas


def save_image(image: Image.Image, output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    standardized = standardize_image(image)
    standardized.save(output_path, format="JPEG", quality=JPEG_QUALITY, optimize=True)
