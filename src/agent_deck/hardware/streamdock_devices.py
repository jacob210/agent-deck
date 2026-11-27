"""识别已知 StreamDock 型号，并为各写入入口选择目标。只读取枚举元数据。"""

from collections.abc import Iterable
from enum import StrEnum
from typing import TypeVar


class StreamDockModel(StrEnum):
    """把已支持型号映射到 Agent Deck 的设备能力 profile ID。"""

    N4 = "mirabox.n4"
    N4_PRO = "mirabox.n4pro"


_USB_MODELS = {
    (0x6602, 0x1001): StreamDockModel.N4,
    (0x6603, 0x1007): StreamDockModel.N4,
    (0x5548, 0x1008): StreamDockModel.N4_PRO,
    (0x5548, 0x1021): StreamDockModel.N4_PRO,
}
_Device = TypeVar("_Device")


def streamdock_usb_identities(model: StreamDockModel) -> tuple[tuple[int, int], ...]:
    """返回指定型号的已知 VID/PID 对；不枚举设备或访问 HID。"""

    return tuple(identity for identity, identified in _USB_MODELS.items() if identified == model)


def identify_streamdock_device(device: object) -> StreamDockModel | None:
    """从 SDK 对象识别型号。未知或不完整的 USB 标识返回 None，不访问 HID。"""

    vendor = getattr(device, "vendor_id", None)
    product = getattr(device, "product_id", None)
    if not isinstance(vendor, int) or not isinstance(product, int):
        return None
    return _USB_MODELS.get((vendor, product))


def select_streamdock_device(
    devices: Iterable[_Device],
    *,
    model: StreamDockModel | None = None,
) -> _Device | None:
    """选择指定型号；自动模式优先保留 N4 Pro 行为，再回退到 N4。

    同型号按 SDK 枚举顺序选择。未发现合格对象时返回 None，未打开任何设备。
    """

    fallback = None
    for device in devices:
        identified = identify_streamdock_device(device)
        if identified == (model or StreamDockModel.N4_PRO):
            return device
        if model is None and identified == StreamDockModel.N4 and fallback is None:
            fallback = device
    return fallback
