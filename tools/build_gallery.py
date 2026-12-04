#!/usr/bin/env python3
"""Rebuild City of Port Allen thumbnails and the Download All zip.

Reads every image in photography/city-of-port-allen/full/, writes a JPEG
thumbnail no wider than 600px (quality 80) to thumbs/ using the same file
stem, and packs those originals, stored and not recompressed, into
City_of_Port_Allen_Tree_Lighting.zip.

The thumbnails shipped with the gallery are the supplied 600px files.
Running this script rebuilds thumbs from full/. Pass --zip-only to refresh
the archive without rewriting those files.

Add a photograph later:

    1. Copy it into photography/city-of-port-allen/full/
       with a web-safe name, for example treelight-pa-41.jpg.
    2. Run:  python3 tools/build_gallery.py
    3. Add a matching figure to photography/city-of-port-allen.html.

Requires Pillow:  pip install pillow
"""

from __future__ import annotations

import argparse
import re
import time
import zipfile
from pathlib import Path

try:
    from PIL import Image, ImageOps
except ImportError as exc:  # pragma: no cover - guidance for a fresh machine
    raise SystemExit("Pillow is required. Install it with: pip install pillow") from exc

ROOT = Path(__file__).resolve().parents[1]
GALLERY = ROOT / "photography" / "city-of-port-allen"
DEFAULT_FULL = GALLERY / "full"
DEFAULT_THUMBS = GALLERY / "thumbs"
DEFAULT_ZIP = GALLERY / "City_of_Port_Allen_Tree_Lighting.zip"

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff"}
THUMB_WIDTH = 600
JPEG_QUALITY = 80


def natural_key(path: Path) -> list[int | str]:
    parts = re.split(r"(\d+)", path.name.lower())
    key: list[int | str] = []
    for part in parts:
        key.append(int(part) if part.isdigit() else part)
    return key


def list_images(folder: Path) -> list[Path]:
    images = [
        path
        for path in folder.iterdir()
        if path.is_file()
        and not path.name.startswith(".")
        and path.suffix.lower() in IMAGE_EXTS
    ]
    return sorted(images, key=natural_key)


def to_rgb(im: Image.Image) -> Image.Image:
    im = ImageOps.exif_transpose(im)
    if im.mode == "RGB":
        return im
    if im.mode in {"RGBA", "LA"} or (im.mode == "P" and "transparency" in im.info):
        rgba = im.convert("RGBA")
        background = Image.new("RGB", rgba.size, (0, 0, 0))
        background.paste(rgba, mask=rgba.getchannel("A"))
        return background
    return im.convert("RGB")


def fit_width(im: Image.Image, width: int) -> Image.Image:
    source_w, source_h = im.size
    if source_w <= width:
        return im
    height = max(1, round(source_h * (width / source_w)))
    return im.resize((width, height), Image.Resampling.LANCZOS)


def write_thumbnail(src: Path, dest: Path, width: int, quality: int) -> tuple[int, int]:
    with Image.open(src) as raw:
        image = fit_width(to_rgb(raw), width)
        dest.parent.mkdir(parents=True, exist_ok=True)
        image.save(
            dest,
            "JPEG",
            quality=quality,
            optimize=True,
            progressive=True,
        )
        return image.size


def remove_stale_thumbs(thumbs: Path, stems: set[str]) -> None:
    if not thumbs.is_dir():
        return
    for old in thumbs.iterdir():
        if not old.is_file() or old.name.startswith("."):
            continue
        if old.suffix.lower() not in IMAGE_EXTS:
            continue
        if old.stem not in stems:
            old.unlink()
            print(f"removed stale {old.name}")


def write_zip(images: list[Path], dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    temporary = dest.with_suffix(dest.suffix + ".tmp")
    with zipfile.ZipFile(temporary, "w") as archive:
        for src in images:
            stamp = time.localtime(src.stat().st_mtime)[:6]
            if stamp[0] < 1980:
                stamp = (1980, 1, 1, 0, 0, 0)
            info = zipfile.ZipInfo(filename=src.name, date_time=stamp)
            info.compress_type = zipfile.ZIP_STORED
            info.external_attr = 0o644 << 16
            info.file_size = src.stat().st_size
            with src.open("rb") as handle:
                archive.writestr(info, handle.read())
    temporary.replace(dest)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", type=Path, default=DEFAULT_FULL, help="Folder of originals")
    parser.add_argument("--thumbs", type=Path, default=DEFAULT_THUMBS, help="Thumbnail output folder")
    parser.add_argument("--zip", type=Path, dest="zip_path", default=DEFAULT_ZIP, help="Download All zip path")
    parser.add_argument("--width", type=int, default=THUMB_WIDTH, help="Maximum thumbnail width in pixels")
    parser.add_argument("--quality", type=int, default=JPEG_QUALITY, help="JPEG quality (1-95)")
    parser.add_argument("--zip-only", action="store_true", help="Rebuild the stored zip and leave thumbnails untouched")
    args = parser.parse_args()
    if args.width < 1:
        parser.error("--width must be at least 1")
    if not 1 <= args.quality <= 95:
        parser.error("--quality must be between 1 and 95")
    return args


def main() -> None:
    args = parse_args()
    full = args.full
    if not full.is_dir():
        raise SystemExit(f"Missing folder: {full}")

    images = list_images(full)
    if not images:
        raise SystemExit(f"No images in {full}")

    if not args.zip_only:
        stems: set[str] = set()
        for src in images:
            dest = args.thumbs / f"{src.stem}.jpg"
            try:
                size = write_thumbnail(src, dest, args.width, args.quality)
            except Exception as exc:
                raise SystemExit(f"Could not read {src.name}: {exc}") from exc
            stems.add(src.stem)
            print(f"thumb {dest.name}  {size[0]}x{size[1]}")
        remove_stale_thumbs(args.thumbs, stems)

    write_zip(images, args.zip_path)
    zip_bytes = args.zip_path.stat().st_size
    print(f"zip {args.zip_path.name}  {len(images)} files  {zip_bytes / 1_000_000:.1f} MB stored")


if __name__ == "__main__":
    main()
