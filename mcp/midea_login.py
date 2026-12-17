"""Midea/Meiju account login + washer discovery — run once, saves device info.

The home network turned out to be a two-router setup (PC sits behind a
Huawei router on 192.168.3.x, the washer is on the modem WiFi 192.168.1.x),
so LAN UDP discovery and LAN control are unreachable from this PC. The cloud
transparent-control path (the same channel the Meiju app uses for remote
control) is used instead - it needs no device IP at all.

Flow:
  1. Meiju cloud login (account + password) -> session
  2. List appliances -> find the front-load washer (type 0xDB)
  3. Save account+password+device info to ../midea_device.json
     (the password is stored locally because the Meiju session cannot be
     renewed offline the way the Xiaomi token can; the file lives next to
     xiaomi_token.json and must never be committed or shared)

Chinese-only output to match the xiaomi script.
"""

import asyncio
import getpass
import json
import os
import sys

from aiohttp import ClientSession

from midealan.cloud import MeijuCloud

OUT_PATH = os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "midea_device.json")
)

WASHER_TYPE = 0xDB  # front-load washer


async def main() -> None:
    account = input("美的美居账号（手机号）: ").strip()
    if not account:
        print("未输入账号，退出。")
        sys.exit(1)
    password = getpass.getpass("密码（输入时不显示）: ")
    if not password:
        print("未输入密码，退出。")
        sys.exit(2)

    print("\n[1/2] 正在登录美的美居云……")
    async with ClientSession() as session:
        cloud = MeijuCloud("美的美居", session, account, password)
        if not await cloud.login():
            print("\n登录失败。可能账号/密码不对，或触发了验证码流程（该库不支持）。")
            print("请把上面的报错原样发给 Claude。")
            sys.exit(3)

        print("\n[2/2] 正在获取账号下设备列表……")
        appliances = await cloud.list_appliances(None) or {}
        if not appliances:
            print("  云端设备列表为空（确认美居 APP 里能看到洗衣机）。")
            sys.exit(4)
        for dev_id, info in appliances.items():
            mark = " ← 滚筒洗衣机" if info.get("type") == WASHER_TYPE else ""
            print(f"  云端: id={dev_id} type=0x{info['type']:02X} "
                  f"online={info.get('online')} model={info.get('model', '')}{mark}")

        washer = {k: v for k, v in appliances.items() if v.get("type") == WASHER_TYPE}
        if not washer:
            print("\n账号下没有找到滚筒洗衣机（type 0xDB）。把上面打印的设备类型发给 Claude。")
            sys.exit(5)
        if len(washer) > 1:
            print(f"\n发现 {len(washer)} 台滚筒洗衣机，默认用第一台。")
        w_id, w_info = next(iter(washer.items()))

        device = {
            "name": w_info.get("name") or "小天鹅洗衣机",
            "device_id": w_id,
            "type": WASHER_TYPE,
            "model": w_info.get("model") or w_info.get("sn8") or "00000000",
            "account": account,
            "password": password,
        }
        with open(OUT_PATH, "w", encoding="utf-8") as f:
            json.dump(device, f, ensure_ascii=False, indent=2)

    print(f"\n登录成功，洗衣机信息已保存到: {OUT_PATH}")
    print("注意：该文件里有账号密码（云端会话无法像小米一样离线续期，只能这样存），")
    print("      千万不要上传/共享这个文件。接下来运行 midea_selftest 验证云端控制。")


if __name__ == "__main__":
    asyncio.run(main())
