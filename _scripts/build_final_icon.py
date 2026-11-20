"""把定稿 SVG 出成整套图标资源（branding/final-icon/）。

要点：
- 栅格化用 Chrome headless，页面底色透明，颜色全由 SVG 自己铺。
- 缩放一律在「不透明方图」上做，缩完再按目标尺寸扣圆角/圆形遮罩，
  避免 RGBA 双通道插值带来的暗边。
"""

from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
BRAND = ROOT / "branding"
OUT = BRAND / "final-icon"
OUT.mkdir(parents=True, exist_ok=True)
def _find_chrome() -> str:
    """找 Chrome：优先 CHROME_PATH，其次常见安装位置，最后交给 PATH。"""
    env = os.environ.get("CHROME_PATH")
    if env:
        return env
    for cand in (
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/usr/bin/google-chrome",
        "/usr/bin/chromium",
    ):
        if Path(cand).exists():
            return cand
    return "chrome"


CHROME = _find_chrome()

SRC = BRAND / "v22-red.svg"
FG_SRC = BRAND / "v22-red-fg.svg"
BG_COLOR = (244, 236, 217)


def render(svg_text: str, side: int, dest: Path, inner: int | None = None) -> None:
    inner = inner or side
    pad = (side - inner) // 2
    with tempfile.TemporaryDirectory() as tmp:
        html = Path(tmp) / "p.html"
        html.write_text(
            "<!doctype html><meta charset='utf-8'>"
            "<style>html,body{margin:0;padding:0;background:transparent}"
            f".box{{width:{side}px;height:{side}px;position:relative}}"
            f".box svg{{position:absolute;left:{pad}px;top:{pad}px;"
            f"width:{inner}px;height:{inner}px;display:block}}</style>"
            + f"<div class='box'>{svg_text}</div>",
            encoding="utf-8",
        )
        subprocess.run([
            CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars",
            "--default-background-color=00000000",
            f"--window-size={side},{side}",
            f"--screenshot={dest}",
            html.as_uri(),
        ], check=True, capture_output=True)


def rounded(img: Image.Image, ratio: float = 0.224) -> Image.Image:
    w, h = img.size
    mask = Image.new("L", (w * 4, h * 4), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        [0, 0, w * 4 - 1, h * 4 - 1], radius=int(w * 4 * ratio), fill=255
    )
    mask = mask.resize((w, h), Image.LANCZOS)
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    out.paste(img, (0, 0), mask)
    return out


def circled(img: Image.Image) -> Image.Image:
    w, h = img.size
    mask = Image.new("L", (w * 4, h * 4), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, w * 4 - 1, h * 4 - 1], fill=255)
    mask = mask.resize((w, h), Image.LANCZOS)
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    out.paste(img, (0, 0), mask)
    return out


def main() -> None:
    svg_text = SRC.read_text(encoding="utf-8")
    square_svg = svg_text.replace('rx="118"', 'rx="0"')

    master = OUT / "_master-square-1024.png"
    render(square_svg, 1024, master)
    base = Image.open(master).convert("RGB")

    # 圆角（给安卓 legacy / 商店 / 预览用）
    for px in (1024, 512, 256, 192, 128, 96, 64, 48, 32, 16):
        rounded(base.resize((px, px), Image.LANCZOS)).save(OUT / f"icon-{px}.png")

    # 方形（给需要满幅的场合）
    for px in (1024, 512, 256, 192, 128, 96, 48):
        base.resize((px, px), Image.LANCZOS).save(OUT / f"icon-square-{px}.png")

    # 圆形
    circled(base.resize((1024, 1024), Image.LANCZOS)).save(OUT / "icon-round-1024.png")
    for px in (192, 96, 48):
        circled(base.resize((px, px), Image.LANCZOS)).save(OUT / f"icon-round-{px}.png")

    # Windows ICO
    rounded(base.resize((256, 256), Image.LANCZOS)).save(
        OUT / "icon.ico",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )

    # Web
    rounded(base.resize((180, 180), Image.LANCZOS)).save(OUT / "apple-touch-icon-180.png")
    rounded(base.resize((64, 64), Image.LANCZOS)).save(OUT / "favicon-64.png")
    rounded(base.resize((32, 32), Image.LANCZOS)).save(OUT / "favicon-32.png")

    # Android legacy mipmaps
    densities = {"mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}
    for dpi, px in densities.items():
        d = OUT / "android" / f"mipmap-{dpi}"
        d.mkdir(parents=True, exist_ok=True)
        rounded(base.resize((px, px), Image.LANCZOS)).save(d / "ic_launcher.png")
        circled(base.resize((px, px), Image.LANCZOS)).save(d / "ic_launcher_round.png")

    # Android adaptive：前景直接按目标尺寸栅格化（透明底，viewBox 收到桥的包围盒）
    fg_svg = FG_SRC.read_text(encoding="utf-8")
    for dpi, px in densities.items():
        d = OUT / "android" / f"mipmap-{dpi}"
        side = int(px * 108 / 48)
        dest = d / "ic_launcher_foreground.png"
        probe = d / "_probe.png"
        base_inner = int(side * 0.70)
        render(fg_svg, side, probe, inner=base_inner)
        im = Image.open(probe).convert("RGBA")
        b = im.split()[3].getbbox()
        ink = max(b[2] - b[0], b[3] - b[1]) or 1
        target = 0.66 * side
        inner = max(1, min(int(base_inner * target / ink), int(side * 0.98)))
        render(fg_svg, side, dest, inner=inner)
        probe.unlink(missing_ok=True)
        Image.new("RGB", (side, side), BG_COLOR).save(d / "ic_launcher_background.png")

    # 单色图标（主题图标 / 水印）：前景统一填一种颜色
    mono_svg = (
        fg_svg.replace('fill="url(#ink)"', 'fill="#111111"')
    )
    render(mono_svg, 512, OUT / "icon-mono-512.png", inner=440)

    (OUT / "adaptive-icon.xml").write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">\n'
        '    <background android:drawable="@mipmap/ic_launcher_background"/>\n'
        '    <foreground android:drawable="@mipmap/ic_launcher_foreground"/>\n'
        '    <monochrome android:drawable="@mipmap/ic_launcher_foreground"/>\n'
        '</adaptive-icon>\n',
        encoding="utf-8",
    )

    (OUT / "README.txt").write_text(
        "枫桥 / MemoryDepot 图标资源\n"
        "主图标：石桥 + 月（墨蓝底、奶油桥、金月）\n"
        "备选：branding/v13-b-flat-blue.svg（白底单色蓝桥）、"
        "branding/v13-c-warm.svg（暖黄描边桥）\n\n"
        "桌面 Windows：icon.ico（16-256 多尺寸）\n"
        "桌面网页：favicon-32/64.png、apple-touch-icon-180.png\n"
        "安卓 legacy：android/mipmap-*/ic_launcher.png（圆角方）、ic_launcher_round.png（圆）\n"
        "安卓自适应：同目录 ic_launcher_foreground.png + ic_launcher_background.png，"
        "配合 adaptive-icon.xml（放进 mipmap-anydpi-v26/）\n"
        "其他尺寸：icon-1024/512/256/192/128/96/64/48/32/16.png；满幅方图 icon-square-*.png\n"
        "单色：icon-mono-512.png\n"
        "源文件：branding/v13-a-indigo.svg（矢量）、v13-a-fg.svg（透明前景）\n",
        encoding="utf-8",
    )
    print("wrote", OUT)


if __name__ == "__main__":
    main()
