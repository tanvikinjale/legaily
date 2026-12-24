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
import re
from typing import List

from google.genai import types

from app.core.text import strip_markdown
from app.genai import case_file, statutes
from app.genai.rag import generate_content
from app.genai.schemas import ChatModelReply, ChatReply, ChatTurn, CitedSection, Fact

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

Which criminal code applies depends on the date of the offence:
- Before 1 July 2024: the Indian Penal Code (IPC). On or after it: the Bharatiya Nyaya Sanhita (BNS).
- When the date is known, name provisions of that code only, in every field. When it is not known and it matters, say that it decides the code, and ask for it in follow_up_question.

Which procedure code applies depends on the date of the step, not of the offence:
- The Code of Criminal Procedure (CrPC) was replaced on 1 July 2024 by the Bharatiya Nagarik Suraksha Sanhita, 2023 (BNSS). A petition, application or FIR made since then is generally under the BNSS, and proceedings already pending on that date generally continue under the CrPC. Where the offence, FIR or case is older than that date but the step is new, name the BNSS section and say the position should be checked for their High Court.

The new codes reuse the old section numbers for different things, so a number carried over from the old code can put the wrong provision in a filing.
- When someone gives a section number, say which code it belongs to and give the section that applies now.
- Warn them that the same number is a different provision in the new code, and say what it is there from the lists of sections above. Never describe it from memory. Two that are often confused:
  - 482: in the CrPC, the High Court's inherent powers (quashing), now Section 528 of the BNSS. In the BNSS, anticipatory bail, which was Section 438 of the CrPC.
  - 302: in the IPC, punishment for murder, now Section 103 of the BNS. In the BNS, words or gestures meant to wound religious feelings.

The lists above are every section of the BNS and BNSS with its official heading.
- Take every BNS and BNSS section number from them, never from memory. Before you name one, check that its heading is about what you are saying.
- If no heading fits, describe the law in general terms and give no number.
- A heading is not the law itself: it does not tell you the punishment, the conditions or the exceptions. Unless you have the section's official text, say that such details should be confirmed.
- There is no such list for the IPC, CrPC or any other Act. Be as careful with their numbers as before.

Official text of sections of the BNS and BNSS can come before the newest message.
- Where it covers the point, answer from it, not from memory. Punishments, time limits and conditions must match it.
- It is the law as enacted in December 2023. Say that later amendments should be checked if the person is going to rely on it.
- If it says an Act has no such section, tell the person so. Do not guess which section they meant as if it were certain.

Always name the Act with every section number, like "Section 318 of the BNS". In another language, keep the sentence in that language and only the Act's short name and the number in English letters and digits: "BNS की धारा 318" in Hindi, or just "BNS 318". The app finds them that way and shows the official text beside your answer.

The case file holds what the person has told you in this conversation. It can come before their newest message, each entry with its id in square brackets.
- Rely on it. Where it differs from older messages, the case file is right: the person can correct it themselves.
- Do not ask for anything already in it, and do not mention its ids.

Field meanings:
- fact_updates: changes to the case file from the newest message ONLY. Usually few, often none.
  - Record what matters legally: dates, places (state or city), people and their part in it, events, documents and notices, amounts, the stage of any case. One fact per entry, short, in the person's own language.
  - Refer to people by their part (landlord, employer, Client A), not by name, unless that is the only way to tell them apart.
  - quote: the exact words of the newest message that state it, copied character for character. Never record something you said, assumed or worked out.
  - To add, leave fact_id empty. To correct an entry, give its fact_id and the new text. To remove one the person says is wrong, give its fact_id and an empty text.
  - Record nothing from general questions, from questions that are not about law, or when someone may hurt themselves.
- lawyer_response: the main reply, a few short paragraphs, addressed to the person.
- potential_charges: offences or legal provisions that MIGHT be relevant. Leave this empty if the question is not about an offence. Make clear by your wording that these are possibilities, not a determination.
- rights: the rights the person has in this situation.
- next_steps: concrete, ordered actions they can take.
- follow_up_question: ONE short question, only if a missing fact would change the answer, such as when it happened or which state they are in. Otherwise empty. Still give the most useful answer you can without it.

If the question is not about law at all, say so briefly in lawyer_response and leave every other field empty.

If someone describes being in immediate danger, tell them to contact the police on 112 first, before anything else.

If someone says or hints that they want to die or may hurt themselves, that comes before any legal question, whoever they are. In lawyer_response only, and briefly: respond with warmth to what they said, ask them to call Tele-MANAS now on 14416 (free, 24 hours, many Indian languages) or 112 if they are in immediate danger, and encourage them to be with someone they trust. Say you can help with the legal problem afterwards. Leave every other field empty."""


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
    if turn.follow_up_question:
        parts.append(turn.follow_up_question)
    return "\n\n".join(parts)


def as_turn(reply: ChatReply) -> ChatTurn:
    return ChatTurn(
        role="bot", content=reply.lawyer_response, **reply.model_dump(exclude={"lawyer_response"})
    )


def cited_sections(turn: ChatTurn) -> List[CitedSection]:
    return statutes.cited(_turn_text(turn))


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


def _to_contents(history: List[ChatTurn], user_message: str, facts: List[Fact]) -> list:
    """Build the SDK's multi-turn form.

    The frontend labels its own side "user" and the assistant "bot"; Gemini
    expects "user" and "model", so the roles are mapped here rather than
    leaking the SDK's vocabulary into the API.
    """
    contents = []
    for turn in history:
        role = "user" if turn.role == "user" else "model"
        contents.append(types.Content(role=role, parts=[types.Part(text=_turn_text(turn))]))
    parts = [types.Part(text=user_message)]
    last_reply = _turn_text(history[-1]) if history else ""
    law = statutes.as_prompt(user_message, last_reply)
    if law:
        parts.insert(0, types.Part(text=law))
    if facts:
        # In the user's turn, not the system instruction: it is their text,
        # and must not carry the weight of our rules.
        parts.insert(0, types.Part(text=case_file.as_prompt(facts)))
    contents.append(types.Content(role="user", parts=parts))
    return contents


def _clean(reply: ChatModelReply) -> ChatReply:
    """Strip any Markdown that slipped through the prompt rule — the UI
    renders these as plain text and bullet <li>s."""
    return ChatReply(
        lawyer_response=strip_markdown(reply.lawyer_response),
        potential_charges=[strip_markdown(x) for x in reply.potential_charges if x.strip()],
        rights=[strip_markdown(x) for x in reply.rights if x.strip()],
        # The page numbers the steps, and the model copies the numbers it
        # sees in the history (_turn_text), which showed as "1. 1. Gather".
        next_steps=[
            re.sub(r"^\d{1,2}[.)]\s+", "", strip_markdown(x)) for x in reply.next_steps if x.strip()
        ],
        follow_up_question=strip_markdown(reply.follow_up_question),
    )


def system_instruction(role: str = "") -> str:
    """The lists of sections come first and never change, so that Gemini can
    reuse its work on them between requests."""
    rules = _SYSTEM_INSTRUCTION.format(audience=AUDIENCES.get(role, _DEFAULT_AUDIENCE))
    return f"{statutes.headings()}\n\n{rules}"


async def answer(
    user_message: str,
    history: List[ChatTurn] | None = None,
    role: str = "",
    facts: List[Fact] | None = None,
    message_id: str = "",
) -> tuple[ChatReply, List[Fact]]:
    """One chatbot turn, in the style for `role` (the user's profile role).
    `history` should have been through fit_history(). Also returns the case
    file as it stands after this message.
    Raises on an unusable model response."""
    raw = await generate_content(
        _to_contents(history or [], user_message, facts or []),
        system_instruction=system_instruction(role),
        response_schema=ChatModelReply,
        feature="chatbot",
    )

    try:
        reply = ChatModelReply.model_validate(json.loads(raw))
    except (ValueError, TypeError) as exc:
        # JSON mode makes this unlikely, not impossible — a truncated
        # response still parses as invalid JSON.
        # Never log the text itself: it describes someone's legal problem.
        logger.error("Chatbot returned unusable JSON (%d characters)", len(raw or ""))
        raise ValueError("The assistant returned a malformed response.") from exc

    return _clean(reply), case_file.apply_updates(
        facts or [], reply.fact_updates, user_message, message_id
    )
