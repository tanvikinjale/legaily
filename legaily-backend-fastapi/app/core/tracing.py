"""LangSmith tracing for Gemini calls. Off unless LANGSMITH_API_KEY is set.

For the app, a trace holds measurements only: which feature, the model, how
long it took, tokens, how it finished, the type of any error, and the random
id of a saved chat so its messages can be seen together. Never the question, the answer, a document, a user id or an error's message (which can
quote the text). People describe legal problems here, and LangSmith is another
company. Don't add content to these.

scripts/eval_chatbot.py asks made-up questions, so inside `test_question()`
the full text is sent.

Built by hand rather than with LangSmith's wrap_gemini, which records the
whole request and leaves it to a setting to hide it. Nothing here may break or
delay a request: runs are sent by the client's background thread, and any
failure is logged and dropped.
"""
import logging
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from functools import lru_cache
from typing import Iterator, Optional

from langsmith import Client, agent_address
from langsmith.run_trees import RunTree

from app.core.config import settings

logger = logging.getLogger(__name__)


class TestQuestion:
    """The test question being asked. `run_id` is its latest call, so the
    marks can be attached to it."""

    __test__ = False  # Not a pytest class.

    def __init__(self, metadata: dict):
        self.metadata = metadata
        self.run_id: Optional[str] = None


_test_question: ContextVar[Optional[TestQuestion]] = ContextVar("test_question", default=None)


# LangSmith groups traces that share a thread_id into one conversation.
_thread_id: ContextVar[Optional[str]] = ContextVar("thread_id", default=None)


class Call:
    response = None


def enabled() -> bool:
    return bool(settings.langsmith_api_key) and settings.langsmith_tracing


@lru_cache(maxsize=1)
def _client() -> Client:
    return Client(
        api_url=settings.langsmith_endpoint,
        api_key=settings.langsmith_api_key,
        # Otherwise every trace carries details of this computer and the
        # values of LANGSMITH_* / LANGCHAIN_* environment variables.
        omit_traced_runtime_info=True,
    )


def _address():
    """The agent and environment that traces, and their scores, belong to."""
    return agent_address(settings.langsmith_agent_id, settings.langsmith_agent_environment)


@contextmanager
def test_question(**metadata: str) -> Iterator[TestQuestion]:
    """Send full text for the calls inside. Made-up material only."""
    question = TestQuestion(metadata)
    token = _test_question.set(question)
    try:
        yield question
    finally:
        _test_question.reset(token)


@contextmanager
def thread(thread_id: Optional[str]) -> Iterator[None]:
    """Group the calls inside as one conversation. None for a chat the user
    chose not to save: nothing should tie its messages together."""
    token = _thread_id.set(thread_id)
    try:
        yield
    finally:
        _thread_id.reset(token)


@contextmanager
def gemini_call(feature: str, model: str, contents, system_instruction: Optional[str]) -> Iterator[Call]:
    """Record the Gemini call made inside. Set `.response` on what it yields."""
    call = Call()
    if not enabled():
        yield call
        return
    start = datetime.now(timezone.utc)
    error = None
    try:
        yield call
    except BaseException as exc:  # Cancelled and timed-out calls count too.
        error = f"{type(exc).__name__} {getattr(exc, 'code', None) or ''}".strip()
        raise
    finally:
        try:
            _send(feature, model, contents, system_instruction, call.response, start, error)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Could not record a LangSmith trace: %s", type(exc).__name__)


def _send(feature, model, contents, system_instruction, response, start, error) -> None:
    metadata = {"feature": feature, "ls_provider": "google_genai", "ls_model_name": model}
    if _thread_id.get():
        metadata["thread_id"] = _thread_id.get()
    if response is not None:
        metadata["usage_metadata"] = _usage(response.usage_metadata)
        if response.candidates and response.candidates[0].finish_reason:
            metadata["finish_reason"] = response.candidates[0].finish_reason.name

    inputs, outputs = {}, {}
    question = _test_question.get()
    if question:
        metadata.update(question.metadata)
        inputs = {"messages": _messages(contents, system_instruction)}
        if response is not None:
            outputs = {"role": "assistant", "content": response.text or ""}

    run = RunTree(
        name=feature,
        run_type="llm",
        inputs=inputs,
        start_time=start,
        address=_address(),
        extra={"metadata": metadata},
        ls_client=_client(),
    )
    run.end(outputs=outputs, error=error)
    run.post()
    if question:
        question.run_id = str(run.id)


def _usage(usage) -> dict:
    if usage is None:
        return {}
    thinking = usage.thoughts_token_count or 0
    given = usage.prompt_token_count or 0
    # Thinking is billed as output.
    written = (usage.candidates_token_count or 0) + thinking
    return {
        "input_tokens": given,
        "output_tokens": written,
        "total_tokens": given + written,
        "output_token_details": {"reasoning": thinking},
    }


def _messages(contents, system_instruction) -> list:
    messages = [{"role": "system", "content": system_instruction}] if system_instruction else []
    for item in [contents] if isinstance(contents, str) else contents:
        if isinstance(item, str):
            messages.append({"role": "user", "content": item})
            continue
        parts = getattr(item, "parts", None) or [item]
        text = "\n\n".join(getattr(p, "text", None) or "[file, not sent]" for p in parts)
        role = "assistant" if getattr(item, "role", None) == "model" else "user"
        messages.append({"role": role, "content": text})
    return messages


def score(run_id: Optional[str], passed: bool, comment: str) -> None:
    """Attach a test question's result to its trace."""
    if not (run_id and enabled()):
        return
    try:
        _client().create_feedback(
            run_id,
            key="passed",
            score=passed,
            comment=comment,
            trace_id=run_id,
            # Required: LangSmith is dropping scores that don't say where
            # their trace is.
            address=_address(),
            # On by default, and keeping a trace longer costs more.
            extend_trace_retention=False,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Could not record a LangSmith score: %s", type(exc).__name__)


def flush(timeout: float = 5) -> None:
    """Send what is still queued. Blocking: for shutdown and scripts."""
    if enabled() and _client.cache_info().currsize:
        _client().flush(timeout=timeout)
