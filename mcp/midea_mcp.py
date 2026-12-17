"""Midea/Little Swan washer MCP tools for the XiaoZhi agent (multi-brand demo).

Cloud transparent-control edition. The home network is a two-router setup
(PC behind a Huawei router, washer on the modem WiFi), so LAN control is
unreachable from the bridging PC. Every tool call logs into the Meiju cloud
with the credentials saved by midea_login.py and drives the washer through
the cloud transparent proxy - the exact channel the Meiju app's own remote
control uses. No device IP or LAN keys are involved.

Mode select / start / pause stay intentionally unexposed: the demo story is
"power it on like pressing the button", same as the Mi washer demo.
"""

import asyncio
import json
import logging
import os

from aiohttp import ClientSession
from mcp.server.fastmcp import FastMCP
from midealan.cloud import MeijuCloud
from midealan.const import ProtocolVersion
from midealan.devices import device_selector
from midealan.devices.db import DeviceAttributes

logging.basicConfig(level=logging.WARNING)

DEVICE_PATH = os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "midea_device.json")
)

mcp = FastMCP("MideaHome")

_NEED_LOGIN = (
    "小天鹅洗衣机信息不存在：请在这台电脑上运行 midea_login.bat 重新登录美的账号，"
    "然后对机器人说“再试一次”。"
)


class CloudWasher:
    """One tool-call-scoped cloud session wrapped around the DB washer."""

    def __init__(self, data: dict) -> None:
        self._data = data
        self._session: ClientSession | None = None
        self.device = None

    async def __aenter__(self) -> "CloudWasher":
        self._session = ClientSession()
        try:
            cloud = MeijuCloud("美的美居", self._session,
                               self._data["account"], self._data["password"])
            if not await cloud.login():
                raise RuntimeError("美的账号登录失败（密码可能被改，重跑 midea_login.bat）")
        except Exception:
            await self._session.close()
            self._session = None
            raise
        w_id = int(self._data["device_id"])

        device = device_selector(
            name=self._data.get("name") or "小天鹅洗衣机",
            device_id=w_id,
            device_type=int(self._data.get("type", 0xDB)),
            # Unused placeholders in cloud-only mode; the cloud proxy owns the
            # appliance session, so no LAN address or handshake keys exist.
            ip_address="0.0.0.0",
            port=6444,
            token="",
            key="",
            device_protocol=ProtocolVersion(int(self._data.get("protocol", 3))),
            model=self._data.get("model") or "00000000",
            subtype=int(self._data.get("subtype", 0)),
            customize="",
            sn8=self._data.get("sn8"),
        )
        device.set_cloud_send_factory(
            lambda frame, _id=w_id, _c=cloud: _c.send_transparent(_id, frame)
        )
        device.set_cloud_only(True)
        # open() starts the device's service task and captures the event loop;
        # without it a set_attribute from off-loop rejects with SocketException
        # (cloud sends out of the loop need _is_run + a captured loop to
        # marshal onto). refresh_status works either way, which is why status
        # succeeded while power failed before this call.
        await device.open()
        self.device = device
        return self

    async def __aexit__(self, *exc) -> None:
        if self.device is not None:
            self.device.close()
        if self._session is not None:
            await self._session.close()

    async def status(self) -> dict:
        # check_protocol=True lets the device probe V2/V3 framing over the
        # cloud, mirroring the CLI's cloud-only discovery path.
        await self.device.refresh_status(True)
        attrs = self.device.attributes
        return {
            "power": attrs.get(DeviceAttributes.power),
            "running": attrs.get(DeviceAttributes.start),
            "status": attrs.get(DeviceAttributes.status),
            "mode": attrs.get(DeviceAttributes.mode),
            "progress": attrs.get(DeviceAttributes.progress),
            "time_remaining_min": attrs.get(DeviceAttributes.time_remaining),
            "error_code": attrs.get(DeviceAttributes.error_code),
        }


def _load_data() -> dict | None:
    if not os.path.exists(DEVICE_PATH):
        return None
    with open(DEVICE_PATH, encoding="utf-8") as f:
        return json.load(f)


@mcp.tool()
async def list_midea_devices() -> dict:
    """列出美的/小天鹅侧已接入的设备（当前为小天鹅滚筒洗衣机，走美的云端通道）。
    用户问“家里有哪些美的设备/小天鹅洗衣机在不在”时调用。"""
    data = _load_data()
    if data is None:
        return {"error": _NEED_LOGIN}
    return {
        "count": 1,
        "devices": [
            {
                "name": data.get("name") or "小天鹅洗衣机",
                "model": data.get("model"),
                "channel": "美的云端",
            }
        ],
    }


@mcp.tool()
async def get_littleswan_washer_status() -> dict:
    """查询小天鹅滚筒洗衣机的状态：电源、是否运行、当前程序、洗涤进度、剩余时间、故障码。
    用户问“小天鹅洗衣机开着吗/洗到哪了/还有多久”时调用。"""
    data = _load_data()
    if data is None:
        return {"error": _NEED_LOGIN}
    try:
        async with CloudWasher(data) as washer:
            return await washer.status()
    except Exception as e:
        logging.exception("littleswan status failed")
        return {"error": f"查询失败: {e}"}


@mcp.tool()
async def power_littleswan_washer(power: bool) -> dict:
    """给小天鹅滚筒洗衣机开机或关机（相当于按机身的电源键，和美居 APP 的远程开机同一条通道）。
    power=True 开机进入待机、False 关机。用户说“打开小天鹅洗衣机/把小天鹅关了”时调用。
    注意：只开关电源，不会启动洗涤；要真洗衣服请在机身或美居 APP 上操作。"""
    data = _load_data()
    if data is None:
        return {"error": _NEED_LOGIN}
    try:
        async with CloudWasher(data) as washer:
            await washer.device.async_set_attribute(DeviceAttributes.power, power)
            # The set is fire-and-forget over the cloud; poll the appliance
            # until it echoes the new power bit (or give up). Polling also
            # keeps the session alive until the in-flight send has drained,
            # instead of closing it under a queued cloud request.
            state = None
            for _ in range(5):
                await asyncio.sleep(2)
                state = await washer.status()
                if state.get("power") == power:
                    return {"result": "小天鹅洗衣机已开机" if power else "小天鹅洗衣机已关机",
                            "state": state}
            return {"error": "洗衣机没有确认这次开关机（可能正在洗涤或被锁屏保护），状态如下",
                    "state": state}
    except Exception as e:
        logging.exception("littleswan power failed")
        return {"error": f"指令失败: {e}"}


if __name__ == "__main__":
    mcp.run(transport="stdio")
