"""Text fonts a device can use, and the size each is drawn at.

Pixel fonts only look sharp at sizes where one font pixel is a whole number of
LEDs, so every font lists those sizes; the size used is the largest of them that
fits the space. Fonts without a pixel grid (Rain DRM3) can use any size.
"""
from __future__ import annotations

import functools
import os
from dataclasses import dataclass

_BUNDLED = os.path.join(os.path.dirname(__file__), "fonts")

# Glyphs that set how tall a font's ink gets: accented capitals and descenders,
# and the same without accents (accents may be clipped when nothing else fits).
_INK_FULL = "ÄÅÉgjpqy"
_INK_CORE = "Hgjpqy"
_INK_WIDE = "MW@m"
# Text mode sends every character as a bitmap of 16x32 pixels, or 8x16 when every
# character of the message fits that (the library decides per message).
TEXT_CELL = (16, 32)
# 16x16 displays fail on 16x32 characters, so text there must fit the 8x16 cell.
SMALL_TEXT_CELL = (8, 16)
# Sizes tried for fonts without a pixel grid, and as the last resort for others.
_ANY_SIZE = range(4, 65)


@dataclass(frozen=True)
class Face:
    """A font file at one size; px is the LED width of one font pixel."""

    path: str
    size: int
    px: int


def _library(name: str) -> str:
    """Path of a font that ships with the idotmatrix library."""
    import idotmatrix

    return os.path.join(os.path.dirname(idotmatrix.__file__), "fonts", name)


def _scaled(path: str, unit: int) -> tuple[Face, ...]:
    """Sharp sizes of a pixel font designed on a grid of ``unit`` pixels."""
    return tuple(Face(path, unit * k, k) for k in range(1, 9))


def _faces(name: str) -> tuple[Face, ...]:
    if name == "Press Start 2P":
        return _scaled(_library("16-PressStart2P-Regular.ttf"), 8)
    if name == "Tiny5":
        return _scaled(os.path.join(_BUNDLED, "Tiny5-Regular.ttf"), 8)
    if name == "Cozette":
        return _scaled(os.path.join(_BUNDLED, "CozetteVector.ttf"), 13)
    if name == "Spleen":
        # A hand-drawn bitmap per size; 5x8 covers ASCII only.
        return tuple(
            Face(os.path.join(_BUNDLED, f"spleen-{w}x{h}.{ext}"), h, 2 if h >= 24 else 1)
            for w, h, ext in ((5, 8, "otb"), (6, 12, "otf"), (8, 16, "otf"), (12, 24, "otf"), (16, 32, "otf"))
        )
    path = _library("Rain-DRM3.otf")
    return tuple(Face(path, size, max(1, round(size / 12))) for size in _ANY_SIZE)


FONTS = ("Press Start 2P", "Tiny5", "Cozette", "Rain DRM3", "Spleen")
DEFAULT_FONT = FONTS[0]

# Characters Press Start 2P lacks, replaced by their closest look-alikes.
SUBSTITUTES = str.maketrans({"Ș": "Ş", "ș": "ş", "Ț": "Ţ", "ț": "ţ", "ẞ": "SS"})


@functools.lru_cache(maxsize=64)
def load(face: Face):
    """The Pillow font for a face."""
    from PIL import ImageFont

    return ImageFont.truetype(face.path, face.size)


def _box(face: Face, text: str) -> tuple[int, int, int, int]:
    from PIL import Image, ImageDraw

    return ImageDraw.Draw(Image.new("1", (1, 1))).textbbox((0, 0), text, font=load(face))


def _ink(face: Face, char: str) -> bytes:
    from PIL import Image, ImageDraw

    image = Image.new("1", (64, 64))
    ImageDraw.Draw(image).text((0, 0), char, fill=1, font=load(face))
    return image.tobytes()


def _has_glyphs(face: Face, text: str) -> bool:
    """Whether the face draws every visible character of ``text`` itself.

    A missing character is drawn as the font's fallback glyph (a box, or nothing),
    which is what a private-use code point that no font has looks like.
    """
    missing = _ink(face, "\U0010fffd")
    return all(_ink(face, c) != missing for c in set(text) if not c.isspace())


def _height(face: Face, text: str) -> int:
    box = _box(face, text)
    return box[3] - box[1]


@functools.lru_cache(maxsize=64)
def strip_face(name: str, height: int) -> tuple[Face, int]:
    """Face for a text strip ``height`` pixels tall, and the y to draw it at.

    Prefers the largest sharp size that fits accents and descenders, then one where
    only accents get clipped, then any size that fits.
    """
    faces = _faces(name if name in FONTS else DEFAULT_FONT)
    for ref in (_INK_FULL, _INK_CORE):
        fitting = [f for f in faces if _height(f, ref) <= height]
        if fitting:
            face = fitting[-1]
            break
    else:
        path = faces[0].path
        fitting = [Face(path, s, 1) for s in _ANY_SIZE if _height(Face(path, s, 1), _INK_FULL) <= height]
        face, ref = (fitting[-1] if fitting else Face(path, _ANY_SIZE[0], 1)), _INK_FULL
    # Centre the reference ink; the same y for every glyph keeps a common baseline.
    box = _box(face, ref)
    return face, (height - (box[3] - box[1])) // 2 - box[1]


@functools.lru_cache(maxsize=64)
def text_mode_face(name: str, font_size: int, cell: tuple[int, int] = TEXT_CELL, text: str = "") -> Face:
    """Face for the device's text mode: the largest sharp size up to ``font_size``
    whose glyphs fit the device's character cell.

    Rain DRM3 has no pixel grid and is used at exactly ``font_size``, as before fonts
    were selectable. In the small 8x16 cell every glyph of ``text`` must fit too,
    measured the way the library does, or it would switch to 16x32 characters.
    """
    if cell == SMALL_TEXT_CELL:
        return _small_cell_face(name, font_size, text)
    if name == "Rain DRM3":
        return Face(_library("Rain-DRM3.otf"), font_size, 1)
    faces = [
        f for f in _faces(name if name in FONTS else DEFAULT_FONT)
        if max(_box(f, c)[2] for c in _INK_WIDE) <= cell[0] and _height(f, _INK_FULL) <= cell[1]
    ]
    fitting = [f for f in faces if f.size <= font_size]
    return fitting[-1] if fitting else faces[0]


def _small_cell_face(name: str, font_size: int, text: str) -> Face:
    chars = set(_INK_FULL + _INK_WIDE + text)

    def fits(face: Face) -> bool:
        return all(
            box[2] <= SMALL_TEXT_CELL[0] and box[3] <= SMALL_TEXT_CELL[1]
            for box in (_box(face, c) for c in chars)
        )

    faces = _faces(name if name in FONTS else DEFAULT_FONT)
    fitting = [f for f in faces if fits(f)]
    smaller = [f for f in fitting if f.size <= font_size]
    if smaller:
        if _has_glyphs(smaller[-1], text):
            return smaller[-1]
        # A size that can draw the message beats the exact size: Spleen 5x8 is
        # ASCII only, so umlauts at a small font size take its 6x12 face instead.
        drawable = [f for f in fitting if _has_glyphs(f, text)]
        if drawable:
            drawable_smaller = [f for f in drawable if f.size <= font_size]
            return drawable_smaller[-1] if drawable_smaller else drawable[0]
        return smaller[-1]
    # Nothing sharp fits (Rain DRM3, or very wide glyphs in the message): the
    # largest size of the font that fits, however it looks.
    path = faces[0].path
    for size in reversed(range(_ANY_SIZE[0], min(font_size, _ANY_SIZE[-1]) + 1)):
        face = Face(path, size, 1)
        if fits(face):
            return face
    return Face(path, _ANY_SIZE[0], 1)
