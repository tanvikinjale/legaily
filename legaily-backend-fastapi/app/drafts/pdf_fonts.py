"""Fonts for the PDF export.

The PDF's built-in Times has no rupee sign and no Indian scripts, and prints
a black box for each. Characters it lacks go to a bundled Noto font (SIL Open
Font License, fonts/OFL-Noto.txt). Indian scripts also need shaping (joining
letters, moving vowel signs), which reportlab does through uharfbuzz.
"""
import re
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import uharfbuzz  # noqa: F401  Without it reportlab skips shaping and says nothing.
from reportlab.lib.fonts import addMapping
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont, makeShapedFragWord, shapeFragWord
from reportlab.platypus import paragraph as rl_paragraph

FONT_DIR = Path(__file__).parent / "fonts"
FONT_NAMES = (
    "NotoSerif",  # first: the rupee sign and other symbols
    "NotoSerifDevanagari",
    "NotoSerifBengali",
    "NotoSerifGujarati",
    "NotoSerifGurmukhi",
    "NotoSerifKannada",
    "NotoSerifMalayalam",
    "NotoSansOriya",
    "NotoSerifTamil",
    "NotoSerifTelugu",
)
# Zero-width space, direction marks and byte-order mark: nothing to draw.
# The joiners (200C, 200D) are kept, because they change how letters join.
INVISIBLE = re.compile("[\u200b\u200e\u200f\ufeff]")


def _shape_word(word):
    """ReportLab shapes a whole word with its first letter's font, so
    "(धारा" or a half-bold word comes out broken. Shape each font's part of
    the word by itself. A word is [width, (style, text), ...]."""
    parts: List[List] = []
    for item in word[1:]:
        if parts and parts[-1][-1][0].fontName == item[0].fontName:
            parts[-1].append(item)
        else:
            parts.append([item])
    if len(parts) < 2:
        return shapeFragWord(word)
    shaped = []
    for part in parts:
        width = sum(pdfmetrics.stringWidth(text, f.fontName, f.fontSize) for f, text in part)
        shaped.append(shapeFragWord([width, *part]))
    return makeShapedFragWord(word)(
        [sum(part[0] for part in shaped)] + [item for part in shaped for item in part[1:]]
    )


rl_paragraph.shapeFragWord = _shape_word
# ReportLab only shapes a paragraph if its base font says it can be. Times
# itself is left as it is.
pdfmetrics.getFont("Times-Roman").shapable = True


@lru_cache(maxsize=1)
def coverage() -> Dict[str, frozenset]:
    """Register the fonts once. Returns the characters each one has."""
    coverage = {}
    for name in FONT_NAMES:
        regular = TTFont(name, str(FONT_DIR / f"{name}-Regular.ttf"), shapable=True)
        bold = TTFont(f"{name}-Bold", str(FONT_DIR / f"{name}-Bold.ttf"), shapable=True)
        pdfmetrics.registerFont(regular)
        pdfmetrics.registerFont(bold)
        for italic in (0, 1):
            addMapping(name, 0, italic, name)
            addMapping(name, 1, italic, f"{name}-Bold")
        coverage[name] = frozenset(regular.face.charToGlyph)
    return coverage


def _in_times(char: str) -> bool:
    try:
        char.encode("cp1252")
        return True
    except UnicodeEncodeError:
        return False


def split_by_font(text: str) -> Tuple[List[Tuple[Optional[str], str]], List[str]]:
    """Cut text into (font, piece), where None is the document's own Times.
    Also returns the characters no font has."""
    pieces: List[List] = []
    missing: List[str] = []
    font: Optional[str] = None
    for char in text:
        if _in_times(char):
            font = None
        else:
            fonts = coverage()
            # Stay in the same font if it has the character, so signs shared
            # between scripts don't cut a word in two.
            if font is None or ord(char) not in fonts[font]:
                font = next((name for name in FONT_NAMES if ord(char) in fonts[name]), None)
                if font is None:
                    missing.append(char)
        if pieces and pieces[-1][0] == font:
            pieces[-1][1] += char
        else:
            pieces.append([font, char])
    return [(name, piece) for name, piece in pieces], missing
