"""api_agent.py cuts long tool output to --tool-chars before the model sees it (no network)."""

import api_agent
from hud.agents.types import OpenAIChatConfig
from hud.types import TextContent, ToolCall, ToolResult


def test_tool_output_is_cut():
    api_agent.TOOL_CHARS = 10
    agent = api_agent.LocalAgent(OpenAIChatConfig(model="m", model_client=object()))
    msg = agent._format_result(ToolCall(id="1", name="bash", arguments={}),
                               ToolResult(content=[TextContent(type="text", text="x" * 25)]), None)
    text = str(msg)
    assert "x" * 10 in text and "x" * 11 not in text and "15 more characters" in text
