<!--
本文件记录 Agent Deck 对 MiraBox N4 的适配边界、设备证据与后续验证步骤。
它是工程参考文档，不代替真实硬件 smoke；涉及写屏的命令仍需用户显式执行。
-->

# MiraBox N4 适配说明

## 结论

当前 USB 设备已确认是普通 MiraBox N4，而不是 N4 Pro：macOS 枚举到的设备为
`VID 0x6602 / PID 0x1001`，vendored StreamDock SDK 将这组 ID 注册为
`StreamDockN4`。只读探针实际读取到：

- SDK 类型：`StreamDockN4`
- 固件：`V3.293N4.00.004`
- 路径：`DevSrvsID:4294973497`
- 序列号：`0300D0783C3A`
- `can_open=true`，且探针没有调用 `init()`

设备产品字符串显示为 `HOTSPOTEKUSB HID DEMO`，这不改变 VID/PID 与 SDK 型号匹配结果。

## Agent Deck 结构

项目的核心链路是：

```text
Agent ingress -> NormalizedEvent -> AgentStateStore -> DeckMode/LayoutPlan
             -> HardwareSurface -> InteractionIntent/ActionExecutor
```

Codex 状态、quota、布局和安全策略不应绑定具体型号。型号差异只进入 capability profile、
SDK device adapter 和输入归一化层。仓库当前已经有 `mirabox.n4` profile，但真实 renderer
原先只选择 `StreamDockN4Pro`，所以 N4 会被安全探针发现，却不能被 daemon 或 splash sink 接管。

## 已完成的 N4 改造

`streamdock_n4pro.py` 现在将 `StreamDockN4` 和 `StreamDockN4Pro` 视为同一渲染能力族：

- N4 使用 SDK 的 `set_touchscreen_image` 作为背景写入回退；N4 Pro 继续优先使用
  `set_frame_background`。
- 两种设备都保持一次 `open -> init -> background -> keys -> refresh -> close` 的会话顺序。
- N4 的 14 个 SDK logical keys 可由现有按键写入路径处理，其中前 10 个是主 LCD key，后 4 个
 由 SDK 作为 secondary screen slot 处理。
- CLI 新增 `agent-deckctl hardware n4 status` 和显式写屏命令
  `agent-deckctl hardware n4 splash`。
- 通用 `hardware status` 会把 N4 报告为 `mirabox.n4`，不会误报为 unknown 或 N4 Pro。

## 旋钮输入（2026-11-24 真机确认）

vendored `StreamDockN4.decode_input_event` 只认 1–14 号按键，其余硬件码返回
`EventType.UNKNOWN`，而 SDK 读取线程会直接丢弃 UNKNOWN。因此普通 N4 的旋钮报文原先根本
到不了 Agent Deck，Web 里配置的旋钮动作永远不触发。

2026-11-24 用 raw HID 抓包确认普通 N4 与 N4 Pro 使用**同一组旋钮硬件码**（`ACK..OK` 报文
第 9/10 字节）：

| 动作 | 硬件码 |
|---|---|
| 右转 knob_1..4 | `0xA1`、`0x51`、`0x91`、`0x71` |
| 左转 knob_1..4 | `0xA0`、`0x50`、`0x90`、`0x70` |
| 按下 knob_1..4 | `0x37`、`0x35`、`0x33`、`0x36` |

实现放在 Agent Deck 驱动边界（`_install_plain_n4_knob_decoding`），而不是修改 vendored SDK：
`sdk` 既可能来自 `vendor/` 也可能来自 `.venv` 安装副本，实例级包装可以同时覆盖两者，也不会在
SDK 升级时丢失。包装只在原始解码返回 UNKNOWN 时才尝试旋钮码表。

实测四块触条点按分别报告 `0x40–0x43`，状态均为 0。日常服务已将这四个事件接入面板切换。另采到 `0x38`、`0x39`，滑动方向仍待确认，目前只记入原始输入诊断。硬件动作继续使用既有绑定和安全边界。

## 普通 N4 整屏 background：一条 USB 连接只能写一次

2026-11-24 真机逐项验证的结论：

- 整屏 `set_touchscreen_image` 在一条 **USB 连接周期**内只成功一次；第二次起立刻返回
  native 错误 `83886849`（0.06 秒返回，与 3 秒超时无关，加大超时无效）。
- `close(notify=False)` / `close(notify=True)` + 重新枚举 + `init()` 之后再写：返回 `0`
  但**屏幕不重绘**；`HAN` 握手也救不回来。
- 局部位图接口 `set_background_frame_stream` / `setBackgroundImgFrame` 返回 `0`，但真机
  **完全不显示**（不是可用替代）。
- 二次写入被拒绝时还会**破坏 framebuffer**，触屏角落出现残缺图块；只有物理拔插 USB
  才能恢复。
- 因此每次 daemon 重启都盲目重写背景会持续制造残缺画面。

当前策略：

- 只有检测到 **USB 重新枚举**（HID `DevSrvsID` 变化）才写整屏背景。成功写入后把该 path
  记录到 `~/Library/Application Support/AgentDeck/n4-touchscreen-painted.json`；
  daemon 重启但未拔插时 path 相同，直接跳过，保留屏幕上已有画面。
- 保护只对真实 `DevSrvsID:` 路径生效，测试 fake 路径不受影响。
- 800×480 整屏背景使用纯色。在同一 USB 实例内，动态面板经 SDK 11–14 写入四块独立区域。新的整屏底色在 USB 重新枚举后写入。
- 静态键图不受影响，仍按每秒全量重发。
- 控制台亮度旋钮步进从 2% 调到 5%：2% 在真机上几乎无法察觉，会被误认为旋钮失效。

### 旋钮 1/2（切换面板）的反馈

普通 N4 可以通过四块触条显示当前面板。实测 `hasRGBLed` 在 N4 SDK 类里是关闭的，手工打开后
`set_led_color` 仍返回 0 且灯环未亮，Web 隐藏该设置。

旋钮切换还提供两种反馈：

- **按键 HUD**：面板切换时在第一个 `disabled`/`unassigned` 主键上渲染当前面板标签
  （如 `QUOTA`、`TOKENS`），2 秒后自动恢复。实现见 `render_panel_hud_key_image` 与
  `_show_rotary_panel_hud`；HUD 状态通过 `/status` 的 `rotary.hud_text` 暴露，便于排查。
- **提示音**：同时播放一次短系统提示音（`/usr/bin/afplay /System/Library/Sounds/Tink.aiff`，
  120 毫秒内合并），使用固定路径和参数，不经过 shell，也不接受用户输入。

如果布局里没有空闲键，HUD 自动降级为只有提示音。

## 验证命令

只读诊断：

```bash
AGENT_DECK_STREAMDOCK_SDK_PATH="$PWD/vendor/streamdock-python-sdk/src" \
  uv run agent-deckctl doctor --json
```

普通 N4 状态诊断：

```bash
AGENT_DECK_STREAMDOCK_SDK_PATH="$PWD/vendor/streamdock-python-sdk/src" \
  uv run agent-deckctl hardware n4 status --json
```

`hardware n4 splash` 会初始化设备并写入 800x480 背景，只能在确认要改变 N4 显示内容后手动执行。


## 静态键图必须持续重发（2026-11-24 真机结论）

现象：Web 预览正常，真机上应用型键（App Store、Bambu Studio）始终不显示，而网址键和
Agent 动画键显示正常；点击“保存并应用”会短暂提示“下发失败”。

真机实验证据：

- 单独写入一次全部 10 个编号测试键，SDK 全部返回 `0`、`transport.get_last_error()` 为
  `[HID] Success`，但真机全黑。
- 改为每秒连续重写同一批键 20 轮后，10 个编号全部正常显示。
- 因此根因不是图标生成、不是权限、也不是 key 编号映射，而是：普通 N4 在 `init()` 后会把
  按键层异步清空，**只写一次的键图会永久丢失，持续重写的键图才能稳定显示**。

旧实现的两个问题：

1. 静态键按“图片对象是否变化”决定是否重发。App 图标在 `AppIconCache` 里是稳定引用，所以
   只写一次后再也不重发，清屏后永久空白；网址图标每轮都会换新对象，反而一直重写，所以能显示。
2. 普通 N4 的 legacy 整屏 background stream 在重复下发相同内容时返回 native 错误
   `83886849`。一次保存会重新渲染 logical panel 并 bump revision，触发一次内容未变的
   background 热更新，于是出现“下发失败”并伴随一次重连。

当前实现：

- 普通 N4 每一轮 `play` 都全量重发全部静态键图（排除动画键），并在帧循环里按
  `_PLAIN_N4_STATIC_KEY_REFRESH_SECONDS = 1.0` 的节奏周期性全量补发。
- 普通 N4 每个 USB 连接只写一次整屏 background。触条内容使用独立显示路径刷新。
- N4 Pro 保持原有差异下发策略，行为不变。

回归测试：`tests/test_streamdock_n4pro.py::test_persistent_animator_repushes_all_plain_n4_static_keys_every_call`
锁定“普通 N4 每轮全量重发、N4 Pro 仍只发一次”。

旧版整屏曾包含 AGENT DECK 字样，用户在其他面板上看到了残留。新版改用纯色底图，须重新插接
标准版 N4 清除旧底图。当前真机复测状态见 [N4 测试报告](../../N4_TEST_REPORT.md)。

## 按键层卡死（真机观察，2026-11-24）

在一次密集的调试会话后（同一条 USB 连接内反复 `open/init/close`、抓包、帧写入和手工改
`feature_option`），出现过一次设备端异常：

- 按键背光全灭、按下无任何 `BUTTON` 事件；
- 触屏仍有画面，旋钮事件也仍然上报；
- daemon 侧 `last_result.ok=True`、`static_keys` 正常耗时、`key_hot_keys` 持续增长，
  说明**写入被接受但设备没有显示，也没有上报按键**。

结论：这不是渲染器或布局问题，而是普通 N4 固件在反复会话切换后进入了半卡死状态。物理拔插
USB 后立即恢复（新 `DevSrvsID`，daemon 重新写屏，按键与输入均正常）。

日常使用（daemon 长驻、不反复 init）不应触发。若再次出现同样现象，先拔插 USB，再确认
`/status` 的 `streamdock_input.event_count` 是否会随按键增长；如果长时间不增长，就是这类
设备端卡死，而不是软件 bug。排查时避免在一条连接上反复执行会改变设备模式的实验。
