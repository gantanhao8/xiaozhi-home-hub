# 小智 · 家庭中枢（xiaozhi-home-hub）

> 一台 ESP32-S3 桌面机器人，被改造成会聊天的家庭设备管家：
> **一句话，跨品牌控制家电**——已验证小米、美的/小天鹅两个品牌，架构上可无限扩展。

🎬 **演示视频（B 站）**：https://www.bilibili.com/video/BV1vwmRzjEen/

---

## 项目故事

家里每买一个品牌的智能设备，就要多装一个 APP：米家的管小米，美居的管美的。
我想验证一个更自然的交互：**不挑品牌、不装多个 APP，对桌面上一个有表情、有性格的机器人说话，它来调度一切。**

选 MCP（Model Context Protocol，大模型界的"USB 接口"）作为工具协议的原因：
**每接入一个新品牌，只需要在 PC 侧加一个服务进程，机器人固件零改动。**
未来把它放大成能在家里自动跟随的机器人形态时，"跟随 + 对话 + 跨品牌控制"这套架构原样复用——
形态放大只是工程问题，不是架构问题。

## 系统架构

```mermaid
flowchart LR
    U["用户"] -->|"语音"| R["ESP-S3 桌面机器人<br/>(自编译固件)"]
    R -->|"WebSocket 音频流"| C["小智云端<br/>(语音识别 + 大模型)"]
    C -->|"MCP tools/call"| B["PC 桥接进程<br/>mcp_pipe.py"]
    B --> X["xiaomi_mcp.py<br/>小米云 API"]
    B --> M["midea_mcp.py<br/>美的云透传"]
    X --> XA["米家洗衣机 / 冷风扇<br/>摄像机 / 温湿度计"]
    M --> MA["小天鹅滚筒洗衣机<br/>TG100APUREPRO"]
    W["手机浏览器"] -->|"HTTP + WebSocket :8080<br/>实时画面 + 方向键"| R
```

- **语音链路**：唤醒词（离线 WakeNet）→ 小智云端识别 + 大模型理解 → 模型决定调用哪个工具
- **网页控制台**：机器人固件内嵌 HTTP 服务器，浏览器打开即得实时画面（MJPEG）与全部 MCP 工具——网页与语音共用同一套工具
- **多品牌接入层**：桥接进程上每挂一个 MCP 服务 = 一个新品牌，机器人无感

## 项目出处与致谢（License 与衍生关系）

本仓库是**增量作品**，站在两个优秀的开源项目上：

| 上游 | 说明 | License |
|---|---|---|
| [78/xiaozhi-esp32](https://github.com/78/xiaozhi-esp32) | 虾哥开源的「小智 AI」ESP32 对话机器人固件（GitHub 80k+ star） | MIT |
| [ESP-SparkBot](https://oshwhub.com/esp-college/esp-sparkbot)（立创开源平台 esp-college 官方工程） | 乐鑫官方桌面机器人硬件平台，硬件电路参考 ESP32-S3-EYE 等官方开发板 | GPL 3.0（硬件工程） |

**本仓库的增量工作**（不含上游已有能力）：

1. **多品牌 MCP 接入层**——小米云 API + 美的云透传双通道，`mcp/`
2. **网页控制台**——内嵌 HTTP + WebSocket 服务器：实时画面、方向键驾驶、全工具调用，`firmware/patches/0003~0006`
3. **跨路由器网络适配**——家庭网络为光猫 + 二级路由结构，LAN 直控不可达，改走美的云透传通道（与美居 APP 远程控制同路径）
4. **换料硬件适配**——复刻版摄像头为 GC2145（非官方 OV2640），DVP 驱动、拍照链路、屏幕预览全流程适配
5. **动作队列**——底盘指令排队执行，多动作连续调用不再互相覆盖
6. **OTA 防覆盖**——自定义固件三层防护（版本盾 / 忽略云端固件段 / 拒绝运行时刷机）
7. **真机踩坑修复**——WebSocket 回包生命周期、弱 WiFi 流媒体降档等，见下方"踩坑记录"

## 目录结构

```
xiaozhi-home-hub/
├── README.md                  # 本文档
├── firmware/
│   ├── README.md               # 固件构建/烧录指南
│   └── patches/                # 对上游 xiaozhi-esp32 的 6 个增量提交（git am 应用）
├── mcp/                        # 多品牌 MCP 接入层（PC 侧）
│   ├── xiaomi_mcp.py           #   小米：10 个工具（洗衣机/风扇/摄像机/温湿度）
│   ├── midea_mcp.py            #   美的：小天鹅洗衣机（云端透传）
│   ├── xiaomi_login.py         #   小米账号登录（处理新设备短信 OTP）
│   ├── midea_login.py          #   美的账号登录（自动发现 0xDB 滚筒洗衣机）
│   └── *_selftest.py           #   各工具离线/在线自测
├── tools/                      # 工程脚本
│   ├── flash_firmware.py       #   NVS 保留式烧录（不抹配网绑定）
│   ├── archive_firmware.py     #   固件归档（sha256 + manifest + diff）
│   ├── eaf_tool.py             #   EAF 表情动画编解码（自制素材管线）
│   ├── make_greetings.py      #   开场白 TTS 素材生成
│   └── check_layout.py         #   表情布局出界校验
└── docs/
    └── 01-角色与表情设定-v1.md  # 人设提示词与表情系统设定
```

## 快速开始

### 1. 固件（机器人本体）

```sh
git clone https://github.com/78/xiaozhi-esp32.git
cd xiaozhi-esp32
git checkout 64fce18                      # 本补丁序列的基线
git am /path/to/xiaozhi-home-hub/firmware/patches/*.patch
python scripts/build.py espressif/esp-sparkbot --name esp-sparkbot \
    --language zh-CN --build-options-json "{\"display_style\":\"emote\"}"
```

烧录用 `tools/flash_firmware.py`（校验 sha256、**绕开 NVS 分区保留配网与账号绑定**）。
详见 [firmware/README.md](firmware/README.md)。

### 2. MCP 桥接（PC 侧，多品牌控制）

```sh
python -m venv .venv
.venv/Scripts/pip install mcp aiohttp miservice==3.0.1 midea-lan   # Windows 示例
```

1. 登录小智控制台 → 智能体 → 扩展能力 → MCP 接入点，复制 WebSocket 端点，写入 `.env`：
   `MCP_ENDPOINT=wss://api.xiaozhi.me/mcp/?token=...`（**端点是凭据，勿提交勿截图**）
2. `python xiaomi_login.py` 登录小米账号（首次会触发短信验证码），
   `python midea_login.py` 登录美的账号（自动发现洗衣机）
3. 配置 `mcp_config.json`（模板见 `mcp/mcp_config.example.json`），
   运行官方桥接 `mcp_pipe.py`（来自 [78/mcp-calculator](https://github.com/78/mcp-calculator)）
4. 对机器人说："打开小米洗衣机""小天鹅洗衣机什么状态""打开小天鹅洗衣机"

会话凭据保存在仓库外的 `xiaomi_token.json` / `midea_device.json`，
`.gitignore` 已将它们全部拦截——**任何凭据都不应出现在任何提交里**。

## 真机踩坑记录

调试档案按时间序，每条都是真机上复现并解决（或明确搁置）的问题：

1. **换料摄像头**：复刻板摄像头实为 GC2145（I2C 0x3C），非官方 OV2640（0x30）。
   XCLK 16→20MHz、RGB565 大端 800×600、字节序双路径处理（AI 上传要小端 / 面板要大端）。
2. **缩放三重影**：esp_imgfx 缩放器无源 stride 参数，直接喂子区域导致逐行漂移；
   先 crop 出紧凑缓冲再 scale 解决。
3. **take_photo 注册被吞**：官方把它包在 `#ifdef HAVE_LVGL` 里，emote 显示风格下
   静默不注册——AI 一本正经地编造"拍了照"回答。移出宏后正常。
4. **官方 OTA 会覆盖自编译固件**：三层防护（版本号 10.9.0 永远高于云端 / 忽略
   firmware 段含 force 标志 / `UpgradeFirmware()` 拒绝任意运行时 URL，堵住 MCP 工具旁路）。
5. **WebSocket 回包静默丢失**：`tools/call` 经主任务异步调度，回包时 HTTP handler
   已返回、`req` 失效——快工具回包秒到、动作工具永远丢回包。改为
   `httpd_queue_work` + 按 socket fd 异步发送。上游 otto-robot 板存在同款缺陷。
6. **弱 WiFi 的流媒体经济学**：MJPEG 全尺寸流（25KB/1.2s）会挤占语音带宽导致
   对话无响应 + 僵尸连接耗尽 socket 池。解法：默认快照、视频手动开、5 分钟自动停、
   `MSG_PEEK` 秒杀半开连接、帧降采样到 320×240（带宽降 2/3）。
7. **双路由器网络**：光猫（WiFi 设备）+ 二级华为路由（PC），UDP 广播不可跨路由，
   LAN 直控无解 → 美的改走**云端透传**（与美居 APP 远程控制同通道），反而更稳。
8. **美的登录体系**：美居 APP 默认手机号+短信验证码，无密码——`midealan` 只支持
   密码登录；在 APP"账号与安全"里补设密码解决。
9. **小米新设备登录**：miservice_fork 遇新设备风控死于 `KeyError: 'userId'`；
   换 miservice 3.0.1（支持短信 OTP 交互）解决。
10. **洗衣机 -704030023**：关机状态下拒绝模式设置与动作指令（读正常写报错）。
    先发电源位再操作——这正是 APP 能控而裸 API 不能的原因。
11. **midealan cloud-only 模式**：`set_attribute` 走后台线程路径，必须先
    `await device.open()` 启动服务任务，否则 `SocketException`；且 set 是
    fire-and-forget，需轮询 status 确认执行。
12. **未解之案（诚实记录）**：复刻板 0x68 处有非官方 IMU（WHO_AM_I 读 0x27，
    已排除 BMI270/QMI8658/MPU/SH3001），上电无数据输出。"拿起打招呼"暂以
    闲置 30 分钟主动搭话 + 溜达替代，拿起检测留待芯片破案。

## Roadmap

- [ ] 原创外壳：3ds Max 基于官方 STL 基准重设计（呆毛/腮红），头身之间加中继件抬高摄像头视线
- [ ] 人脸识别打招呼（绑定"被拿起来对着脸"场景）
- [ ] 家庭安防联动（摄像头事件 → 机器人主动播报）
- [ ] 形态畅想：放大一号 → 家庭跟随机器人，走到哪个房间控制哪个房间

## License

本仓库新增代码采用 MIT License。
固件补丁为 [78/xiaozhi-esp32](https://github.com/78/xiaozhi-esp32)（MIT）的衍生作品；
硬件平台信息见 [ESP-SparkBot 官方工程](https://oshwhub.com/esp-college/esp-sparkbot)（GPL 3.0）。
