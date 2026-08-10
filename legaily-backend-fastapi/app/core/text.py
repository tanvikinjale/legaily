"""Small text helpers shared by the GenAI features.

`strip_markdown` started life in app/cases/service.py for the judgment
explainer and moved here when the chatbot needed the same thing — both
render model output as plain text, and both models emit Markdown whatever
the prompt says.
"""
import re


def strip_markdown(text: str) -> str:
    """Belt and braces for a "no Markdown" prompt rule.

    Gemini returned "### 1. What the dispute was about" on the first live run
    of the judgment explainer despite being told not to, and the UI renders
    plain text (whitespace-pre-wrap), so the reader saw the hashes. Asking
    nicely is not a guarantee; this makes it one. Deliberately minimal —
    headings, bold/italic markers, bullet dashes and code ticks, not a
    Markdown parser.
    """
    out = []
    for line in (text or "").split("\n"):
        line = re.sub(r"^\s{0,3}#{1,6}\s*", "", line)
        line = re.sub(r"^\s*[*+]\s+", "- ", line)
        line = re.sub(r"\*\*(.+?)\*\*", r"\1", line)
        line = re.sub(r"(?<!\w)\*(?!\s)(.+?)(?<!\s)\*(?!\w)", r"\1", line)
        line = re.sub(r"`([^`]*)`", r"\1", line)
        out.append(line.rstrip())
    return "\n".join(out).strip()
