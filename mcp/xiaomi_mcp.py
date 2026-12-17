"""Xiaomi smart-home MCP tools for the XiaoZhi agent.

Runs on the user's PC behind mcp_pipe.py; authenticates to the Xiaomi cloud
only via the token file saved by xiaomi_login.py (no credentials here).
Device DIDs come from the account device list fetched 2026-12-09; the two
retired devices (10kg washer, S2 humidifier) are intentionally absent.

MIoT property/action IDs were derived from the official specs:
  dmaker.fan.p44 / mibx2.washer.v13 / chuangmi.camera.066a01 /
  miaomiaoce.sensor_ht.t9   (see spec_dump.py for the source of truth)
"""

import asyncio
import logging
import os

from aiohttp import ClientSession, ClientTimeout
from mcp.server.fastmcp import FastMCP
from miservice import MiAccount, MiIOService

logging.basicConfig(level=logging.INFO)

TOKEN_PATH = os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "xiaomi_token.json")
)

mcp = FastMCP("XiaomiHome")

_NEED_LOGIN = (
    "小米账号会话不存在或已过期：请在这台电脑上运行 xiaomi_login.bat 重新登录，"
    "然后对机器人说“再试一次”。"
)

# (did, human name) — from the account device list, 2026-12-09
FAN_DID = "991832650"  # 米家智能蒸发式冷风扇 dmaker.fan.p44
WASHER_DID = "834202801"  # 米家Mini洗衣机 1kg mibx2.washer.v13
CAMERA_DID = "1067571366"  # 小米智能摄像机 母婴看护版 chuangmi.camera.066a01
SENSOR_DID = "blt.3.1l1kgfmjckg00"  # 米家智能温湿度计3 miaomiaoce.sensor_ht.t9 (BLE)

FAN_MODES = {"直风": 0, "自然风": 1, "睡眠": 2, "冷风": 3}
WASH_MODES = {"内衣": 1, "婴儿": 2, "快洗": 3, "漂脱": 4, "轻柔": 5, "脱水": 6}

# Cloud returns -704030023 when the device rejects an operation for its
# current state (e.g. selecting a wash mode or stopping while powered off).
_STATE_CODE = -704030023


def _fan_mode_text(v):
    return {0: "直风", 1: "自然风", 2: "睡眠", 3: "冷风"}.get(v, f"未知({v})")


def _fan_fault_text(v):
    return {0: "正常", 1: "缺水", 2: "未连接"}.get(v, f"未知({v})")


def _wash_status_text(v):
    return {0: "关机", 1: "待机", 2: "已暂停", 3: "工作中", 4: "预约中", 5: "已完成"}.get(
        v, f"未知({v})"
    )


def _wash_run_text(v):
    return {
        0: "未运行",
        1: "执行预约任务中",
        2: "称重中",
        3: "预洗中",
        4: "浸泡中",
        5: "洗涤中",
        6: "漂洗中",
        7: "防皱浸泡中",
    }.get(v, f"未知({v})")


def _wash_mode_text(v):
    return {0: "无", 1: "内衣", 2: "婴儿洗", 3: "快洗", 4: "漂脱", 5: "轻柔", 6: "脱水", 7: "自定义"}.get(
        v, f"未知({v})"
    )


def _wash_fault_text(v):
    return {
        0: "无故障",
        1: "进水故障",
        2: "排水故障",
        3: "开盖故障",
        4: "排水故障",
        6: "水位传感器故障",
        7: "加热管故障",
    }.get(v, f"未知({v})")


def _sd_status_text(v):
    return {
        0: "正常",
        1: "未插卡",
        2: "已满",
        3: "损坏",
        4: "格式化中",
        5: "已弹出",
        6: "修复中",
        7: "弹出中",
    }.get(v, f"未知({v})")


async def _open_service():
    """Return (MiIOService | None, ClientSession). Caller must close the session."""
    session = ClientSession(timeout=ClientTimeout(total=20))
    account = MiAccount(session, "", "", token_store=TOKEN_PATH)
    if not account.token:
        await session.close()
        return None, None
    return MiIOService(account), session


def _friendly_error(e) -> str:
    msg = str(e)
    if "Login failed" in msg or "401" in msg:
        return _NEED_LOGIN
    return f"调用小米云端失败: {msg[:200]}"


async def _miot_action(svc, did, siid, aiid):
    """Run a MIoT action and normalize the response code (0 = success)."""
    result = await svc.miot_request(
        "action", {"did": did, "siid": siid, "aiid": aiid, "in": []}
    )
    if isinstance(result, list):
        result = result[0] if result else {}
    if isinstance(result, dict):
        return result.get("code", -1)
    return -1


async def _fan_state(svc) -> dict:
    vals = await svc.miot_get_props(
        FAN_DID, [(2, 1), (2, 2), (2, 3), (2, 4), (2, 6), (2, 7)]
    )
    power, level, mode, swing, cooler, fault = vals
    state = {
        "power": None if power is None else bool(power),
        "level": level,
        "mode": None if mode is None else _fan_mode_text(mode),
        "swing": None if swing is None else bool(swing),
        "water_cooling": None if cooler is None else bool(cooler),
        "fault": None if fault is None else _fan_fault_text(fault),
    }
    return state


# ============================================================================
# Tools
# ============================================================================


@mcp.tool()
async def list_xiaomi_devices() -> dict:
    """列出这个小米账号下的全部智能设备（名称、型号、设备ID）。
    用户问“我家里有哪些小米设备”，或需要先确认有哪些设备可控制时调用。"""
    svc, session = await _open_service()
    if svc is None:
        return {"error": _NEED_LOGIN}
    try:
        devices = await svc.device_list("full")
        result = [
            {"name": d.get("name"), "model": d.get("model"), "did": d.get("did")}
            for d in devices
        ]
        return {"count": len(result), "devices": result}
    except Exception as e:
        logging.exception("list_xiaomi_devices failed")
        return {"error": _friendly_error(e)}
    finally:
        await session.close()


@mcp.tool()
async def get_home_environment() -> dict:
    """读取家里米家温湿度计3的当前温度、湿度和电量。
    用户问“家里温度多少/湿度多少/温湿度计还有电吗”时调用。"""
    svc, session = await _open_service()
    if svc is None:
        return {"error": _NEED_LOGIN}
    try:
        temperature, humidity, battery = await svc.miot_get_props(
            SENSOR_DID, [(3, 1001), (3, 1002), (2, 1003)]
        )
        return {
            "temperature_c": temperature,
            "humidity_pct": humidity,
            "battery_pct": battery,
        }
    except Exception as e:
        logging.exception("get_home_environment failed")
        return {"error": _friendly_error(e)}
    finally:
        await session.close()


@mcp.tool()
async def get_fan_status() -> dict:
    """查询蒸发式冷风扇的当前状态：开关、档位、模式、摆风、水冷、故障（含缺水提醒）。
    用户问“风扇开着吗/现在几档/什么模式”时调用。"""
    svc, session = await _open_service()
    if svc is None:
        return {"error": _NEED_LOGIN}
    try:
        return await _fan_state(svc)
    except Exception as e:
        logging.exception("get_fan_status failed")
        return {"error": _friendly_error(e)}
    finally:
        await session.close()


@mcp.tool()
async def control_fan(
    power: bool | None = None,
    level: int | None = None,
    mode: str | None = None,
    swing: bool | None = None,
    water_cooling: bool | None = None,
) -> dict:
    """控制蒸发式冷风扇（开关/档位/模式/摆风/水冷），改完返回最新状态。
    power=True 开、False 关；level 档位 1~4；mode 为“直风/自然风/睡眠/冷风”之一；
    swing 摆风开/关；water_cooling 水冷雾化开/关（缺水时会失败，状态里会提示）。
    不需要改的字段就不传，只查状态请用 get_fan_status。"""
    svc, session = await _open_service()
    if svc is None:
        return {"error": _NEED_LOGIN}
    try:
        props = []
        if power is not None:
            props.append((2, 1, bool(power)))
        if level is not None:
            if not 1 <= level <= 4:
                return {"error": "档位必须是 1~4"}
            props.append((2, 2, level))
        if mode is not None:
            if mode not in FAN_MODES:
                return {"error": f"模式必须是 {'/'.join(FAN_MODES)} 之一"}
            props.append((2, 3, FAN_MODES[mode]))
        if swing is not None:
            props.append((2, 4, bool(swing)))
        if water_cooling is not None:
            props.append((2, 6, bool(water_cooling)))
        if not props:
            return {"error": "至少要传一个要改的参数"}

        codes = await svc.miot_set_props(FAN_DID, props)
        failed = [c for c in codes if c != 0]
        state = await _fan_state(svc)
        if failed:
            return {"error": f"部分设置未成功（云端返回码 {failed}）", "state": state}
        return {"result": "设置完成", "state": state}
    except Exception as e:
        logging.exception("control_fan failed")
        return {"error": _friendly_error(e)}
    finally:
        await session.close()


@mcp.tool()
async def get_washer_status() -> dict:
    """查询迷你洗衣机（1kg）的状态：开关、工作状态、当前环节、剩余时间、模式、已洗次数、故障。
    用户问“洗衣机开着吗/还有多久/洗完了吗/在洗什么”时调用。"""
    svc, session = await _open_service()
    if svc is None:
        return {"error": _NEED_LOGIN}
    try:
        power, status, run, left_min, mode, washed, fault = await svc.miot_get_props(
            WASHER_DID, [(2, 1), (2, 2), (2, 12), (2, 7), (2, 3), (2, 13), (2, 4)]
        )
        return {
            "power": None if power is None else bool(power),
            "status": None if status is None else _wash_status_text(status),
            "phase": None if run is None else _wash_run_text(run),
            "left_time_min": left_min,
            "mode": None if mode is None else _wash_mode_text(mode),
            "washed_times": washed,
            "fault": None if fault is None else _wash_fault_text(fault),
        }
    except Exception as e:
        logging.exception("get_washer_status failed")
        return {"error": _friendly_error(e)}
    finally:
        await session.close()


@mcp.tool()
async def power_washer(power: bool) -> dict:
    """给迷你洗衣机（1kg）开机或关机（相当于按洗衣机上的电源键）。
    power=True 开机（进入待机）、False 关机。用户说“打开洗衣机/洗衣机开机/把洗衣机关了”时调用。
    注意：这只开关电源，不会启动洗涤；要开始洗衣服请用 start_washer。"""
    svc, session = await _open_service()
    if svc is None:
        return {"error": _NEED_LOGIN}
    try:
        codes = await svc.miot_set_props(WASHER_DID, [(2, 1, bool(power))])
        if codes[0] != 0:
            if codes[0] == _STATE_CODE:
                return {"error": "洗衣机拒绝了开关机指令（可能正在洗，先停止再关机）"}
            return {"error": f"开关机指令未成功（云端返回码 {codes[0]}）"}
        return {"result": "洗衣机已开机" if power else "洗衣机已关机"}
    except Exception as e:
        logging.exception("power_washer failed")
        return {"error": _friendly_error(e)}
    finally:
        await session.close()


@mcp.tool()
async def start_washer(mode: str = "快洗") -> dict:
    """启动迷你洗衣机（1kg）开始洗涤：自动开机→选择模式→启动洗涤。
    mode 为“内衣/婴儿/快洗/漂脱/轻柔/脱水”之一，默认“快洗”。
    仅当用户明确要求“开始洗衣服/启动洗衣机洗衣服”时才调用；只是开机不开洗的话用 power_washer。"""
    svc, session = await _open_service()
    if svc is None:
        return {"error": _NEED_LOGIN}
    try:
        if mode not in WASH_MODES:
            return {"error": f"模式必须是 {'/'.join(WASH_MODES)} 之一"}

        # The device rejects mode changes and the start action while powered
        # off (-704030023), so power it on first — same as pressing the
        # power button in the Mi Home APP before starting a cycle.
        power = await svc.miot_get_prop(WASHER_DID, (2, 1))
        if power is not True:
            codes = await svc.miot_set_props(WASHER_DID, [(2, 1, True)])
            if codes[0] != 0:
                return {"error": f"开机指令未成功（云端返回码 {codes[0]}）"}
            await asyncio.sleep(2)  # let the device reach standby

        codes = await svc.miot_set_props(WASHER_DID, [(2, 3, WASH_MODES[mode])])
        if codes[0] != 0:
            if codes[0] == _STATE_CODE:
                return {"error": "洗衣机拒绝了模式设置（状态不允许，请稍后再试）"}
            return {"error": f"设置洗涤模式失败（云端返回码 {codes[0]}）"}
        code = await _miot_action(svc, WASHER_DID, 2, 1)  # Start Wash
        if code != 0:
            return {"error": f"启动指令未成功（云端返回码 {code}），请确认洗衣机门已关好"}
        return {"result": f"已启动（{mode}模式）"}
    except Exception as e:
        logging.exception("start_washer failed")
        return {"error": _friendly_error(e)}
    finally:
        await session.close()


@mcp.tool()
async def pause_washer() -> dict:
    """暂停迷你洗衣机（1kg）当前洗涤程序。用户明确要求“暂停洗衣机”时调用。"""
    svc, session = await _open_service()
    if svc is None:
        return {"error": _NEED_LOGIN}
    try:
        code = await _miot_action(svc, WASHER_DID, 2, 2)  # Pause
        if code != 0:
            if code == _STATE_CODE:
                return {"error": "洗衣机现在没有在洗，暂停不了"}
            return {"error": f"暂停指令未成功（云端返回码 {code}）"}
        return {"result": "已暂停"}
    except Exception as e:
        logging.exception("pause_washer failed")
        return {"error": _friendly_error(e)}
    finally:
        await session.close()


@mcp.tool()
async def stop_washer() -> dict:
    """停止迷你洗衣机（1kg）当前洗涤程序（不关机，回到待机）。
    用户明确要求“停止/取消洗衣服”时调用；要直接关机用 power_washer。"""
    svc, session = await _open_service()
    if svc is None:
        return {"error": _NEED_LOGIN}
    try:
        code = await _miot_action(svc, WASHER_DID, 2, 3)  # Stop Washing
        if code != 0:
            if code == _STATE_CODE:
                return {"error": "洗衣机现在没有在洗，不需要停止"}
            return {"error": f"停止指令未成功（云端返回码 {code}）"}
        return {"result": "已停止"}
    except Exception as e:
        logging.exception("stop_washer failed")
        return {"error": _friendly_error(e)}
    finally:
        await session.close()


@mcp.tool()
async def control_camera(power: bool | None = None) -> dict:
    """查看或开关家里的母婴看护摄像机。power=True 开机看护、False 关机（停止看护）。
    不传 power 时只返回当前状态（含移动侦测、SD 卡情况）。
    用户说“打开/关闭摄像机”或问“摄像机开着吗”时调用。"""
    svc, session = await _open_service()
    if svc is None:
        return {"error": _NEED_LOGIN}
    try:
        if power is not None:
            codes = await svc.miot_set_props(CAMERA_DID, [(2, 1, bool(power))])
            if codes[0] != 0:
                return {"error": f"开关指令未成功（云端返回码 {codes[0]}）"}
        cam_power, motion, sd = await svc.miot_get_props(
            CAMERA_DID, [(2, 1), (5, 1), (4, 1)]
        )
        return {
            "result": "已开机，正在看护" if power else ("已关机" if power is False else None),
            "power": None if cam_power is None else bool(cam_power),
            "motion_detection": None if motion is None else bool(motion),
            "sd_card": None if sd is None else _sd_status_text(sd),
        }
    except Exception as e:
        logging.exception("control_camera failed")
        return {"error": _friendly_error(e)}
    finally:
        await session.close()


if __name__ == "__main__":
    mcp.run(transport="stdio")
