"""Draft template business logic — migrated from
legaily-backend-node/controllers/draftController.js (see migration/plan.md §4).

Uses the same Firebase Storage `templates/` prefix Node used for
list_templates/fetch_template, and activates the Firestore persistence
save_draft's Node counterpart had written but commented out (see
migration/node-backend-inventory.md and the note in app/drafts/router.py).
"""
import io
import logging
import re
import threading
import time
from pathlib import Path
from datetime import datetime, timezone
from typing import List, Optional, Tuple
from xml.sax.saxutils import escape

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from google.cloud import firestore
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph as PdfParagraph
from reportlab.platypus import SimpleDocTemplate, Table

from app.core.errors import ApiError
from app.core.firebase import get_bucket, get_firestore_client
from app.drafts import pdf_fonts
from app.drafts.templates import COMMON_TEMPLATES

logger = logging.getLogger(__name__)


class ConvertFileError(Exception):
    """convertFile's error responses are plain text in Node
    (`res.status(...).send("...")`), not JSON — so this is a distinct type
    from ApiError, handled in app/drafts/router.py with a PlainTextResponse
    instead of going through app/main.py's ApiError -> JSON handler."""

    def __init__(self, status_code: int, message: str):
        self.status_code = status_code
        self.message = message
        super().__init__(message)


# --- templates ----------------------------------------------------------

TEMPLATE_PREFIX = "templates/"


def list_templates() -> List[dict]:
    try:
        blobs = get_bucket().list_blobs(prefix=TEMPLATE_PREFIX)
        result = []
        for blob in blobs:
            if blob.name.endswith("/"):
                continue  # skip folder-placeholder objects
            # path.basename(name, path.extname(name)) in Node == Path.stem here
            name = Path(blob.name).stem
            result.append({"name": name, "file": blob.name[len(TEMPLATE_PREFIX):]})
        return result
    except Exception as exc:
        raise ApiError(500, "Error fetching template names") from exc


def fetch_template(file: str) -> str:
    """Read one file from the bucket's templates/ folder.

    Takes a file name, never a URL: this used to GET whatever URL the caller
    supplied, which let anyone use the server to reach internal addresses.
    """
    if not file:
        raise ApiError(400, "Template file is required")
    try:
        # Object names are literal in Cloud Storage, so "../" cannot climb
        # out of the prefix.
        blob = get_bucket().get_blob(f"{TEMPLATE_PREFIX}{file}")
        content = None if blob is None else blob.download_as_bytes()
    except Exception as exc:
        raise ApiError(500, "Error fetching template content") from exc
    if content is None:
        raise ApiError(404, "Template not found")
    return content.decode("utf-8", errors="replace")


# --- convertFile ----------------------------------------------------------

_SOFT_HYPHEN = chr(0x00AD)
_NON_BREAKING_HYPHEN = chr(0x2011)


def _clean_content(content: str) -> str:
    """Port of convertFile's PDF-branch cleanup: strip soft hyphens and
    non-breaking hyphens, normalize line endings to \\n. Uses chr(0x00AD)/
    chr(0x2011) rather than embedding the literal (invisible) characters
    in source, so the strip targets are unambiguous on inspection."""
    content = content.replace(_SOFT_HYPHEN, "").replace(_NON_BREAKING_HYPHEN, "")
    content = content.replace("\r\n", "\n").replace("\r", "\n")
    return content.strip()


# "______" is a blank to fill in and "=====" a ruled line, so three or more in
# a row are text, not markers.
_MARKERS = re.compile(r"_{3,}|={3,}|\*\*|__|==")


def _parse_formatted_content(content: str) -> List[dict]:
    """Read **bold**, __underline__ and ==centre markers, line by line, for
    both exports. Bold and underline can be combined.

    A line is centred if it has a centre marker anywhere, so ==TITLE and
    ==TITLE== are the same. (The Node original deleted the text inside a
    closed pair; see CLAUDE.md.)
    """
    paragraphs = []
    for line in content.split("\n"):
        runs: List[dict] = []
        style = {"bold": False, "underline": False}
        centred = False

        def add(text: str) -> None:
            if not text:
                return
            marks = {name: True for name, on in style.items() if on}
            if runs and {k: v for k, v in runs[-1].items() if k != "text"} == marks:
                runs[-1]["text"] += text
            else:
                runs.append({"text": text, **marks})

        position = 0
        for match in _MARKERS.finditer(line):
            add(line[position : match.start()])
            position = match.end()
            marker = match.group()
            if marker == "**":
                style["bold"] = not style["bold"]
            elif marker == "__":
                style["underline"] = not style["underline"]
            elif marker == "==":
                centred = True
            else:
                add(marker)
        add(line[position:])

        paragraphs.append({"runs": runs, "alignment": "center" if centred else "left"})
    return paragraphs


# Templates push signatures and "... Petitioner" to the right with a long run
# of spaces. That only lines up in the editor's fixed-width font, so the
# exports put what follows the gap at the right margin instead. A gap at the
# start of a line must be longer, so an ordinary indent stays an indent.
# The editor shows the same: keep legaily-frontend/src/api/draftMarkup.js in step.
_GAP = re.compile(r"(?:^ {20,}|(?<=\S) {8,})(?=\S)")
_MAX_RIGHT_CHARS = 60


def _slice_runs(runs: List[dict], start: int, end: int) -> List[dict]:
    result = []
    offset = 0
    for run in runs:
        text = run["text"][max(0, start - offset) : max(0, end - offset)]
        offset += len(run["text"])
        if text:
            result.append({**run, "text": text})
    return result


def _split_at_gap(paragraph: dict) -> Tuple[List[dict], Optional[List[dict]]]:
    """(left runs, right runs), or (all runs, None) if there is no gap."""
    runs = paragraph["runs"]
    text = "".join(run["text"] for run in runs)
    gaps = list(_GAP.finditer(text))
    if paragraph["alignment"] == "center" or not gaps:
        return runs, None
    gap = gaps[0] if gaps[0].start() == 0 else gaps[-1]
    # Only for the end of a line: a right-aligned line can be any length.
    if gap.start() and len(text) - gap.end() > _MAX_RIGHT_CHARS:
        return runs, None
    return _slice_runs(runs, 0, gap.start()), _slice_runs(runs, gap.end(), len(text))


def _runs_to_pdf_markup(runs: List[dict]) -> str:
    """Turn parsed runs into ReportLab's mini-HTML.

    Escaping happens FIRST and the tags are added after, so a document
    containing a literal "<" or "&" can't inject markup into the PDF.
    """
    parts = []
    for run in runs:
        # ReportLab shrinks repeated spaces to one unless they can't break.
        spaced = re.sub(r" {2,}", lambda m: "\u00a0" * (len(m.group()) - 1) + " ", run["text"])
        text = ""
        for font, piece in pdf_fonts.split_by_font(spaced)[0]:
            piece = escape(piece)
            if run.get("bold"):
                piece = f"<b>{piece}</b>"
            # Outside <b>, because naming a font switches bold off.
            text += f'<font name="{font}">{piece}</font>' if font else piece
        if run.get("underline"):
            text = f"<u>{text}</u>"
        parts.append(text)
    return "".join(parts)


# Fonts are shared between exports, and shaping adds letters to them.
_pdf_lock = threading.Lock()


def _build_pdf(content: str) -> bytes:
    """PDF export, with the same markup and layout as the DOCX one."""
    with _pdf_lock:
        return _render_pdf(content)


def _render_pdf(content: str) -> bytes:
    clean = pdf_fonts.INVISIBLE.sub("", _clean_content(content)).replace("\t", " " * 4)
    missing = pdf_fonts.split_by_font(clean.replace("\n", " "))[1]
    if missing:
        # Better than a legal document with black boxes in it.
        shown = " ".join(dict.fromkeys(missing[:5]))
        raise ConvertFileError(
            422,
            f"the PDF can't show some characters in this draft ({shown}). "
            "Download it as a Word file instead.",
        )

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter)
    # SimpleDocTemplate's frame has 6pt of padding on each side.
    width = doc.width - 12

    base = ParagraphStyle(name="Body", fontName="Times-Roman", fontSize=12, leading=16, shaping=1)
    centred = ParagraphStyle(name="BodyCentred", parent=base, alignment=TA_CENTER)
    right = ParagraphStyle(name="BodyRight", parent=base, alignment=TA_RIGHT)

    story = []
    for paragraph in _parse_formatted_content(clean):
        left_runs, right_runs = _split_at_gap(paragraph)
        markup = _runs_to_pdf_markup(left_runs)
        if right_runs is None:
            # Blank lines still need a paragraph or the spacing collapses.
            style = centred if paragraph["alignment"] == "center" else base
            story.append(PdfParagraph(markup if markup.strip() else "&nbsp;", style))
            continue
        right_paragraph = PdfParagraph(_runs_to_pdf_markup(right_runs), right)
        if not left_runs:
            story.append(right_paragraph)
            continue
        story.append(
            Table(
                [[PdfParagraph(markup, base), right_paragraph]],
                colWidths=[width * 0.6, width * 0.4],
                style=[
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 0),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                    ("TOPPADDING", (0, 0), (-1, -1), 0),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                ],
            )
        )

    doc.build(story)
    return buffer.getvalue()


def _build_docx(content: str) -> bytes:
    document = Document()
    section = document.sections[0]
    text_width = section.page_width - section.left_margin - section.right_margin

    for para in _parse_formatted_content(content):
        left_runs, right_runs = _split_at_gap(para)
        paragraph = document.add_paragraph()
        paragraph.alignment = (
            WD_ALIGN_PARAGRAPH.CENTER if para["alignment"] == "center" else WD_ALIGN_PARAGRAPH.LEFT
        )
        runs = left_runs
        if right_runs is not None:
            if left_runs:
                paragraph.paragraph_format.tab_stops.add_tab_stop(text_width, WD_TAB_ALIGNMENT.RIGHT)
                runs = left_runs + [{"text": "\t"}] + right_runs
            else:
                paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
                runs = right_runs
        for run_spec in runs:
            run = paragraph.add_run(run_spec["text"])
            if run_spec.get("bold"):
                run.bold = True
                # Word keeps a separate bold switch for Indian scripts.
                run.font.cs_bold = True
            if run_spec.get("underline"):
                run.underline = True
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def convert_file(content: str, file_type: str, file_name: str) -> Tuple[bytes, str, str]:
    """Returns (file_bytes, media_type, download_filename)."""
    if not content or not file_type or not file_name:
        raise ConvertFileError(400, "Missing content, fileType, or fileName.")

    if file_type == "pdf":
        try:
            data = _build_pdf(content)
        except ConvertFileError:
            raise
        except Exception as exc:
            raise ConvertFileError(500, f"Error converting file: {exc}") from exc
        return data, "application/pdf", f"{file_name}.pdf"

    if file_type == "docx":
        try:
            data = _build_docx(content)
        except Exception as exc:
            raise ConvertFileError(500, f"Error converting file: {exc}") from exc
        return (
            data,
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            f"{file_name}.docx",
        )

    raise ConvertFileError(400, "Unsupported file type.")


# --- common templates -----------------------------------------------------

COMMON_TEMPLATES_COLLECTION = "common_templates"


def _seed_common_templates(collection) -> None:
    """Write the bundled set into Firestore once, so they can be edited or
    extended from the console afterwards. Best-effort: a failure here must
    not stop the caller returning the bundled copy."""
    try:
        batch = get_firestore_client().batch()
        for template in COMMON_TEMPLATES:
            batch.set(collection.document(template["id"]), template)
        batch.commit()
        logger.info("Seeded %d common templates into Firestore", len(COMMON_TEMPLATES))
    except Exception as exc:
        logger.warning("Could not seed common templates: %s", exc)


def list_common_templates() -> List[dict]:
    """Common templates from Firestore, seeded from the bundled set.

    Firestore is the store of record so they can be edited or added to
    without a redeploy. app/drafts/templates.py stays as the seed AND the
    fallback, deliberately: Firestore needs Admin credentials, and a legal
    drafting tool that shows an empty template list because a service
    account is missing is worse than one serving slightly stale copies.

    So: read Firestore; if it's empty, seed it and serve the bundle; if it
    errors entirely, serve the bundle and log. The feature never breaks.
    """
    try:
        collection = get_firestore_client().collection(COMMON_TEMPLATES_COLLECTION)
        stored = [doc.to_dict() for doc in collection.stream()]
    except Exception as exc:
        logger.warning("Firestore unavailable for common templates, using bundled set: %s", exc)
        return COMMON_TEMPLATES

    if not stored:
        _seed_common_templates(collection)
        return COMMON_TEMPLATES

    # Stable order — Firestore streams by document id, which would put
    # "affidavit" before "legal-notice" and shuffle categories together.
    stored.sort(key=lambda t: (t.get("category", ""), t.get("name", "")))
    return stored


# --- user templates -------------------------------------------------------
#
# Stored per user at draft_templates/{userId}/templates/{id} — a
# subcollection, so a user can have any number of them.
#
# user_id is the verified uid from the caller's Firebase ID token — see
# get_current_user_id in app/auth/dependencies.py.


def _templates_collection(user_id: str):
    return (
        get_firestore_client()
        .collection("draft_templates")
        .document(user_id)
        .collection("templates")
    )


def list_user_templates(user_id: str) -> List[dict]:
    if not user_id:
        raise ApiError(400, "User ID is required.")
    try:
        return [doc.to_dict() for doc in _templates_collection(user_id).stream()]
    except Exception as exc:
        raise ApiError(500, "Error fetching your templates") from exc


def save_user_template(user_id: str, name: str, content: str, category: str, description: str) -> dict:
    if not user_id or not name.strip() or not content.strip():
        raise ApiError(400, "User ID, template name and content are required.")

    # Slug + timestamp: readable in the Firestore console, and re-saving under
    # the same name creates a new template rather than silently replacing one.
    slug = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-") or "template"
    template = {
        "id": f"{slug}-{int(time.time())}",
        "name": name.strip(),
        "category": category or "My templates",
        "description": description,
        "content": content,
    }

    try:
        _templates_collection(user_id).document(template["id"]).set(template)
    except Exception as exc:
        raise ApiError(500, "Error saving template") from exc
    return template


def docx_to_markup(data: bytes) -> str:
    """Convert an uploaded .docx back into the editor's markup.

    The inverse of the DOCX export: bold/underline runs become **/__ and a
    centred paragraph becomes ==...==. The closed form is used deliberately
    — it is the natural way to express "this line is centred". Text at the
    right margin becomes a long gap, which the exports turn back.

    Limitation, stated rather than hidden: only body paragraphs are read.
    Tables, headers, footers, images and footnotes are dropped, because the
    editor is a plain textarea with three inline markers and has nowhere to
    put them.
    """
    try:
        document = Document(io.BytesIO(data))
    except Exception as exc:
        raise ApiError(400, "That file could not be read as a Word document.") from exc

    lines = []
    for paragraph in document.paragraphs:
        alignment = paragraph.alignment
        has_right_tab = any(
            stop.alignment == WD_TAB_ALIGNMENT.RIGHT for stop in paragraph.paragraph_format.tab_stops
        )
        parts = []
        bold = underline = False
        for run in paragraph.runs:
            if not run.text:
                continue
            # Write a marker only where the formatting changes. Wrapping each
            # run would put "____" between neighbours, which reads as a blank.
            if bool(run.bold) != bold:
                bold = not bold
                parts.append("**")
            if bool(run.underline) != underline:
                underline = not underline
                parts.append("__")
            parts.append(run.text.replace("\t", " " * (40 if has_right_tab else 4)))
        parts.append(("**" if bold else "") + ("__" if underline else ""))

        line = "".join(parts).rstrip()
        if line and alignment == WD_ALIGN_PARAGRAPH.CENTER:
            line = f"=={line}=="
        elif line and alignment == WD_ALIGN_PARAGRAPH.RIGHT:
            line = " " * 40 + line
        lines.append(line)

    return "\n".join(lines).strip("\n")


def import_user_template(user_id: str, filename: str, data: bytes, name: str = "") -> dict:
    """Save an uploaded .docx or .txt as one of the user's templates."""
    if not user_id:
        raise ApiError(400, "User ID is required.")
    if not data:
        raise ApiError(400, "The uploaded file is empty.")

    lower = (filename or "").lower()
    if lower.endswith(".docx"):
        content = docx_to_markup(data)
    elif lower.endswith(".txt"):
        try:
            content = data.decode("utf-8")
        except UnicodeDecodeError:
            # Word-adjacent tools still emit cp1252 text files.
            content = data.decode("cp1252", errors="replace")
    else:
        # .doc is the old binary format; python-docx cannot read it and
        # saying so is more useful than a parse error further down.
        raise ApiError(
            400,
            "Only .docx and .txt files are supported. "
            "If this is an old .doc file, open it in Word and save as .docx.",
        )

    if not content.strip():
        raise ApiError(422, "No readable text was found in that file.")

    template_name = name.strip() or Path(filename).stem or "Imported template"
    return save_user_template(user_id, template_name, content, "My templates", f"Imported from {filename}")


def delete_user_template(user_id: str, template_id: str) -> None:
    if not user_id or not template_id:
        raise ApiError(400, "User ID and template ID are required.")
    try:
        _templates_collection(user_id).document(template_id).delete()
    except Exception as exc:
        raise ApiError(500, "Error deleting template") from exc


# --- drafts ---------------------------------------------------------------
#
# drafts/{userId}/items/{id}, one document per draft. The editor saves by
# itself while the user types. Never log a draft's text or name.

# Firestore refuses documents over 1MB; Hindi takes 3 bytes a character.
MAX_DRAFT_BYTES = 900_000
UNTITLED = "Untitled draft"
# Drafts used to be one per user, in drafts/{userId} itself, and nothing could
# open them again. list_drafts() moves that one into the list under this id.
OLD_DRAFT_ID = "saved-draft"


def _drafts_document(user_id: str):
    return get_firestore_client().collection("drafts").document(user_id)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _move_old_draft(parent) -> None:
    old = parent.get()
    content = (old.to_dict() or {}).get("content") if old.exists else None
    if not content:
        return
    batch = get_firestore_client().batch()
    batch.set(
        parent.collection("items").document(OLD_DRAFT_ID),
        {
            "id": OLD_DRAFT_ID,
            "name": "Saved draft",
            "content": content,
            "revision": 1,
            "editor": "",
            "updated_at": _now(),
        },
    )
    batch.delete(parent)  # leaves the items under it alone
    batch.commit()


def list_drafts(user_id: str) -> List[dict]:
    """Newest first, without the text."""
    try:
        parent = _drafts_document(user_id)
        _move_old_draft(parent)
        query = parent.collection("items").select(["id", "name", "updated_at"])
        drafts = [doc.to_dict() for doc in query.stream()]
    except Exception as exc:
        logger.error("Listing drafts failed: %s", type(exc).__name__)
        raise ApiError(500, "Error fetching your drafts") from exc
    drafts.sort(key=lambda d: d.get("updated_at", ""), reverse=True)
    return drafts


def get_draft(user_id: str, draft_id: str) -> dict:
    try:
        stored = _drafts_document(user_id).collection("items").document(draft_id).get()
    except Exception as exc:
        logger.error("Opening a draft failed: %s", type(exc).__name__)
        raise ApiError(500, "Error opening the draft") from exc
    if not stored.exists:
        raise ApiError(404, "This draft no longer exists.")
    return stored.to_dict()


def _write_draft(transaction, document, draft: dict, revision: int) -> Optional[dict]:
    """The saved draft, or None if someone else changed it since `revision`."""
    stored = document.get(transaction=transaction)
    current = stored.to_dict() if stored.exists else None
    if current is None:
        if revision:
            return None  # deleted in another tab
        latest = 0
    else:
        latest = current.get("revision", 0)
        # The same open editor may resend a save whose answer got lost.
        if latest != revision and current.get("editor") != draft["editor"]:
            return None
    saved = {**draft, "revision": latest + 1, "updated_at": _now()}
    transaction.set(document, saved)
    return saved


def save_draft(
    user_id: str, draft_id: str, name: str, content: str, revision: int, editor: str
) -> dict:
    """Create or update a draft. `revision` is the one the editor last saw (0
    for a new draft), so an old tab can't overwrite newer text."""
    if len(content.encode("utf-8", errors="replace")) > MAX_DRAFT_BYTES:
        raise ApiError(413, "This draft is too long to save. Split it into two drafts.")
    draft = {"id": draft_id, "name": name.strip() or UNTITLED, "content": content, "editor": editor}
    try:
        client = get_firestore_client()
        document = client.collection("drafts").document(user_id).collection("items").document(draft_id)
        saved = firestore.transactional(_write_draft)(client.transaction(), document, draft, revision)
    except Exception as exc:
        logger.error("Saving a draft failed: %s", type(exc).__name__)
        raise ApiError(500, "Error saving draft") from exc
    if saved is None:
        raise ApiError(409, "This draft was changed or deleted somewhere else.")
    return saved


def delete_draft(user_id: str, draft_id: str) -> None:
    try:
        _drafts_document(user_id).collection("items").document(draft_id).delete()
    except Exception as exc:
        logger.error("Deleting a draft failed: %s", type(exc).__name__)
        raise ApiError(500, "Error deleting draft") from exc
