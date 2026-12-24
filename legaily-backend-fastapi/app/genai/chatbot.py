"""The /chatbot endpoint's brain — general legal guidance for India.

This route was referenced by QueryPage.jsx from the very beginning and never
existed on any backend (see CLAUDE.md's Features list). The frontend already
defined the response contract it wanted, so this implements exactly that
shape rather than inventing a new one:

    {lawyer_response, potential_charges[], rights[], next_steps[]}

Two deliberate choices:

  * **JSON mode, not prose parsing.** The four fields come back through
    Gemini's response_schema rather than being teased out of free text with
    regexes. The model constrains its own output, so a missing section is a
    schema violation rather than a silent rendering gap.

  * **No Indian Kanoon lookup.** Grounding every message in live case law
    would cost Rs 0.50 a turn and turn a conversation into a bill. Users who
    want real citations have Case Search, which is built for it and
    links out to the judgments. This endpoint costs a Gemini call only.

SAFETY: this is a legal-aid tool for people who may not have a lawyer, so
the prompt is explicit that it gives general information rather than advice,
must not invent statutes, and must point at real help. The UI carries a
matching disclaimer. Do not loosen either without thinking about who is on
the other end.
"""
import json
import logging
from typing import List

from google.genai import types

from app.core.text import strip_markdown
from app.genai.rag import generate_content
from app.genai.schemas import ChatReply, ChatTurn

logger = logging.getLogger(__name__)

# Bounds the prompt (and the bill) no matter how long a conversation runs. A
# token budget rather than a turn count: most chats fit whole, and a few very
# long messages can't blow past it.
MAX_HISTORY_TOKENS = 20_000
# Room for a pasted notice. Longer documents belong in Doc.AI.
MAX_MESSAGE_CHARS = 8_000

# Who the reply is written for, by profile role. The same idea as
# rag.AUDIENCES, worded for conversation: style only, and the "Never" rules
# below apply to everyone. The role is self-declared, so it must not relax them.
_DEFAULT_AUDIENCE = """The person you are talking to may have no legal training and may be in a stressful situation.
- Use plain, everyday words. Explain any legal term in brackets the first time you use it.
- Be concrete about what the person can actually do next.
- Point to real avenues of help where relevant: a District Legal Services Authority (free legal aid), the police, a lawyer, the relevant consumer forum or tribunal, or the National Legal Services Authority helpline 15100."""

AUDIENCES = {
    "Advocate": """The person you are talking to is an advocate, probably asking about a client's matter.
- Write as you would to a colleague: precise legal terms, no explanations of basic ones.
- Cover the ingredients of the offence or claim, burden of proof, limitation, jurisdiction and forum, and likely defences, where relevant.
- Do not tell them to consult a lawyer or refer them to legal aid. Suggest verifying provisions against the bare Act and current case law.
- Unless they say the matter is their own, rights are the client's and next_steps are procedural steps for the advocate.""",
    "Law student": """The person you are talking to is a law student.
- Use the correct legal terms, with a short explanation in brackets of any beyond the basics.
- Explain the principle behind the rule and the elements that must be shown.
- If the question is academic rather than about a real situation, next_steps are things worth reading or checking.
- If they describe a real problem of their own, point to practical help such as a lawyer or a District Legal Services Authority.""",
    "Court staff": """The person you are talking to works in a court and knows its procedure.
- Be brief and factual. Use procedural terms without explaining them.
- Lead with the applicable procedure, forum, time limits and filings.
- If they describe a problem of their own, point to practical help such as a lawyer or a District Legal Services Authority.""",
}

_SYSTEM_INSTRUCTION = """You are a legal information assistant for Legaily, an Indian legal-aid application.

{audience}

Answer about Indian law: the Constitution, central statutes (IPC/BNS, CrPC/BNSS, Contract Act, Consumer Protection Act, etc.), and general procedure.

Never, whoever is asking:
- Invent a section number, case name, or citation. If you are not certain of a provision, describe the law in general terms instead and say the exact provision needs to be confirmed.
- Claim to be a lawyer or say that you are giving legal advice.
- Promise an outcome, or state what a court will decide.
- Use Markdown. Write plain sentences with no #, *, _ or backticks.

Field meanings:
- lawyer_response: the main reply, a few short paragraphs, addressed to the person.
- potential_charges: offences or legal provisions that MIGHT be relevant. Leave this empty if the question is not about an offence. Make clear by your wording that these are possibilities, not a determination.
- rights: the rights the person has in this situation.
- next_steps: concrete, ordered actions they can take.

If the question is not about law at all, say so briefly in lawyer_response and leave the three lists empty.

If someone describes being in immediate danger, tell them to contact the police on 112 first, before anything else.

If someone says or hints that they want to die or may hurt themselves, that comes before any legal question, whoever they are. In lawyer_response only, and briefly: respond with warmth to what they said, ask them to call Tele-MANAS now on 14416 (free, 24 hours, many Indian languages) or 112 if they are in immediate danger, and encourage them to be with someone they trust. Say you can help with the legal problem afterwards. Leave the three lists empty."""


def _turn_text(turn: ChatTurn) -> str:
    """A turn as the person saw it. Steps are numbered like on the page, so
    "explain step 2" means the same thing to the model."""
    parts = [turn.content]
    for title, items in (
        ("Potential charges", turn.potential_charges),
        ("Rights", turn.rights),
    ):
        if items:
            parts.append(title + ":\n" + "\n".join(f"- {item}" for item in items))
    if turn.next_steps:
        steps = "\n".join(f"{n}. {step}" for n, step in enumerate(turn.next_steps, 1))
        parts.append("Next steps:\n" + steps)
    return "\n\n".join(parts)


def _estimated_tokens(text: str) -> int:
    # Bytes, not characters: Indian scripts take 3 bytes a character and also
    # cost more tokens, so this errs on the safe side for them.
    return len(text.encode("utf-8")) // 4 + 1


def fit_history(history: List[ChatTurn]) -> List[ChatTurn]:
    """The most recent turns that fit the budget, starting with a question."""
    budget = MAX_HISTORY_TOKENS
    start = len(history)
    while start > 0:
        budget -= _estimated_tokens(_turn_text(history[start - 1]))
        if budget < 0:
            break
        start -= 1
    while start < len(history) and history[start].role == "bot":
        start += 1
    return history[start:]


def _to_contents(history: List[ChatTurn], user_message: str) -> list:
    """Build the SDK's multi-turn form.

    The frontend labels its own side "user" and the assistant "bot"; Gemini
    expects "user" and "model", so the roles are mapped here rather than
    leaking the SDK's vocabulary into the API.
    """
    contents = []
    for turn in history:
        role = "user" if turn.role == "user" else "model"
        contents.append(types.Content(role=role, parts=[types.Part(text=_turn_text(turn))]))
    contents.append(types.Content(role="user", parts=[types.Part(text=user_message)]))
    return contents


def _clean(reply: ChatReply) -> ChatReply:
    """Strip any Markdown that slipped through the prompt rule — the UI
    renders these as plain text and bullet <li>s."""
    return ChatReply(
        lawyer_response=strip_markdown(reply.lawyer_response),
        potential_charges=[strip_markdown(x) for x in reply.potential_charges if x.strip()],
        rights=[strip_markdown(x) for x in reply.rights if x.strip()],
        next_steps=[strip_markdown(x) for x in reply.next_steps if x.strip()],
    )


def system_instruction(role: str = "") -> str:
    return _SYSTEM_INSTRUCTION.format(audience=AUDIENCES.get(role, _DEFAULT_AUDIENCE))


async def answer(
    user_message: str, history: List[ChatTurn] | None = None, role: str = ""
) -> ChatReply:
    """One chatbot turn, in the style for `role` (the user's profile role).
    `history` should have been through fit_history().
    Raises on an unusable model response."""
    raw = await generate_content(
        _to_contents(history or [], user_message),
        system_instruction=system_instruction(role),
        response_schema=ChatReply,
    )

    try:
        reply = ChatReply.model_validate(json.loads(raw))
    except (ValueError, TypeError) as exc:
        # JSON mode makes this unlikely, not impossible — a truncated
        # response still parses as invalid JSON.
        # Never log the text itself: it describes someone's legal problem.
        logger.error("Chatbot returned unusable JSON (%d characters)", len(raw or ""))
        raise ValueError("The assistant returned a malformed response.") from exc

    return _clean(reply)
