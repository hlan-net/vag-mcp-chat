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
        assert resp.status_code == 200
        assert _events(resp) == [{"type": "error", "message": "Empty message"}]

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


class TestDispatch:
    async def test_unknown_tool_returns_error(self):
        assert "error" in await chat._dispatch("no_such_tool", {})
