# MCP 多品牌接入层（PC 侧）

每挂一个 MCP 服务 = 接入一个品牌。机器人固件零改动——这就是把"控制所有品牌家电"
从口号变成架构事实的方式。

## 依赖

```sh
python -m venv .venv
# Windows
.venv/Scripts/pip install mcp aiohttp miservice==3.0.1 midea-lan
```

- `miservice==3.0.1`：唯一支持小米新设备**短信 OTP 登录**的版本
  （miservice_fork 会死于 `KeyError: 'userId'`，见主 README 踩坑记录 #9）
- `midea-lan`：美的/小天鹅设备库，本仓库使用其**云端透传**通道
- 桥接本体用官方 [78/mcp-calculator](https://github.com/78/mcp-calculator) 的 `mcp_pipe.py`

## 首次配置

1. **桥接端点**：登录 [小智控制台](https://xiaozhi.me/console/) → 智能体 → 扩展能力 →
   MCP 接入点，复制 WebSocket 地址写入 `.env`：
   ```
   MCP_ENDPOINT=wss://api.xiaozhi.me/mcp/?token=...
   ```
   **端点即凭据**：不进 git、不进截图、不进任何日志。

2. **小米**：`python xiaomi_login.py`（交互输入账号密码；触发风控时会等短信验证码，
   落在 `../otp_code.txt`，也可改交互输入）。会话存 `../xiaomi_token.json`。

3. **美的**：APP"账号与安全"里**补设密码**（美居默认只有短信验证码登录，库不支持），
   然后 `python midea_login.py`。自动发现 type 0xDB 滚筒洗衣机并存 `../midea_device.json`。

4. **桥接配置**：参考 `mcp_config.example.json` 写 `mcp_config.json`，运行 `python mcp_pipe.py`。

## 工具清单

**xiaomi_mcp.py（小米，10 个）**：设备列表 / 温湿度 / 冷风扇状态与控制（开关、
1~4 档、直风-自然风-睡眠-冷风、摆风、水冷）/ 迷你洗衣机状态、电源、启动、暂停、
停止 / 摄像机开关与状态。洗衣机控制已处理 `-704030023`（关机拒绝写，先开机再操作）。

**midea_mcp.py（美的/小天鹅，3 个）**：设备列表 / 洗衣机状态（电源、程序、进度、
剩余时间、故障码）/ 电源开关（云端透传，与美居 APP 远程控制同通道；
跨路由器网络下唯一可用路径）。故意不暴露"启动洗涤"——演示口径与安全考虑。

## 自测

```sh
python offline_selftest.py     # 加法工具（官方 quickstart 冒烟）
python xiaomi_selftest.py      # 小米全部只读工具打真实云端
python midea_selftest.py       # 小天鹅状态查询（只读）
python midea_write_test.py     # 小天鹅开关机全回路（真实写测试）
```

## 安全模型

- 凭据文件（`xiaomi_token.json` / `midea_device.json` / `.env` / `otp_code.txt`）
  一律存仓库外，且已列入 `.gitignore` 双保险
- `midea_device.json` 含美的账号密码（美的会话无法像小米 token 一样离线续期，
  只能如此）——**该文件永不分享、永不上传**
- 工具返回值不含任何设备 token；错误信息引导"重新登录"而非泄露内部状态
