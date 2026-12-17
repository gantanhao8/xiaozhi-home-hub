"""Full-loop test for the Little Swan power tool: MCP call -> cloud -> washer.

Power ON, verify, power OFF, verify. Same channel as the Meiju app's remote
power button, so this is a safe real-device write test."""

import asyncio
import json
import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main() -> None:
    params = StdioServerParameters(command=sys.executable, args=["midea_mcp.py"])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            async def power(value: bool) -> dict:
                r = await session.call_tool("power_littleswan_washer", {"power": value})
                return json.loads(r.content[0].text)

            print("== power ON ==")
            on = await power(True)
            print(json.dumps(on, ensure_ascii=False, indent=2))
            assert on.get("result"), f"power on failed: {on}"

            print("\n== power OFF ==")
            off = await power(False)
            print(json.dumps(off, ensure_ascii=False, indent=2))
            assert off.get("result"), f"power off failed: {off}"

            print("\nPASS: washer powered on and back off via cloud")


if __name__ == "__main__":
    asyncio.run(main())
