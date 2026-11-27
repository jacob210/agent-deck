"""普通 N4 旋钮适配测试。

本文件验证 Agent Deck 在 SDK 边界上补的旋钮解码：官方 `StreamDockN4.decode_input_event`
只认 1-14 号按键，旋钮报文会被判为 `UNKNOWN` 丢弃，导致 Web 里配置的旋钮动作永不触发。

测试用 2026-11-24 真机抓包得到的硬件码验证适配层，不打开、不写入真实 HID 设备，也不执行
音量、亮度或 LED 操作。

抓包证据（普通 N4，`ACK..OK` 报文第 9/10 字节）：

- 右转 knob_1..4：`0xA1`、`0x51`、`0x91`、`0x71`
- 按下 knob_1..4：`0x37`、`0x35`、`0x33`、`0x36`
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from agent_deck.hardware.streamdock_n4 import (
    install_n4_input_decoder,
    _plain_n4_knob_event,
)
from agent_deck.input.rotary import rotary_input_from_streamdock_input_event
from agent_deck.rendering.rotary_surface import (
    RotaryRotateAction,
    default_n4pro_rotary_layout,
)

_ROTATE_CODES = {
    0xA1: ("knob_1", "right"),
    0x51: ("knob_2", "right"),
    0x91: ("knob_3", "right"),
    0x71: ("knob_4", "right"),
    0xA0: ("knob_1", "left"),
}

_PRESS_CODES = {
    0x37: "knob_1",
    0x35: "knob_2",
    0x33: "knob_3",
    0x36: "knob_4",
}


class _FakeUnknownEvent:
    """模拟 SDK 对未知硬件码返回的 `EventType.UNKNOWN` 事件。

    入参：无。
    返回：带 `event_type.value == "unknown"` 的最小事件对象。
    错误处理：无。
    副作用：无。
    """

    def __init__(self) -> None:
        self.event_type = SimpleNamespace(value="unknown")
        self.knob_id = None
        self.direction = None
        self.state = 0


class _FakeN4KnobDevice:
    """模拟普通 N4 的 SDK 解码入口。

    入参：无。
    返回：提供 `decode_input_event` 与可写实例属性。
    错误处理：无。
    副作用：只记录调用次数。
    """

    def __init__(self) -> None:
        self.calls = 0

    def decode_input_event(self, hardware_code: int, state: int) -> object:
        """返回 UNKNOWN，模拟官方 N4 解码器对旋钮报文的行为。

        入参：`hardware_code`/`state` 是 HID 报文字节。
        返回：`_FakeUnknownEvent`。
        错误处理：无。
        副作用：累加内存计数。
        """

        self.calls += 1
        return _FakeUnknownEvent()


@pytest.mark.parametrize(("code", "expected"), sorted(_ROTATE_CODES.items()))
def test_plain_n4_knob_event_maps_rotation(
    code: int,
    expected: tuple[str, str],
) -> None:
    """抓包得到的旋转码应映射成正确的 knob_id 和方向。

    入参：`code` 是硬件码；`expected` 是期望的旋钮与方向。
    返回：无返回值；断言通过代表码表与真机一致。
    错误处理：映射错误时由 pytest 报告。
    副作用：只创建内存事件。
    """

    event = _plain_n4_knob_event(code, 0x00)

    assert event is not None
    assert event.event_type.value == "knob_rotate"
    assert event.knob_id.value == expected[0]
    assert event.direction.value == expected[1]


@pytest.mark.parametrize(("code", "expected_knob"), sorted(_PRESS_CODES.items()))
def test_plain_n4_knob_event_maps_press(
    code: int,
    expected_knob: str,
) -> None:
    """抓包得到的按下码应映射成带按下状态的 knob_press 事件。

    入参：`code` 是硬件码；`expected_knob` 是期望旋钮。
    返回：无返回值；断言通过代表按下动作可进入旋钮路由。
    错误处理：映射或状态错误时由 pytest 报告。
    副作用：只创建内存事件。
    """

    event = _plain_n4_knob_event(code, 0x01)

    assert event is not None
    assert event.event_type.value == "knob_press"
    assert event.knob_id.value == expected_knob
    assert event.state == 1


def test_plain_n4_installation_replaces_unknown_with_knob_event() -> None:
    """安装适配后，原本会被丢弃的旋钮报文应变成可消费的旋钮事件。

    入参：无。
    返回：无返回值；断言通过代表 SDK 回调链路上旋钮不再丢失。
    错误处理：事件类型未替换时由 pytest 报告。
    副作用：只操作内存 fake 设备。
    """

    device = _FakeN4KnobDevice()
    install_n4_input_decoder(device)

    rotated = device.decode_input_event(0xA1, 0x00)
    pressed = device.decode_input_event(0x35, 0x01)
    unknown = device.decode_input_event(0xEF, 0x01)

    assert rotated.event_type.value == "knob_rotate"
    assert rotated.knob_id.value == "knob_1"
    assert pressed.event_type.value == "knob_press"
    assert pressed.knob_id.value == "knob_2"
    assert unknown.event_type.value == "unknown"


def test_plain_n4_installation_is_idempotent() -> None:
    """重复注册回调不应层层包装解码器。

    入参：无。
    返回：无返回值；断言通过代表安装标记生效。
    错误处理：重复包装时由 pytest 报告。
    副作用：只操作内存 fake 设备。
    """

    device = _FakeN4KnobDevice()
    install_n4_input_decoder(device)
    install_n4_input_decoder(device)

    device.decode_input_event(0xA1, 0x00)

    assert device.calls == 1


@pytest.mark.parametrize("key", range(1, 11))
def test_n4_primary_input_codes_match_physical_key_numbers(key):
    """实测主键的输入码不经过 SDK 的写图地址反查。"""

    device = _FakeN4KnobDevice()
    install_n4_input_decoder(device)
    pressed = device.decode_input_event(key, 1)
    released = device.decode_input_event(key, 0)
    assert pressed.event_type.value == "button"
    assert pressed.key.value == released.key.value == key
    assert (pressed.state, released.state) == (1, 0)
    assert device.calls == 0


def test_n4_ignores_unverified_secondary_button_code():
    """SDK 将写图地址误解为主键时，不能触发已绑定动作。"""

    device = _FakeN4KnobDevice()
    device.decode_input_event = lambda *_: SimpleNamespace(
        event_type=SimpleNamespace(value="button"), key=1, state=1,
    )
    install_n4_input_decoder(device)
    assert device.decode_input_event(11, 1).event_type.value == "unknown"


def test_plain_n4_decoded_rotation_reaches_rotary_router() -> None:
    """适配后的旋转事件应被 Agent Deck 旋钮路由转换成配置动作。

    入参：无；测试把 knob 1 配置为切换 virtual panel。
    返回：无返回值；断言通过代表从硬件码到 intent 的整条链路已打通。
    错误处理：intent 为空或动作不匹配时由 pytest 报告。
    副作用：只创建内存事件和配置模型。
    """

    body = default_n4pro_rotary_layout().model_dump(mode="json")
    body["controls"][0]["rotate_action"] = RotaryRotateAction.CYCLE_VIRTUAL_PANEL.value
    layout = type(default_n4pro_rotary_layout()).model_validate(body)
    device = _FakeN4KnobDevice()
    install_n4_input_decoder(device)

    event = device.decode_input_event(0xA1, 0x00)
    intent = rotary_input_from_streamdock_input_event(event, layout)

    assert intent is not None
    assert intent.control_id == "knob_1"
    assert intent.rotate_action == RotaryRotateAction.CYCLE_VIRTUAL_PANEL
    assert intent.direction == 1
