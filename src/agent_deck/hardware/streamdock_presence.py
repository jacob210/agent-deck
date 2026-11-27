"""用 macOS IORegistry 查验 SDK HID 路径是否仍在，不打开设备。"""

import ctypes
import sys
from functools import lru_cache


@lru_cache(maxsize=1)
def _iokit() -> ctypes.CDLL:
    """加载 IOKit 并声明三个查询函数；失败交给调用方处理。"""

    lib = ctypes.CDLL("/System/Library/Frameworks/IOKit.framework/IOKit")
    lib.IORegistryEntryIDMatching.argtypes = [ctypes.c_uint64]
    lib.IORegistryEntryIDMatching.restype = ctypes.c_void_p
    lib.IOServiceGetMatchingService.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
    lib.IOServiceGetMatchingService.restype = ctypes.c_uint32
    lib.IOObjectRelease.argtypes = [ctypes.c_uint32]
    lib.IOObjectRelease.restype = ctypes.c_int
    return lib


def macos_streamdock_session_present(path: str) -> bool | None:
    """判断该 HID 实例是否仍在；非 macOS、未知路径或无法查询时返回 None。"""

    prefix, _, registry_id = path.partition(":")
    if sys.platform != "darwin" or prefix != "DevSrvsID" or not registry_id.isdecimal():
        return None
    value = int(registry_id)
    if not 0 < value < 2**64:
        return None
    try:
        lib = _iokit()
        matching = lib.IORegistryEntryIDMatching(value)
        if not matching:
            return None
        # IOServiceGetMatchingService 消费 matching 字典的引用。
        service = lib.IOServiceGetMatchingService(0, matching)
        if service:
            lib.IOObjectRelease(service)
            return True
        return False
    except (OSError, AttributeError):
        return None
