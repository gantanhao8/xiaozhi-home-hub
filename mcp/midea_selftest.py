"""Offline self-test for midea_mcp.py: tool discovery + status-only call.

Requires the washer info from midea_login.py. Only the READ-ONLY tool runs
against the real device (LAN); power on/off stays a voice-verified operation,
same policy as the xiaomi selftest."""

import asyncio
import json
import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

HERE = os.path.dirname(os.path.abspath(__file__))
DEVICE_PATH = os.path.normpath(os.path.join(HERE, "..", "midea_device.json"))

EXPECTED_TOOLS = {"list_midea_devices", "get_littleswan_washer_status",
                  "power_littleswan_washer"}


async def main() -> None:
    params = StdioServerParameters(command=sys.executable, args=["midea_mcp.py"])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            names = {t.name for t in tools.tools}
            print("tools:", sorted(names))
            assert EXPECTED_TOOLS <= names, f"missing: {EXPECTED_TOOLS - names}"

            result = await session.call_tool("get_littleswan_washer_status", {})
            payload = json.loads(result.content[0].text)
            print("status:", json.dumps(payload, ensure_ascii=False, indent=2))

            if not os.path.exists(DEVICE_PATH):
                assert "error" in payload and "midea_login" in payload["error"], payload
                print("PASS: friendly NEED_LOGIN message without device info")
            else:
                assert "error" not in payload, f"status failed: {payload}"
                print("PASS: real washer status retrieved over LAN")


if __name__ == "__main__":
    asyncio.run(main())
