import argparse
from pathlib import Path

from config import get_config


def parse_args() -> argparse.Namespace:
    config = get_config()
    parser = argparse.ArgumentParser(
        description="Clean generated photo output artifacts before a fresh fetch run."
    )
    parser.add_argument(
        "--output-dir",
        default=str(config.photo_output_dir),
        help="Directory with images, reports, checkpoint, final state and review queue.",
    )
    return parser.parse_args()


def delete_path(path: Path) -> None:
    if not path.exists():
        return

    if path.is_file():
        path.unlink()
        return

    for child in path.iterdir():
        if child.is_dir():
            delete_path(child)
            try:
                child.rmdir()
            except OSError:
                pass
        else:
            child.unlink()


def main() -> None:
    args = parse_args()
    output_dir = Path(args.output_dir)
    images_dir = output_dir / "images"

    output_dir.mkdir(parents=True, exist_ok=True)
    images_dir.mkdir(parents=True, exist_ok=True)

    for pattern in ("*.csv", "*.json"):
        for file_path in output_dir.glob(pattern):
            file_path.unlink()

    for image_path in images_dir.glob("*"):
        if image_path.is_file():
            image_path.unlink()
        elif image_path.is_dir():
            delete_path(image_path)
            try:
                image_path.rmdir()
            except OSError:
                pass

    print(f"Cleaned output directory: {output_dir}")
    print(f"Images directory preserved: {images_dir}")


if __name__ == "__main__":
    main()
