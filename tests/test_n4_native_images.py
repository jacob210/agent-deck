"""验证 N4 SDK 在已知 native 写入边界使用 JPEG 和确切按键地址，不访问 USB。"""

from types import SimpleNamespace

import pytest
from PIL import Image

from StreamDock.Devices.StreamDockN4 import StreamDockN4


@pytest.mark.parametrize(
    ("key", "address", "size"),
    [(1, 11, (112, 112)), (5, 15, (112, 112)), (6, 6, (112, 112)),
     (10, 10, (112, 112)), (11, 1, (176, 112)), (14, 4, (176, 112))],
)
def test_sdk_encodes_n4_images_before_native_write(tmp_path, monkeypatch, key, address, size):
    """模拟 native transport 内的文件读取，验证 180° 旋转和主/次地址。"""

    monkeypatch.chdir(tmp_path)
    input_image = Image.new("RGB", size, (235, 42, 50))
    input_image.paste((35, 88, 230), (0, size[1] // 2, *size))
    path = tmp_path / "source.png"
    input_image.save(path)
    captures = []

    def capture(encoded_path, target_address):
        """将 SDK 打算发送的图像解码到内存，并记录目标地址。"""

        with Image.open(encoded_path.value.decode("utf-8")) as encoded:
            captures.append((target_address, encoded.format, encoded.copy()))
        return 0

    device = SimpleNamespace(transport=SimpleNamespace(setKeyImgDualDevice=capture))
    device.get_image_key = StreamDockN4._IMAGE_KEY_MAP.__getitem__
    device.key_image_format = lambda: StreamDockN4.key_image_format(device)
    device.secondscreen_image_format = lambda: StreamDockN4.secondscreen_image_format(device)
    device.set_seondscreen_image = lambda key, path: StreamDockN4.set_seondscreen_image(device, key, path)

    assert StreamDockN4.set_key_image(device, key, path) == 0
    [(observed_address, image_format, image)] = captures
    assert observed_address == address and image_format == "JPEG"
    assert image.size == size
    red, _, blue = image.getpixel((size[0] // 2, 12))
    assert blue > red + 100
    red, _, blue = image.getpixel((size[0] // 2, size[1] - 12))
    assert red > blue + 100
