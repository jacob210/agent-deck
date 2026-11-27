# N4 移植测试报告

## 软件基线

- 2026-11-28，macOS 26.3 arm64、Python 3.13、uv 0.10.11。Git 检查点 `397444e`，标签 `n4-port-baseline`。
- `uv run --locked pytest -q`：原有 497 项通过。一个 Starlette TestClient 弃用警告。单测未使用物理设备。
- 现行 Pro 参考是上游 GitHub `41ab2ae` 独立目录与工作区的宠物兼容入口；在本轮双机采样期间继续由原进程持有。

## 本轮真机证据

| 项目 | N4 | N4 Pro | 证据或未验原因 |
| --- | --- | --- | --- |
| 双机 USB/HID 识别 | PASS | PASS | 11-28 libusb、IOKit、HID 报告一致 |
| SDK 只读打开 | PASS | PASS | N4 本轮返回固件且未 init；Pro 此前探针且本轮常驻会话正常 |
| 初始化 | PASS | PASS | N4 显式 smoke 单次 open/init，随后向真实第 1 键写入并由用户见到；Pro 常驻会话成功 |
| 单键纯色 | PASS | BLOCKED | N4 用户确认第 1 键亮青蓝色；单一会话 30 轮，native 未报告错误 |
| 单键图片 | PASS | BLOCKED | N4 用户确认第 1 键的白字、方向及双色样图正确 |
| 全部编号 | PASS | BLOCKED | N4 用户确认 10 个编号位置和方向正确，上排 1–5、下排 6–10 |
| 图像方向、颜色和接缝 | FAIL | BLOCKED | N4 10 键方向及第 1 键双色正确，触条文字正向。横向接缝红带完整，移除补偿并调整字号后用户仍看到两页裁切。已采集四边色带，待确认上下可视范围 |
| 全部主键按下及释放 | PASS | BLOCKED | N4 最终输入日志按顺序收到 1–10 各一组，原始码一致 |
| 四个旋钮旋转及按压 | PASS | BLOCKED | N4 在两轮采集覆盖四个旋钮左右转与按下；按压释放未见独立报文 |
| 四块触条显示 | PASS | N/A | N4 SDK 11–14 持续写入，用户确认看到全部四个测试图块。Pro 使用既有整屏触条渲染 |
| Pro 实时帧路径驱动长条 | FAIL | PASS | 标准版 `V3.293N4.00.004` 清除图标层后，直接调用 Pro SDK 实时帧方法发送 A、B 两张 800×480 测试帧。两次调用和刷新均返回 0，但用户确认两种颜色都未出现 |
| 触条输入记录 | PASS | PASS | N4 捕获四块点按及两种滑动码，滑向仍待核对；Pro 日常服务已收到坐标点按及两个方向的 SDK 滑动事件 |
| 日常触条面板切换 | PASS | PASS | 用户确认 N4 实体点按后切换了面板，日志同时记录已处理点按；Pro 已处理实体点按并通过此前触屏目视确认。画面残影单独验收 |
| N4 触条切换无残影 | PASS | N/A | 新 USB 实例成功写入纯色底图，后台收到实体点按并切到额度和用量，用户确认两个页面都没有 AGENT DECK 残影 |
| 全局亮度 | PASS | PASS | N4 与 Pro 均暂设 20% 并恢复 100%。用户确认两台设备分别变暗，N4 用户也确认恢复变亮 |
| RGB 灯圈 | BLOCKED | PASS | N4 SDK 默认不开放，历史未观察到灯圈响应。Pro 用户确认灯圈变蓝，服务随后恢复为原本的关闭状态 |
| 额度、用量及宠物主键 | PASS | BLOCKED | N4 后端已取得两项数据、加载 BSOD；用户确认三个键都显示且宠物在动 |
| 模拟任务状态 | PASS | BLOCKED | N4 走正式 `/events`、渲染到真机；用户看到下排活动动画，后台达到 `completed_recently` |
| 真实任务活动动画 | PASS | BLOCKED | N4 从真实 Codex App 会话读到 `thinking`，用户确认第 6 键显示活动动画。Pro 已完成更新后稳定性采集，实体任务动画待确认 |
| 真实任务结束后的画面 | BLOCKED | BLOCKED | 真实 Codex 轮次的隔离回放已验证第 6 键从运行到空闲，实体画面待验证 |
| Pro 触屏及宠物键 | N/A | PASS | 两个型号采用不同输出；用户确认 Pro 在移植代码下仍显示触屏和原有宠物键 |
| 连续五轮拔插 | PASS | BLOCKED | N4 修复后记录 5 个新 HID 实例和重连计数 1…5；用户确认每轮三个键都恢复。Pro 保持连接 |
| 程序重启 | PASS | PASS | 两款 daemon 更换 PID 后在各自原 USB 实例恢复 HTTP 和渲染。N4 保留现有底图，Pro 重新握手并恢复配额页 |
| 15 分钟连续运行 | PASS | PASS | 两款当前运行版本分别采集 900.041 秒和 900.048 秒，各 180 次采样，全程 USB 实例固定，严格采集均以 0 退出。实体裁切待单独确认 |

`BLOCKED` 表示该验收项缺少必要操作或物理证据，不代表整个开发已暂停。禁止将返回码 0 当作显示正确。

## Web 与配置验收

| 检查 | 结论 | 证据 |
| --- | --- | --- |
| 在线型号与布局 | PASS | 两个本机服务分别返回 `mirabox.n4` 和 `mirabox.n4pro`，各有 2×5 主键和 4 个旋钮，页面上的互链指向对侧端口。N4 隐藏灯圈配置，Pro 保留 |
| 自定义配置隔离与恢复 | PASS | 两个在线进程均从独立文件加载 10 个键位。隔离 HTTP 进程另验证自定义图标、快捷键和亮度在重启后恢复，Pro 原文件字节不变 |
| 审批及过期状态回归 | PASS | 重点回归 14 项通过，覆盖允许和拒绝、并发超时及重复决策。全量回归另覆盖过期和不匹配的任务完成事件 |
| 实体触条画面比对 | BLOCKED | macOS 没有枚举到摄像头。主机端原图和 SDK 编码结果已保存，需要实体照或上下色带目视结果来定位裁切 |

## 本地证据

纯色按键图与日志位于 `tmp/n4-smoke/key-1-cyan.png` 和 `tmp/n4-smoke/key-1-cyan.jsonl`。测试命令为
`uv run --locked python scripts/n4-smoke-key.py --write --seconds 30 --output tmp/n4-smoke/key-1-cyan.png`。

- `key-1-orientation.png/.jsonl`：30 轮。用户确认红上蓝下、箭头向上。
- `key-grid.png/.jsonl`：35 轮、每轮 10 键，无 SDK 错误。用户确认显示为两排 1–5/6–10。
- `input-after-replug.jsonl`：第一次输入测试后用户看到黑屏并拔插，重新枚举后采集到四个旋钮事件；尚未验证自动重连。
- `raw-input.jsonl`：物理上排原始码为 1–5，旧 SDK 将 1–4 解为 11–14 且丢弃 5。
- `fixed-input.jsonl`：修正后 10 键各一组按下/释放，顺序为 1–10；补测旋钮 3 左转。以上日志均位于 `tmp/n4-smoke/`。
- `reconnect-1.jsonl`：修复前拔插后 USB 出现新实例，旧会话仍返回成功且重连计数为 0；用户确认没有恢复。
- `reconnect-fixed.jsonl`：五轮分别恢复到实例 `0x100001dd7`、`0x100001e55`、`0x100001e9e`、`0x100001ee5`、`0x100001f2d`。
- `applied-key-1.png`、`applied-key-2.png`、`applied-key-3.png`：重启后从实际键图 preview 路由保存的 112×112 渲染输入。
- Chrome headless 实测两页均显示各自型号、已连接、10 键和到另一型号的切换链接；N4 隐藏灯圈入口，Pro 保留入口。N4 使用真实渲染输入的预览路由。
- Pro 已由同一移植源码接管，状态确认握手完成、渲染无误、现有 BSOD 已加载并选回 PETS；物理检查仍按表中单项记载。
- `brightness-contrast.jsonl`：20% 和恢复后的 100% 都已应用，用户目视确认。
- `pro-brightness-lighting.jsonl`：N4 Pro 从 100% 息灯改为 20% 和蓝色灯圈，用户确认两项变化。日志确认恢复 100% 和息灯，三个阶段无 renderer 输出错误。
- `n4-soak.jsonl` 与 `n4-soak-shortened.json`：把用户缩短后的 900 秒应用于原有连续采集。达标后主动终止的进程退出码为 143，stderr 为空；N4、Pro 服务均保持在线。
- `n4-continuous-soak.jsonl` 与 `n4pro-resumed-soak.jsonl`：两款同轮各跑满 15 分钟并正常退出，N4 连续布局已上线。两个服务均保持同一个 HID 实例和零输出错误，每轮渲染时间戳都有更新。
- `n4pro-final-source-soak.jsonl`：Pro 重新加载任务状态修复后再跑 900.048 秒，采样 180 次、179 个独立渲染时间戳，单一 USB 实例，严格采集退出码 0。
- `n4-after-ruler-soak.jsonl`：N4 的 704×112 原生画布版本运行 900.046 秒，180 次采样均为独立渲染时间戳，USB 实例固定，严格采集退出码 0。此轮是在旧帧顺序防护上线前完成。
- `n4-frame-order-final-soak.jsonl`：N4 在旧帧顺序防护上线并完成 Pro 路径复测后，运行 900.041 秒。180 次采样均为独立渲染时间戳，覆盖品牌、宠物、额度和用量，USB 实例固定，严格采集退出码 0。
- `strip-physical.jsonl`、`strip-physical-input.png`：75 轮写四块触条，零 SDK 错误，用户确认四块可见。记录点按 `0x40–0x43` 与滑动候选 `0x38/0x39`，这 10 条报告状态全为 0。测试退出后 N4 服务自动恢复，双机 renderer 均为成功。
- `strip-input-8766.json` 与 `strip-input-8765.json`：日常服务实体输入摘要，N4 点按已绑定到 `touch.tap`，Pro 的点按、旋钮和滑动仍由既有驱动处理。
- `strip-http-cycle.jsonl` 和 `strip-http-*-*.png`：通过本机接口切换品牌、额度、用量、宠物并恢复，四个面板图像摘要不同，renderer 每轮 30 帧且无错误。该测试不代替实体屏幕目视。
- `strip-neutral-replug.jsonl`：纯色底图版本上线后的 105 秒中，整屏写入保护继续保留原 USB 实例的底图。
- `n4-neutral-replug-fix.jsonl`：随后检测到拔出，再确认新实例 `0x100002647`、renderer 路径一致和重连计数 1。新实例收到整屏底图成功码；日志显示切至额度、用量和宠物。用户确认额度与用量页都没有残影。
- `live-codex-app-task.json`：N4 本地轮询从正在执行的真实会话读取 `thinking`，布局第 6 键同步标为活动，真机 renderer 一轮 30 帧成功。用户目视确认第 6 键的活动动画。
- `live-codex-turn-completion.json`：隔离回放真实本地轮次的开始和结束日志。两次观察相隔 3 秒，第 6 键从 `thinking` 变为 `idle`。已确认的同轮结束可以跳过 30 秒防抖。缺少结束凭据、旧轮次或时间无效时保留原有防抖。
- `strip-qa-before.png` 与 `strip-qa-continuous.png`：连续布局保持原来的信息层级和跨接缝的趋势线，文字位置避开接缝。自动化测试证明去除每侧的补偿像素后可无损还原画布。8 像素是软件起始值，实体可视范围仍待目视复测。
- 标准版服务在同一 USB 实例上部署连续布局，依次切到额度、用量、额度。两页在线合图逐字节匹配各自四张待写图块，renderer 未报告输出错误。Pro 服务持续在线。
- `strip-ruler.png`：软件样图验证每块左右都有四条 8 像素色带。可通过实物可见色带校准接缝裁切范围，样图阶段未写屏。
- `strip-ruler-live.jsonl`：N4 写入四块色尺约 20 秒，20 次采样零输出错误。用户确认三条接缝的最外侧红带均完整。随后的 `strip-ruler-adjusted.png` 使用 704×112 原生画布，合并四块可逐像素还原原图。长文字优先缩字号。
- `strip-ruler-adjusted-live.json`：已在线验证两种视图的 704×112 原生画布及 Web 合图。用户在实体设备仍看到两页裁切。补测 `strip-ruler-four-edges.jsonl` 运行约 20 秒，20 次采样无输出错误，上下边缘目视结论待补。
- `strip-sdk-replay.json` 和 `strip-encoded-*.png`：将现场保存的两页原图逐块经过实际 vendored SDK 的旋转和 JPEG 编码，在 native transport 前截取。四个地址顺序正确，画面拼回后为 704×112。按亮度阈值检查，原图所有高对比像素在解码后仍有前景响应。此回放没有 USB 写入，无法判断固件合成或实体可视范围。
- `n4-pro-whole-frame-retest.jsonl`：2026-11-28 对标准版真实 USB 实例直接调用 vendored `StreamDockN4Pro.set_frame_background`。测试前清除图标层，每张图观察约 10 秒。用户确认洋红 A 和蓝色 B 都未出现。N4 正常服务随后恢复宠物页，Pro 保持原 USB 实例和进程。
- 独立 HTTP 进程验证了配置保存和恢复。N4 保存了第 4 键自定义快捷键和上传图标，以及 73% 亮度。重启后设置及图标完整恢复，图标派生图像为 112×112，中心像素匹配。Pro 的布局文件保持字节级一致。两进程均为离线预览，未执行快捷键或写入真实硬件。
- `usb-descriptors.json`：可复现的 libusb 设备、配置、接口及端点描述符。纯自动测试另外验证 N4 主/次地址和传给 native 层的 JPEG 尺寸、方向；尚未证明 USB 总线的逐包头部。
- 当前 `uv run --locked pytest -q`：548 项通过。其中覆盖型号选择及物理布局、输入纠正、独立配置保存/恢复、内置宠物、本地 Web 端点、JPEG 编码、触条合图和旧帧过滤、纯色静态底图、重连和 Codex App 活动轮次。双型号分别通过 App 启动、音量、快捷键的假执行器回归，未触发真实系统操作。
- `uv sync --locked --check` 确认依赖环境和锁文件一致，CLI 帮助列出型号选择和对侧端口。两个日常 Web 服务分别只监听 `127.0.0.1:8766` 与 `127.0.0.1:8765`。
