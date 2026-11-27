"""在标准版 N4 的逻辑面板与四个次显示图块之间转换，只处理内存图像。"""

from collections.abc import Mapping

from PIL import Image, ImageDraw, ImageFont, ImageOps

from agent_deck.hardware.streamdock_n4 import N4_SECONDARY_KEYS
from agent_deck.rendering.appearance import DeckAppearanceSettings, resolve_render_palette
from agent_deck.rendering.control_feedback import ControlFeedback, ControlFeedbackKind
from agent_deck.rendering.n4pro_panel import N4PRO_BACKGROUND_COLOR, N4PRO_BACKGROUND_SIZE

N4_STRIP_BLOCK_SIZE = (176, 112)
N4_STRIP_SIZE = (N4_STRIP_BLOCK_SIZE[0] * len(N4_SECONDARY_KEYS), N4_STRIP_BLOCK_SIZE[1])


def n4_strip_text_span(slot: int) -> tuple[int, int]:
    """返回连续画布上避开接缝的文字范围。图表可跨越这些范围。"""

    width, _ = N4_STRIP_BLOCK_SIZE
    return slot * width + 16, (slot + 1) * width - 12


def draw_n4_strip_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    *,
    slot: int,
    y: int,
    font: ImageFont.ImageFont | ImageFont.FreeTypeFont,
    fill: tuple[int, int, int],
    indent: int = 0,
) -> None:
    """让文字在接缝前完整显示，优先缩小字号，极长字段才省略。"""

    left, right = n4_strip_text_span(slot)
    left += indent
    available = right - left
    text_left, _, text_right, _ = font.getbbox(text)
    if isinstance(font, ImageFont.FreeTypeFont):
        while text_right - text_left > available and font.size > 10:
            font = font.font_variant(size=font.size - 1)
            text_left, _, text_right, _ = font.getbbox(text)
    if text_right - text_left > available:
        text = text.rstrip()
        while text:
            text = text[:-1].rstrip()
            text_left, _, text_right, _ = font.getbbox(text + "…")
            if text_right - text_left <= available:
                text += "…"
                break
    draw.text((left - text_left, y), text, font=font, fill=fill)


def render_n4_strip_feedback(base: Image.Image, feedback: ControlFeedback) -> Image.Image:
    """在原生 N4 面板的最后一块显示短暂反馈，保留其他显示块。"""

    image = base.copy()
    draw = ImageDraw.Draw(image)
    slot = len(N4_SECONDARY_KEYS) - 1
    left, right = n4_strip_text_span(slot)
    accent = (75, 207, 255) if feedback.kind == ControlFeedbackKind.VALUE else (244, 82, 94)
    draw.rectangle((left, 19, right, 92), fill=(19, 27, 41))
    draw.line((left, 19, right, 19), fill=accent, width=2)
    draw_n4_strip_text(
        draw, feedback.label, slot=slot, y=29,
        font=ImageFont.load_default(size=15), fill=(230, 238, 248),
    )
    if feedback.value:
        draw_n4_strip_text(
            draw, feedback.value, slot=slot, y=51,
            font=ImageFont.load_default(size=23), fill=accent,
        )
    return image


def render_n4_static_background(appearance: DeckAppearanceSettings | None = None) -> Image.Image:
    """生成纯色整屏底图，避免动态触条之间露出先前固定的品牌字样。"""

    palette = resolve_render_palette(appearance, default_background=N4PRO_BACKGROUND_COLOR)
    return Image.new("RGB", N4PRO_BACKGROUND_SIZE, palette.background)


def split_n4_strip(
    panel: Image.Image,
    *,
    appearance: DeckAppearanceSettings | None = None,
) -> dict[int, Image.Image]:
    """从左到右裁出四份连续像素，非原生尺寸的旧面板先等比投影。"""

    width, height = N4_STRIP_BLOCK_SIZE
    image = panel.convert("RGB")
    if image.size != N4_STRIP_SIZE:
        palette = resolve_render_palette(appearance, default_background=N4PRO_BACKGROUND_COLOR)
        image = ImageOps.pad(
            image, N4_STRIP_SIZE, method=Image.Resampling.LANCZOS, color=palette.background,
        )
    return {
        key: image.crop((index * width, 0, (index + 1) * width, height))
        for index, key in enumerate(N4_SECONDARY_KEYS)
    }


def join_n4_strip(images: Mapping[int, Image.Image]) -> Image.Image:
    """把完整的 SDK 11–14 图块拼成 Web 预览，缺块时抛出 KeyError。"""

    width, _ = N4_STRIP_BLOCK_SIZE
    preview = Image.new("RGB", N4_STRIP_SIZE)
    for index, key in enumerate(N4_SECONDARY_KEYS):
        preview.paste(images[key], (index * width, 0))
    return preview
