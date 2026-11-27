"""用 PyUSB/libusb 读取 N4 系列描述符。不打开 USB 句柄，不读序列号。"""

import ctypes.util
import json
from pathlib import Path
from types import SimpleNamespace

import usb.backend.libusb1
import usb.core

from agent_deck.hardware.streamdock_devices import identify_streamdock_device


def _find_libusb(name: str) -> str | None:
    """优先查找系统库，兼容 macOS Homebrew 的 ARM64 和 Intel 安装。"""

    available = ctypes.util.find_library(name)
    if available:
        return available
    for root in (Path("/opt/homebrew/lib"), Path("/usr/local/lib")):
        path = root / "libusb-1.0.dylib"
        if path.is_file():
            return str(path)
    return None


def main() -> int:
    """输出设备、配置、接口和端点描述符，未知型号不进入报告。"""

    backend = usb.backend.libusb1.get_backend(find_library=_find_libusb)
    if backend is None:
        raise SystemExit("libusb 1.0 unavailable")
    result = []
    for device in usb.core.find(find_all=True, backend=backend):
        # 这里仅使用 libusb 已取得的 descriptor 字段，不访问字符串索引。
        model = identify_streamdock_device(SimpleNamespace(
            vendor_id=device.idVendor, product_id=device.idProduct,
        ))
        if model is None:
            continue
        configs = []
        for config in device:
            interfaces = []
            for interface in config:
                interfaces.append({
                    "index": interface.bInterfaceNumber,
                    "alternate": interface.bAlternateSetting,
                    "class": interface.bInterfaceClass,
                    "subclass": interface.bInterfaceSubClass,
                    "protocol": interface.bInterfaceProtocol,
                    "endpoints": [{
                        "address": endpoint.bEndpointAddress,
                        "attributes": endpoint.bmAttributes,
                        "maximum_packet": endpoint.wMaxPacketSize,
                        "interval": endpoint.bInterval,
                    } for endpoint in interface],
                })
            configs.append({
                "value": config.bConfigurationValue,
                "total_descriptor_length": config.wTotalLength,
                "attributes": config.bmAttributes,
                "declared_max_ma": 2 * config.bMaxPower,
                "interfaces": interfaces,
            })
        result.append({
            "model": model.value,
            "vid_pid": f"{device.idVendor:04x}:{device.idProduct:04x}",
            "usb_bcd": f"{device.bcdUSB:04x}",
            "device_bcd": f"{device.bcdDevice:04x}",
            "device_class": device.bDeviceClass,
            "speed": device.speed,
            "endpoint_0_packet": device.bMaxPacketSize0,
            "configurations": configs,
        })
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
