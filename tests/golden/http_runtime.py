"""HTTP companions over the same real graph and deterministic golden providers."""

from contextlib import AsyncExitStack
from unittest.mock import AsyncMock, call

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from src.dss.application.ports.notifier import Notifier
from src.dss.application.ports.speech import SpeechProvider
from src.dss.domain.conversations.session import Session
from src.dss.domain.conversations.states import ConversationState
from src.dss.infrastructure.sessions.session_store import InMemorySessionStore
from src.dss.interfaces.api.app import register_routes
from src.dss.interfaces.api.dependencies import APIDependencies
from src.dss.interfaces.api.http import HTTPRoutes
from src.dss.interfaces.telegram.dispatch import TelegramHandler
from src.dss.interfaces.telegram.formatting import _clean_for_telegram, _split_message
from src.dss.settings import CHAT_SESSION_PREFIX, Settings
from tests.golden.harness import _FixedClock, compare_results, load_fixture
from tests.golden.runtime import run_scenario


async def run_http_scenario(scenario_id, user_id, turns, *, channel="chat"):
    """Compare real HTTP dispatch and every snapshot field with frozen expectations."""
    assert channel in {"chat", "telegram"}
    assert all(turn.message_type in {"text", "callback"} for turn in turns)
    expected = load_fixture(scenario_id)
    replay_turns = turns
    callback = None
    if channel == "chat" and any(turn.message_type != "text" for turn in turns):
        # Chat has no callback API; pin its rejection and replay the full webhook case separately.
        assert scenario_id == "s04_help_language"
        assert [turn.message_type for turn in turns] == ["text", "text", "text", "callback"]
        callback = turns[-1]
        assert callback.message == "" and callback.callback_data == "lang:hi"
        replay_turns = turns[:-1]
        expected["turns"] = expected["turns"][:-1]

    stored_id = f"{CHAT_SESSION_PREFIX}{user_id[:64]}" if channel == "chat" else user_id
    for turn in expected["turns"]:
        turn["session_user_id"] = stored_id
    clock = _FixedClock()
    store = InMemorySessionStore(clock)
    if channel == "chat":
        sentinel = Session(
            user_id=user_id, state=ConversationState.CSC_HANDOFF,
            created_at=clock.now(), updated_at=clock.now(),
        ).with_clock(clock)
        await store.save(sentinel)
        untouched = sentinel.model_dump()

    async with AsyncExitStack() as cleanup:
        async def make_http_handler(handle_message, schemes):
            replies = []

            async def observe(request):
                response = await handle_message(request)
                replies.append((request, response))
                return response

            notifier = AsyncMock(spec=Notifier)
            telegram = TelegramHandler(notifier, AsyncMock(spec=SpeechProvider), store, clock, observe)
            settings = Settings(_env_file=None, chat_api_key="", telegram_webhook_secret="")
            dependencies = APIDependencies(settings, schemes, None, None, None, observe, telegram.handle)
            app = FastAPI()
            register_routes(app, HTTPRoutes(dependencies), settings)
            client = await cleanup.enter_async_context(AsyncClient(
                transport=ASGITransport(app=app), base_url="http://golden.invalid",
            ))

            async def dispatch(request):
                index = len(replies)
                frozen = expected["turns"][index]
                notifier.reset_mock()
                if channel == "chat":
                    response = await client.post("/api/chat", json={
                        "user_id": user_id, "message": request.message,
                    })
                    assert response.status_code == 200
                    assert response.json() == {
                        "response": frozen["response_text"], "next_state": frozen["next_state"],
                        "schemes": frozen["schemes"], "documents": frozen["response_documents"],
                        "rejection_warnings": frozen["response_rejection_warnings"],
                    }, "HTTP response differs from the frozen contract"
                else:
                    actor = {"id": int(user_id)}
                    if request.message_type == "callback":
                        payload = {"update_id": index + 1, "callback_query": {
                            "id": f"synthetic-callback-{index}", "from": actor,
                            "message": {"chat": actor}, "data": request.callback_data,
                        }}
                    else:
                        payload = {"update_id": index + 1, "message": {
                            "chat": actor, "from": actor, "text": request.message,
                        }}
                    response = await client.post("/webhook/telegram", json=payload)
                    assert response.status_code == 200
                    assert response.json() == {"status": "ok"}
                    parts = _split_message(_clean_for_telegram(frozen["response_text"]))
                    if frozen["inline_keyboard"]:
                        assert notifier.send_text.await_args_list == [call(int(user_id), p) for p in parts[:-1]]
                        notifier.send_inline_keyboard.assert_awaited_once_with(
                            chat_id=int(user_id), text=parts[-1], buttons=frozen["inline_keyboard"],
                        )
                    else:
                        assert notifier.send_text.await_args_list == [call(int(user_id), p) for p in parts]
                        notifier.send_inline_keyboard.assert_not_awaited()
                    if request.message_type == "callback":
                        notifier.answer_callback_query.assert_awaited_once_with(f"synthetic-callback-{index}")
                    else:
                        notifier.answer_callback_query.assert_not_awaited()

                assert response.headers["content-type"].startswith("application/json")
                assert len(replies) == index + 1, "HTTP must invoke the real graph exactly once"
                actual_request, actual_response = replies[-1]
                wire_request = request.model_copy(update={"message": request.callback_data}) if request.message_type == "callback" else request
                assert actual_request == wire_request, "HTTP request binding or namespace drift"

                if callback is not None and index == len(replay_turns) - 1:
                    before = (await store.get(stored_id)).model_dump()
                    rejected = await client.post("/api/chat", json={
                        "user_id": user_id, "message": callback.message,
                        "message_type": callback.message_type, "callback_data": callback.callback_data,
                    })
                    assert rejected.status_code == 400
                    assert rejected.json() == {"detail": "Message is required"}
                    assert len(replies) == index + 1
                    assert (await store.get(stored_id)).model_dump() == before
                return actual_response

            return dispatch

        result = await run_scenario(
            scenario_id, stored_id, replay_turns, session_store=store,
            handler_factory=make_http_handler,
        )

    differences = compare_results(result, expected)
    assert not differences, "HTTP golden snapshot drift:\n" + "\n".join(differences[:20])
    if channel == "chat":
        assert (await store.get(user_id)).model_dump() == untouched
        assert await store.get(stored_id) is not None
    return result
