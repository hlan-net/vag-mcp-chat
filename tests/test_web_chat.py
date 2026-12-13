"""Tests for the web chat HTTP handlers (no OpenAI calls are made)."""

import json
from unittest.mock import patch

import pytest
from starlette.applications import Starlette
from starlette.routing import Route
from starlette.testclient import TestClient

from server.web import chat


@pytest.fixture
def client():
    app = Starlette(
        routes=[
            Route("/api/chat", chat.chat_endpoint, methods=["POST"]),
            Route("/api/chat/clear", chat.clear_session_endpoint, methods=["POST"]),
        ]
    )
    with patch.dict(chat._sessions, clear=True), TestClient(app) as test_client:
        yield test_client


def _events(response) -> list[dict]:
    return [
        json.loads(line[len("data: "):])
        for line in response.text.splitlines()
        if line.startswith("data: ")
    ]


class TestChatEndpoint:
    @pytest.mark.parametrize(
        "kwargs",
        [
            {"content": b"not json"},
            {"json": ["a", "list"]},
            {"json": {"message": "   "}},
            {"json": {"message": 42}},
        ],
    )
    def test_invalid_body_yields_error_event(self, client, kwargs):
        resp = client.post("/api/chat", **kwargs)
        assert resp.status_code == 400
        assert _events(resp) == [{"type": "error", "message": "Empty message"}]

    def test_oversized_message_is_rejected_and_not_stored(self, client):
        with patch.object(chat, "_MAX_MESSAGE_CHARS", 10):
            resp = client.post("/api/chat", json={"message": "x" * 11, "session_id": "s1"})
        assert resp.status_code == 413
        assert _events(resp)[0]["type"] == "error"
        assert "s1" not in chat._sessions

    def test_oversized_body_is_rejected_by_declared_length(self, client):
        with patch.object(chat, "_MAX_BODY_BYTES", 64):
            resp = client.post(
                "/api/chat", json={"message": "hi", "session_id": "s" * 100}
            )
        assert resp.status_code == 413
        assert _events(resp)[0]["type"] == "error"
        assert not chat._sessions

    def test_oversized_body_without_declared_length_is_rejected(self, client):
        def chunks():
            yield b'{"message": "hi", "session_id": "'
            yield b"s" * 100
            yield b'"}'

        with patch.object(chat, "_MAX_BODY_BYTES", 64):
            resp = client.post("/api/chat", content=chunks())
        assert resp.status_code == 413
        assert not chat._sessions

    async def test_chunk_beyond_the_limit_is_not_buffered(self):
        class UnbufferableChunk:
            """Reports a length but cannot be copied into a buffer."""

            def __len__(self):
                return 100

        class FakeRequest:
            headers: dict = {}

            async def stream(self):
                yield b'{"message": "'
                yield UnbufferableChunk()

        with patch.object(chat, "_MAX_BODY_BYTES", 64):
            with pytest.raises(chat._BodyTooLarge):
                await chat._json_object(FakeRequest())

    def test_body_at_the_limit_is_accepted(self, client):
        payload = json.dumps({"message": "hi", "session_id": "s1"}).encode()
        with (
            patch.object(chat, "_MAX_BODY_BYTES", len(payload)),
            patch("server.settings.settings.openai_api_key", ""),
        ):
            resp = client.post("/api/chat", content=payload)
        assert resp.status_code == 200
        assert "s1" in chat._sessions

    def test_oversized_session_id_is_replaced(self, client):
        long_id = "s" * (chat._MAX_SESSION_ID_CHARS + 1)
        with patch("server.settings.settings.openai_api_key", ""):
            client.post("/api/chat", json={"message": "hi", "session_id": long_id})
        assert long_id not in chat._sessions
        assert len(chat._sessions) == 1

    def test_missing_api_key_yields_error_event(self, client):
        with patch("server.settings.settings.openai_api_key", ""):
            resp = client.post("/api/chat", json={"message": "hi", "session_id": "s1"})
        events = _events(resp)
        assert events[0]["type"] == "error"
        assert "OPENAI_API_KEY" in events[0]["message"]


class TestClearSessionEndpoint:
    def test_clears_existing_session(self, client):
        chat._sessions["s1"] = [{"role": "user", "content": "hi"}]
        resp = client.post("/api/chat/clear", json={"session_id": "s1"})
        assert resp.status_code == 200
        assert "s1" not in chat._sessions

    @pytest.mark.parametrize(
        "kwargs",
        [
            {"content": b"not json"},
            {"json": ["a", "list"]},
            {"json": {"session_id": ["unhashable"]}},
            {"json": {}},
        ],
    )
    def test_invalid_body_is_ignored(self, client, kwargs):
        resp = client.post("/api/chat/clear", **kwargs)
        assert resp.status_code == 200

    def test_oversized_body_is_rejected(self, client):
        with patch.object(chat, "_MAX_BODY_BYTES", 16):
            resp = client.post("/api/chat/clear", json={"session_id": "s" * 64})
        assert resp.status_code == 413


class TestSessionStore:
    def test_least_recently_used_session_is_evicted(self):
        with patch.dict(chat._sessions, clear=True), patch.object(chat, "_MAX_SESSIONS", 2):
            first = chat._get_history("a")
            chat._get_history("b")
            assert chat._get_history("a") is first  # touch "a"; "b" is now oldest
            chat._get_history("c")
            assert list(chat._sessions) == ["a", "c"]

    def test_history_length_is_capped(self, client):
        chat._sessions["s1"] = [{"role": "user", "content": str(i)} for i in range(10)]
        with (
            patch.object(chat, "_MAX_HISTORY_MESSAGES", 4),
            patch("server.settings.settings.openai_api_key", ""),
        ):
            client.post("/api/chat", json={"message": "latest", "session_id": "s1"})
        history = chat._sessions["s1"]
        assert len(history) == 4
        assert history[-1] == {"role": "user", "content": "latest"}


class TestDispatch:
    async def test_unknown_tool_returns_error(self):
        assert "error" in await chat._dispatch("no_such_tool", {})
