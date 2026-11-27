"""验证 N4 选择、Web 配置和持久化隔离；不访问物理 USB。"""

import asyncio
import json
from io import BytesIO
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image
from typer.testing import CliRunner

from agent_deck import cli
from agent_deck.hardware.streamdock_devices import StreamDockModel
from agent_deck.hardware.streamdock_n4 import N4StripTap
from agent_deck.hardware.streamdock_n4pro import StreamDockN4ProAnimationResult
from agent_deck.rendering.appearance import DeckAppearanceSettings
from agent_deck.server.app import _render_streamdock_n4pro_once, create_app


def test_startup_models_resolve_without_opening_devices(monkeypatch):
    """自动模式选唯一可用 N4，双型号时优先 Pro；显式预览无需枚举。"""

    calls = []
    models = {StreamDockModel.N4}

    def discover():
        """提供内存中已接入的型号集合。"""

        calls.append(True)
        return frozenset(models)

    monkeypatch.setattr(cli, "discover_streamdock_models", discover)
    assert cli._resolve_daemon_device_model("auto", detect=True) == StreamDockModel.N4
    models.add(StreamDockModel.N4_PRO)
    assert cli._resolve_daemon_device_model("auto", detect=True) == StreamDockModel.N4_PRO
    assert cli._resolve_daemon_device_model("n4", detect=False) == StreamDockModel.N4
    assert len(calls) == 2


def test_n4_web_profile_and_settings_round_trip(tmp_path, monkeypatch):
    """N4 离线仍可配置，保存后按 N4 恢复且 Pro 文件不受影响。"""

    n4_dir = tmp_path / "n4"
    pro_keys = tmp_path / "pro-layout.json"
    monkeypatch.setenv("AGENT_DECK_N4_CONFIG_DIR", str(n4_dir))
    monkeypatch.setenv("AGENT_DECK_N4PRO_KEY_LAYOUT", str(pro_keys))
    n4_paths = cli._device_configuration_paths(StreamDockModel.N4)
    pro_paths = cli._device_configuration_paths(StreamDockModel.N4_PRO)
    assert n4_paths["key_layout_path"] != pro_paths["key_layout_path"]
    pro_keys.write_text("pro sentinel")

    client = TestClient(create_app(
        device_model=StreamDockModel.N4, peer_device_port=8765, **n4_paths,
    ))
    page = client.get("/").text
    assert "<title>Agent Deck · N4</title>" in page
    assert 'href="http://127.0.0.1:8765/">切换到 N4 Pro' in page
    capabilities = client.get("/ui/control-capabilities").json()["device_profile"]
    assert capabilities["device_id"] == "mirabox.n4"
    assert capabilities["secondary_key_count"] == 4
    assert capabilities["light"] is None
    assert client.get("/status").json()["streamdock_n4pro_renderer"]["last_result"] is None

    layout = client.get("/ui/key-layout").json()["layout"]
    assert len(layout["keys"]) == 10
    assert [key["kind"] for key in layout["keys"][:3]] == [
        "quota_status", "usage_summary", "codex_pet",
    ]
    saved = client.put("/ui/key-layout", json=layout)
    assert saved.status_code == 200
    assert json.loads(n4_paths["key_layout_path"].read_text())["device_profile"] == "mirabox.n4"
    assert pro_keys.read_text() == "pro sentinel"
    restarted = TestClient(create_app(device_model=StreamDockModel.N4, **n4_paths))
    response = restarted.get("/ui/key-layout").json()
    assert response["source"] == "persisted"
    assert response["layout"] == layout


def test_preview_flag_disables_all_hardware_writers(monkeypatch):
    """Pro/N4 的预览模式均不得回退到旧的额度触屏写入入口。"""

    calls = []
    monkeypatch.setattr(cli, "create_app", lambda **kwargs: calls.append(kwargs))
    monkeypatch.setattr(cli.uvicorn, "run", lambda *args, **kwargs: None)
    for model in ("n4", "n4pro"):
        result = CliRunner().invoke(
            cli.daemon_app, ["--device-profile", model, "--disable-hardware-renderer"],
        )
        assert result.exit_code == 0
        pollers = calls[-1]["poller_config"]
        assert not pollers.streamdock_n4pro_renderer_enabled
        assert not pollers.streamdock_quota_touchscreen_enabled


def test_applied_key_preview_serves_same_renderer_source_pixels():
    """N4 Web 的已应用预览使用真实渲染输入，而不是再画一套猜测图标。"""

    app = create_app(device_model=StreamDockModel.N4)
    app.state.runtime.hardware_key_surface_images = {
        1: Image.new("RGB", (112, 112), (24, 206, 231)),
    }
    client = TestClient(app)
    preview = client.get("/ui/hardware-preview/key/1.png")
    assert preview.status_code == 200
    assert preview.headers["content-type"] == "image/png"
    with Image.open(BytesIO(preview.content)) as actual:
        assert actual.size == (112, 112)
        assert actual.getpixel((56, 56)) == (24, 206, 231)
    assert client.get("/ui/hardware-preview/key/11.png").status_code == 404


def test_n4_strip_tap_switches_panel_and_preview_uses_renderer_tiles():
    """验证物理点按、面板状态、四块 SDK 写图输入及 Web PNG 是同一条链路。"""

    app = create_app(device_model=StreamDockModel.N4)
    runtime = app.state.runtime
    before = runtime.logical_panel_selection.active_kind
    first_revision, first_images = runtime.current_hardware_key_surface_images()
    assert set(first_images) >= {11, 12, 13, 14}
    result = runtime.apply_streamdock_input_event(N4StripTap(block=3))
    assert result["handled"] and result["panel_event"] == "touch.tap"
    assert runtime.logical_panel_selection.active_kind != before
    assert runtime.streamdock_last_input_event["strip_block"] == 3
    second_revision, second_images = runtime.current_hardware_key_surface_images()
    assert second_revision >= first_revision
    client = TestClient(app)
    preview = client.get("/ui/hardware-preview/strip/3.png")
    assert preview.status_code == 200
    with Image.open(BytesIO(preview.content)) as image:
        assert image.size == (176, 112)
        assert image.tobytes() == second_images[13].tobytes()
    assert client.get("/ui/hardware-preview/strip/5.png").status_code == 404
    frame = client.get("/ui/hardware-preview/strip.png")
    assert frame.status_code == 200
    with Image.open(BytesIO(frame.content)) as image:
        assert image.size == (704, 112)
        for index in range(4):
            assert image.crop((176 * index, 0, 176 * (index + 1), 112)).tobytes() == second_images[11 + index].tobytes()
    assert client.get("/status").json()["hardware_preview"]["strip_blocks"] == [1, 2, 3, 4]
    pro = create_app(device_model=StreamDockModel.N4_PRO)
    assert not pro.state.runtime.apply_streamdock_input_event(N4StripTap(block=3))["handled"]
    assert TestClient(pro).get("/ui/hardware-preview/strip/3.png").status_code == 404


def test_n4_strip_ignores_late_projection_of_an_older_panel(monkeypatch):
    """模拟两次采样倒序完成，旧画面不能覆盖已发布的新面板。"""

    runtime = create_app(device_model=StreamDockModel.N4).state.runtime
    old = Image.new("RGB", (704, 112), "red")
    new = Image.new("RGB", (704, 112), "blue")
    samples = iter(((2, new), (1, old), (3, new)))
    monkeypatch.setattr(runtime, "current_hardware_background", lambda: next(samples))

    revision, tiles = runtime.current_n4_strip_images()
    assert revision == 2
    assert all(tile.getpixel((88, 56)) == (0, 0, 255) for tile in tiles.values())
    after_late, late_tiles = runtime.current_n4_strip_images()
    assert after_late == revision and late_tiles is tiles
    after_reuse, reused_tiles = runtime.current_n4_strip_images()
    assert after_reuse == 3 and reused_tiles is tiles


def test_n4_renderer_keeps_brand_off_static_background():
    """整屏送纯色图片；品牌面板只走四块可覆盖的 SDK 图像地址。"""

    runtime = create_app(device_model=StreamDockModel.N4).state.runtime
    runtime.display_appearance = DeckAppearanceSettings(background_color="#29486C")
    frames = []

    def sink(**arguments):
        """记录 daemon 真正交给硬件的渲染输入；不枚举 USB。"""

        frames.append(arguments)
        return StreamDockN4ProAnimationResult(ok=True)

    asyncio.run(_render_streamdock_n4pro_once(
        runtime,
        duration_seconds=0.1,
        fps=1,
        frame_root=Path("assets/codex/generated/n4pro-key-112-fps10"),
        renderer_sink=sink,
    ))
    [frame] = frames
    assert frame["background_image"].size == (800, 480)
    assert frame["background_image"].getcolors(maxcolors=1) == [(800 * 480, (41, 72, 108))]
    tiles = [frame["key_images"][key] for key in range(11, 15)]
    assert all(tile.size == (176, 112) for tile in tiles)
    assert any(tile.getcolors(maxcolors=1) is None for tile in tiles)
