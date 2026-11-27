"""标准版 N4 的主键、旋钮和触条诊断，保留 SDK 的统一回调合同。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar, Literal

N4_SECONDARY_KEYS = (11, 12, 13, 14)


@dataclass(frozen=True)
class N4StripTap:
    """本机 N4 实测的点按事件，只携带物理块号，不伪造触点坐标。"""

    event_type: ClassVar[str] = "n4_strip_tap"
    block: int


@dataclass(frozen=True)
class N4StripInputCandidate:
    """保留候选报告的种类，供诊断不同固件的状态字节。"""

    kind: Literal["tap", "release", "gesture"]
    block: int | None = None


def classify_n4_strip_candidate(code: int, state: int) -> N4StripInputCandidate | None:
    """从已知候选码生成诊断，不推断滑动方向，也不生成软件动作。"""

    if 0x40 <= code <= 0x43 and state in (0, 1):
        return N4StripInputCandidate("tap" if state == 1 else "release", code - 0x3F)
    if code in (0x38, 0x39) and state == 0:
        return N4StripInputCandidate("gesture")
    return None

_PLAIN_N4_KNOB_ROTATE_CODES: dict[int, tuple[str, str]] = {
    0xA0: ("knob_1", "left"),
    0xA1: ("knob_1", "right"),
    0x50: ("knob_2", "left"),
    0x51: ("knob_2", "right"),
    0x90: ("knob_3", "left"),
    0x91: ("knob_3", "right"),
    0x70: ("knob_4", "left"),
    0x71: ("knob_4", "right"),
}
"""普通 N4 旋钮旋转硬件码。

2026-11-24 真机抓包确认：普通 N4 的 `ACK..OK` 报文第 9 字节使用与 N4 Pro 相同的码，
右转依次为 `0xA1/0x51/0x91/0x71`（knob_1..knob_4），左转为相邻的偶数前缀码。
"""

_PLAIN_N4_KNOB_PRESS_CODES: dict[int, str] = {
    0x37: "knob_1",
    0x35: "knob_2",
    0x33: "knob_3",
    0x36: "knob_4",
}
"""普通 N4 旋钮按下硬件码，同一份真机抓包确认，与 N4 Pro 相同。"""


def _plain_n4_knob_event(hardware_code: int, state: int) -> object | None:
    """把普通 N4 旋钮硬件码转换成官方 SDK `InputEvent`。

    入参：`hardware_code` 是 HID 报文第 9 字节；`state` 是第 10 字节（0x01 表示按下）。
    返回：可被 SDK 回调和 Agent Deck 旋钮路由消费的 `InputEvent`；不是旋钮码时返回 None。
    错误处理：SDK 尚未可用或枚举构造失败时返回 None，让调用方保留原始事件。
    副作用：无；只创建内存事件对象。
    """

    rotate = _PLAIN_N4_KNOB_ROTATE_CODES.get(hardware_code)
    press = _PLAIN_N4_KNOB_PRESS_CODES.get(hardware_code)
    if rotate is None and press is None:
        return None
    try:
        from StreamDock.InputTypes import (  # noqa: PLC0415 - 按需导入避免驱动层强依赖 SDK
            Direction,
            EventType,
            InputEvent,
            KnobId,
        )
    except Exception:
        return None
    if rotate is not None:
        knob_id, direction = rotate
        return InputEvent(
            event_type=EventType.KNOB_ROTATE,
            knob_id=KnobId(knob_id),
            direction=Direction(direction),
        )
    return InputEvent(
        event_type=EventType.KNOB_PRESS,
        knob_id=KnobId(press),
        state=1 if state == 0x01 else 0,
    )


def install_n4_input_decoder(device: object) -> None:
    """为普通 N4 的 SDK 会话应用已验证的主键、旋钮和触条输入映射。

    入参：`device` 是官方 `StreamDockN4` 或测试 fake。
    返回：无返回值。
    错误处理：设备没有可包装的 `decode_input_event` 时静默跳过。
    副作用：在实例上替换 `decode_input_event`，不修改 SDK 类，也不访问硬件。
    """

    original = getattr(device, "decode_input_event", None)
    if not callable(original):
        return
    if getattr(device, "_agent_deck_input_decoder_installed", False):
        return
    from StreamDock.InputTypes import ButtonKey, EventType, InputEvent

    def decode_input_event(hardware_code: int, state: int) -> object:
        """按输入码恢复主键位置，再为原 SDK 补充已知旋钮事件。

        入参：`hardware_code`/`state` 与 SDK 原始解码相同。
        返回：已验证的主键/旋钮事件或 SDK 的其他非按键事件。
        错误处理：原始解码异常按原语义传播。
        副作用：无；只创建事件对象。
        """

        # 2026-11-28 真机 ACK 输入码为物理顺序 1–10，和写图地址不同。
        if 1 <= hardware_code <= 10:
            if state not in (0x00, 0x01, 0x02):
                return InputEvent(event_type=EventType.UNKNOWN)
            return InputEvent(
                event_type=EventType.BUTTON,
                key=ButtonKey(hardware_code),
                state=int(state == 0x01),
            )

        # 本机只观察到一次 state=0 报告。只将该状态路由为点按，避免重复触发。
        if 0x40 <= hardware_code <= 0x43 and state == 0:
            return N4StripTap(block=hardware_code - 0x3F)

        event = original(hardware_code, state)
        event_type = getattr(getattr(event, "event_type", None), "value", None)
        if event_type == "button":
            # 其余写图地址不是已确认的物理键输入，不执行任何按键动作。
            return InputEvent(event_type=EventType.UNKNOWN)
        if event_type == "unknown":
            knob_event = _plain_n4_knob_event(hardware_code, state)
            if knob_event is not None:
                return knob_event
        return event

    try:
        device.decode_input_event = decode_input_event
        device._agent_deck_input_decoder_installed = True
    except Exception:
        return


