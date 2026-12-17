# 固件（机器人本体）

固件不整库存放（上游 [78/xiaozhi-esp32](https://github.com/78/xiaozhi-esp32) 是活的仓库，
重复托管没有意义），以 **6 个补丁**的形式提供增量——每个补丁对应一轮真机迭代，
提交信息里写清了改了什么、为什么。

## 应用补丁

```sh
git clone https://github.com/78/xiaozhi-esp32.git
cd xiaozhi-esp32
git checkout 64fce18        # 补丁序列基线（上游 commit）
git am /path/to/patches/*.patch
```

## 补丁清单

| # | 补丁 | 内容 |
|---|---|---|
| 1 | GC2145 camera, motion queue, emote photo preview | 换料摄像头驱动与全链路拍照、屏幕预览（crop+scale+字节序）、底盘动作队列 |
| 2 | Xiaokui v10 - OTA lockout, pickup greeting, wander | OTA 三层防护、拿起检测框架（含 0x68 未知 IMU 诊断）、闲置主动搭话 + 自主溜达 |
| 3 | browser control console with live camera stream | 网页控制台：内嵌 HTML / WebSocket 直通 MCP / MJPEG 流 |
| 4 | queue console WS replies past the handler lifetime | 动作类工具回包经 httpd_queue_work 异步发送（修复静默丢失） |
| 5 | make the console stream safe for the voice path | 流量经济学：默认快照、流 5 分钟自动停、僵尸连接秒杀 |
| 6 | downscale console JPEG frames to 320x240 | 帧降采样，带宽降 2/3，弱 WiFi 下视频可看 |

## 构建

ESP-IDF v6.x（上游要求 ≥ v6.0.1），Windows 下建议走上游官方构建脚本：

```sh
python scripts/build.py espressif/esp-sparkbot --name esp-sparkbot \
    --language zh-CN --build-options-json "{\"display_style\":\"emote\"}"
```

板级关键配置（`config.json`）：GC2145 DVP RGB565_BE_800X600_20FPS、字节序交换开、
`CONFIG_HTTPD_WS_SUPPORT=y`（网页控制台依赖）。

## 烧录（保留配网）

`tools/flash_firmware.py` 的关键设计：merged binary 含 0xFF 填充间隙，整块写会抹掉
NVS 分区（WiFi 凭据 + 账号绑定）。脚本按 0x0~0x9000 与 0xD000~EOF 两段写入，
**绕开 0x9000~0xD000**，烧前校验归档 sha256。

## 素材管线

- `tools/make_greetings.py`：edge-tts 生成开场白 → 16kHz 单声道 OGG/Opus → C 头文件
  （固件 `PlaySound` 直接吃，与内置提示音同格式）
- `tools/eaf_tool.py`：PNG 序列 ↔ EAF 动画（RLE + 共享调色板），官方表情格式自制素材
