# Agent Deck N4 系列使用和验证

## 安装与启动

在项目根目录使用 macOS ARM64、Python 3.11+、uv 和 tmux。运行 `uv sync --locked` 安装项目及锁定的 SDK。

```bash
uv sync --locked
AGENT_DECK_STREAMDOCK_SDK_PATH="$PWD/vendor/streamdock-python-sdk/src" \
  uv run --no-sync agent-deckd --device-profile auto
```

打开 [本机配置页](http://127.0.0.1:8765/)。自动模式在启动时枚举，它优先使用 N4 Pro，其次选择标准版 N4。手动启动可指定 `--device-profile n4` 或 `--device-profile n4pro`。运行中拔插同型号会尝试恢复当前型号的会话。使用 `--disable-hardware-renderer` 可离线编辑指定型号。

同时使用两台设备时，可以为各型号指定独立端口。在已有 N4 Pro 服务的情况下，N4 可使用下述命令：

```bash
AGENT_DECK_STREAMDOCK_SDK_PATH="$PWD/vendor/streamdock-python-sdk/src" \
  AGENT_DECK_TMUX_SESSION=agent-deck-n4 AGENT_DECK_PORT=8766 \
  scripts/agent-deckd-tmux.sh start --device-profile n4 --peer-device-port 8765 --disable-log-file
```

标准版配置页为 [N4](http://127.0.0.1:8766/)，Pro 继续使用 [N4 Pro](http://127.0.0.1:8765/)。标准版按键、旋钮、PETS、外观和额度配置位于 macOS Application Support 的 `AgentDeck/devices/n4` 下。Pro 沿用既有路径。N4 可通过 `AGENT_DECK_N4_CONFIG_DIR` 指定独立目录。

两端口都空闲时，可运行 `bash scripts/agent-deck-dual.sh start`。这个入口用同一份源码各启动一个型号的服务，配置页会显示型号切换链接。分别保持两个具有独立标识的硬件会话，也支持在设备脱机时浏览对应布局。若只需要双型号离线预览，启动时设置 `AGENT_DECK_DUAL_PREVIEW=1`。

## 显示与使用

- 标准版上排第 1–3 键默认显示订阅额度、Token 用量和 Codex 宠物；其余主键可在 Web 自定义。
- 已确认的 N4 固件只可靠接受一次整屏写入。标准版使用纯色整屏底图，品牌与其他动态面板独立写入四块触条，并可点按触条切换。旧版整屏底图需要重新插接 N4 才能刷新。滑动方向和灯圈输出仍未验证。
- 如果切到额度、用量或宠物时还有 AGENT DECK 旧字样，保持 Pro 连接，只重插标准版 N4。待按键恢复后，再点触条确认额度和用量画面。
- 预览或修改文件不会接管 USB。点“保存并应用”才会提交网页设置。如果修改 N4 整屏外观，只会在下一次设备重新枚举后应用。
- 如果 Web 显示未连接，先核对型号和端口、是否用了预览参数，再确认 macOS 已枚举、官方 StreamDock 未占用同一设备。若屏幕亮但主键全黑，可先查看 renderer 状态；仅当需要物理恢复时再拔插。

## 验证命令

```bash
uv run --locked pytest -q
mkdir -p tmp/n4-smoke
uv run --locked --with pyusb python scripts/n4-usb-descriptors.py > tmp/n4-smoke/usb-descriptors.json
uv run --locked python scripts/n4-smoke-key.py --stage numbers --output tmp/n4-smoke/number-preview.png
uv run --locked python scripts/n4-watch-runtime.py --seconds 900 --interval 5 --strict > tmp/n4-smoke/n4-soak.jsonl
uv run --locked python scripts/n4-watch-runtime.py --device-profile n4pro --seconds 900 --interval 5 --strict > tmp/n4-smoke/n4pro-soak.jsonl
uv run --locked python scripts/n4-smoke-key.py --stage strip --output tmp/n4-smoke/strip-preview.png
```

只有明确传入 `--write` 才能运行单键真机 smoke。运行前先停止持有 **N4** 的 daemon，同型号同一时刻仅运行一个硬件会话。稳定性工具默认使用 N4 的 8766 端口或 Pro 的 8765 端口，可用 `--port` 覆盖。`--strict` 核对 USB 实例、实际渲染路径、HTTP 状态、错误及 renderer 更新，屏幕内容仍需目视确认。

`--stage strip` 生成四块次显示测试图；在没有其他 N4 会话且准备好目视验证时，可加 `--write --capture-input --capture-raw-input-codes`。候选触条报告仅记入诊断。

`--stage strip-ruler` 在各块四边放置红、橙、黄、绿四条色带，每条 8 像素。通过实物仍可见的色带估算接缝和上下边缘的裁切。默认只生成样图，真机步骤可用 `--write --seconds 20`。

USB 描述符工具需要系统可找到 libusb 1.0（例如 Homebrew 的 `libusb`），只读取已知型号描述符。

限制和验收状态见 [测试报告](N4_TEST_REPORT.md) 与 [协议分析](N4_PROTOCOL_ANALYSIS.md)。
