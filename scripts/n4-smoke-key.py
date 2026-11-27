"""显式启用的 N4 按键 smoke。默认仅导出样图，不触碰硬件。"""

import argparse
import json
import time
from enum import Enum
from pathlib import Path
from threading import Lock

from PIL import Image, ImageDraw, ImageFont

from agent_deck.hardware.streamdock_devices import (
    StreamDockModel,
    identify_streamdock_device,
)
from agent_deck.hardware.streamdock_n4pro import StreamDockN4ProPersistentAnimator
from agent_deck.hardware.streamdock_n4 import classify_n4_strip_candidate
from agent_deck.hardware.streamdock_probe import _load_default_manager
from agent_deck.rendering.n4_strip import N4_STRIP_BLOCK_SIZE, N4_STRIP_SIZE, split_n4_strip


def _make_key_pattern(label: str) -> Image.Image:
    """生成带上下方向和色块标记的 112×112 RGB 键图，不访问硬件。"""

    image = Image.new("RGB", (112, 112), (15, 22, 35))
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 111, 20), fill=(231, 50, 60))
    draw.rectangle((0, 91, 111, 111), fill=(45, 105, 240))
    draw.polygon([(56, 25), (47, 43), (65, 43)], fill="white")
    draw.text(
        (56, 65), label, font=ImageFont.load_default(size=31),
        fill="white", anchor="mm",
    )
    return image


def _make_strip_ruler(index: int) -> Image.Image:
    """生成一块次显示测试图，四边各用四种色带标记每 8 像素。"""

    width, height = N4_STRIP_BLOCK_SIZE
    image = Image.new("RGB", (width, height), (15, 22, 35))
    draw = ImageDraw.Draw(image)
    for band, color in enumerate(("#FF3260", "#FF9920", "#FFE05A", "#46D989")):
        start, end = 8 * band, 8 * band + 7
        draw.rectangle((start, 20, end, height - 21), fill=color)
        draw.rectangle((width - end - 1, 20, width - start - 1, height - 21), fill=color)
        draw.rectangle((width // 3, start, width * 2 // 3, end), fill=color)
        draw.rectangle(
            (width // 3, height - end - 1, width * 2 // 3, height - start - 1),
            fill=color,
        )
    draw.text(
        (width // 2, height // 2), f"S{index + 1}",
        font=ImageFont.load_default(size=30), fill="white", anchor="mm",
    )
    return image


def main() -> int:
    """导出样图；指定 --write 后按所选阶段写 N4，并输出脱敏 JSON。"""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--stage", choices=("solid", "image", "numbers", "strip", "strip-ruler"), default="solid",
    )
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--capture-input", action="store_true")
    parser.add_argument("--capture-raw-input-codes", action="store_true")
    parser.add_argument("--seconds", type=int, default=20)
    args = parser.parse_args()
    if not 5 <= args.seconds <= 180:
        parser.error("--seconds must be between 5 and 180")
    if args.stage in ("strip", "strip-ruler"):
        preview = Image.new("RGB", N4_STRIP_SIZE)
        for index in range(4):
            image = (
                _make_strip_ruler(index)
                if args.stage == "strip-ruler"
                else _make_key_pattern(f"S{index + 1}").resize(N4_STRIP_BLOCK_SIZE)
            )
            preview.paste(image, (index * N4_STRIP_BLOCK_SIZE[0], 0))
        keys = split_n4_strip(preview)
    elif args.stage == "numbers":
        keys = {key: _make_key_pattern(str(key)) for key in range(1, 11)}
        preview = Image.new("RGB", (560, 224))
        for key, image in keys.items():
            preview.paste(image, (((key - 1) % 5) * 112, ((key - 1) // 5) * 112))
    elif args.stage == "image":
        preview = _make_key_pattern("N4")
        keys = {1: preview}
    else:
        preview = Image.new("RGB", (112, 112), (24, 206, 231))
        keys = {1: preview}
    preview.save(args.output, format="PNG")
    if not args.write:
        return 0

    start = time.monotonic()
    log_lock = Lock()

    def log(record: dict) -> None:
        """写入一行 JSON，防止 SDK 输入线程与渲染输出交叉。"""

        with log_lock:
            print(json.dumps({"elapsed_s": round(time.monotonic() - start, 3), **record}),
                  flush=True)

    def capture_input(_device: object, event: object) -> None:
        """记录已解码按钮、旋钮或触点，不执行绑定动作，不保存原始载荷。"""

        event_type = getattr(event, "event_type", None)
        if event_type is None:
            return
        record = {"event": event_type.value}
        for field in ("key", "knob_id", "direction", "state", "x", "y"):
            value = getattr(event, field, None)
            if value is not None:
                record[field] = value.value if isinstance(value, Enum) else value
        log(record)

    def capture_raw(_device: object, packet: bytes) -> None:
        """记录输入码或 ACK 报文类型；不保存非输入报文的载荷。"""

        if len(packet) < 7 or packet[:3] != b"ACK":
            return
        if len(packet) >= 11 and packet[5:7] == b"OK" and packet[9] != 0xFF:
            candidate = classify_n4_strip_candidate(packet[9], packet[10])
            record = {"raw_code": packet[9], "raw_state": packet[10]}
            if candidate is not None:
                record["strip_candidate"] = candidate.kind
                record["strip_block"] = candidate.block
            log(record)
        elif packet[4:7] != b"\x00OK":
            log({"raw_header": bytes(packet[4:7]).hex(), "length": len(packet)})

    class InputTraceManager:
        """在已知 N4 的枚举对象注册无副作用的原始输入观察器。"""

        def enumerate(self):
            """返回 SDK 设备，仅标准版 N4 注册原始报告观察。"""

            devices = _load_default_manager().enumerate()
            for device in devices:
                if identify_streamdock_device(device) == StreamDockModel.N4:
                    device.set_raw_read_callback(capture_raw)
            return devices

    animator = StreamDockN4ProPersistentAnimator(
        target_model=StreamDockModel.N4,
        manager=InputTraceManager() if args.capture_raw_input_codes else None,
        input_callback=capture_input if args.capture_input else None,
    )
    try:
        deadline = start + args.seconds
        sample = 0
        while time.monotonic() < deadline:
            result = animator(
                background_image=None,
                key_frame_paths={},
                key_images=keys,
                duration_seconds=1,
                fps=1,
            )
            sample += 1
            log({"sample": sample, **result.model_dump(exclude={"path"})})
            if not result.ok or result.session_output_error:
                return 1
            remaining = deadline - time.monotonic()
            if remaining > 0:
                time.sleep(min(1, remaining))
    except KeyboardInterrupt:
        return 130
    finally:
        animator.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
