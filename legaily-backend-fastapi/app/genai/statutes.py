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

from app.genai.schemas import CitedSection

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
    ("BNSS", r"(?i:Bharatiya Nagarik Suraksha Sanhita|\bB\.?N\.?S\.?S\b\.?)|भारतीय नागरिक सुरक्षा संहिता|बीएनएसएस"),
    ("BNS", r"(?i:Bharatiya Nyaya Sanhita|\bB\.?N\.?S\b\.?)|भारतीय न्याय संहिता|बीएनएस"),
    ("BSA", r"(?i:Bharatiya Sakshya Adhiniyam|\bB\.?S\.?A\b\.?)"),
    ("CrPC", r"(?i:Code of Criminal Procedure|Criminal Procedure Code|\bCr\.?\s?P\.?C\b\.?)|दंड प्रक्रिया संहिता|सीआरपीसी"),
    ("IPC", r"(?i:Indian Penal Code|Penal Code|\bI\.?P\.?C\b\.?)|भारतीय दंड संहिता|आईपीसी"),
    ("other", r"Constitution|[A-Z]\w+ (?:[A-Z]\w+ |of |and |the )*(?:Act|Code|Sanhita|Adhiniyam)\b|[A-Z]{2,} Act\b"),
]


def _code_pattern(prefix: str) -> str:
    return "|".join(f"(?P<{prefix}{name}>{pattern})" for name, pattern in _CODES)


_YEAR = r"(?:,?\s*(?:1860|1973|2023))?"
# An Act's name before its section, which can be given both ways:
# "भारतीय नागरिक सुरक्षा संहिता, 2023 (BNSS) की धारा 173". Only the same Act's
# other name is skipped in the brackets.
_ACT_FIRST = "|".join(
    rf"(?P<b_{name}>(?:{pattern}){_YEAR}(?:\s*\(\s*(?:{pattern}){_YEAR}\s*\))?{_YEAR})"
    for name, pattern in _CODES[:-1]
)

# At most four digits would let "BNS 2023" through, and no Act here has 1,000.
_NUMBER = r"(?<!\d)\d{1,3}(?!\d)(?:[A-Z]{1,2}\b)?(?:\s?\(\w{1,4}\))*"
_NUMBERS = rf"{_NUMBER}(?:\s*(?:,\s*and|,\s*or|,|and|or|read with|r/w|to|/|&|और|या|व)\s*(?:[Ss]ections?\s+)?{_NUMBER})*"
_SECTIONS = r"(?:(?i:\bsections?|\bsecs?\b\.?|\bu/s\.?)|\b[Ss]s?\.|धारा(?:ओं|एं|एँ)?|कलम)"
_REFERENCE = re.compile(
    # "BNS Section 302", "BNSS 528", "BNS, 2023 (Section 318)", "BNS की धारा 318"
    rf"(?:{_ACT_FIRST})"
    rf"(?:[\s,(]*(?:की|के|का|च्या|चे)?\s*(?:तहत|अंतर्गत|अनुसार)?\s*{_SECTIONS}\s*|\s+)(?P<n1>{_NUMBERS})"
    # "Sections 101 and 103 of the BNS", "Section 482 CrPC", "Section 302"
    rf"|{_SECTIONS}\s*(?P<n2>{_NUMBERS})(?:\s*(?:,|of|under|in)?\s*(?:the\s+)?(?:former |old |new |repealed )*(?:{_code_pattern('a_')}))?"
)
_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def mentions(text: str) -> List[Mention]:
    """Every section referred to, once each, in order."""
    found = []
    for match in _REFERENCE.finditer(text.translate(_DIGITS)):
        code = next((name[2:] for name, value in match.groupdict().items() if value and name[1] == "_"), "")
        numbers = re.sub(r"\(\w{1,4}\)", "", match["n1"] or match["n2"])
        found += [Mention(code, number) for number in re.findall(r"\d+(?:[A-Z]{1,2}\b)?", numbers)]
    return list(dict.fromkeys(found))


def cited(*texts: str) -> List[CitedSection]:
    """What the Acts say at each BNS or BNSS section the bot named. A number
    that is in neither Act comes back with no heading, so the page can warn."""
    result = []
    for code, number in mentions("\n".join(texts)):
        if covers(code):
            found = section(code, number)
            result.append(
                CitedSection(**found._asdict()) if found else CitedSection(code=code, number=number)
            )
    return result


@lru_cache(maxsize=1)
def headings() -> str:
    """Every section's number and heading, for the bot to pick numbers from."""
    lines = []
    for code, act in (("BNS", "Bharatiya Nyaya Sanhita"), ("BNSS", "Bharatiya Nagarik Suraksha Sanhita")):
        lines.append(f"SECTIONS OF THE {code} ({act}, 2023), as enacted")
        lines += [f"{s.number} {s.heading}" for (c, _), s in _sections().items() if c == code]
    return "\n".join(lines)


# The old codes' numbers were reused by these, for different things.
_REPLACED_BY = {"IPC": "BNS", "CrPC": "BNSS"}
# About 6,000 tokens. The longest section (definitions) alone is 12,600.
MAX_PROMPT_CHARS = 24_000


def as_prompt(message: str, last_reply: str = "") -> str:
    """The official text of the sections the user names, and of those in the
    reply they are answering, so "explain that section" works. "" if none."""
    entries = []
    asked = mentions(message)
    for code, number in asked:
        if code in _REPLACED_BY:
            new = _REPLACED_BY[code]
            same = section(new, number)
            entries.append(
                f"The person named Section {number} of the {code}, whose text is not here. "
                + (f"The same number in the {new} is a different provision: {same.heading}."
                   if same else f"The {new} has no Section {number}.")
            )
        elif covers(code):
            entries.append(_entry(code, number))
        elif not code and (section("BNS", number) or section("BNSS", number)):
            entries.append(f"The person did not say which Act Section {number} is in. It may be another one.")
            entries += [_entry(c, number) for c in ("BNS", "BNSS") if section(c, number)]
    entries += [_entry(*m) for m in mentions(last_reply) if m not in asked and section(*m)]

    kept, size = [], 0
    for entry in dict.fromkeys(entries):
        size += len(entry)
        if size > MAX_PROMPT_CHARS:
            break
        kept.append(entry)
    if not kept:
        return ""
    return "OFFICIAL TEXT (from the Gazette of India, as enacted in December 2023)\n\n" + "\n\n".join(kept)


def _entry(code: str, number: str) -> str:
    found = section(code, number)
    if not found:
        return f"The {code} has no Section {number}."
    note = f"\nNote: {found.note}" if found.note else ""
    return f"Section {number} of the {code}: {found.heading}\n{found.text}{note}"
