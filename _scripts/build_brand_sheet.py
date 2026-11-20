"""交付图：和真实竞品图标并排 + 尺寸 + 桌面模拟。"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIN = ROOT / "branding" / "final-icon"
DATA = ROOT / "data"

refs = [
    ("chatbox_icon.png", "Chatbox"),
    ("deepseek_icon.png", "DeepSeek"),
    ("cherry_icon.png", "Cherry"),
    ("kelivo_icon.png", "Kelivo"),
    ("operit_icon.png", "Operit"),
    ("rikkahub_icon.png", "RikkaHub"),
]
ref_html = "".join(
    f'<div class="app"><img src="{(DATA / f).as_uri()}"><span>{n}</span></div>'
    for f, n in refs
)

sizes = "".join(
    f'<div class="ti"><img src="icon-{px}.png" style="width:{px}px;height:{px}px">'
    f'<span>{px}</span></div>'
    for px in (128, 96, 64, 48, 32, 16)
)

home = "".join(
    f'<div class="app"><img src="{(DATA / f).as_uri()}"><span>{n}</span></div>'
    for f, n in [("chatbox_icon.png", "Chatbox"), ("deepseek_icon.png", "DeepSeek"),
                 ("cherry_icon.png", "Cherry")]
) + f'<div class="app"><img src="{(FIN / "icon-96.png").as_uri()}"><span>枫桥</span></div>'

html = f'''<!doctype html><html><head><meta charset="utf-8"><style>
* {{ box-sizing:border-box; }}
body {{ margin:0; background:#0b0e15; font-family:"Microsoft YaHei UI",sans-serif; color:#e8ecf6; }}
.wrap {{ width:1180px; padding:30px 34px; }}
.hd {{ font-size:12px; letter-spacing:.1em; color:#7f8ca4; margin:0 0 12px; }}
.refs {{ display:flex; gap:22px; background:#151b28; padding:14px 18px; border-radius:14px; }}
.app {{ text-align:center; font-size:11px; color:#c6cfe0; }}
.app img {{ width:52px; height:52px; border-radius:12px; display:block; margin-bottom:6px; }}
.main {{ display:flex; gap:28px; margin-top:26px; align-items:flex-end; }}
.panel {{ border-radius:22px; padding:20px; }}
.panel.dark {{ background:#151b28; }}
.panel.light {{ background:#ece7db; }}
.panel img.big {{ width:250px; height:250px; display:block; }}
.sizes {{ display:flex; gap:16px; align-items:flex-end; }}
.ti {{ text-align:center; }}
.ti span {{ display:block; font-size:10px; color:#6f7c94; margin-top:6px; }}
.phone {{ background:linear-gradient(150deg,#1c2334,#262f45); border-radius:20px;
          padding:18px 20px; display:flex; gap:18px; }}
hr {{ border:0; border-top:1px solid #1b2434; margin:26px 0; }}
.note {{ font-size:12px; color:#8d9ab3; margin-top:14px; line-height:1.7; }}
</style></head><body><div class="wrap">

<p class="hd">同类应用官方图标</p>
<div class="refs">{ref_html}</div>

<div class="main">
  <div class="panel dark"><img class="big" src="icon-512.png"></div>
  <div class="panel light"><img class="big" src="icon-512.png"></div>
  <div>
    <div class="sizes">{sizes}</div>
    <div class="note">96 / 64 / 48 / 32 / 16 px 实际大小</div>
  </div>
</div>

<hr>
<p class="hd">放到一起</p>
<div class="phone">{home}</div>

</div></body></html>'''
path = FIN / "brand-sheet.html"
path.write_text(html, encoding="utf-8")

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


chrome = _find_chrome()
subprocess.run([
    chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars",
    "--force-device-scale-factor=2", "--window-size=1180,720",
    f"--screenshot={FIN / 'brand-sheet.png'}",
    path.as_uri(),
], check=False)
print("done")
