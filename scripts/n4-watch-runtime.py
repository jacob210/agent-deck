"""只读记录 N4 系列 USB 枚举和渲染健康，用于人工拔插及稳定性验收。"""

import argparse
import json
import subprocess
import time
from urllib.error import URLError
from urllib.request import urlopen

from agent_deck.hardware.streamdock_devices import StreamDockModel, streamdock_usb_identities


def _registry_ids(model: StreamDockModel) -> list[str]:
    """读取指定型号厂商 HID 接口的 IORegistry 实例 ID，不打开设备。"""

    ids = set()
    for vendor, product in streamdock_usb_identities(model):
        matching = json.dumps({"VendorID": vendor, "ProductID": product})
        output = subprocess.check_output(
            ["hidutil", "list", "--matching", matching], text=True, timeout=2,
        )
        for line in output.splitlines():
            fields = line.split()
            if len(fields) > 6 and fields[:2] == [hex(vendor), hex(product)] and fields[3] == "65440":
                ids.add(fields[5])
    return sorted(ids)


def _snapshot(port: int, model: StreamDockModel) -> dict:
    """返回指定型号的 USB 实例和脱敏的 daemon 状态，保留 HTTP 中断。"""

    snapshot = {"usb_interfaces": _registry_ids(model)}
    try:
        with urlopen(f"http://127.0.0.1:{port}/status", timeout=2) as response:
            status = json.load(response)
    except (URLError, TimeoutError, ValueError) as exc:
        return {**snapshot, "http_ok": False, "http_error": type(exc).__name__}
    renderer = status.get("streamdock_n4pro_renderer") or {}
    result = renderer.get("last_result") or {}
    path_type, _, path_id = (result.get("path") or "").partition(":")
    render_registry_id = (
        hex(int(path_id)) if path_type == "DevSrvsID" and path_id.isdecimal() else None
    )
    return {
        **snapshot,
        "http_ok": True,
        "model": status.get("hardware_capabilities", {}).get("device_id"),
        "render_ok": result.get("ok"),
        "render_registry_id": render_registry_id,
        "panel": status.get("logical_panel", {}).get("effective_kind"),
        "rendered_at": renderer.get("updated_at"),
        "render_count": status.get("render_count"),
        "render_error": result.get("error") or renderer.get("last_error"),
        "output_error": result.get("session_output_error"),
        "device_reconnect_count": result.get("timing_seconds", {}).get("device_reconnect_count"),
    }


def main() -> int:
    """按时间间隔输出 JSONL；不重启服务，不把日志等同于屏幕目视确认。"""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device-profile", choices=("n4", "n4pro"), default="n4")
    parser.add_argument("--port", type=int, help="Default: 8766 for N4, 8765 for N4 Pro")
    parser.add_argument("--seconds", type=float, required=True)
    parser.add_argument("--interval", type=float, default=1.0)
    parser.add_argument("--strict", action="store_true", help="Fail if any sample fails validation")
    args = parser.parse_args()
    model = StreamDockModel(f"mirabox.{args.device_profile}")
    port = args.port if args.port is not None else (8766 if model == StreamDockModel.N4 else 8765)
    if not 1 <= port <= 65535 or args.seconds < 1 or args.interval < 0.5:
        parser.error("port must be 1–65535; seconds >= 1 and interval >= 0.5")
    start = time.monotonic()
    deadline = start + args.seconds
    last_rendered_at = None
    last_advance = start
    errors = 0
    while True:
        observation = _snapshot(port, model)
        now = time.monotonic()
        elapsed = now - start
        timestamp = observation.get("rendered_at")
        if timestamp and timestamp != last_rendered_at:
            last_rendered_at = timestamp
            last_advance = now
        if args.strict:
            valid = (
                observation["http_ok"]
                and observation.get("model") == model
                and observation.get("render_registry_id") in observation["usb_interfaces"]
                and observation.get("render_ok") is True
                and bool(timestamp)
                and not observation.get("render_error")
                and not observation.get("output_error")
                and now - last_advance <= max(12, args.interval * 2)
            )
            observation["strict_ok"] = bool(valid)
            errors += not valid
        print(json.dumps({"elapsed_s": round(elapsed, 3), **observation}), flush=True)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return int(errors > 0)
        time.sleep(min(args.interval, remaining))


if __name__ == "__main__":
    raise SystemExit(main())
