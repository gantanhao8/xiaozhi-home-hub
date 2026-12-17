"""Xiaomi account login (run via xiaomi_login.bat, or with --via-file by Claude).

Credentials are pre-filled per the user's explicit instruction (2026-12-09).
Uses the local copy of miservice 3.0.1 instead of the installed miservice_fork,
because only 3.0.1 handles Xiaomi's SMS/email verification for new-device
logins (miservice_fork dies with KeyError 'userId' at exactly that point).

Saves the session token to ../xiaomi_token.json, which xiaomi_mcp.py loads
without ever seeing the password. The token file contains no password.

OTP input modes:
    (default)   type the SMS code in this window
    --via-file  poll ../otp_code.txt for the code (for non-interactive runs)
"""

import asyncio
import os
import sys

from aiohttp import ClientSession

# Prefer the local miservice 3.0.1 copy over the installed miservice_fork.
sys.path.insert(
    0,
    os.path.normpath(
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "miservice_301", "src")
    ),
)

from miservice import MiAccount  # noqa: E402  (resolves to the 3.0.1 copy above)

# Credentials cleared after first successful login (2026-12-09). The saved
# session token in ../xiaomi_token.json is enough to re-auth; if it ever
# expires, re-enter credentials here temporarily and clear them again.
XIAOMI_USER = ""
XIAOMI_PASS = ""

TOKEN_PATH = os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "xiaomi_token.json")
)
OTP_CODE_PATH = os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "otp_code.txt")
)

VIA_FILE = "--via-file" in sys.argv


async def otp_via_terminal(method: str) -> str:
    label = "短信" if method == "Phone" else "邮件"
    return await asyncio.get_running_loop().run_in_executor(
        None, input, f"小米已向该账号发送{label}验证码，请输入："
    )


async def otp_via_file(method: str) -> str:
    label = "短信" if method == "Phone" else "邮件"
    print(f"OTP_NEEDED: 小米已发送{label}验证码，等待 {OTP_CODE_PATH}", flush=True)
    for _ in range(150):  # ~5 minutes
        await asyncio.sleep(2)
        if os.path.exists(OTP_CODE_PATH):
            with open(OTP_CODE_PATH, encoding="utf-8") as f:
                code = f.read().strip()
            if code:
                os.remove(OTP_CODE_PATH)
                print(f"OTP received: {code}", flush=True)
                return code
    raise Exception("5 分钟内没有等到验证码文件")


async def main() -> None:
    print("正在登录小米账号……", flush=True)
    async with ClientSession() as session:
        account = MiAccount(
            session,
            XIAOMI_USER,
            XIAOMI_PASS,
            token_store=TOKEN_PATH,
            otp_callback=otp_via_file if VIA_FILE else otp_via_terminal,
        )
        ok = await account.login("xiaomiio")
    if not ok:
        err = getattr(account, "_login_error", "") or "unknown"
        print(f"\nLOGIN_FAILED: {err[:800]}", flush=True)
        sys.exit(2)
    print(f"\nLOGIN_OK: 会话已保存到 {TOKEN_PATH}", flush=True)
    print("token 文件里没有密码。可以对机器人说“我家里有哪些小米设备”来验证。", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
