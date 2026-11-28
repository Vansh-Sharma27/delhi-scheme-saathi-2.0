"""Real cancellation and exact safe outputs for all four orchestrated tasks."""

import asyncio
from unittest.mock import AsyncMock

import pytest

from src.dss.application.conversation.ai_orchestrator import (
    AIExecutionPolicy,
    AIOrchestrator,
    AITaskType,
)
from src.dss.application.ports.llm import LLMProvider
from src.dss.domain.conversations.session import ConversationMemory, Message, Session
from src.dss.infrastructure.ai.fallback_client import FallbackLLMClient
from src.dss.settings import Settings


@pytest.mark.parametrize("language", ["hi", "en", "hinglish"])
@pytest.mark.parametrize("summary", [None, "Existing synthetic summary."])
@pytest.mark.parametrize("task,method,priority", [
    (AITaskType.ANALYZE_MESSAGE, "analyze_message_with_meta", "inline"),
    (AITaskType.JUDGE_SCHEME_RELEVANCE, "judge_scheme_relevance_with_meta", "inline"),
    (AITaskType.GENERATE_RESPONSE, "generate_response_with_meta", "inline"),
    (AITaskType.REFRESH_WORKING_MEMORY, "summarize_conversation_with_meta", "background"),
])
async def test_expired_task_cancels_provider_and_preserves_safe_payload(
    task, method, priority, language, summary,
) -> None:
    cancelled = asyncio.Event()

    async def blocked(**kwargs):
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.set()

    provider = AsyncMock(spec=LLMProvider)
    call = getattr(provider, method)
    call.side_effect = blocked
    events = []
    orchestrator = AIOrchestrator(
        provider, settings=Settings(_env_file=None),
        safe_analysis=FallbackLLMClient._safe_analysis_payload,
        safe_relevance=FallbackLLMClient._safe_relevance_payload,
        safe_generation=FallbackLLMClient._safe_generation_text,
        policies={task: AIExecutionPolicy(0.01, priority)}, usage_sink=events.append,
    )
    session = Session(
        user_id="synthetic-deadline", messages=[Message(role="user", content="housing")],
        working_memory=ConversationMemory(summary=summary),
    )
    before = session.model_dump()
    candidates = [{"scheme_id": "SYNTHETIC-1", "deterministic_score": 0.7},
                  {"scheme_id": "SYNTHETIC-2"}]
    arguments = {
        AITaskType.ANALYZE_MESSAGE: {
            "user_message": "housing", "conversation_history": [],
            "system_prompt": "synthetic", "session_language": language,
        },
        AITaskType.JUDGE_SCHEME_RELEVANCE: {
            "user_message": "housing", "conversation_history": [],
            "candidate_schemes": candidates, "session_language": language,
        },
        AITaskType.GENERATE_RESPONSE: {
            "context": {"synthetic": True}, "system_prompt": "synthetic",
            "user_language": language,
        },
        AITaskType.REFRESH_WORKING_MEMORY: {"queue_lag_ms": 12.0},
    }
    expected = {
        AITaskType.ANALYZE_MESSAGE: {
            "intent": "unknown", "life_event": None, "extracted_fields": {},
            "language": language, "selected_scheme_id": None, "action": None,
            "needs_clarification": True, "clarification_question": None,
            "response_text": None, "error": "LLM service unavailable",
        },
        AITaskType.JUDGE_SCHEME_RELEVANCE: {
            "should_clarify": False, "clarification_question": None,
            "overall_confidence": 0.5, "candidate_scores": [
                {"scheme_id": "SYNTHETIC-1", "relevance_score": 0.7,
                 "topic_match": None, "reason": None},
                {"scheme_id": "SYNTHETIC-2", "relevance_score": 0.5,
                 "topic_match": None, "reason": None},
            ], "error": "LLM service unavailable",
        },
        AITaskType.GENERATE_RESPONSE: (
            "माफ़ कीजिए, कुछ तकनीकी समस्या है। कृपया थोड़ी देर बाद प्रयास करें।"
            if language == "hi" else "Sorry, there is a technical issue. Please try again later."
        ),
        AITaskType.REFRESH_WORKING_MEMORY: ConversationMemory(
            summary=summary, pending_action="GREETING",
        ),
    }

    result = await asyncio.wait_for(
        getattr(orchestrator, task.value)(session=session, **arguments[task]), timeout=1.0,
    )

    assert result == expected[task]
    assert session.model_dump() == before
    assert cancelled.is_set()
    call.assert_awaited_once()
    assert call.await_args.kwargs["priority"] == priority
    assert len(events) == 1
    event = events[0]
    assert event.task_type == task.value
    assert event.error == "timeout"
    assert event.provider is None
    assert event.fallback_used is False
    assert event.latency_ms == 10.0
    assert event.prompt_chars > 0
    assert event.queue_lag_ms == (12.0 if priority == "background" else None)


def test_task_deadline_defaults_remain_frozen() -> None:
    expected = {
        AITaskType.ANALYZE_MESSAGE: AIExecutionPolicy(8.0, "inline"),
        AITaskType.JUDGE_SCHEME_RELEVANCE: AIExecutionPolicy(3.0, "inline"),
        AITaskType.GENERATE_RESPONSE: AIExecutionPolicy(8.0, "inline"),
        AITaskType.REFRESH_WORKING_MEMORY: AIExecutionPolicy(20.0, "background"),
    }
    assert expected == AIOrchestrator._POLICIES
