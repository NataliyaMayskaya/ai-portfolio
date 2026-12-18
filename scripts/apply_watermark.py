#!/usr/bin/env python3
"""Apply a subtle author mark to newly added public portfolio images."""

from pathlib import Path
import sys
from PIL import Image, ImageDraw, ImageFont, ImageOps, PngImagePlugin

SUPPORTED = {".jpg", ".jpeg", ".png", ".webp"}
AUTHOR = "Наталия Майская"
SUBTITLE = "AI VISUAL PORTFOLIO"
MARKER = "Nataliya Mayskaya | AI VISUAL PORTFOLIO"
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
        exif = source.getexif()
        if MARKER in str(exif.get(270, "")) or MARKER in str(source.info.get("portfolio_watermark", "")):
            print(f"Already watermarked: {path}")
            return False

        image = ImageOps.exif_transpose(source).convert("RGBA")
        width, height = image.size
        if width < 180 or height < 120:
            print(f"Skipped small image: {path}")
            return False

        # Compact two-line signature, scaled with the image.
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

        # Select a contrasting ink from the image area behind the signature.
        sample = image.convert("RGB").crop((
            max(0, width - margin - block_w - 8),
            max(0, height - margin - block_h - 8),
            width,
            height,
        ))
        r, g, b = sample.resize((1, 1)).getpixel((0, 0))
        luminance = 0.2126 * r + 0.7152 * g + 0.0722 * b
        rgb = (35, 35, 35) if luminance > 150 else (255, 255, 255)
        fill = (*rgb, 185)
        shadow = (0, 0, 0, 55)

        # No badge or frame: just a restrained signature and soft shadow.
        draw.text((x + 1, y + 1), AUTHOR, font=name_font, fill=shadow)
        draw.text((x, y), AUTHOR, font=name_font, fill=fill)
        sub_y = y + name_h + gap
        draw.text((x + 1, sub_y + 1), SUBTITLE, font=sub_font, fill=shadow)
        draw.text((x, sub_y), SUBTITLE, font=sub_font, fill=fill)

        exif[270] = MARKER
        exif[274] = 1  # Orientation is normalized above.
        suffix = path.suffix.lower()
        if suffix in {".jpg", ".jpeg"}:
            image.convert("RGB").save(path, quality=94, optimize=True, exif=exif.tobytes())
        elif suffix == ".webp":
            image.save(path, quality=94, method=6, exif=exif.tobytes())
        else:
            pnginfo = PngImagePlugin.PngInfo()
            pnginfo.add_text("portfolio_watermark", MARKER)
            image.save(path, optimize=True, pnginfo=pnginfo, exif=exif.tobytes())

        print(f"Watermarked: {path}")
        return True


if __name__ == "__main__":
    changed = False
    for argument in sys.argv[1:]:
        changed = apply(Path(argument)) or changed
    if not changed:
        print("No supported images needed watermarking.")
