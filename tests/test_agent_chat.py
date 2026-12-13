"""Tests for the CLI chat agent (no OpenAI or MCP network calls)."""

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from agent.chat import ChatAgent, _mcp_tools_to_openai


def _tool_call(call_id: str, name: str, arguments: str) -> SimpleNamespace:
    return SimpleNamespace(
        id=call_id, function=SimpleNamespace(name=name, arguments=arguments)
    )


class TestSystemPrompt:
    def test_default_vin_is_given_to_the_model(self):
        agent = ChatAgent(MagicMock(), default_vin="WVWTEST123")
        assert "WVWTEST123" in agent._messages[0]["content"]

    def test_no_vin_hint_without_default_vin(self):
        agent = ChatAgent(MagicMock())
        assert "VIN" not in agent._messages[0]["content"]


class TestHandleToolCalls:
    async def test_tool_result_is_appended(self):
        mcp = MagicMock()
        mcp.call_tool = AsyncMock(return_value={"battery_level_pct": 80})
        agent = ChatAgent(mcp)

        await agent._handle_tool_calls(
            [_tool_call("c1", "get_vehicle_battery", '{"vin": "WVW1"}')]
        )

        mcp.call_tool.assert_awaited_once_with("get_vehicle_battery", {"vin": "WVW1"})
        assert agent._messages[-1] == {
            "role": "tool",
            "tool_call_id": "c1",
            "content": json.dumps({"battery_level_pct": 80}),
        }

    async def test_default_vin_is_added_when_the_model_omits_it(self):
        mcp = MagicMock()
        mcp.list_tools = AsyncMock(
            return_value=[
                {
                    "name": "get_vehicle_battery",
                    "description": "",
                    "inputSchema": {"type": "object", "properties": {"vin": {"type": "string"}}},
                },
                {"name": "ping", "description": "", "inputSchema": None},
            ]
        )
        mcp.call_tool = AsyncMock(return_value={})
        agent = ChatAgent(mcp, default_vin="WVWTEST123")
        await agent.initialize()

        await agent._handle_tool_calls(
            [
                _tool_call("c1", "get_vehicle_battery", "{}"),
                _tool_call("c2", "get_vehicle_battery", '{"vin": ""}'),
                _tool_call("c3", "get_vehicle_battery", '{"vin": "WVWOTHER"}'),
                _tool_call("c4", "ping", "{}"),
            ]
        )

        assert [c.args for c in mcp.call_tool.await_args_list] == [
            ("get_vehicle_battery", {"vin": "WVWTEST123"}),
            ("get_vehicle_battery", {"vin": "WVWTEST123"}),
            ("get_vehicle_battery", {"vin": "WVWOTHER"}),
            ("ping", {}),
        ]

    async def test_malformed_arguments_still_produce_a_tool_message(self):
        mcp = MagicMock()
        mcp.call_tool = AsyncMock(return_value={})
        agent = ChatAgent(mcp)

        await agent._handle_tool_calls(
            [
                _tool_call("c1", "get_vehicle_battery", "{not json"),
                _tool_call("c2", "get_vehicle_battery", "[]"),
            ]
        )

        mcp.call_tool.assert_not_awaited()
        replies = agent._messages[-2:]
        assert [m["tool_call_id"] for m in replies] == ["c1", "c2"]
        assert all("error" in json.loads(m["content"]) for m in replies)


def test_mcp_tools_to_openai_defaults_missing_schema():
    converted = _mcp_tools_to_openai(
        [{"name": "t", "description": "d", "inputSchema": None}]
    )
    assert converted == [
        {
            "type": "function",
            "function": {
                "name": "t",
                "description": "d",
                "parameters": {"type": "object", "properties": {}},
            },
        }
    ]
