"""The text of the new criminal codes, and the sections a text refers to.

statutes.json is built from the Gazette of India by scripts/build_statutes.py.
It is the law as enacted in December 2023: later amendments, including any made
by a state, are not in it. Use it to show what a section says, not to claim
it is still current.

Only the BNS and BNSS are here. A section of any other Act, the old codes
included, is reported with no text: that means "not checked", never "wrong".
"""
import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, NamedTuple, Optional

# Parts of the Acts that were not brought into force on 1 July 2024.
NOTES = {
    ("BNS", "106"): "Sub-section (2), on hit and run, was held back when the rest of the Act came "
    "into force on 1 July 2024. Check whether it has been brought into force since.",
}


class Section(NamedTuple):
    code: str
    number: str
    heading: str
    text: str
    page: int
    source: str
    note: str = ""


class Mention(NamedTuple):
    code: str  # "BNS", "BNSS", another Act's short name, or "" when not stated.
    number: str  # Without sub-sections: "318" for "Section 318(4)".


@lru_cache(maxsize=1)
def _sections() -> Dict[tuple, Section]:
    acts = json.loads((Path(__file__).with_name("statutes.json")).read_text(encoding="utf-8"))
    return {
        (code, s["number"]): Section(
            code, s["number"], s["heading"].rstrip("."), s["text"], s["page"], act["source"],
            NOTES.get((code, s["number"]), ""),
        )
        for code, act in acts.items()
        for s in act["sections"]
    }


def covers(code: str) -> bool:
    return any(c == code for c, _ in _sections())


def section(code: str, number: str) -> Optional[Section]:
    return _sections().get((code, number))


# Longest first, so "BNSS" is not read as "BNS". The old codes and the common
# Acts are here so that "Section 138 of the NI Act and Section 318 of the BNS"
# gives each number to the right one.
_CODES = [
    ("BNSS", r"Bharatiya Nagarik Suraksha Sanhita|B\.?N\.?S\.?S\b\.?"),
    ("BNS", r"Bharatiya Nyaya Sanhita|B\.?N\.?S\b\.?"),
    ("BSA", r"Bharatiya Sakshya Adhiniyam|B\.?S\.?A\b\.?"),
    ("CrPC", r"Code of Criminal Procedure|Criminal Procedure Code|Cr\.?\s?P\.?C\b\.?"),
    ("IPC", r"Indian Penal Code|Penal Code|I\.?P\.?C\b\.?"),
    ("other", r"Constitution|[A-Z]\w+ (?:[A-Z]\w+ |of |and |the )*(?:Act|Code|Sanhita|Adhiniyam)\b|[A-Z]{2,} Act\b"),
]
_CODE = "|".join(f"(?P<{name}>{pattern})" for name, pattern in _CODES)
_NUMBER = r"\d+[A-Z]{0,2}\b(?:\s?\(\w{1,4}\))*"
_NUMBERS = rf"{_NUMBER}(?:\s*(?:,\s*and|,\s*or|,|and|or|read with|r/w|to|/|&)\s*(?:[Ss]ections?\s+)?{_NUMBER})*"
_SECTIONS = r"(?:[Ss]ections?|[Ss]ecs?\.|[Ss]s?\.|SECTIONS?|धारा)"
_REFERENCE = re.compile(
    # "BNS Section 302", "BNSS 528"
    rf"(?P<before>\b(?:BNSS|BNS|BSA|IPC|CrPC))\s+(?:{_SECTIONS}\s*)?(?P<n1>{_NUMBERS})"
    # "Sections 101 and 103 of the BNS", "Section 482 CrPC", "Section 302"
    rf"|{_SECTIONS}\s*(?P<n2>{_NUMBERS})(?:\s*(?:,|of|under|in)?\s*(?:the\s+)?(?:former |old |new |repealed )*(?:{_CODE}))?"
)


def mentions(text: str) -> List[Mention]:
    """Every section referred to, once each, in order."""
    found = []
    for match in _REFERENCE.finditer(text):
        code = match["before"] or next((name for name, _ in _CODES if match[name]), "")
        for number in re.findall(r"\d+[A-Z]{0,2}\b(?=(?:\s?\(\w{1,4}\))*)", re.sub(r"\(\w{1,4}\)", "", match["n1"] or match["n2"])):
            found.append(Mention(code, number))
    return list(dict.fromkeys(found))
