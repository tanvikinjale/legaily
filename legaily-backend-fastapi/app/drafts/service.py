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
import time
from pathlib import Path
from typing import List, Tuple
from xml.sax.saxutils import escape

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph as PdfParagraph
from reportlab.platypus import SimpleDocTemplate

from app.core.errors import ApiError
from app.core.firebase import get_bucket, get_firestore_client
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


def _parse_formatted_content(content: str) -> List[dict]:
    """Character-by-character scan for **bold**, __underline__ and ==centre
    markers, line by line. Only used for the docx branch — the pdf branch
    never parsed markup in Node either.

    Ported from draftController.js's parseFormattedContent, with ONE
    deliberate divergence: the `==` handling is fixed. The original had two
    linked bugs that made a closed pair useless —

      1. it reset the text buffer without flushing it, so the enclosed text
         was silently deleted (the ** and __ branches flush first; `==` did
         not), and
      2. it decided alignment from the toggle's state at end of line, so a
         closed pair flipped back to False and the paragraph came out
         left-aligned as well as empty.

    Net effect: `==TITLE==` produced a centred blank line. That was carried
    forward verbatim during the migration to match Node, and preserved
    afterwards on purpose — but a formatter that quietly deletes text from
    legal documents is not a behaviour worth keeping bug-compatible, so it
    now flushes like the other markers and treats "this line had a centre
    marker" as the alignment signal.

    Both spellings therefore behave the same now:
        ==TITLE==   -> centred, text kept   (previously: centred, text lost)
        ==TITLE     -> centred, text kept   (unchanged)
    The open-only form is what the bundled templates use, and it renders
    identically before and after this fix.
    """
    paragraphs = []
    for line in content.split("\n"):
        runs: List[dict] = []
        is_bold = False
        is_underline = False
        # Alignment is a paragraph property, so what matters is whether the
        # line carried a centre marker at all — not whether the author
        # happened to close the pair.
        saw_center_marker = False
        current_text = ""
        i = 0
        n = len(line)
        while i < n:
            if line[i] == "*" and i + 1 < n and line[i + 1] == "*":
                if is_bold:
                    runs.append({"text": current_text, "bold": True})
                    is_bold = False
                else:
                    if current_text:
                        runs.append({"text": current_text})
                    is_bold = True
                current_text = ""
                i += 2
                continue
            if line[i] == "_" and i + 1 < n and line[i + 1] == "_":
                if is_underline:
                    runs.append({"text": current_text, "underline": True})
                    is_underline = False
                else:
                    if current_text:
                        runs.append({"text": current_text})
                    is_underline = True
                current_text = ""
                i += 2
                continue
            if line[i] == "=" and i + 1 < n and line[i + 1] == "=":
                # Flush before toggling, exactly as ** and __ do. Skipping
                # this is what used to delete the enclosed text.
                if current_text:
                    run = {"text": current_text}
                    if is_bold:
                        run["bold"] = True
                    if is_underline:
                        run["underline"] = True
                    runs.append(run)
                saw_center_marker = True
                current_text = ""
                i += 2
                continue
            current_text += line[i]
            i += 1

        if current_text:
            run = {"text": current_text}
            if is_bold:
                run["bold"] = True
            if is_underline:
                run["underline"] = True
            runs.append(run)

        paragraphs.append({"runs": runs, "alignment": "center" if saw_center_marker else "left"})
    return paragraphs


def _runs_to_pdf_markup(runs: List[dict]) -> str:
    """Turn parsed runs into ReportLab's mini-HTML.

    Escaping happens FIRST and the tags are added after, so a document
    containing a literal "<" or "&" can't inject markup into the PDF.
    """
    parts = []
    for run in runs:
        text = escape(run["text"])
        if run.get("bold"):
            text = f"<b>{text}</b>"
        if run.get("underline"):
            text = f"<u>{text}</u>"
        parts.append(text)
    return "".join(parts)


def _build_pdf(content: str) -> bytes:
    """PDF export, now honouring the same **bold** / __underline__ / ==centre
    markup the DOCX branch does.

    This is a deliberate divergence from Node, where the PDF branch ignored
    markup entirely and printed the raw asterisks and equals signs into the
    document. Users reasonably expect the two export buttons to produce the
    same-looking document from the same source, and a legal draft with
    literal `**` all over it is not a usable output.
    """
    clean = _clean_content(content)
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter)

    base = ParagraphStyle(name="Body", fontName="Times-Roman", fontSize=12, leading=14)
    centred = ParagraphStyle(name="BodyCentred", parent=base, alignment=TA_CENTER)

    story = []
    for paragraph in _parse_formatted_content(clean):
        markup = _runs_to_pdf_markup(paragraph["runs"])
        # Blank lines still need a paragraph or the spacing collapses.
        story.append(
            PdfParagraph(
                markup if markup.strip() else "&nbsp;",
                centred if paragraph["alignment"] == "center" else base,
            )
        )

    doc.build(story)
    return buffer.getvalue()


def _build_docx(content: str) -> bytes:
    paragraphs = _parse_formatted_content(content)
    document = Document()
    for para in paragraphs:
        paragraph = document.add_paragraph()
        paragraph.alignment = (
            WD_ALIGN_PARAGRAPH.CENTER if para["alignment"] == "center" else WD_ALIGN_PARAGRAPH.LEFT
        )
        for run_spec in para["runs"]:
            run = paragraph.add_run(run_spec["text"])
            if run_spec.get("bold"):
                run.bold = True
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


# --- saveDraft ----------------------------------------------------------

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
# subcollection, deliberately not the `document(user_id).set({...})` shape
# save_draft() uses below, which overwrites the user's whole document each
# time and therefore can only ever hold one thing.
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
    — it is the natural way to express "this line is centred", and it is
    only safe to emit because the parser bug that deleted the enclosed text
    has been fixed (see _parse_formatted_content).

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
        parts = []
        for run in paragraph.runs:
            if not run.text:
                continue
            text = run.text
            if run.bold:
                text = f"**{text}**"
            if run.underline:
                text = f"__{text}__"
            parts.append(text)

        line = "".join(parts).rstrip()
        if line and paragraph.alignment is not None and "CENTER" in str(paragraph.alignment):
            line = f"=={line}=="
        lines.append(line)

    return "\n".join(lines).strip()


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


def save_draft(user_id: str, document_content: str) -> None:
    """Node's saveDraft is a no-op stub today — this activates the
    validation + Firestore write its controller had written but commented
    out (see migration/node-backend-inventory.md), rather than porting the
    stub forward. See app/drafts/router.py for why."""
    if not user_id or not document_content:
        raise ApiError(400, "User ID and document content are required.")
    try:
        get_firestore_client().collection("drafts").document(user_id).set({"content": document_content})
    except Exception as exc:
        raise ApiError(500, "Error saving draft") from exc
