#!/usr/bin/env python3
"""Apply a subtle author mark to newly added public portfolio images."""

from pathlib import Path
import sys
from PIL import Image, ImageDraw, ImageFont

SUPPORTED = {".jpg", ".jpeg", ".png", ".webp"}
AUTHOR = "Наталия Майская"
SUBTITLE = "AI VISUAL PORTFOLIO"
FONT_REGULAR = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def load_font(path: str, size: int):
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.load_default()


def apply(path: Path) -> bool:
    if path.suffix.lower() not in SUPPORTED or not path.is_file():
        return False

    with Image.open(path) as source:
        image = source.convert("RGBA")
        width, height = image.size
        if width < 180 or height < 120:
            print(f"Skipped small image: {path}")
            return False

        # A compact signature, scaled with the image and kept clear of the edge.
        name_size = max(13, round(width * 0.020))
        sub_size = max(8, round(width * 0.009))
        margin = max(12, round(width * 0.028))
        gap = max(3, round(width * 0.004))
        name_font = load_font(FONT_REGULAR, name_size)
        sub_font = load_font(FONT_BOLD, sub_size)

        draw = ImageDraw.Draw(image)
        name_box = draw.textbbox((0, 0), AUTHOR, font=name_font)
        sub_box = draw.textbbox((0, 0), SUBTITLE, font=sub_font)
        name_w, name_h = name_box[2] - name_box[0], name_box[3] - name_box[1]
        sub_w, sub_h = sub_box[2] - sub_box[0], sub_box[3] - sub_box[1]
        block_w = max(name_w, sub_w)
        block_h = name_h + gap + sub_h
        x = width - margin - block_w
        y = height - margin - block_h

        # Choose ink with contrast against the local bottom-right area.
        sample = image.convert("RGB").crop((
            max(0, width - margin - block_w - 8),
            max(0, height - margin - block_h - 8),
            width,
            height,
        ))
        pixels = list(sample.resize((1, 1)).getdata())
        luminance = sum(pixels[0]) / 3 if pixels else 128
        rgb = (35, 35, 35) if luminance > 150 else (255, 255, 255)
        alpha = 185
        fill = (*rgb, alpha)
        shadow = (0, 0, 0, 45) if luminance > 150 else (0, 0, 0, 85)

        # A restrained soft shadow keeps the signature legible without a badge.
        draw.text((x + 1, y + 1), AUTHOR, font=name_font, fill=shadow)
        draw.text((x, y), AUTHOR, font=name_font, fill=fill)
        sub_y = y + name_h + gap
        draw.text((x + 1, sub_y + 1), SUBTITLE, font=sub_font, fill=shadow)
        draw.text((x, sub_y), SUBTITLE, font=sub_font, fill=fill)

        output = image
        save_args = {}
        if path.suffix.lower() in {".jpg", ".jpeg"}:
            output = image.convert("RGB")
            save_args = {"quality": 94, "optimize": True}
        elif path.suffix.lower() == ".webp":
            save_args = {"quality": 94, "method": 6}
        else:
            save_args = {"optimize": True}

        output.save(path, **save_args)
        print(f"Watermarked: {path}")
        return True


if __name__ == "__main__":
    changed = False
    for argument in sys.argv[1:]:
        changed = apply(Path(argument)) or changed
    if not changed:
        print("No supported images needed watermarking.")
