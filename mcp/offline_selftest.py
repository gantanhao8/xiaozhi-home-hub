"""Offline self-test: spawn safe_calculator.py as a real stdio MCP server,
discover its tools, call add_numbers(37, 58), and assert the result.
No network involved. Exit code 0 = tool works end to end locally."""

import asyncio
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main() -> None:
    params = StdioServerParameters(
        command=sys.executable,
        args=["safe_calculator.py"],
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            names = [t.name for t in tools.tools]
            print("tools:", names)
            assert "add_numbers" in names, "add_numbers not discovered"
            result = await session.call_tool("add_numbers", {"a": 37, "b": 58})
            print("result:", result.content)
            import json
            payload = json.loads(result.content[0].text)
            assert payload == {"sum": 95}, f"unexpected payload: {payload}"
            print("PASS: add_numbers(37,58) = 95")


if __name__ == "__main__":
    asyncio.run(main())
