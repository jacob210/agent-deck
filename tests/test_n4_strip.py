"""验证标准版四块触条图像和输入候选诊断，不访问物理设备。"""

from unittest.mock import Mock

from PIL import Image, ImageFont

from types import SimpleNamespace

from StreamDock.InputTypes import EventType, InputEvent

from agent_deck.hardware.streamdock_n4 import (
    N4StripTap,
    classify_n4_strip_candidate,
    install_n4_input_decoder,
)
from agent_deck.rendering.n4_strip import (
    N4_STRIP_SIZE,
    draw_n4_strip_text,
    join_n4_strip,
    n4_strip_text_span,
    split_n4_strip,
)


def test_strip_splits_four_native_slots_in_physical_order():
    """四个内容块无串位，输出尺寸可直接交给 N4 次显示 SDK。"""

    combined = Image.new("RGB", N4_STRIP_SIZE)
    for index in range(4):
        combined.paste((index + 30, 100, 200), (index * 176, 0, (index + 1) * 176, 112))
    images = split_n4_strip(combined)
    assert tuple(images) == (11, 12, 13, 14)
    assert all(image.size == (176, 112) for image in images.values())
    assert [image.getpixel((88, 56)) for image in images.values()] == [
        (index + 30, 100, 200) for index in range(4)
    ]


def test_strip_candidates_preserve_block_without_inventing_swipe_direction():
    """候选码仅供日志比对，按下、释放和手势区分清楚。"""

    for code in range(0x40, 0x44):
        down = classify_n4_strip_candidate(code, 1)
        up = classify_n4_strip_candidate(code, 0)
        assert down is not None and (down.kind, down.block) == ("tap", code - 0x3F)
        assert up is not None and up.kind == "release"
    gesture = classify_n4_strip_candidate(0x38, 0)
    assert gesture is not None and gesture.kind == "gesture" and gesture.block is None
    assert classify_n4_strip_candidate(0x50, 0) is None


def test_split_preserves_every_column_of_the_continuous_canvas():
    """四幅图逐像素还原同一个画面，接缝附近没有重复列。"""

    canvas = Image.new("RGB", N4_STRIP_SIZE)
    for x in range(canvas.width):
        canvas.paste((x % 256, x // 256, 0), (x, 0, x + 1, canvas.height))
    tiles = split_n4_strip(canvas)
    assert join_n4_strip(tiles).tobytes() == canvas.tobytes()


def test_long_quota_text_fits_without_ellipsis():
    """窗口名可通过缩小字号完整显示，同时避开接缝。"""

    draw = Mock()
    text = "CODE REVIEW · WEEK"
    font = ImageFont.load_default(size=26)
    draw_n4_strip_text(draw, text, slot=1, y=25, font=font, fill=(255, 255, 255))
    args, options = draw.text.call_args
    assert args[1] == text
    resized = options["font"]
    assert resized.size < font.size
    left, right = n4_strip_text_span(1)
    x = args[0][0]
    bounds = resized.getbbox(text)
    assert left <= x + bounds[0] < x + bounds[2] <= right


def test_n4_decoder_only_routes_verified_tap_reports():
    """四个实测点按报告进入应用层；同一码的另一状态和滑动保留未映射。"""

    device = SimpleNamespace(
        decode_input_event=lambda *_: InputEvent(event_type=EventType.UNKNOWN),
    )
    install_n4_input_decoder(device)
    assert [device.decode_input_event(code, 0) for code in range(0x40, 0x44)] == [
        N4StripTap(block) for block in range(1, 5)
    ]
    for code, state in [(0x40, 1), (0x38, 0), (0x39, 0)]:
        assert device.decode_input_event(code, state).event_type == EventType.UNKNOWN
