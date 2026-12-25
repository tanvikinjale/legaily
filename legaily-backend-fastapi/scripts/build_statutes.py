"""Build app/genai/statutes.json: every section of the new criminal codes,
from the Acts as published in the Gazette of India.

    python -m scripts.build_statutes [folder with 250883.pdf and 250884.pdf]

Rarely needed: the result is committed. The PDFs are checked against known
hashes, so a changed file stops the build instead of changing the law quietly.
The text is as enacted on 25 December 2023; later amendments are NOT in it.
"""
import hashlib
import io
import json
import re
import sys
from pathlib import Path

import requests
from pypdf import PdfReader

OUT = Path(__file__).resolve().parents[1] / "app" / "genai" / "statutes.json"

# The same files, byte for byte (the hashes prove it). Python can't verify the
# Gazette site's certificate: it leaves out part of its chain.
PRS = "https://prsindia.org/files/bills_acts/bills_parliament/2023/"

ACTS = {
    "BNS": {
        "name": "Bharatiya Nyaya Sanhita, 2023",
        "url": "https://egazette.gov.in/WriteReadData/2023/250883.pdf",
        "download": PRS + "The%20Bharatiya%20Nyaya%20Sanhita,%202023.pdf",
        "sha256": "67c92f7869420685e6cdc29b1bdde19fff91312b10241b3ed3e1163c5399600b",
        "sections": 358,
    },
    "BNSS": {
        "name": "Bharatiya Nagarik Suraksha Sanhita, 2023",
        "url": "https://egazette.gov.in/WriteReadData/2023/250884.pdf",
        "download": PRS + "The%20Bharatiya%20Nagarik%20Suraksha%20Sanhita,%202023.pdf",
        "sha256": "5e60e2afe30d0fe7eca4f8126301146b76c86a444e690581f81eb564843517fe",
        "sections": 531,
    },
}

BODY_LEFT, BODY_RIGHT = 112, 480  # Points. Headings are printed outside these.
PAGE_TOP = 762  # Running header above this.


def lines_of(page):
    """[(y, x, size, text)] top to bottom, fragments on one line joined."""
    bits = []

    def visit(text, cm, tm, _font, size):
        x, y = tm[4] * cm[0] + cm[4], tm[5] * cm[3] + cm[5]
        if text.strip() and 0 < y < PAGE_TOP:
            bits.append((y, x, size * abs(tm[0]), text.replace("\n", "")))

    page.extract_text(visitor_text=visit)
    rows = []
    for y, x, size, text in bits:
        zone = "body" if BODY_LEFT <= x < BODY_RIGHT else "margin"
        for row in rows:
            if row["zone"] == zone and abs(row["y"] - y) < 3 and (zone == "body" or abs(row["x"] - x) < 90):
                row["bits"].append((x, text))
                break
        else:
            rows.append({"y": y, "x": x, "size": size, "zone": zone, "bits": [(x, text)]})
    for row in rows:
        row["bits"].sort(key=lambda b: b[0])
        row["x"] = row["bits"][0][0]
        row["text"] = re.sub(r"\s+", " ", "".join(t for _, t in row["bits"])).strip()
    return sorted(rows, key=lambda r: -r["y"])


def parse(pdf: bytes, act: dict) -> list:
    sections, chapter, started = [], "", False
    for number, page in enumerate(PdfReader(io.BytesIO(pdf)).pages, 1):
        rows = lines_of(page)
        starts = []
        for row in rows:
            if row["zone"] != "body":
                continue
            text = row["text"]
            if text.startswith("CHAPTER I"):
                started = True
            if not started:
                continue
            if re.match(r"THE FIRST SCHEDULE", text):
                add_headings(rows, starts)
                return sections
            if re.fullmatch(r"_+", text):
                continue
            begins = re.match(r"(\d+)\s*\.\s*(.*)", text)
            if begins and int(begins[1]) == len(sections) + 1 and row["x"] > 130:
                sections.append({"number": begins[1], "heading": "", "page": number, "lines": [{"x": 142, "text": begins[2]}]})
                starts.append((row["y"], sections[-1]))
            elif sections:
                sections[-1]["lines"].append(row)
        add_headings(rows, starts)
        if len(sections) == act["sections"] and re.search(r"Secretary to the Govt", page.extract_text()):
            break
    return sections


def add_headings(rows, starts):
    """Match the margin headings on a page to the sections that start on it.
    Each heading ends with a full stop and begins level with its section, but
    a line or so higher where the one before it leaves too little room."""
    blocks = []
    for row in rows:
        text = row["text"]
        if row["zone"] != "margin" or row["size"] > 9 or re.fullmatch(r"\d+ of \d{4}\.?", text):
            continue
        if text.startswith("UPLOADED BY"):
            break
        if blocks and not blocks[-1]["text"].endswith(".") and blocks[-1]["y"] - row["y"] < 14:
            blocks[-1]["text"] += " " + text
            blocks[-1]["y"] = row["y"]
        else:
            blocks.append({"top": row["y"], "y": row["y"], "text": text})
    if len(blocks) == len(starts):
        for block, (_, section) in zip(blocks, starts):
            section["heading"] = block["text"]
        return
    for block in blocks:
        if starts:
            _, section = min(starts, key=lambda s: abs(s[0] - block["top"]))
            section["heading"] = f"{section['heading']} {block['text']}".strip()


def tidy(lines: list) -> str:
    """Join printed lines into paragraphs, without the chapter titles that
    follow a chapter's last section."""
    texts = [line["text"] for line in lines]
    # The printer's note after the last section, or the next chapter's title.
    ends = re.compile(r"————|CHAPTER [IVXL]+$")
    end = next((i for i, t in enumerate(texts) if ends.match(t)), len(texts))
    lines = lines[:end]
    while lines and not re.search(r"[.:;”’]$", lines[-1]["text"]):
        lines = lines[:-1]
    paragraphs = []
    for line in lines:
        # New sub-sections, clauses, illustrations and provisos are indented.
        if paragraphs and not re.match(r"\(\w{1,4}\)|Provided|Explanation|Illustration|Exception", line["text"]):
            paragraphs[-1] += " " + line["text"]
        else:
            paragraphs.append(line["text"])
    return "\n".join(re.sub(r"\s+", " ", p) for p in paragraphs)


def main() -> None:
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    out = {}
    for code, act in ACTS.items():
        name = act["url"].rsplit("/", 1)[1]
        pdf = (folder / name).read_bytes() if folder else requests.get(act["download"], timeout=120).content
        if hashlib.sha256(pdf).hexdigest() != act["sha256"]:
            sys.exit(f"{code}: this is not the PDF the build was checked against.")
        sections = parse(pdf, act)
        if len(sections) != act["sections"]:
            sys.exit(f"{code}: found {len(sections)} of {act['sections']} sections.")
        for section in sections:
            section["text"] = tidy(section.pop("lines"))
            if not section["heading"].endswith(".") or not section["text"].endswith((".", "”", "’")):
                sys.exit(f"{code} {section['number']}: the heading or text looks cut off.")
        out[code] = {"name": act["name"], "source": act["url"], "sections": sections}
        print(f"{code}: {len(sections)} sections")
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
