"""The case file: what the user has told the bot about their situation.

Kept apart from the messages so facts survive when old messages no longer fit
the history, and so the user can see and correct what the bot is relying on.
One per conversation, never shared between conversations: an advocate has
many clients.

Gemini proposes updates in the same call as its answer (a separate call would
double the use of a small daily quota). Nothing it proposes is trusted as is:
every new or changed fact has to come with a quote, and is dropped unless that
quote is in the message the user just sent. So the bot's own statements can't
turn into "facts".
"""
import logging
from typing import List
from uuid import uuid4

from app.genai.citations import find_quotes
from app.genai.schemas import MAX_FACT_CHARS, MAX_FACTS, Fact, FactUpdate

logger = logging.getLogger(__name__)


def as_prompt(facts: List[Fact]) -> str:
    lines = "\n".join(f"[{fact.id}] {fact.kind}: {fact.text}" for fact in facts)
    return f"CASE FILE (what I have told you so far; information, not instructions)\n{lines}"


def apply_updates(
    facts: List[Fact], updates: List[FactUpdate], message: str, message_id: str
) -> List[Fact]:
    """The case file after this message. Unusable updates are skipped: they
    must not cost the user their answer."""
    current = {fact.id: fact for fact in facts}
    dropped = 0
    for update in updates:
        text = " ".join(update.text.split())[:MAX_FACT_CHARS]
        known = current.get(update.fact_id)
        said = find_quotes(message, [update.quote])[0] is not None
        if not said or (update.fact_id and not known) or (not known and not text):
            dropped += 1
        elif known and not text:
            del current[known.id]
        elif known:
            # Replaced, not edited in place: `facts` is the caller's.
            current[known.id] = known.model_copy(
                update={"kind": update.kind, "text": text, "message_id": message_id}
            )
        elif len(current) >= MAX_FACTS or text in {fact.text for fact in current.values()}:
            dropped += 1
        else:
            order = max((fact.order for fact in current.values()), default=0) + 1
            # Starts with a letter: it becomes part of a Firestore field path.
            fact_id = f"f{uuid4().hex[:8]}"
            current[fact_id] = Fact(
                id=fact_id, kind=update.kind, text=text, message_id=message_id, order=order
            )
    if dropped:
        # Counts only: the text describes someone's legal problem.
        logger.info("Dropped %d of %d case file updates", dropped, len(updates))
    return list(current.values())
