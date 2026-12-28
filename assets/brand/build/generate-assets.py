#!/usr/bin/env python3
"""Generate lerqio brand assets.

Build tooling only; the app itself has no dependencies. Requirements:

    pip install fonttools pillow
    rsvg-convert (librsvg)
    Lato Regular and Bold installed as system fonts (social PNGs only)

Run from the repository root:

    python3 assets/brand/build/generate-assets.py

The wordmark is outlined from Instrument Serif (SIL OFL 1.1). The font and its
license live in assets/brand/build/fonts/, so the committed SVG logos carry no
font dependency. Social PNGs render the tagline and eyebrow text with Lato;
the wordmark itself is always paths.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Optional, Tuple

from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont
from PIL import Image, ImageFont

ROOT = Path(__file__).resolve().parents[3]
BRAND = ROOT / "assets" / "brand"
LOGO_DIR = BRAND / "logo"
ICON_DIR = BRAND / "icons"
SOCIAL_DIR = BRAND / "social"
RUNTIME_DIR = ROOT / "web"
FONT_DIR = Path(__file__).resolve().parent / "fonts"

PAPER = "#F4F1EA"
INK = "#241F1A"
INK_SOFT = "#5C5348"
TERRACOTTA = "#8A3B12"

SERIF = FONT_DIR / "InstrumentSerif-Regular.ttf"
LATO = Path("/usr/share/fonts/truetype/lato/Lato-Regular.ttf")
LATO_BOLD = Path("/usr/share/fonts/truetype/lato/Lato-Bold.ttf")

TAGLINE = "Where stories become cinema."
EYEBROW = "SCREENPLAY EDITOR  ·  FOUNTAIN"

# Symbol geometry on a 64x64 grid: a screenplay page with a clipped top-right
# corner and a terracotta play triangle. The page reads as story, the triangle
# as cinema and the act of creation.
PAGE = ("M17.5 9H39L49 19V52.5A2.5 2.5 0 0 1 46.5 55H17.5"
        "A2.5 2.5 0 0 1 15 52.5V11.5A2.5 2.5 0 0 1 17.5 9Z")
PLAY = "M27 24L40 32L27 40Z"

# Small-size cut, symmetric around x=16 on a 32x32 grid. The dog-ear and
# triangle are proportionally larger so they survive at 16px.
SMALL_PAGE = ("M8.5 5H19L25 11V25.5A1.5 1.5 0 0 1 23.5 27H8.5"
              "A1.5 1.5 0 0 1 7 25.5V6.5A1.5 1.5 0 0 1 8.5 5Z")
SMALL_PLAY = "M12.5 11.5L22 16.5L12.5 21.5Z"


def r(value: float, digits: int = 2) -> str:
    text = ("%.*f" % (digits, value)).rstrip("0").rstrip(".")
    return text if text not in ("", "-0") else "0"


def wordmark(text: str = "lerqio", tracking: float = -10) -> tuple:
    """Return (glyph paths, bbox, units_per_em) in font units."""
    font = TTFont(str(SERIF))
    cmap = font.getBestCmap()
    glyphs = font.getGlyphSet()
    upm = font["head"].unitsPerEm

    paths = []
    bounds = None
    x = 0.0
    for char in text:
        glyph = glyphs[cmap[ord(char)]]
        pen = SVGPathPen(glyphs)
        glyph.draw(pen)
        paths.append((x, pen.getCommands()))
        bounds_pen = BoundsPen(glyphs)
        glyph.draw(bounds_pen)
        if bounds_pen.bounds:
            x0, y0, x1, y1 = bounds_pen.bounds
            box = (x + x0, y0, x + x1, y1)
            if bounds is None:
                bounds = box
            else:
                bounds = (min(bounds[0], box[0]), min(bounds[1], box[1]),
                          max(bounds[2], box[2]), max(bounds[3], box[3]))
        x += glyph.width + tracking
    return paths, bounds, upm


WORDS, WORD_BOX, UPM = wordmark()


def word_group(color: str, scale: float, tx: float, ty: float) -> str:
    """Wordmark as outlines, baseline at ty, scaled from font units."""
    parts = []
    for offset, commands in WORDS:
        parts.append('<path transform="translate(%s 0)" d="%s"/>'
                     % (r(offset), commands))
    return ('<g transform="translate(%s %s) scale(%s %s)" fill="%s">%s</g>'
            % (r(tx), r(ty), r(scale, 5), r(-scale, 5), color, "".join(parts)))


def word_width(scale: float) -> float:
    return (WORD_BOX[2] - WORD_BOX[0]) * scale


def word_height(scale: float) -> float:
    return (WORD_BOX[3] - WORD_BOX[1]) * scale


def symbol(page: str, play: str, x: float = 0, y: float = 0,
           hole: bool = False) -> str:
    if hole:
        return ('<path transform="translate(%s %s)" fill="%s" fill-rule="evenodd" '
                'd="%s %s"/>' % (r(x), r(y), page, PAGE, PLAY))
    return ('<g transform="translate(%s %s)"><path fill="%s" d="%s"/>'
            '<path fill="%s" d="%s"/></g>'
            % (r(x), r(y), page, PAGE, play, PLAY))


def small_symbol(page: str, play: str, x: float = 0, y: float = 0,
                 hole: bool = False) -> str:
    if hole:
        return ('<path transform="translate(%s %s)" fill="%s" fill-rule="evenodd" '
                'd="%s %s"/>' % (r(x), r(y), page, SMALL_PAGE, SMALL_PLAY))
    return ('<g transform="translate(%s %s)"><path fill="%s" d="%s"/>'
            '<path fill="%s" d="%s"/></g>'
            % (r(x), r(y), page, SMALL_PAGE, play, SMALL_PLAY))


def document(width: float, height: float, body: str, title: str) -> str:
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %s %s" '
            'role="img" aria-label="%s"><title>%s</title>\n%s\n</svg>\n'
            % (r(width), r(height), title, title, body))


def horizontal(page: str, play: str, word: str, pad: float = 4,
               gap: float = 18, word_size: float = 44,
               plate: Optional[str] = None, hole: bool = False) -> Tuple[float, float, str]:
    scale = word_size / word_height(1.0)
    w = word_width(scale)
    width = pad * 2 + 64 + gap + w
    height = pad * 2 + 64
    baseline = pad + 32 + (WORD_BOX[1] + WORD_BOX[3]) / 2 * scale
    body = symbol(page, play, pad, pad, hole=hole)
    body += word_group(word, scale, pad + 64 + gap, baseline)
    if plate:
        frame = 18
        inner = ('<g transform="translate(%s %s)">%s</g>'
                 % (r(frame), r(frame), body))
        body = ('<rect width="%s" height="%s" rx="16" fill="%s"/>%s'
                % (r(width + frame * 2), r(height + frame * 2), plate, inner))
        width += frame * 2
        height += frame * 2
    return width, height, body


def stacked(page: str, play: str, word: str, hole: bool = False) -> Tuple[float, float, str]:
    pad = 4
    gap = 18
    scale = 42 / word_height(1.0)
    w = word_width(scale)
    width = max(64, w) + pad * 2
    height = pad * 2 + 64 + gap + word_height(scale)
    baseline = pad + 64 + gap + WORD_BOX[3] * scale
    body = symbol(page, play, (width - 64) / 2, pad, hole=hole)
    body += word_group(word, scale, (width - w) / 2, baseline)
    return width, height, body


def text_width(text: str, size: float, bold: bool = False,
               tracking: float = 0) -> float:
    font = ImageFont.truetype(str(LATO_BOLD if bold else LATO), int(size))
    if tracking:
        return sum(font.getlength(ch) for ch in text) + tracking * (len(text) - 1)
    return font.getlength(text)


def svg_text(x: float, y: float, text: str, size: float, fill: str,
             weight: str = "400", tracking: float = 0,
             anchor: str = "start") -> str:
    spacing = ' letter-spacing="%s"' % r(tracking) if tracking else ""
    return ('<text x="%s" y="%s" font-family="Lato, sans-serif" font-weight="%s" '
            'font-size="%s"%s text-anchor="%s" fill="%s">%s</text>'
            % (r(x), r(y), weight, r(size), spacing, anchor, fill, text))


def canvas(width: int, height: int, body: str, background: str) -> str:
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d">'
            '<rect width="%d" height="%d" fill="%s"/>%s</svg>'
            % (width, height, width, height, background, body))


def social_wide(width: int, height: int, symbol_size: int, word_size: int,
                tagline_size: int, label_size: int,
                background: str = PAPER, ink: str = INK,
                soft: str = INK_SOFT, accent: str = TERRACOTTA) -> str:
    """Symbol on the left, text block on the right, centred on the canvas."""
    scale = word_size / word_height(1.0)
    wm_w = word_width(scale)
    label_track = label_size * 0.22
    label_w = text_width(EYEBROW, label_size, bold=True, tracking=label_track)
    tagline_w = text_width(TAGLINE, tagline_size)
    text_w = max(wm_w, label_w, tagline_w)

    gap = round(symbol_size * 0.28)
    x = (width - (symbol_size + gap + text_w)) / 2

    label_h = label_size
    label_gap = label_size * 1.1
    tagline_gap = tagline_size * 1.05
    tagline_h = tagline_size * 0.78
    text_h = label_h + label_gap + word_size + tagline_gap + tagline_h
    top = (height - text_h) / 2

    label_baseline = top + label_size * 0.76
    wm_top = top + label_h + label_gap
    wm_baseline = wm_top + WORD_BOX[3] * scale
    wm_bottom = wm_baseline - WORD_BOX[1] * scale
    tagline_baseline = wm_bottom + tagline_gap + tagline_size * 0.76

    text_x = x + symbol_size + gap
    symbol_y = (top + top + text_h) / 2 - symbol_size / 2
    body = ('<g transform="translate(%s %s) scale(%s)">%s</g>'
            % (r(x), r(symbol_y), r(symbol_size / 64, 5),
               symbol(accent, background, hole=True)))
    body += word_group(ink, scale, text_x, wm_baseline)
    body += svg_text(text_x, label_baseline, EYEBROW, label_size, accent,
                     weight="700", tracking=label_track)
    body += svg_text(text_x, tagline_baseline, TAGLINE, tagline_size, soft)
    return canvas(width, height, body, background)


def social_centered(width: int, height: int, symbol_size: int, word_size: int,
                    tagline_size: int, label_size: int,
                    background: str = PAPER, ink: str = INK,
                    soft: str = INK_SOFT, accent: str = TERRACOTTA) -> str:
    """Stacked lockup centred on the canvas."""
    scale = word_size / word_height(1.0)
    wm_w = word_width(scale)
    label_track = label_size * 0.22
    label_gap_above = symbol_size * 0.2
    label_h = label_size
    label_gap = label_size * 1.15
    tagline_gap = tagline_size * 1.0
    tagline_h = tagline_size * 0.78
    block_h = (symbol_size + label_gap_above + label_h + label_gap + word_size
               + tagline_gap + tagline_h)
    top = (height - block_h) / 2

    symbol_x = (width - symbol_size) / 2
    label_top = top + symbol_size + label_gap_above
    label_baseline = label_top + label_size * 0.76
    wm_top = label_top + label_h + label_gap
    wm_baseline = wm_top + WORD_BOX[3] * scale
    wm_bottom = wm_baseline - WORD_BOX[1] * scale
    tagline_baseline = wm_bottom + tagline_gap + tagline_size * 0.76

    body = ('<g transform="translate(%s %s) scale(%s)">%s</g>'
            % (r(symbol_x), r(top), r(symbol_size / 64, 5),
               symbol(accent, background, hole=True)))
    body += word_group(ink, scale, (width - wm_w) / 2, wm_baseline)
    body += svg_text(width / 2, label_baseline, EYEBROW, label_size, accent,
                     weight="700", tracking=label_track, anchor="middle")
    body += svg_text(width / 2, tagline_baseline, TAGLINE, tagline_size, soft,
                     anchor="middle")
    return canvas(width, height, body, background)


def app_icon(body: str, size: int = 64, background: str = INK) -> str:
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d">'
            '<rect width="%d" height="%d" fill="%s"/>%s</svg>\n'
            % (size, size, size, size, background, body))


def favicon_svg() -> str:
    body = ('<rect width="32" height="32" rx="7" fill="%s"/>%s'
            % (INK, small_symbol(PAPER, TERRACOTTA, hole=False)))
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">%s</svg>\n'
            % body)


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def validate_svg(path: Path) -> None:
    root = ET.parse(str(path)).getroot()
    if root.tag != "{http://www.w3.org/2000/svg}svg":
        raise ValueError("%s is not an SVG document" % path)


def render(svg: str, out: Path, width: int, height: int) -> None:
    with tempfile.NamedTemporaryFile("w", suffix=".svg", delete=False) as handle:
        handle.write(svg)
        temp = Path(handle.name)
    try:
        subprocess.run(["rsvg-convert", "-w", str(width), "-h", str(height),
                        "-o", str(out), str(temp)], check=True)
    finally:
        temp.unlink(missing_ok=True)


def build_logos() -> None:
    # Primary mark: terracotta page with the play triangle cut out.
    w, h, body = horizontal(TERRACOTTA, PAPER, INK, hole=True)
    write(LOGO_DIR / "lerqio-logo.svg", document(w, h, body, "lerqio"))

    # Reverse mark for ink/dark surfaces: paper page, terracotta play.
    w, h, body = horizontal(PAPER, TERRACOTTA, PAPER)
    write(LOGO_DIR / "lerqio-logo-dark.svg", document(w, h, body, "lerqio"))

    # Primary mark on a paper plate, for backgrounds without paper contrast.
    w, h, body = horizontal(TERRACOTTA, PAPER, INK, plate=PAPER, hole=True)
    write(LOGO_DIR / "lerqio-logo-light.svg", document(w, h, body, "lerqio"))

    scale = 44 / word_height(1.0)
    baseline = 4 + 32 + (WORD_BOX[1] + WORD_BOX[3]) / 2 * scale
    mono_body = symbol(INK, INK, 4, 4, hole=True)
    mono_body += word_group(INK, scale, 4 + 64 + 18, baseline)
    mono_w = 4 * 2 + 64 + 18 + word_width(scale)
    write(LOGO_DIR / "lerqio-logo-mono.svg",
          document(mono_w, 72, mono_body, "lerqio"))

    w, h, body = stacked(TERRACOTTA, PAPER, INK, hole=True)
    write(LOGO_DIR / "lerqio-logo-stacked.svg", document(w, h, body, "lerqio"))

    write(LOGO_DIR / "lerqio-symbol.svg",
          document(64, 64, symbol(TERRACOTTA, PAPER, hole=True),
                   "lerqio symbol"))
    write(LOGO_DIR / "lerqio-symbol-dark.svg",
          document(64, 64, symbol(PAPER, TERRACOTTA), "lerqio symbol"))
    write(LOGO_DIR / "lerqio-symbol-mono.svg",
          document(64, 64, symbol(INK, INK, hole=True), "lerqio symbol"))
    write(LOGO_DIR / "lerqio-symbol-small.svg",
          document(32, 32, small_symbol(TERRACOTTA, PAPER, hole=True),
                   "lerqio symbol"))


def build_icons() -> None:
    favicon = favicon_svg()
    write(ICON_DIR / "favicon.svg", favicon)

    # On an Ink tile the reversed mark (Paper page, Terracotta play) has the
    # strongest contrast. On a Paper tile the primary mark is used.
    dark_icon = app_icon(symbol(PAPER, TERRACOTTA))
    light_icon = app_icon(symbol(TERRACOTTA, PAPER), background=PAPER)
    write(ICON_DIR / "icon.svg", dark_icon)
    write(ICON_DIR / "icon-light.svg", light_icon)

    sizes = {
        "icon-192.png": (dark_icon, 192),
        "icon-512.png": (dark_icon, 512),
        "icon-light-192.png": (light_icon, 192),
        "icon-light-512.png": (light_icon, 512),
        "apple-touch-icon.png": (dark_icon, 180),
    }
    for name, (svg, size) in sizes.items():
        render(svg, ICON_DIR / name, size, size)

    render(app_icon(symbol(PAPER, TERRACOTTA)),
           SOCIAL_DIR / "avatar-512.png", 512, 512)

    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / "favicon.png"
        render(favicon, source, 256, 256)
        image = Image.open(source).convert("RGBA")
        image.save(ICON_DIR / "favicon.ico", format="ICO",
                   sizes=[(16, 16), (32, 32), (48, 48), (64, 64)])


def build_social() -> None:
    github = social_wide(1280, 640, 224, 140, 32, 18)
    render(github, SOCIAL_DIR / "github-social-preview.png", 1280, 640)

    og = social_wide(1200, 630, 212, 132, 30, 17)
    render(og, SOCIAL_DIR / "og-image.png", 1200, 630)

    cover = social_centered(1600, 900, 240, 140, 36, 20)
    render(cover, SOCIAL_DIR / "brand-cover.png", 1600, 900)


def copy_runtime() -> None:
    """Copy the assets the web app serves into web/."""
    runtime = {
        "favicon.svg": ICON_DIR / "favicon.svg",
        "favicon.ico": ICON_DIR / "favicon.ico",
        "apple-touch-icon.png": ICON_DIR / "apple-touch-icon.png",
        "icon-192.png": ICON_DIR / "icon-192.png",
        "icon-512.png": ICON_DIR / "icon-512.png",
        "icon.svg": ICON_DIR / "icon.svg",
    }
    for name, source in runtime.items():
        shutil.copyfile(source, RUNTIME_DIR / name)


def main() -> None:
    for folder in (LOGO_DIR, ICON_DIR, SOCIAL_DIR):
        folder.mkdir(parents=True, exist_ok=True)
    build_logos()
    build_icons()
    build_social()
    for svg in list(LOGO_DIR.glob("*.svg")) + list(ICON_DIR.glob("*.svg")):
        validate_svg(svg)
    copy_runtime()
    print("wrote brand assets under %s" % BRAND)


if __name__ == "__main__":
    main()
