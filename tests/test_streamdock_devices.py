"""验证 USB 目标路由，整个测试模块只使用内存中的 SDK 元数据。"""

from types import SimpleNamespace

import pytest

from agent_deck.hardware.streamdock_devices import (
    StreamDockModel,
    identify_streamdock_device,
    select_streamdock_device,
)


@pytest.mark.parametrize(
    ("vid", "pid", "profile"),
    [
        (0x6602, 0x1001, StreamDockModel.N4),
        (0x6603, 0x1007, StreamDockModel.N4),
        (0x5548, 0x1008, StreamDockModel.N4_PRO),
        (0x5548, 0x1021, StreamDockModel.N4_PRO),
        (0x6602, 0x1008, None),
        (0x5548, 0x1001, None),
        (0x5548, None, None),
    ],
)
def test_usb_identity(vid, pid, profile):
    """地区版和标准版使用 SDK 的完整 VID/PID，混合及缺失字段不匹配。"""

    assert identify_streamdock_device(SimpleNamespace(vendor_id=vid, product_id=pid)) == profile


def test_auto_and_explicit_selection_with_both_devices():
    """任何枚举顺序下都保留 Pro 自动优先，显式型号永不写入另一台。"""

    n4 = SimpleNamespace(vendor_id=0x6602, product_id=0x1001)
    pro = SimpleNamespace(vendor_id=0x5548, product_id=0x1008)
    for devices in ([n4, pro], [pro, n4]):
        assert select_streamdock_device(devices) is pro
        assert select_streamdock_device(devices, model=StreamDockModel.N4) is n4
        assert select_streamdock_device(devices, model=StreamDockModel.N4_PRO) is pro
    assert select_streamdock_device([pro], model=StreamDockModel.N4) is None
    assert select_streamdock_device([n4]) is n4


def test_class_name_cannot_authorize_writes():
    """名字与 SDK 相同也不能绕过未知 USB 标识的拒绝。"""

    impostor = type("StreamDockN4Pro", (), {"vendor_id": 0x1234, "product_id": 0x5678})()
    assert select_streamdock_device([impostor]) is None
