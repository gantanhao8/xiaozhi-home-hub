import logging
from mcp.server.fastmcp import FastMCP

logging.basicConfig(level=logging.INFO)  # 日志默认写到 stderr

mcp = FastMCP("XiaoZhiSafeCalculator")


@mcp.tool()
def add_numbers(a: int, b: int) -> dict:
    """需要精确相加两个整数时调用。每个输入范围为 -1000000 到 1000000。"""
    if not (-1_000_000 <= a <= 1_000_000 and -1_000_000 <= b <= 1_000_000):
        raise ValueError("每个输入必须在 -1000000 到 1000000 之间")
    return {"sum": a + b}


if __name__ == "__main__":
    mcp.run(transport="stdio")
