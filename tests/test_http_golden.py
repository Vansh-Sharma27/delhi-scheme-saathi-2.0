"""Frozen conversation journeys traverse real FastAPI routes, not stub replies."""

import pytest
from fastapi import Request

from src.dss.application.conversation.service import ConversationApplication
from src.dss.infrastructure.sessions.session_store import InMemorySessionStore
from src.dss.interfaces.api import http
from tests.golden.http_runtime import run_http_scenario
from tests.golden.scenarios import ALL_SCENARIOS


@pytest.mark.parametrize("channel", ["chat", "telegram"])
@pytest.mark.parametrize("scenario_id,user_id,turns", [
    (name, str(900000000000000 + index), turns)
    for index, (name, _, turns) in enumerate(ALL_SCENARIOS, start=1)
], ids=[scenario[0] for scenario in ALL_SCENARIOS])
async def test_http_companion_matches_frozen_conversation(scenario_id, user_id, turns, channel):
    # Synthetic numeric identities exercise API/Telegram separation without real user data.
    await run_http_scenario(scenario_id, user_id, turns, channel=channel)


async def test_http_companion_rejects_wire_response_drift(monkeypatch):
    original = http.HTTPRoutes.chat_endpoint

    async def changed(self, payload: dict, request: Request):
        body = await original(self, payload, request)
        return {**body, "response": "synthetic transport corruption"}

    monkeypatch.setattr(http.HTTPRoutes, "chat_endpoint", changed)
    scenario_id, _, turns = ALL_SCENARIOS[0]
    with pytest.raises(AssertionError, match="HTTP response differs"):
        await run_http_scenario(scenario_id, "900000000000099", turns)


async def test_http_companion_rejects_missing_namespace(monkeypatch):
    monkeypatch.setattr(http, "CHAT_SESSION_PREFIX", "")
    scenario_id, _, turns = ALL_SCENARIOS[13]
    with pytest.raises(AssertionError, match="namespace drift"):
        await run_http_scenario(scenario_id, "900000000000099", turns)


async def test_http_companion_rejects_persisted_snapshot_drift(monkeypatch):
    original = InMemorySessionStore.save

    async def changed(self, session):
        if session.user_id.startswith("api:"):
            session = session.model_copy(update={"metadata": {"synthetic_corruption": True}})
        await original(self, session)

    monkeypatch.setattr(InMemorySessionStore, "save", changed)
    scenario_id, _, turns = ALL_SCENARIOS[0]
    with pytest.raises(AssertionError, match="HTTP golden snapshot drift"):
        await run_http_scenario(scenario_id, "900000000000099", turns)


async def test_http_companion_checks_keyboard_even_when_chat_json_omits_it(monkeypatch):
    original = ConversationApplication.handle_message

    async def changed(self, request):
        response = await original(self, request)
        return response.model_copy(update={"inline_keyboard": [[{
            "text": "synthetic corruption", "callback_data": "synthetic:wrong",
        }]]})

    monkeypatch.setattr(ConversationApplication, "handle_message", changed)
    scenario_id, _, turns = ALL_SCENARIOS[0]
    with pytest.raises(AssertionError, match="HTTP golden snapshot drift"):
        await run_http_scenario(scenario_id, "900000000000099", turns)
