"""Synthetic applicant values must not enter operational INFO/error logs."""

import io
import json
import logging
import sys
from unittest.mock import AsyncMock, Mock

import httpx
import pytest

from src.dss.application.conversation.background_memory import MemoryJobs
from src.dss.application.conversation.contracts import ChatResponse
from src.dss.application.conversation.sessions import get_or_create_session
from src.dss.application.matching.scheme_matcher import SchemeMatcher
from src.dss.application.ports.embeddings import EmbeddingProvider
from src.dss.application.ports.scheme_repository import SchemeRepository
from src.dss.application.ports.speech import STTResult
from src.dss.application.ports.work_queue import AIWorkItem, AIWorkType
from src.dss.bootstrap.memory_worker import process_event
from src.dss.domain.conversations.session import Session
from src.dss.domain.profiles.profile import UserProfile
from src.dss.infrastructure.ai.fallback_client import FallbackLLMClient
from src.dss.infrastructure.embeddings.jina_client import JinaEmbeddingClient
from src.dss.infrastructure.sessions.session_store import InMemorySessionStore
from src.dss.interfaces.telegram.dispatch import TelegramHandler
from src.dss.observability.llm_usage import LLMUsageEvent, log_llm_usage
from src.dss.observability.logging_config import configure_logging
from src.dss.settings import Settings
from tests.conversation_fakes import ConversationFixture
from tests.golden.harness import SCHEME_HOUSING, _make_match
from tests.test_phase6_sessions import FixedClock

MARKER = "synthetic-applicant-private-content"
USER = "synthetic-private-user-id"


@pytest.fixture(autouse=True)
def capture_info(caplog):
    caplog.set_level(logging.INFO)


async def test_session_creation_does_not_log_identifier(caplog):
    session = await get_or_create_session(USER, store=InMemorySessionStore(), clock=FixedClock())
    assert session.user_id == USER
    assert USER not in caplog.text


@pytest.mark.parametrize("cached", [False, True])
def test_unhandled_exception_tracebacks_keep_frames_but_not_private_values(monkeypatch, cached):
    output = io.StringIO()
    second_output = io.StringIO()
    handler = logging.StreamHandler(output)
    root = logging.getLogger()
    previous = root.level
    monkeypatch.setattr(root, "handlers", [handler, logging.StreamHandler(second_output)])
    try:
        configure_logging("INFO", secrets=lambda: ())
        try:
            raise ValueError(MARKER)
        except ValueError:
            record = logging.LogRecord("synthetic-errors", logging.ERROR, __file__, 1,
                                       "Unexpected request failure", (), sys.exc_info())
        if cached:
            record.exc_text = f"Cached exception: {MARKER}"
        logging.getLogger(record.name).handle(record)
        rendered = output.getvalue()
        assert MARKER not in rendered
        assert "ValueError" in rendered
        assert "test_unhandled_exception_tracebacks" in rendered
        assert second_output.getvalue() == rendered
    finally:
        root.setLevel(previous)


@pytest.mark.parametrize("error", [None, "timeout", MARKER])
def test_usage_logs_keep_metrics_without_identifiers_or_provider_text(caplog, error):
    event = LLMUsageEvent("analyze_message", USER, "bedrock", False, 12.0, 100, error=error)
    log_llm_usage(event, logging.getLogger("synthetic-usage"))
    payload = json.loads(caplog.records[-1].getMessage().removeprefix("llm_usage "))
    assert USER not in caplog.text
    assert MARKER not in caplog.text
    assert "session_id" not in payload
    assert payload["provider"] == "bedrock"
    assert payload["latency_ms"] == 12.0
    assert payload["prompt_chars"] == 100
    assert payload["error"] == ("provider_error" if error == MARKER else error)
    assert event.session_id == USER and event.error == error


async def test_matching_does_not_log_applicant_profile_or_judge_error(caplog):
    fixture = ConversationFixture()
    profile = UserProfile(life_event="HOUSING", age=47, category="SC", annual_income=312345)
    session = Session(user_id=USER, user_profile=profile)
    fixture.match_schemes.return_value = [_make_match(SCHEME_HOUSING)]
    fixture.llm.judge_scheme_relevance.side_effect = ValueError(MARKER)
    result = await fixture.application.renderer._run_matching(profile, MARKER, session, "en")
    assert result.schemes
    repository = AsyncMock(spec=SchemeRepository)
    repository.retrieve_candidates.return_value = []
    embeddings = AsyncMock(spec=EmbeddingProvider)
    embeddings.get_embedding.side_effect = ValueError(MARKER)
    matcher = SchemeMatcher(repository, embeddings, lambda sid: [], embedding_dimension=1024)
    assert await matcher.match_schemes(profile=profile, query_text=MARKER) == []
    for value in (USER, MARKER, "312345", "age=47", "category=SC"):
        assert value not in caplog.text
    assert "ValueError" in caplog.text


@pytest.mark.parametrize("voice,fail", [(False, True), (True, False), (True, True)])
async def test_telegram_keeps_transcript_echo_but_not_private_logs(caplog, voice, fail):
    notifier, speech = AsyncMock(), Mock()
    speech.is_available.return_value = True
    speech.speech_to_text = AsyncMock(return_value=STTResult(text=MARKER, language="en", confidence=0.9))
    speech.text_to_speech = AsyncMock()
    notifier.download_voice.return_value = b"synthetic-audio"
    conversation = AsyncMock(return_value=ChatResponse(text="synthetic reply", next_state="GREETING", language="hinglish"))
    if fail:
        conversation.side_effect = ValueError(MARKER)
    clock = FixedClock()
    handler = TelegramHandler(notifier, speech, InMemorySessionStore(clock), clock, conversation)
    message = {"chat": {"id": USER}, "from": {"id": USER}}
    if voice:
        message["voice"] = {"file_id": "synthetic-private-file-id", "duration": 2}
    else:
        message["text"] = MARKER
    result = await handler.handle({"update_id": 1, "message": message})
    assert result["status"] == ("error" if fail else "ok")
    assert conversation.await_args.args[0].message == MARKER
    if voice:
        assert any(MARKER in call.args[1] for call in notifier.send_text.await_args_list)
    for value in (USER, MARKER, "synthetic-private-file-id"):
        assert value not in caplog.text
    if fail:
        assert "ValueError" in caplog.text
        assert "Traceback" not in caplog.text


async def test_background_and_batch_errors_do_not_echo_identifiers_or_payloads(caplog):
    clock = FixedClock()
    store = InMemorySessionStore(clock)
    await store.save(Session(user_id=USER, pending_memory_job=True))
    ai = AsyncMock()
    ai.refresh_working_memory.side_effect = ValueError(MARKER)
    jobs = MemoryJobs(store, ai, clock, None)
    await jobs.process(AIWorkItem(AIWorkType.REFRESH_WORKING_MEMORY, USER, 8, clock.now()))
    assert not (await store.get(USER)).pending_memory_job
    failures = await process_event({"Records": [{
        "messageId": "synthetic-delivery", "body": json.dumps({"work_type": MARKER}),
    }]}, AsyncMock())
    assert failures == {"batchItemFailures": [{"itemIdentifier": "synthetic-delivery"}]}
    assert USER not in caplog.text and MARKER not in caplog.text
    assert "ValueError" in caplog.text


async def test_provider_failures_do_not_log_response_bodies(caplog, monkeypatch):
    primary, secondary = AsyncMock(), AsyncMock()
    primary.generate_response.side_effect = ValueError(MARKER)
    secondary.generate_response.side_effect = ValueError(MARKER)
    client = FallbackLLMClient(
        Settings(_env_file=None, use_bedrock=True, xai_api_key="synthetic-fixture"),
        bedrock=lambda: primary, grok=lambda: secondary,
    )
    result = await client.generate_response_with_meta({}, "synthetic", "en")
    assert result.provider is None and result.error == "LLM service unavailable"
    jina = JinaEmbeddingClient("synthetic-fixture")
    transport = AsyncMock()
    transport.post.return_value = httpx.Response(
        400, text=MARKER, request=httpx.Request("POST", "https://example.invalid/embeddings"),
    )
    monkeypatch.setattr(jina, "_get_client", AsyncMock(return_value=transport))
    with pytest.raises(httpx.HTTPStatusError):
        await jina.get_embedding(MARKER)
    assert MARKER not in caplog.text
    assert "ValueError" in caplog.text
