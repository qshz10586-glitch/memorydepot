# -*- coding: utf-8 -*-
"""从官方安装包提取六个应用的图标，统一输出 128px PNG。

- RikkaHub / RikkaHub agent / Chatbox / Kelivo：自适应图标的前景+背景合成
- Operit：APK 内 mipmap-xxxhdpi 的旧版图标
- Cherry Studio：asar 内的官方 logo PNG
"""
from __future__ import annotations

import io
import sys
import zipfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]


def _zip_image(apk: Path, name: str) -> Image.Image:
    with zipfile.ZipFile(apk) as zf:
        return Image.open(io.BytesIO(zf.read(name))).convert("RGBA")


def _adaptive(apk: Path, bg_name: str, fg_name: str) -> Image.Image:
    background = _zip_image(apk, bg_name)
    foreground = _zip_image(apk, fg_name)
    side = max(background.width, background.height, foreground.width, foreground.height)
    background = background.resize((side, side), Image.LANCZOS)
    foreground = foreground.resize((side, side), Image.LANCZOS)
    return Image.alpha_composite(background, foreground)


def _adaptive_solid(apk: Path, fg_name: str, color: str) -> Image.Image:
    foreground = _zip_image(apk, fg_name)
    side = max(foreground.width, foreground.height)
    background = Image.new("RGBA", (side, side), color)
    return Image.alpha_composite(background, foreground.resize((side, side), Image.LANCZOS))


def main() -> int:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data"
    out.mkdir(parents=True, exist_ok=True)
    apks = ROOT / "_analysis"

    icons = {
        "deepseek_icon.png": Image.open(
            ROOT / "_analysis" / "icons_src" / "deepseek_icon-180.png").convert("RGBA"),
        "rikkahub_icon.png": _adaptive(
            apks / "versions" / "rikkahub-3.2.0.apk", "res/Gx.png", "res/as.png"),
        "agent_icon.png": _adaptive(
            apks / "agent-2.5.1.apk", "res/Gx.png", "res/as.png"),
        "chatbox_icon.png": _adaptive(
            apks / "versions" / "chatbox-1.24.3.apk", "res/Gx.png", "res/as.png"),
        "kelivo_icon.png": _adaptive_solid(
            apks / "xapp" / "kelivo.apk", "res/CH.png", "#ffffffff"),
        "operit_icon.png": _zip_image(apks / "xapp" / "operit.apk", "res/sK.webp"),
        "cherry_icon.png": Image.open(ROOT / "_analysis" / "icons_src" / "cherry_logo.png").convert("RGBA"),
    }
    for name, image in icons.items():
        image.resize((128, 128), Image.LANCZOS).save(out / name, optimize=True)
        print("wrote", out / name, image.size)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
