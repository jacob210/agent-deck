# N4 系列 USB/HID 协议证据

## 2026-11-28 只读描述符采样

Mac arm64、macOS 26.3，两个设备同时在线。使用 IOKit `ioreg` 读取 HID 描述符，使用 PyUSB 的 libusb 1.0 后端遍历缓存的 Device、Configuration、Interface 和 Endpoint 描述符。未 claim 接口、未改变配置，也未向两个设备写入。以下端点大小是描述符字段值。

| 字段 | N4 | N4 Pro |
| --- | --- | --- |
| USB Device | `6602:1001`，USB 2.0，rev `0002` | `5548:1008`，USB 2.0，rev `0002` |
| Speed / 设备 class / EP0 包大小 | High Speed / 0 / 64 B | High Speed / 0 / 64 B |
| Configuration 1 | 总长 66，2 接口，属性 `0x80`，最大 100 mA | 总长 66，2 接口，属性 `0x80`，最大 450 mA |
| Interface 0，Alt 0，Class/Sub/Protocol | `3/0/0` | `3/0/0` |
| Interface 0 interrupt IN/OUT | `0x82` 512 B / `0x03` 1024 B，interval 均为 1 | 同 N4 |
| Interface 1，Alt 0，Class/Sub/Protocol | `3/1/1` | `3/1/1` |
| Interface 1 interrupt IN | `0x81` 8 B，interval 10 | `0x81` 64 B，interval 1 |
| HID interface 0 最大 input/output/feature | 512 / 1024 / 0 B，无 Report ID item | 512 / 1024 / 0 B，无 Report ID item |
| HID interface 1 | IOKit 最大输入 8 B，无 Report ID item | IOKit 最大输入 9 B，Report ID 1、2 |

Interface 0 Report Descriptor:

```text
N4     06a0ff0901a1010902a10006a1ff090309041580257f350045ff75089600028102090509061580257f350045ff75089600049102c0c0
N4 Pro 06a0ff0901a1010902150026ff00750896000281020903150026ff0075089600049102c0
```

Interface 1 Report Descriptor:

```text
N4     05010906a101050719e029e71500250175019508810295017508810395057501050819012905910295017503910395067508150025ff0507190029658100c0
N4 Pro 05010906a1018501050719e029e71500250175019508810295017508810195057501050819012905910295017503910195067508150025650507190029658100c0050c0901a101850219002a3c021500263c02950175108100c0
```

## SDK 与 Agent Deck 数据链路

- **源码**：两款 SDK 均配置 `(513, 1025, 0)`。这与 HID 描述符的 512/1024 B payload 分开记录，SDK API 报告缓冲包含首字节的报告 ID 约定。Pro 的 `send_handshake` 发送 ID 0、`HAN` 及填充。N4 不借用 Pro 握手。
- **源码**：设备打开后进入 SDK reader、固件查询和 heartbeat；`init` 配置模型、唤醒、设亮度、清键、刷新。Agent Deck 生成 Pillow 画面，硬件 adapter 将静态/动画帧交给 SDK。SDK 应用型号图像尺寸和旋转后交给 native transport，随后刷新。N4 按键走 JPEG；Pro 按键使用 PNG 输入。屏幕用 JPEG，Pro 常规使用 `set_frame_background`，N4 使用 legacy 整屏入口。
- **源码与历史实测**：原始 HID 回包进入 SDK decoder，Agent Deck 将按钮、旋钮和两款触条输入归一为硬件事件。运行时查布局和绑定再生成 intent，由动作执行层处理。N4 旋钮补齐由此前的真机码支持，参见 [已有 N4 记录](docs/references/mbox-n4-adaptation.md)。
- **当前实测**：N4 物理主键输入使用 `ACK..OK` 包第 9 字节 1–10，第 10 字节 1/0 为按下/释放。SDK 错把写图地址反查用作输入映射，导致上排 1–4 解为 11–14、5 丢失。适配层针对 N4 分开处理主键输入和写图。修正后测试 1–10 均一一对应。
- **厂商资料**：MiraBox 的 N4 产品页列有 10 个 LCD 键、4 个旋钮和触条。触条的物理宣传规格不等同于 Agent Deck 已解码事件。[MiraBox N4 产品页](https://mirabox.net/collections/all/products/mbox-n4)
- **历史实测**：N4 整屏重写可能报 `83886849` 并损坏当前 framebuffer；同一连接不重复试验。持续重发静态键图曾使全部编号稳定显示。
- **当前官方 SDK 源码**：标准版 `set_touchscreen_image` 调用开机图例程，动态更新走四个次显示地址，每个地址接受 176×112 JPEG。官方产品页将这四个区域称为一条触控屏。本项目仍使用此前验证过的 vendored SDK 和纯色底图。[官方 N4 SDK](https://raw.githubusercontent.com/MiraboxSpace/StreamDock-Device-SDK/main/Python-SDK/src/StreamDock/Devices/StreamDockN4.py) · [MiraBox N4 产品页](https://mirabox.net/collections/all/products/mbox-n4)
- **Pro 整条刷新**：官方 Python SDK 在 Pro 上开启 `supportBackgroundGif`，`set_frame_background` 才通过共享 transport 发送实时帧。标准版未开启这个能力。此前在本机标准版直接调用同一个 transport，返回 0 且实体屏无变化。MiraBox 的 Dynamic Background 专文列出 N4 Pro、XL 和 M3。[官方共享 SDK](https://raw.githubusercontent.com/MiraboxSpace/StreamDock-Device-SDK/main/Python-SDK/src/StreamDock/Devices/StreamDock.py) · [官方 N4 Pro SDK](https://raw.githubusercontent.com/MiraboxSpace/StreamDock-Device-SDK/main/Python-SDK/src/StreamDock/Devices/StreamDockN4Pro.py) · [MiraBox 动态背景文档](https://mirabox.net/blogs/tutorial/how-to-set-dynamic-backgrounds-on-streamdock)
- **按用户要求复测**：保留 N4 的 USB 标识和设备初始化，只复用 vendored `StreamDockN4Pro.set_frame_background` 的旋转、JPEG 与实时帧发送逻辑。清除图标层后依次发送两整帧并刷新，SDK 与 HID 均报成功，用户确认长条屏未显示任一测试图。目前证据表明这条实时帧路径对实测标准版固件无显示效果。
- **本地 SDK 二进制静态分析**：macOS arm64 dylib 的 `transport_set_key_image_stream` 转入 `Transport::setKeyImgFileStream`。它先提交 `CRT 00 00 BAT` 头、四字节大端图像长度和目标地址，再按配置报告长度减 1 分块。在两款设备的 1025 B 输出约定下，每块最多承载 1024 B 图像数据。设备发送层进入 `hid_write`。静态分析未验证真机收到的逐包内容、ACK 或时序。DeckOut 的公开实现提供独立对照。[DeckOut Packets.swift](https://github.com/okoker/DeckOut/blob/main/Sources/DeckCore/Packets.swift)
- **触条源码**：Pro SDK 的触点头部是 `ACK…ARX`，坐标位于 10–13 字节。官方 N4 C++ SDK 的候选事件是 `0x40–0x43`（第 1–4 块）及 `0x38/0x39`（滑动）。DeckOut 记录相邻块之间的点按可能同样产生 `0x38`。滑动报告目前保留为诊断。图像验证使用四块 `176×112`（SDK 键 11–14）。[MiraBox C++ SDK](https://github.com/MiraboxSpace/StreamDock-Device-SDK/blob/main/CPP-SDK/src/HotspotDevice/StreamDockN4/streamdockN4.cpp) · [DeckOut N4](https://github.com/okoker/DeckOut/blob/main/docs/reference/n4.md)
- **本机实测**：N4 的四块次显示地址独立写图成功，用户目视确认 4 块可见。点按 1–4 分别上报 `0x40–0x43`，本轮状态为 0，已用于日常切页。采集见到两种滑动候选码，方向仍待独立验证。整屏纯色底图写入新 USB 实例后，用户确认额度与用量页无旧品牌字样。

macOS 二进制静态复核使用仓库 `libtransport_arm64.dylib`，SHA-256 为
`9978e7ba598504ef9733339a03c0c088a75264947c59afaa08953cef9aaad6c9`。
用 `nm -gU` 查符号，再用 `xcrun llvm-objdump --demangle --disassemble` 查看
`0x35f8`、`0xb9a8` 和 `0x6758` 附近的包装层、分包层与发送层。这些地址仅适用于该文件。
