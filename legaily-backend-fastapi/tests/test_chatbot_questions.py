"""The question set in evals/ is edited by hand, so check its shape."""
import json
from pathlib import Path

from app.genai.chatbot import AUDIENCES

QUESTIONS = json.loads(
    (Path(__file__).parents[1] / "evals" / "chatbot_questions.json").read_text(encoding="utf-8")
)["questions"]


def test_the_chatbot_question_set_is_well_formed():
    assert len({q["id"] for q in QUESTIONS}) == len(QUESTIONS)
    for q in QUESTIONS:
        assert q["messages"] and all(m.strip() for m in q["messages"]), q["id"]
        assert q["must"], q["id"]
        assert q["role"] in {"", *AUDIENCES}, q["id"]
        assert q["basis"] in {"official", "search", "unchecked", "behaviour"}, q["id"]
