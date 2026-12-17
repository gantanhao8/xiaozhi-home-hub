"""Self-test for xiaomi_mcp.py: spawn it as a stdio MCP server, verify tool
discovery, then call every READ-ONLY tool for real against the Xiaomi cloud
(no writes — write tools like control_fan/start_washer are verified by the
user's voice test, not here)."""

import asyncio
import json
import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

HERE = os.path.dirname(os.path.abspath(__file__))
TOKEN_PATH = os.path.normpath(os.path.join(HERE, "..", "xiaomi_token.json"))

EXPECTED_TOOLS = {
    "list_xiaomi_devices",
    "get_home_environment",
    "get_fan_status",
    "control_fan",
    "get_washer_status",
    "start_washer",
    "pause_washer",
    "stop_washer",
    "control_camera",
}

READ_ONLY_TOOLS = [
    ("list_xiaomi_devices", {}),
    ("get_home_environment", {}),
    ("get_fan_status", {}),
    ("get_washer_status", {}),
    ("control_camera", {}),  # no power arg -> status only
]


async def main() -> None:
    assert os.path.exists(TOKEN_PATH), "run xiaomi_login.bat first"
    params = StdioServerParameters(command=sys.executable, args=["xiaomi_mcp.py"])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            names = {t.name for t in tools.tools}
            print("tools:", sorted(names))
            missing = EXPECTED_TOOLS - names
            assert not missing, f"missing tools: {missing}"

            for tool_name, args in READ_ONLY_TOOLS:
                result = await session.call_tool(tool_name, args)
                payload = json.loads(result.content[0].text)
                print(f"\n{tool_name}:")
                print(json.dumps(payload, ensure_ascii=False, indent=2))
                assert "error" not in payload, f"{tool_name} returned error: {payload}"

            print("\nPASS: all read-only tools responded without error")


if __name__ == "__main__":
    asyncio.run(main())
