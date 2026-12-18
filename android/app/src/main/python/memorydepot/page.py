"""页面模板与渲染。

PAGE 是整页 HTML/JS；渲染（本地化 + 图标 + 语言切换按钮）按语言各做一次并缓存。
从 web.py 拆出来，行为不变。
"""

from __future__ import annotations

import base64

from . import catalog as catalog_mod, i18n


_PAGES: dict[str, str] = {}

_TOGGLE = {
    "en": '<a class="lang-toggle" href="?lang=zh&amp;save=1" title="Switch to Chinese">中文</a>',
    "zh": '<a class="lang-toggle" href="?lang=en&amp;save=1" title="切换到英文">EN</a>',
}

_TOGGLE_PLACEHOLDER = ('<a class="lang-toggle" href="__LANG_LINK__" '
                       'title="__LANG_TITLE__">__LANG_LABEL__</a>')


def render_page(lang: str) -> str:
    """整页（本地化 + 图标 + 切换按钮）按语言渲染一次并缓存。"""
    cached = _PAGES.get(lang)
    if cached is not None:
        return cached
    page = i18n.localize_page(PAGE, lang)
    for placeholder, name in (
        ("__MEMORYDEPOT_ICON__", "memorydepot_icon.png"),
        ("__MEMORYDEPOT_FAVICON__", "memorydepot_favicon.png"),
        ("__DEEPSEEK_ICON__", "deepseek_icon.png"),
        ("__CHATBOX_ICON__", "chatbox_icon.png"),
        ("__OPERIT_ICON__", "operit_icon.png"),
        ("__RIKKAHUB_ICON__", "rikkahub_icon.png"),
        ("__CHERRY_ICON__", "cherry_icon.png"),
        ("__KELIVO_ICON__", "kelivo_icon.png"),
        ("__AGENT_ICON__", "agent_icon.png"),
    ):
        uri = _icon_data_uri(name) or (
            "data:image/gif;base64,R0lGODlhAQABAAAAACw=")
        page = page.replace(placeholder, uri)
    page = page.replace(_TOGGLE_PLACEHOLDER, _TOGGLE[lang])
    _PAGES[lang] = page
    return page



def _icon_data_uri(name: str) -> str:
    path = catalog_mod.DATA_DIR / name
    try:
        data = path.read_bytes()
    except OSError:
        return ""
    return "data:image/png;base64," + base64.b64encode(data).decode("ascii")


PAGE = r"""<!doctype html>
<html lang="zh-CN">
<head>
<!-- rev mdx-8f3c1d7a-7f19 -->
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="color-scheme" content="light dark">
<title>枫桥 · MemoryDepot</title>
<link rel="icon" type="image/png" href="__MEMORYDEPOT_FAVICON__">
<style>
  :root {
    --bg: #f2f4fa;
    --card: rgba(255, 255, 255, 0.86);
    --card-solid: #ffffff;
    --card-soft: rgba(247, 248, 253, 0.9);
    --text: #141821;
    --muted: #697180;
    --line: rgba(120, 132, 160, 0.20);
    --line-strong: rgba(120, 132, 160, 0.34);
    --accent: #4f6ef7;
    --accent-2: #8b5cf6;
    --accent-3: #22d3ee;
    --accent-soft: rgba(79, 110, 247, 0.10);
    --ok: #0e9f6e;
    --ok-soft: rgba(14, 159, 110, 0.12);
    --warn: #b97a1c;
    --warn-soft: rgba(185, 122, 28, 0.14);
    --danger: #d24a4a;
    --shadow: 0 24px 60px -28px rgba(24, 38, 92, 0.30);
    --shadow-soft: 0 10px 30px -18px rgba(24, 38, 92, 0.24);
    --radius: 22px;
    color-scheme: light dark;
  }
  @media (prefers-color-scheme: dark) {
    :root {
      --bg: #0a0d13;
      --card: rgba(21, 26, 35, 0.82);
      --card-solid: #151a23;
      --card-soft: rgba(17, 22, 30, 0.92);
      --text: #eaeef7;
      --muted: #96a0b4;
      --line: rgba(150, 165, 195, 0.16);
      --line-strong: rgba(150, 165, 195, 0.30);
      --accent-soft: rgba(79, 110, 247, 0.18);
      --ok-soft: rgba(14, 159, 110, 0.18);
      --warn-soft: rgba(185, 122, 28, 0.20);
      --shadow: 0 28px 70px -30px rgba(0, 0, 0, 0.75);
      --shadow-soft: 0 12px 36px -20px rgba(0, 0, 0, 0.65);
    }
  }
  * { box-sizing: border-box; }
  html, body { margin: 0; padding: 0; }
  body {
    min-height: 100vh;
    background: var(--bg);
    color: var(--text);
    font-family: "PingFang SC", "Microsoft YaHei UI", "Microsoft YaHei",
                 system-ui, -apple-system, "Segoe UI", sans-serif;
    font-size: 15px;
    line-height: 1.58;
    -webkit-font-smoothing: antialiased;
    text-rendering: optimizeLegibility;
    overflow-x: hidden;
  }
  .aurora { position: fixed; inset: 0; pointer-events: none; z-index: 0; overflow: hidden; }
  .orb {
    position: absolute; border-radius: 50%;
    filter: blur(70px);
    opacity: .55;
  }
  .orb.one {
    width: 46vw; height: 46vw; max-width: 620px; max-height: 620px;
    left: -12vw; top: -16vw;
    background: radial-gradient(circle at 35% 35%, #6d8bff, #8b5cf6 55%, transparent 72%);
    animation: drift1 22s ease-in-out infinite alternate;
  }
  .orb.two {
    width: 38vw; height: 38vw; max-width: 520px; max-height: 520px;
    right: -10vw; top: -8vw;
    background: radial-gradient(circle at 60% 40%, #22d3ee, #4f6ef7 60%, transparent 74%);
    opacity: .38;
    animation: drift2 26s ease-in-out infinite alternate;
  }
  .orb.three {
    width: 30vw; height: 30vw; max-width: 420px; max-height: 420px;
    left: 34vw; bottom: -18vw;
    background: radial-gradient(circle at 50% 50%, #c084fc, #7c5cff 60%, transparent 75%);
    opacity: .22;
    animation: drift1 30s ease-in-out infinite alternate-reverse;
  }
  @keyframes drift1 {
    from { transform: translate3d(0, 0, 0) scale(1); }
    to { transform: translate3d(4vw, 3vw, 0) scale(1.08); }
  }
  @keyframes drift2 {
    from { transform: translate3d(0, 0, 0) scale(1); }
    to { transform: translate3d(-3vw, 4vw, 0) scale(1.06); }
  }
  .app {
    position: relative; z-index: 1;
    max-width: 820px;
    margin: 0 auto;
    padding: 40px 20px calc(64px + env(safe-area-inset-bottom));
  }
  .hero {
    position: relative;
    display: grid;
    grid-template-columns: 1fr auto;
    align-items: start;
    column-gap: 12px;
    margin-bottom: 14px;
  }
  .brand { display: flex; align-items: center; }
  .brand > * + * { margin-left: 16px; }
  .mark {
    position: relative;
    width: 54px; height: 54px; flex: 0 0 54px;
    border-radius: 17px;
    display: grid; place-items: center;
    background:
      radial-gradient(120% 120% at 20% 10%, rgba(255,255,255,.55), transparent 45%),
      linear-gradient(140deg, var(--accent), var(--accent-2) 70%, #a78bfa);
    box-shadow:
      0 14px 30px -10px rgba(79, 110, 247, 0.55),
      inset 0 1px 0 rgba(255,255,255,.45);
  }
  .mark img {
    width: 100%; height: 100%; display: block;
    object-fit: cover; border-radius: inherit;
  }
  .mark::after {
    content: ""; position: absolute; inset: -5px;
    border-radius: 22px;
    border: 1px solid rgba(124, 92, 255, 0.35);
    opacity: .7;
  }
  .kicker {
    display: flex; align-items: center;
    font-size: 10px; letter-spacing: .24em;
    color: var(--muted); text-transform: uppercase;
    font-weight: 600;
  }
  .kicker::before {
    content: ""; margin-right: 8px; width: 18px; height: 2px; border-radius: 2px;
    background: linear-gradient(90deg, var(--accent), var(--accent-2));
  }
  h1 {
    margin: 6px 0 0;
    font-family: "Songti SC", "Noto Serif SC", "Source Han Serif SC", Georgia, serif;
    font-size: 30px; font-weight: 650; letter-spacing: .01em;
    line-height: 1.2;
  }
  .chips { grid-column: 1 / -1; display: flex; flex-wrap: wrap; padding-top: 10px; }
  .chip + .chip { margin-left: 8px; }
  .chip {
    display: inline-flex; align-items: center;
    font-size: 11px; color: var(--muted);
    border: 1px solid var(--line);
    background: var(--card);
    padding: 6px 11px; border-radius: 999px;
    white-space: nowrap;
  }
  .chip i {
    margin-right: 6px;
    width: 5px; height: 5px; border-radius: 50%;
    background: linear-gradient(135deg, var(--accent), var(--accent-2));
  }
  .lang-toggle {
    position: static; justify-self: end;
    font-size: 11.5px; letter-spacing: .04em;
    color: var(--muted);
    border: 1px solid var(--line-strong);
    background: var(--card-solid);
    padding: 5px 11px; border-radius: 999px;
    text-decoration: none;
  }
  .lang-toggle:hover { color: var(--accent); border-color: var(--accent); }
  .lede {
    margin: 4px 0 22px;
    color: var(--muted);
    font-size: 13.5px;
    max-width: 54ch;
  }
  .steps {
    display: flex; align-items: center; gap: 0;
    margin: 0 0 18px; padding: 0; list-style: none;
  }
  .step {
    display: flex; align-items: center;
    white-space: nowrap;
    color: var(--muted); font-size: 12px;
    position: relative; padding-right: 26px;
  }
  .step:last-child { padding-right: 0; }
  .step::after {
    content: ""; position: absolute; right: 8px; top: 50%;
    width: 12px; height: 1px; background: var(--line-strong);
  }
  .step:last-child::after { display: none; }
  .step .dot {
    margin-right: 8px;
    width: 24px; height: 24px; border-radius: 50%;
    display: grid; place-items: center;
    border: 1px solid var(--line-strong);
    background: var(--card);
    font-size: 11px; font-weight: 600;
    transition: all .25s ease;
  }
  .step.active { color: var(--text); }
  .step.active .dot {
    border-color: transparent;
    color: #fff;
    background: linear-gradient(135deg, var(--accent), var(--accent-2));
    box-shadow: 0 6px 16px -6px rgba(79, 110, 247, 0.7);
  }
  .step.done .dot {
    border-color: transparent;
    color: #fff;
    background: linear-gradient(135deg, #10b981, #0ea5e9);
  }
  .card {
    position: relative;
    background: var(--card);
    border: 1px solid transparent;
    border-radius: var(--radius);
    box-shadow: var(--shadow);
    padding: 22px;
    margin-bottom: 18px;
    background-clip: padding-box;
  }
  .card::before {
    content: ""; position: absolute; inset: 0;
    border-radius: inherit;
    padding: 1px;
    background: linear-gradient(150deg,
      rgba(79, 110, 247, 0.38), rgba(139, 92, 246, 0.16) 34%,
      rgba(120, 132, 160, 0.14) 62%, rgba(34, 211, 238, 0.10));
    -webkit-mask: linear-gradient(#000 0 0) content-box, linear-gradient(#000 0 0);
    -webkit-mask-composite: xor;
            mask: linear-gradient(#000 0 0) content-box, linear-gradient(#000 0 0);
            mask-composite: exclude;
    pointer-events: none;
    opacity: .8;
  }
  .drop {
    position: relative;
    display: flex; align-items: center; justify-content: center;
    border: 1.5px dashed var(--line-strong);
    border-radius: 17px;
    padding: 16px 20px;
    height: 112px;
    min-height: 112px;
    text-align: left;
    cursor: pointer;
    transition: border-color .2s ease, background .2s ease, transform .15s ease, box-shadow .2s ease;
    outline: none;
    -webkit-tap-highlight-color: transparent;
    overflow: hidden;
  }
  .drop::after {
    content: ""; position: absolute; inset: 0;
    background: radial-gradient(420px 220px at 50% 0%, var(--accent-soft), transparent 70%);
    opacity: 0; transition: opacity .2s ease;
    pointer-events: none;
  }
  .drop:hover, .drop:focus-visible, .drop.hover {
    border-color: var(--accent);
    transform: translateY(-1px);
    box-shadow: 0 18px 40px -28px rgba(79, 110, 247, .65);
  }
  .drop:hover::after, .drop:focus-visible::after, .drop.hover::after { opacity: 1; }
  .drop:active { transform: scale(0.997); }
  .drop-icon {
    position: relative;
    width: 62px; height: 62px; flex: 0 0 62px; margin: 0 14px 0 0;
    border-radius: 20px;
    display: grid; place-items: center;
    color: #fff;
    background:
      radial-gradient(120% 120% at 25% 10%, rgba(255,255,255,.55), transparent 45%),
      linear-gradient(140deg, var(--accent), var(--accent-2));
    box-shadow:
      0 14px 28px -12px rgba(79, 110, 247, .65),
      inset 0 1px 0 rgba(255,255,255,.4);
  }
  .drop-icon::before {
    content: ""; position: absolute; inset: -6px; border-radius: 24px;
    border: 1px solid rgba(139, 92, 246, .30);
    opacity: .8;
  }
  .drop-icon svg { width: 27px; height: 27px; position: relative; }
  .drop-title { font-size: 16.5px; font-weight: 650; letter-spacing: .01em; }
  .drop-sub {
    color: var(--muted); font-size: 12.5px; margin-top: 6px;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }
  .file-chip {
    display: inline-flex; align-items: center;
    max-width: 100%;
    background: var(--card-solid);
    border: 1px solid var(--line);
    border-radius: 13px;
    padding: 11px 15px;
    box-shadow: var(--shadow-soft);
  }
  .file-chip > svg { width: 19px; height: 19px; color: var(--accent); flex: 0 0 19px; margin-right: 10px; }
  .file-name {
    font-size: 14px; font-weight: 600;
    overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
    max-width: 44vw;
  }
  .file-size { margin-left: 10px; color: var(--muted); font-size: 12.5px; white-space: nowrap; }
  .drop.has-file {
    border-style: solid; border-color: rgba(79, 110, 247, .45);
    background: linear-gradient(180deg, var(--accent-soft), transparent 70%);
    padding: 16px 20px;
  }
  .drop-text { min-width: 0; overflow: hidden; }
  .drop.has-file .drop-icon, .drop.has-file .drop-text { display: none; }
  .hint {
    display: flex; align-items: center;
    color: var(--muted); font-size: 12px; margin: 13px 2px 0;
  }
  .hint svg { width: 14px; height: 14px; flex: 0 0 14px; margin-right: 7px; }
  .grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
  .native-select { display: none; }
  .app-picker {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 10px;
    margin-top: 2px;
  }
  .app-card {
    position: relative;
    display: flex; align-items: center; gap: 0;
    padding: 11px 12px;
    text-align: left;
    font: inherit;
    color: var(--text);
    background: var(--card-soft);
    border: 1px solid var(--line);
    border-radius: 16px;
    cursor: pointer;
    overflow: hidden;
    transition: transform .16s ease, border-color .16s ease,
                box-shadow .16s ease, background .16s ease;
  }
  .app-card::before {
    content: "";
    position: absolute; inset: 0;
    background: linear-gradient(135deg, rgba(124,58,237,.10), rgba(236,72,153,.07));
    opacity: 0;
    transition: opacity .16s ease;
    pointer-events: none;
  }
  .app-card:focus { outline: none; }
  .app-card:focus-visible {
    outline: 2px solid rgba(124, 58, 237, .55);
    outline-offset: 2px;
  }
  .app-card:hover {
    transform: translateY(-1px);
    border-color: var(--line-strong);
    box-shadow: 0 8px 22px rgba(79, 70, 229, .10);
  }
  .app-card[aria-checked="true"] {
    border-color: rgba(124, 58, 237, .55);
    box-shadow: 0 0 0 3px var(--accent-soft), 0 10px 24px rgba(79,70,229,.12);
  }
  .app-card[aria-checked="true"]::before { opacity: 1; }
  .app-meta { position: relative; display: grid; gap: 2px; min-width: 0; padding-right: 10px; }
  .app-name { font-size: 13px; font-weight: 650; letter-spacing: .01em; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .app-sub { font-size: 10.5px; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .app-icon {
    position: relative;
    width: 34px; height: 34px; flex: 0 0 34px;
    margin-right: 10px;
    display: grid; place-items: center;
    border-radius: 11px;
    color: #fff; font-size: 14px; font-weight: 750;
    box-shadow: inset 0 -6px 12px rgba(0,0,0,.12), 0 4px 10px rgba(0,0,0,.10);
  }
  .app-icon.deepseek { background: linear-gradient(135deg, #4d6bfe, #7c93ff); }
  .app-icon.chatbox { background: linear-gradient(135deg, #2563eb, #38bdf8); }
  .app-icon.operit  { background: linear-gradient(135deg, #7c3aed, #a78bfa); }
  .app-icon.rikka   { background: linear-gradient(135deg, #d946ef, #fb7185); }
  .app-icon.cherry  { background: linear-gradient(135deg, #e11d48, #fb7185); }
  .app-icon.kelivo  { background: linear-gradient(135deg, #059669, #34d399); }
  .app-icon.agent   { background: linear-gradient(135deg, #334155, #64748b); }
  .app-icon img, .version-icon img {
    width: 100%; height: 100%; display: block;
    object-fit: cover; border-radius: inherit;
  }
  .app-icon, .version-icon { overflow: hidden; }
  .app-check {
    position: absolute; top: 8px; right: 9px;
    width: 16px; height: 16px; border-radius: 50%;
    display: grid; place-items: center;
    font-size: 10px; line-height: 1; font-weight: 800;
    color: #fff; background: linear-gradient(135deg, #7c3aed, #db2777);
    opacity: 0; transform: scale(.6);
    transition: opacity .16s ease, transform .16s ease;
  }
  .app-card[aria-checked="true"] .app-check { opacity: 1; transform: scale(1); }
  .field { display: block; min-width: 0; }
  #targetField { margin-top: 14px; }
  .field.attention .version-trigger {
    border-color: var(--accent);
    box-shadow: 0 0 0 3px var(--accent-soft);
  }
  .field.attention .version-sub { color: var(--accent); font-weight: 650; }
  .target-hint {
    margin: 0 14px 0 0;
    font-size: 11.5px;
    line-height: 1.45;
    color: var(--muted);
  }
  .target-hint[hidden] { display: none; }
  .label {
    display: block; font-size: 10.5px; font-weight: 700;
    letter-spacing: .12em; color: var(--muted);
    text-transform: uppercase; margin-bottom: 8px;
  }
  .version-picker { position: relative; }
  .version-trigger {
    width: 100%;
    display: flex; align-items: center;
    padding: 11px 13px;
    border: 1px solid var(--line);
    border-radius: 16px;
    background: var(--card-soft);
    color: var(--text);
    text-align: left;
    font: inherit;
    cursor: pointer;
    transition: border-color .16s ease, box-shadow .16s ease, background .16s ease;
  }
  .version-trigger:hover { border-color: var(--line-strong); }
  .version-trigger.open {
    border-color: rgba(124, 58, 237, .55);
    box-shadow: 0 0 0 3px var(--accent-soft);
  }
  .version-trigger:focus { outline: none; }
  .version-trigger:focus-visible {
    border-color: var(--accent);
    box-shadow: 0 0 0 3px var(--accent-soft);
  }
  @keyframes target-pulse {
    0%   { box-shadow: 0 0 0 0 rgba(79, 110, 247, .38); }
    100% { box-shadow: 0 0 0 14px rgba(79, 110, 247, 0); }
  }
  .field.flash .version-trigger { animation: target-pulse 1.15s ease-out 1; }
  .version-icon {
    width: 34px; height: 34px; flex: 0 0 34px;
    margin-right: 11px;
    border-radius: 11px;
    display: grid; place-items: center;
    color: #fff; font-size: 14px; font-weight: 750;
    background: linear-gradient(135deg, #d946ef, #fb7185);
    box-shadow: inset 0 -6px 12px rgba(0,0,0,.12), 0 4px 10px rgba(0,0,0,.10);
  }
  .version-icon.deepseek { background: linear-gradient(135deg, #4d6bfe, #7c93ff); }
  .version-icon.chatbox { background: linear-gradient(135deg, #2563eb, #38bdf8); }
  .version-icon.operit  { background: linear-gradient(135deg, #7c3aed, #a78bfa); }
  .version-icon.cherry  { background: linear-gradient(135deg, #e11d48, #fb7185); }
  .version-icon.kelivo  { background: linear-gradient(135deg, #059669, #34d399); }
  .version-icon.agent   { background: linear-gradient(135deg, #334155, #64748b); }
  .version-body { flex: 1 1 auto; min-width: 0; display: grid; gap: 2px; }
  .version-title {
    font-size: 14.5px; font-weight: 650;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }
  .version-sub {
    font-size: 11px; color: var(--muted);
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }
  .version-chevron {
    flex: 0 0 auto; margin-left: 10px;
    color: var(--muted); font-size: 17px; line-height: 1;
    transition: transform .18s ease;
  }
  .version-trigger.open .version-chevron { transform: rotate(180deg); }
  .version-menu {
    position: absolute; left: 0; right: 0; top: calc(100% + 8px);
    z-index: 40;
    padding: 7px;
    border: 1px solid var(--line);
    border-radius: 16px;
    background: var(--card-solid, #fff);
    box-shadow: 0 26px 60px -26px rgba(45, 52, 90, .45);
    max-height: 320px;
    overflow: auto;
    animation: menuIn .16s ease;
    overscroll-behavior: contain;
  }
  .version-menu[hidden] { display: none; }
  .version-item {
    width: 100%;
    display: flex; align-items: center;
    padding: 10px 11px;
    border: 0; border-radius: 11px;
    background: transparent;
    color: var(--text);
    text-align: left;
    font: inherit;
    cursor: pointer;
  }
  .version-item:hover { background: var(--accent-soft); }
  .version-item[aria-selected="true"] {
    background: linear-gradient(90deg, rgba(124,58,237,.14), rgba(236,72,153,.08));
  }
  .v-main { font-size: 13.5px; font-weight: 650; margin-right: 10px; white-space: nowrap; }
  .v-sub {
    font-size: 11.5px; color: var(--muted);
    min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  }
  .v-tick {
    margin-left: auto; padding-left: 10px;
    color: var(--accent); font-size: 12px; font-weight: 800;
    opacity: 0;
  }
  .version-item[aria-selected="true"] .v-tick { opacity: 1; }
  .version-empty { padding: 15px; text-align: center; color: var(--muted); font-size: 12.5px; }
  @keyframes menuIn {
    from { opacity: 0; transform: translateY(-4px); }
    to { opacity: 1; transform: none; }
  }
  select {
    width: 100%;
    font: inherit; font-size: 14px;
    color: var(--text);
    background-color: var(--card-soft);
    border: 1px solid var(--line);
    border-radius: 13px;
    padding: 13px 14px;
    outline: none;
    -webkit-appearance: none;
            appearance: none;
    background-image:
      linear-gradient(45deg, transparent 50%, var(--muted) 50%),
      linear-gradient(135deg, var(--muted) 50%, transparent 50%);
    background-position:
      calc(100% - 19px) calc(50% + 1px),
      calc(100% - 14px) calc(50% + 1px);
    background-size: 5px 5px, 5px 5px;
    background-repeat: no-repeat;
    padding-right: 38px;
    transition: border-color .15s ease, box-shadow .15s ease, background-color .15s ease;
  }
  select:hover { border-color: var(--line-strong); }
  select:focus-visible {
    border-color: var(--accent);
    box-shadow: 0 0 0 4px var(--accent-soft);
  }
  .more-toggle, .opt input { position: relative; }
  .more-toggle input, .opt input {
    position: absolute; width: 1px; height: 1px;
    opacity: 0; pointer-events: none;
  }
  .check {
    width: 20px; height: 20px; flex: 0 0 20px;
    margin: 1px 12px 0 0;
    border: 1.5px solid var(--line-strong);
    border-radius: 7px;
    background: var(--card-solid, #fff);
    display: grid; place-items: center;
    transition: background .16s ease, border-color .16s ease, box-shadow .16s ease;
  }
  .check::after {
    content: "";
    width: 9px; height: 5px;
    border-left: 2px solid #fff;
    border-bottom: 2px solid #fff;
    transform: rotate(-45deg) scale(.5) translate(0.5px, -0.5px);
    opacity: 0;
    transition: opacity .14s ease, transform .14s ease;
  }
  input:checked + .check {
    border-color: transparent;
    background: linear-gradient(135deg, var(--accent), var(--accent-2));
    box-shadow: 0 5px 12px -5px rgba(79, 110, 247, .7);
  }
  input:checked + .check::after {
    opacity: 1;
    transform: rotate(-45deg) scale(1) translate(0.5px, -0.5px);
  }
  input:focus-visible + .check {
    box-shadow: 0 0 0 3px var(--accent-soft);
  }
  .more-toggle {
    display: flex; align-items: center;
    margin-top: 12px;
    padding: 9px 11px;
    border: 1px dashed var(--line);
    border-radius: 12px;
    background: rgba(120, 132, 160, .04);
    color: var(--muted); font-size: 12px;
    cursor: pointer;
  }
  .more-toggle .check {
    width: 18px; height: 18px; flex-basis: 18px;
    margin: 0 9px 0 0;
    border-radius: 6px;
  }
  .more-text { line-height: 1.45; }
  .options { display: grid; gap: 10px; margin-top: 18px; }
  .opt {
    display: flex; align-items: flex-start;
    padding: 13px 15px;
    border: 1px solid var(--line);
    border-radius: 14px;
    background: var(--card-soft);
    cursor: pointer;
    transition: border-color .18s ease, background .18s ease, transform .12s ease;
  }
  .opt:hover { border-color: var(--line-strong); }
  .opt:active { transform: scale(0.997); }
  .opt.checked {
    border-color: rgba(79, 110, 247, .55);
    background: linear-gradient(180deg, var(--accent-soft), transparent 85%);
  }
  .opt-text { min-width: 0; }
  .opt b { display: block; font-size: 13.5px; font-weight: 650; }
  .opt small { display: block; color: var(--muted); font-size: 12px; margin-top: 2px; }
  .open-result {
    order: -2;
    width: auto;
    margin: 0 0 4px;
    padding: 0;
    border: 0;
    background: none;
    color: var(--accent);
    font-size: 12.5px;
    font-weight: 600;
    text-align: left;
    text-decoration: underline;
    text-underline-offset: 3px;
  }
  .open-row {
    display: flex; align-items: center; justify-content: space-between;
    width: 100%; margin: 0 0 2px;
  }
  .open-result {
    display: block; min-width: 0; max-width: 62%;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }
  .open-result:hover { color: var(--accent-2); }
  .bar-hint {
    margin-left: 10px; color: var(--ok); font-size: 12px;
    font-weight: 650; white-space: nowrap;
  }
  .status-done {
    border: 0; background: none; padding: 0; margin: 0;
    color: var(--ok); font: inherit; font-size: 13px;
    font-weight: 700; cursor: pointer; text-decoration: underline;
  }
  .save-card {
    display: flex; align-items: center; justify-content: space-between;
    flex-wrap: wrap;
    margin-top: 18px;
    padding: 12px 14px;
    border: 1px solid var(--line);
    border-radius: 16px;
    background:
      radial-gradient(120% 160% at 0% 0%, rgba(79,110,247,.10), transparent 55%),
      linear-gradient(135deg, rgba(79,110,247,.05), rgba(34,211,238,.03));
  }
  .save-icon {
    width: 36px; height: 36px; flex: 0 0 36px;
    margin-right: 11px;
    border-radius: 11px;
    display: grid; place-items: center;
    color: #fff;
    background: linear-gradient(135deg, #4f6ef7, #22d3ee);
    box-shadow: inset 0 -6px 12px rgba(0,0,0,.12), 0 5px 12px -6px rgba(34,211,238,.7);
  }
  .save-icon svg { width: 19px; height: 19px; }
  .save-text { min-width: 0; }
  .save-info { display: flex; align-items: center; min-width: 0; flex: 1 1 auto; }
  .save-hint {
    display: block; margin-top: 3px;
    color: var(--accent); font-size: 11.5px; font-weight: 600;
  }
  .save-path {
    display: block;
    margin-top: 3px;
    font-size: 13px; font-weight: 600;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
    max-width: 52vw;
  }
  .save-buttons { display: flex; flex-wrap: wrap; margin-left: 12px; }
  .save-buttons > * + * { margin-left: 8px; }
  .ghost-btn {
    border: 1px solid var(--line-strong);
    background: var(--card-soft);
    color: var(--muted);
    font-size: 12px;
    padding: 8px 13px;
    border-radius: 10px;
    white-space: nowrap;
  }
  .ghost-btn:hover { border-color: var(--accent); color: var(--accent); }
  .actions {
    display: flex; align-items: center;
    margin-top: 20px; flex-wrap: wrap;
  }
  button { font: inherit; cursor: pointer; }
  .primary {
    position: relative;
    display: inline-flex; align-items: center; justify-content: center;
    margin-right: 18px;
    border: 0; border-radius: 14px;
    padding: 14px 30px;
    min-height: 50px;
    color: #fff; font-size: 15px; font-weight: 650;
    letter-spacing: .02em;
    background:
      radial-gradient(120% 140% at 20% 0%, rgba(255,255,255,.28), transparent 45%),
      linear-gradient(135deg, var(--accent), var(--accent-2) 75%, #a78bfa);
    box-shadow:
      0 16px 34px -16px rgba(79, 110, 247, .75),
      inset 0 1px 0 rgba(255,255,255,.35);
    transition: transform .14s ease, box-shadow .14s ease, opacity .14s ease;
  }
  .primary::after {
    content: "→";
    margin-left: 9px;
    font-size: 16px; line-height: 1;
    opacity: .9; transform: translateY(-0.5px);
  }
  .primary:hover:not(:disabled) {
    transform: translateY(-1px);
    box-shadow:
      0 22px 40px -18px rgba(79, 110, 247, .85),
      inset 0 1px 0 rgba(255,255,255,.35);
  }
  .primary:active:not(:disabled) { transform: translateY(0) scale(0.99); }
  .primary:disabled { opacity: .38; cursor: not-allowed; box-shadow: none; }
  .primary:focus-visible { outline: 3px solid var(--accent-soft); outline-offset: 3px; }
  .status-wrap { flex: 1 1 210px; min-width: 0; }
  .status { color: var(--muted); font-size: 13px; min-height: 20px; word-break: break-word; }
  .status.ok { color: var(--ok); }
  .status.error { color: var(--danger); }
  .status.busy { color: var(--accent); }
  .progress {
    height: 8px; border-radius: 999px;
    background: linear-gradient(90deg, rgba(79,110,247,.14), rgba(139,92,246,.10));
    box-shadow: inset 0 1px 2px rgba(45,52,90,.10);
    overflow: hidden;
    margin-top: 10px;
  }
  .progress > div {
    height: 100%; width: 0;
    border-radius: inherit;
    background: linear-gradient(90deg, var(--accent), var(--accent-2), var(--accent-3));
    box-shadow: 0 0 14px rgba(124, 58, 237, .55);
    transition: width .18s ease;
  }
  .progress.indeterminate > div {
    width: 100% !important;
    background: linear-gradient(90deg, transparent, var(--accent), var(--accent-2), transparent);
    animation: shimmer 1.2s linear infinite;
  }
  .progress-text {
    display: flex; align-items: baseline; justify-content: space-between;
    margin-top: 8px;
    font-size: 11.5px; color: var(--muted);
  }
  .progress-text[hidden] { display: none; }
  .progress-text b { font-weight: 650; color: var(--accent); }
  .bg-hint {
    display: flex; align-items: center; justify-content: space-between;
    margin: 12px 0 0;
    padding: 10px 12px;
    border: 1px solid var(--line);
    border-radius: 12px;
    background: var(--card-2, rgba(128,128,128,.06));
    font-size: 11.5px; color: var(--muted);
  }
  .bg-hint[hidden] { display: none; }
  .bg-hint span { margin-right: 10px; line-height: 1.45; }
  .bg-hint button { flex: 0 0 auto; white-space: nowrap; }
  @keyframes shimmer {
    from { transform: translateX(-100%); }
    to { transform: translateX(100%); }
  }
  .card.result {
    position: relative;
    overflow: hidden;
  }
  .card.result::before {
    content: "";
    position: absolute; left: 0; right: 0; top: 0; height: 3px;
    background: linear-gradient(90deg, var(--accent), var(--accent-2), var(--accent-3));
    opacity: .85;
  }
  .result-head {
    display: flex; align-items: center; justify-content: space-between;
    margin-bottom: 4px;
  }
  .result-head > * + * { margin-left: 12px; }
  .result h2 {
    margin: 0 0 10px;
    font-size: 10.5px; font-weight: 750;
    letter-spacing: .14em; text-transform: uppercase;
    color: var(--muted);
  }
  .result-head h2 { margin-bottom: 10px; }
  .badge {
    display: inline-flex; align-items: center; gap: 6px;
    font-size: 11px; font-weight: 600;
    padding: 4px 10px; border-radius: 999px;
    background: var(--accent-soft); color: var(--accent);
    white-space: nowrap;
  }
  .badge.ok { background: var(--ok-soft); color: var(--ok); }
  .badge.warn { background: var(--warn-soft); color: var(--warn); }
  .inspect-top {
    display: flex; align-items: baseline;
    flex-wrap: wrap; margin-bottom: 14px;
  }
  .inspect-top > * + * { margin-left: 12px; }
  .version {
    font-family: "Songti SC", "Noto Serif SC", Georgia, serif;
    font-size: 30px; font-weight: 650; letter-spacing: -.01em;
    line-height: 1;
    background: linear-gradient(135deg, var(--accent), var(--accent-2));
    -webkit-background-clip: text; background-clip: text;
    color: transparent;
  }
  .version-meta { color: var(--muted); font-size: 12.5px; }
  .tag {
    display: inline-block;
    margin-left: 7px;
    font-size: 10.5px; font-weight: 650;
    padding: 2px 8px; border-radius: 999px;
    background: var(--ok-soft); color: var(--ok);
    vertical-align: 1px;
  }
  .tag.fork { background: var(--warn-soft); color: var(--warn); }
  .stats { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; }
  .stat {
    background: var(--card-soft);
    border: 1px solid var(--line);
    border-radius: 13px;
    padding: 11px 12px;
  }
  .stat .num {
    display: block;
    font-size: 19px; font-weight: 700;
    font-variant-numeric: tabular-nums;
    letter-spacing: -.01em;
  }
  .stat .cap { display: block; color: var(--muted); font-size: 11px; margin-top: 1px; }
  .integrity {
    display: flex; align-items: center;
    margin-top: 13px;
    font-size: 12px; color: var(--muted);
    word-break: break-word;
  }
  .integrity::before {
    content: ""; margin-right: 8px; width: 7px; height: 7px; border-radius: 50%;
    background: var(--ok); flex: 0 0 7px;
    box-shadow: 0 0 0 3px var(--ok-soft);
  }
  .integrity.warn::before { background: var(--warn); box-shadow: 0 0 0 3px var(--warn-soft); }
  .saved {
    display: flex; align-items: center; justify-content: space-between;
    flex-wrap: wrap;
    padding: 15px 16px;
    border-radius: 15px;
    border: 1px solid rgba(79, 110, 247, 0.30);
    background:
      radial-gradient(320px 140px at 0% 0%, rgba(79, 110, 247, .14), transparent 70%),
      var(--card-soft);
    margin-bottom: 14px;
  }
  .saved-main { display: flex; align-items: flex-start; min-width: 0; }
  .saved-icon {
    margin-right: 12px;
    width: 34px; height: 34px; flex: 0 0 34px;
    border-radius: 50%;
    display: grid; place-items: center;
    background: var(--ok-soft); color: var(--ok);
  }
  .saved-icon svg { width: 18px; height: 18px; }
  .saved-text { font-size: 13.5px; min-width: 0; word-break: break-all; }
  .saved-text b { font-weight: 650; }
  .saved-sub { display: block; color: var(--muted); font-size: 12px; margin-top: 3px; }
  .saved-target {
    margin-left: 8px;
    color: var(--accent); font-size: 12.5px; font-weight: 600;
    white-space: nowrap;
  }
  .btn-download {
    display: inline-flex; align-items: center; gap: 7px;
    background: linear-gradient(135deg, var(--accent), var(--accent-2));
    color: #fff;
    text-decoration: none; font-size: 13px; font-weight: 650;
    padding: 11px 17px; border-radius: 11px;
    white-space: nowrap;
    box-shadow: 0 10px 22px -12px rgba(79, 110, 247, .8);
  }
  .btn-download:hover { filter: brightness(1.07); }
  .copy-btn {
    border: 1px solid var(--line-strong);
    background: var(--card-solid);
    color: var(--text);
    font-size: 12px;
    padding: 8px 13px;
    border-radius: 10px;
    white-space: nowrap;
    transition: border-color .15s ease, color .15s ease;
  }
  .copy-btn:hover { border-color: var(--accent); color: var(--accent); }
  .saved-actions { display: flex; align-items: center; flex-wrap: wrap; margin-left: 14px; }
  .saved-actions > * + * { margin-left: 8px; }
  .open-btn {
    border: 0;
    background: linear-gradient(135deg, var(--accent), var(--accent-2));
    color: #fff;
    font-size: 12.5px; font-weight: 600;
    padding: 9px 14px; border-radius: 10px;
    white-space: nowrap;
    box-shadow: 0 8px 18px -12px rgba(79, 110, 247, .8);
  }
  .open-btn:hover { filter: brightness(1.07); }
  details { margin-top: 4px; }
  summary {
    cursor: pointer; color: var(--muted);
    font-size: 12.5px; padding: 7px 2px;
    user-select: none;
    display: flex; align-items: center; gap: 7px;
    list-style: none;
  }
  summary::-webkit-details-marker { display: none; }
  summary::before {
    content: ""; margin-right: 7px; width: 0; height: 0;
    border-left: 5px solid currentColor;
    border-top: 4px solid transparent;
    border-bottom: 4px solid transparent;
    transition: transform .15s ease;
  }
  details[open] summary::before { transform: rotate(90deg); }
  summary:hover { color: var(--text); }
  pre {
    margin: 9px 0 0;
    padding: 15px;
    background: var(--card-soft);
    border: 1px solid var(--line);
    border-radius: 13px;
    font-family: ui-monospace, SFMono-Regular, "Cascadia Mono", Consolas, monospace;
    font-size: 12.5px;
    line-height: 1.7;
    white-space: pre-wrap; word-break: break-word;
    max-height: 46vh; overflow: auto;
  }
  footer {
    color: var(--muted); font-size: 11px;
    text-align: center; margin-top: 26px;
    letter-spacing: .04em;
  }
  footer span { margin: 0 7px; }
  footer a.repo-link {
    display: inline-block; margin-top: 12px;
    padding: 6px 14px; border-radius: 999px;
    font-size: 12.5px; font-weight: 600; letter-spacing: .02em;
    color: var(--accent);
    background: var(--accent-soft);
    border: 1px solid rgba(79, 110, 247, .38);
    text-decoration: none;
    transition: background .15s ease, color .15s ease, border-color .15s ease;
  }
  footer a.repo-link:hover { background: var(--accent); color: #ffffff; border-color: var(--accent); }
  [hidden] { display: none !important; }
  :focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
  @media (max-width: 640px) {
    .app { padding: 22px 15px calc(215px + env(safe-area-inset-bottom)); }
    .hero { margin-bottom: 10px; }
    .hero > * + * { margin-left: 0; }
    .brand > * + * { margin-left: 13px; }
    .mark { width: 46px; height: 46px; flex-basis: 46px; border-radius: 15px; }
    .mark span { font-size: 23px; }
    h1 { font-size: 24px; }
    .kicker { font-size: 9px; letter-spacing: .18em; }
    .lede { font-size: 13px; margin: 2px 0 14px; }
    .steps { margin-bottom: 12px; }
    .step { padding-right: 16px; font-size: 11.5px; }
    .step .dot { width: 22px; height: 22px; }
    .card { padding: 16px; border-radius: 19px; margin-bottom: 14px; }
    .drop-icon svg { width: 23px; height: 23px; }
    /* 选完文件后压缩上传区，目标应用/版本尽量进入首屏，避免用户以为要滚动。 */
    /* 手机端始终紧凑：填充前后保持同一版式，不做 picked 状态重排。 */
    .chips, .lede { display: none; }
    .card { padding: 12px; margin-bottom: 10px; }
    .drop { height: 96px; min-height: 96px; padding: 12px 16px; }
    .drop.has-file { padding: 12px 16px; }
    .hint { display: none; }
    .drop-icon { width: 44px; height: 44px; flex: 0 0 44px; margin: 0 12px 0 0; border-radius: 14px; }
    .drop-sub {
      white-space: normal; overflow: visible; text-overflow: clip;
      line-height: 1.35;
      display: -webkit-box; -webkit-box-orient: vertical;
      -webkit-line-clamp: 2;
    }
    .drop-icon svg { width: 22px; height: 22px; }
    .drop-title { font-size: 15px; }
    .drop-sub { font-size: 11.5px; }
    .hint {
      font-size: 11px; margin: 8px 2px 0;
      white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
    }
    .grid2 { grid-template-columns: 1fr; gap: 14px; }
    .app-picker { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 6px; }
    .app-card { gap: 0; padding: 6px 8px; }
    .app-icon { width: 26px; height: 26px; flex-basis: 26px; margin-right: 7px; border-radius: 9px; font-size: 12px; }
    .app-name { font-size: 12px; line-height: 1.2; }
    .app-card[data-app="agent"] .app-name {
      font-size: 11.5px; line-height: 1.15;
      white-space: normal; overflow: visible; text-overflow: clip;
    }
    .app-sub { display: none; }
    /* 英文文案更长：应用名允许换行，避免手机上被截成 Dee… / Chat… */
    html[lang="en"] .app-name {
      white-space: normal; overflow: visible; text-overflow: clip;
      line-height: 1.15;
    }
    .app-check { top: 4px; right: 5px; width: 12px; height: 12px; font-size: 7px; }
    .target-hint {
      display: -webkit-box; -webkit-line-clamp: 1;
      -webkit-box-orient: vertical; overflow: hidden;
      font-size: 11px; line-height: 1.4; margin-top: 3px;
    }
    #targetField { margin-top: 0; }
    .version-trigger { padding: 7px 10px; border-radius: 14px; }
    .version-icon { width: 28px; height: 28px; flex-basis: 28px; margin-right: 8px; border-radius: 9px; font-size: 12px; }
    .status { font-size: 12px; min-height: 17px; line-height: 1.35; }
    .open-result, .bar-hint { font-size: 11px; line-height: 14px; }
    .open-result { max-width: 66%; }
    .bar-hint { margin-left: 8px; }
    .file-name { max-width: 54vw; }
    .stats { gap: 8px; }
    .stat { padding: 10px; }
    .stat .num { font-size: 17px; }
    .version { font-size: 26px; }

    /* 底部常驻操作栏：按钮、状态、进度始终可见 */
    .actions {
      position: fixed;
      left: 0; right: 0; bottom: 0;
      z-index: 30;
      margin: 0;
      padding: 6px 15px calc(6px + env(safe-area-inset-bottom));
      flex-direction: column;
      align-items: stretch;
      background: var(--card-solid);
      border-top: 1px solid var(--line);
      box-shadow: 0 -18px 40px -26px rgba(18, 30, 76, 0.55);
    }
    .actions::before {
      content: "";
      position: absolute; top: 0; left: 0; right: 0; height: 2px;
      background: linear-gradient(90deg, transparent, var(--accent), var(--accent-2), transparent);
      opacity: .55;
    }
    .actions .primary { width: 100%; margin: 0; padding: 11px 30px; }
    .status-wrap { flex: 0 0 auto; width: 100%; order: -1; margin-bottom: 4px; }
    .status:empty { display: block; visibility: hidden; }
    .saved-actions { width: 100%; margin: 10px 0 0; }
    .save-buttons { width: 100%; margin: 10px 0 0; }
    .status {
      display: -webkit-box;
      -webkit-line-clamp: 3;
      -webkit-box-orient: vertical;
      overflow: hidden;
    }
    footer { margin-top: 14px; }
  }
  @media (prefers-reduced-motion: reduce) {
    *, *::before, *::after { animation: none !important; transition: none !important; }
  }
</style>
</head>
<body>
<div class="aurora" aria-hidden="true">
  <span class="orb one"></span>
  <span class="orb two"></span>
  <span class="orb three"></span>
</div>

<div class="app">
  <header class="hero">
    <div class="brand">
      <div class="mark" aria-hidden="true"><img src="__MEMORYDEPOT_ICON__" alt=""></div>
      <div>
        <div class="kicker">MEMORYDEPOT · TRANSLATOR</div>
        <h1>枫桥</h1>
      </div>
    </div>
    <a class="lang-toggle" href="__LANG_LINK__" title="__LANG_TITLE__">__LANG_LABEL__</a>
    <div class="chips">
      <span class="chip"><i></i>RikkaHub 0.9.4–3.4.0</span>
      <span class="chip"><i></i>RikkaHub agent 2.4.5–2.5.1</span>
    </div>
  </header>

  <p class="lede">AI 聊天备份转换：在不同应用和版本之间搬运对话、记忆与附件。原备份只读，结果另存为新文件。</p>

  <ol class="steps" id="steps">
    <li class="step active" data-step="1"><span class="dot">1</span><span>选备份</span></li>
    <li class="step" data-step="2"><span class="dot">2</span><span>定版本</span></li>
    <li class="step" data-step="3"><span class="dot">3</span><span>转换保存</span></li>
  </ol>

  <main>
    <section class="card">
      <div id="drop" class="drop" role="button" tabindex="0" aria-label="选择备份文件">
        <input id="file" type="file" accept=".zip,.json,.db,.sqlite" hidden>
        <div class="drop-icon" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"
               stroke-linecap="round" stroke-linejoin="round">
            <path d="M12 16V4"></path><path d="m7 9 5-5 5 5"></path>
            <path d="M20 16v2a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2v-2"></path>
          </svg>
        </div>
        <div class="drop-text">
          <div class="drop-title">拖入备份 ZIP，或点击选择</div>
          <div class="drop-sub">支持 DeepSeek / Chatbox / Operit / RikkaHub（含 agent）/ Cherry Studio / Kelivo 备份</div>
        </div>
        <div id="fileChip" class="file-chip" hidden>
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"
               stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path>
            <path d="M14 2v6h6"></path>
          </svg>
          <span class="file-name" id="fileName"></span>
          <span class="file-size" id="fileSize"></span>
        </div>
      </div>
      <p class="hint">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"
             stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
          <rect x="4" y="10" width="16" height="10" rx="2"></rect>
          <path d="M8 10V7a4 4 0 0 1 8 0v3"></path>
        </svg>
        原备份只读，不会被修改；转换结果另存为新文件。
      </p>
    </section>

    <section class="card">
      <div class="field">
        <span class="label">目标应用</span>
        <select id="profile" class="native-select" tabindex="-1" aria-hidden="true">
          <option value="deepseek">DeepSeek</option>
          <option value="chatbox">Chatbox</option>
          <option value="operit">Operit</option>
          <option value="upstream">官方 RikkaHub</option>
          <option value="cherry">Cherry Studio</option>
          <option value="kelivo">Kelivo</option>
          <option value="agent">rik agent</option>
        </select>
        <div class="app-picker" id="appPicker" role="radiogroup" aria-label="目标应用">
          <button type="button" class="app-card" data-app="deepseek" aria-checked="false">
            <span class="app-icon deepseek"><img src="__DEEPSEEK_ICON__" alt=""></span>
            <span class="app-meta"><span class="app-name">DeepSeek</span><span class="app-sub">历史备份 ZIP</span></span>
            <span class="app-check">✓</span>
          </button>
          <button type="button" class="app-card" data-app="chatbox" aria-checked="false">
            <span class="app-icon chatbox"><img src="__CHATBOX_ICON__" alt=""></span>
            <span class="app-meta"><span class="app-name">Chatbox</span><span class="app-sub">V2 备份 ZIP</span></span>
            <span class="app-check">✓</span>
          </button>
          <button type="button" class="app-card" data-app="operit" aria-checked="false">
            <span class="app-icon operit"><img src="__OPERIT_ICON__" alt=""></span>
            <span class="app-meta"><span class="app-name">Operit</span><span class="app-sub">数据库整库恢复</span></span>
            <span class="app-check">✓</span>
          </button>
          <button type="button" class="app-card" data-app="upstream" aria-checked="false">
            <span class="app-icon rikka"><img src="__RIKKAHUB_ICON__" alt=""></span>
            <span class="app-meta"><span class="app-name">RikkaHub</span><span class="app-sub">0.9.4–3.4.0 · 含 agent</span></span>
            <span class="app-check">✓</span>
          </button>
          <button type="button" class="app-card" data-app="cherry" aria-checked="false">
            <span class="app-icon cherry"><img src="__CHERRY_ICON__" alt=""></span>
            <span class="app-meta"><span class="app-name">Cherry Studio</span><span class="app-sub">2.x 备份 ZIP</span></span>
            <span class="app-check">✓</span>
          </button>
          <button type="button" class="app-card" data-app="kelivo" aria-checked="false">
            <span class="app-icon kelivo"><img src="__KELIVO_ICON__" alt=""></span>
            <span class="app-meta"><span class="app-name">Kelivo</span><span class="app-sub">从 Chatbox 导入</span></span>
            <span class="app-check">✓</span>
          </button>
        </div>
      </div>
      <div id="targetHint" class="target-hint" hidden></div>
      <div class="field" id="targetField">
        <span class="label">目标版本</span>
        <select id="target" class="native-select" tabindex="-1" aria-hidden="true"></select>
        <div class="version-picker" id="versionPicker">
          <button type="button" class="version-trigger" id="versionTrigger"
                  aria-haspopup="listbox" aria-expanded="false">
            <span class="version-icon rikka" id="versionIcon">枫</span>
            <span class="version-body">
              <span class="version-title" id="versionTitle">请选择目标版本</span>
              <span class="version-sub" id="versionSub">选择要导入的 RikkaHub 版本</span>
            </span>
            <span class="version-chevron" aria-hidden="true">⌄</span>
          </button>
          <div class="version-menu" id="versionMenu" role="listbox" hidden></div>
        </div>
      </div>

      <label class="more-toggle" id="showAllRow">
        <input type="checkbox" id="showAllVersions">
        <span class="check" aria-hidden="true"></span>
        <span class="more-text">显示中间版本（没有正式版号的版本，普通用户不用管）</span>
      </label>

      <div class="options">
        <label class="opt" id="resetRow">
          <input type="checkbox" id="reset">
          <span class="check" aria-hidden="true"></span>
          <span class="opt-text"><b>只迁移聊天记录</b><small>重置设置，目标版本读不懂新设置时使用</small></span>
        </label>
        <label class="opt" id="forkRow">
          <input type="checkbox" id="fork">
          <span class="check" aria-hidden="true"></span>
          <span class="opt-text"><b>备份来自第三方</b><small>agent 等 fork 备份，按表结构推断等价版本</small></span>
        </label>
      </div>

      <div id="saveRow" class="save-card" hidden>
        <div class="save-info">
          <span class="save-icon" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9"
                 stroke-linecap="round" stroke-linejoin="round">
              <path d="M3 7.5A2.5 2.5 0 0 1 5.5 5h4l2 2.5h7A2.5 2.5 0 0 1 21 10v7.5a2.5 2.5 0 0 1-2.5 2.5h-13A2.5 2.5 0 0 1 3 17.5z"></path>
            </svg>
          </span>
          <div class="save-text">
            <span class="label">保存位置</span>
            <span id="saveDirPath" class="save-path">下载/MemoryDepot</span>
            <span id="saveHint" class="save-hint">转换完成后去对应软件导入</span>
          </div>
        </div>
        <div class="save-buttons">
          <button id="openDir" class="ghost-btn" type="button">打开</button>
          <button id="changeDir" class="ghost-btn" type="button">更改</button>
          <button id="resetDir" class="ghost-btn" type="button" hidden>恢复默认</button>
        </div>
      </div>

      <div id="bgHint" class="bg-hint" hidden>
        <span>转换时可以切到后台继续跑。建议先允许后台运行，避免系统中途暂停。</span>
        <button id="bgAllow" class="ghost-btn" type="button">允许后台运行</button>
      </div>

      <div class="actions">
        <div id="openRow" class="open-row" hidden>
          <button id="openResult" class="open-result" type="button">打开保存位置</button>
          <span id="importHintBar" class="bar-hint">去对应软件导入</span>
        </div>
        <button id="go" class="primary" type="button" disabled>
          <span id="goLabel">开始转换</span>
        </button>
        <div class="status-wrap">
          <div id="status" class="status" role="status" aria-live="polite"></div>
          <div id="progressText" class="progress-text" hidden>
            <span id="progressLabel"></span><b id="progressPct"></b>
          </div>
          <div id="progress" class="progress" hidden><div id="progressBar"></div></div>
        </div>
      </div>
    </section>

    <section id="inspectCard" class="card result" hidden>
      <div class="result-head">
        <h2>源备份</h2>
        <span id="sourceBadge" class="badge"></span>
      </div>
      <div id="inspect" class="inspect"></div>
    </section>

    <section id="reportCard" class="card result" hidden>
      <div class="result-head">
        <h2>转换结果</h2>
        <span class="badge ok">已完成</span>
      </div>
      <div id="savedBanner" class="saved" hidden></div>
      <details open>
        <summary>查看转换报告</summary>
        <pre id="report"></pre>
      </details>
    </section>
  </main>

  <footer>
    <div><span>文件不会上传</span>·<span>原备份只读</span>·<span>结果另存新文件</span></div>
    <a class="repo-link" href="https://github.com/qshz10586-glitch/memorydepot" target="_blank" rel="noopener">★ GitHub 仓库 · 点个 Star</a>
  </footer>
</div>

<script>
const $ = function (id) { return document.getElementById(id); };
const drop = $('drop');
const fileInput = $('file');
const target = $('target');
const profile = $('profile');
const versionTrigger = $('versionTrigger');
const versionMenu = $('versionMenu');

const go = $('go');
const goLabel = $('goLabel');
const statusEl = $('status');
const report = $('report');
const inspectBox = $('inspect');
const inspectCard = $('inspectCard');
const reportCard = $('reportCard');
const savedBanner = $('savedBanner');
const progress = $('progress');
const progressBar = $('progressBar');
const progressText = $('progressText');
const progressLabel = $('progressLabel');
const progressPct = $('progressPct');
const bgHint = $('bgHint');
const fileChip = $('fileChip');
const fileName = $('fileName');
const fileSize = $('fileSize');
const sourceBadge = $('sourceBadge');
const androidBridge = window.AndroidBridge || null;
const openResult = $('openResult');
const openRow = $('openRow');
const importHintBar = $('importHintBar');
const saveRow = $('saveRow');
const saveDirPath = $('saveDirPath');
const resetDir = $('resetDir');
if (androidBridge) {
  saveRow.hidden = false;
  openRow.hidden = false;
  openResult.addEventListener('click', function () {
    try { androidBridge.openSaved(); } catch (e) { /* 忽略 */ }
  });
  if (androidBridge.backgroundStatus) {
    try { androidBridge.backgroundStatus(); } catch (e) { /* 忽略 */ }
  }
  $('bgAllow').addEventListener('click', function () {
    try { androidBridge.requestBackgroundPermission(); } catch (e) { /* 忽略 */ }
  });
}

if (!androidBridge) {
  // 桌面版：不经过浏览器下载，结果直接写到 下载/MemoryDepot。
  // 延后到脚本其余常量初始化完成后再显示，避免 IMPORT_SHORT 的 TDZ。
  setTimeout(function () {
    openRow.hidden = false;
    openResult.textContent = '打开保存位置 · 下载/MemoryDepot';
    openResult.title = openResult.textContent;
    importHintBar.textContent = importShortHint();
    openResult.addEventListener('click', function () { revealLocation(''); });
  }, 0);
}

function revealLocation(token) {
  fetch('/reveal' + (token ? '/' + token : '')).then(function (res) {
    if (!res.ok) throw new Error('not found');
  }).catch(function () {
    setStatus('打开失败，请到“下载/MemoryDepot”查看', 'error');
  });
}

function renderSaveDir(text) {
  let info;
  try { info = JSON.parse(text); } catch (e) { return; }
  const path = info.path || '下载/MemoryDepot';
  saveDirPath.textContent = path;
  if (openResult) {
    openResult.textContent = '打开保存位置 · ' + path;
    openResult.title = path;
  }
  resetDir.hidden = !info.custom;
}

window.androidOnSaveDir = renderSaveDir;
if (androidBridge) {
  try {
    if (androidBridge.saveDirInfo) renderSaveDir(androidBridge.saveDirInfo());
  } catch (e) { /* 忽略 */ }
  try {
    $('openDir').addEventListener('click', function () {
      try { androidBridge.openSaved(); } catch (e) { /* 忽略 */ }
    });
    $('changeDir').addEventListener('click', function () { androidBridge.pickSaveDir(); });
    resetDir.addEventListener('click', function () { androidBridge.resetSaveDir(); });
  } catch (e) { /* 忽略 */ }
}

let file = null;
let androidFile = null;
let versionData = null;
let busy = false;
let versionAttentionDismissed = false;

updateGo();

function appLabel(known) {
  if (!known || !known.length) return '';
  if (known.length <= 2) return known.join(' / ');
  return known[0] + '–' + known[known.length - 1] + '（' + known.length + ' 个版本）';
}

function isRikkaTarget() {
  return profile.value === 'upstream' || profile.value === 'agent';
}

function syncAppCards() {
  document.querySelectorAll('.app-card').forEach(function (card) {
    card.setAttribute('aria-checked', card.dataset.app === profile.value ? 'true' : 'false');
  });
}

function updateTargetVisibility() {
  syncAppCards();
  if (!isRikkaTarget()) closeVersionMenu();
  updateVersionTrigger();
  const field = $('targetField');
  if (field) field.hidden = false;
  const advanced = !isRikkaTarget();
  ['showAllRow', 'resetRow', 'forkRow'].forEach(function (id) {
    const row = $(id);
    if (row) row.hidden = advanced;
  });
  const hint = $('targetHint');
  if (!hint) return;
  if (isRikkaTarget()) {
    hint.hidden = true;
    hint.textContent = '';
    return;
  }
  hint.hidden = false;
  const metas = (versionData && versionData.xapp_versions) || {};
  const meta = metas[profile.value];
  if (meta) {
    // 手机上一行放不下完整说明，只保留版本列表和格式；完整说明在桌面显示。
    hint.textContent = window.innerWidth <= 640
      ? meta.versions.join(' / ') + ' · ' + meta.format
      : '支持 ' + meta.versions.join(' / ') + '：' + meta.format + '；' + meta.note + '。';
  } else if (profile.value === 'deepseek') {
    hint.textContent = '会导出 Markdown 对话记录（.md）；DeepSeek 没有历史导入入口，直接把文件发给对话。';
  } else if (profile.value === 'chatbox') {
    hint.textContent = '会导出 Chatbox V2 备份 ZIP，可直接在 Chatbox 的「数据与备份」里导入。';
  } else if (profile.value === 'kelivo') {
    hint.textContent = '会导出 Chatbox V2 备份 ZIP；在 Kelivo 的「从 Chatbox 导入」里选择它。';
  } else if (profile.value === 'cherry') {
    hint.textContent = '会导出 Cherry Studio 2.x 备份 ZIP，在「设置 → 数据 → 恢复」里导入。';
  } else {
    hint.textContent = '会导出 Operit 数据库备份 ZIP，在 Operit 的聊天备份里整库恢复。';
  }
}

function selectedVersionText() {
  const option = target.options[target.selectedIndex];
  if (!option) return '';
  const text = option.textContent || '';
  const cut = text.indexOf(' · ');
  return cut >= 0 ? text.slice(0, cut) : text;
}

function targetLabel() {
  if (!isRikkaTarget()) {
    return currentAppMeta().name + (target.value ? ' ' + target.value : '');
  }
  return selectedVersionText() || target.value;
}

function selectedAppVersion() {
  return isRikkaTarget() ? '' : (target.value || '');
}

function dbVersionFor(value) {
  const text = String(value || '');
  if (/^\d+$/.test(text)) return text;   // 未发布正式版的选项直接用 DB 号
  const maps = [
    versionData && versionData.app_versions,
    versionData && versionData.agent_app_versions
  ];
  for (let i = 0; i < maps.length; i++) {
    const map = maps[i];
    if (!map) continue;
    for (const db in map) {
      if ((map[db] || []).indexOf(text) >= 0) return db;
    }
  }
  return text;
}

function targetDbValue() {
  return isRikkaTarget() ? dbVersionFor(target.value) : target.value;
}

function effectiveProfile() {
  // agent 版本合并进了 RikkaHub 列表：选中 *-agent.* 时自动走 agent 转换。
  if (profile.value === 'upstream' && /-agent\./.test(target.value || '')) return 'agent';
  return profile.value;
}

const IMPORT_HINTS = {
  deepseek: '打开 DeepSeek 对话，上传或粘贴这个 .md 文件（DeepSeek 没有历史导入入口）',
  chatbox: '打开 Chatbox →「设置 → 数据与备份 → 导入备份」，选择这个文件',
  operit: '打开 Operit → 聊天备份 → 导入/整库恢复，选择这个文件',
  upstream: '打开 RikkaHub →「设置 → 数据备份 → 从文件导入」，选择这个文件',
  cherry: '打开 Cherry Studio →「设置 → 数据 → 恢复」，选择这个文件',
  kelivo: '打开 Kelivo →「备份与恢复 → 从 Chatbox 导入」，选择这个文件',
  agent: '打开 RikkaHub agent →「设置 → 数据备份 → 从文件导入」，选择这个文件'
};

function importHint() {
  return IMPORT_HINTS[effectiveProfile()]
    || '打开对应应用，用它的备份导入功能选择这个文件';
}

const IMPORT_SHORT = {
  deepseek: '去 DeepSeek 发送',
  chatbox: '去 Chatbox 导入',
  operit: '去 Operit 导入',
  upstream: '去 RikkaHub 导入',
  cherry: '去 Cherry Studio 导入',
  kelivo: '去 Kelivo 导入',
  agent: '去 RikkaHub agent 导入'
};

function importShortHint() {
  return IMPORT_SHORT[effectiveProfile()] || '去对应应用导入';
}

function needsTargetVersion() {
  return isRikkaTarget() && !target.value;
}

function versionAttentionNeeded() {
  const hasFile = Boolean(file || androidFile);
  if (!hasFile) return false;
  // RikkaHub 未选版本时必须提示；其他应用自动选了最新版，也在用户
  // 打开/选过版本之前保持高亮，避免用户不知道还要确认这一步。
  if (needsTargetVersion()) return true;
  return !versionAttentionDismissed && Boolean(target.value);
}

function updateTargetAttention() {
  const field = $('targetField');
  if (!field) return;
  field.classList.toggle('attention', versionAttentionNeeded());
}

function highlightTargetPicker() {
  // 不滚动页面：只做一次高亮脉冲，并在未确认版本前保持描边。
  updateTargetAttention();
  if (!versionAttentionNeeded()) return;
  const field = $('targetField');
  if (!field) return;
  field.classList.remove('flash');
  void field.offsetWidth;
  field.classList.add('flash');
  setTimeout(function () { field.classList.remove('flash'); }, 1300);
}

function fmtSize(bytes) {
  if (!bytes || bytes < 0 || !isFinite(bytes)) return '';
  if (bytes < 1048576) return Math.max(1, Math.round(bytes / 1024)) + ' KB';
  const mb = bytes / 1048576;
  return mb >= 1024 ? (mb / 1024).toFixed(2) + ' GB' : mb.toFixed(1) + ' MB';
}

function setStatus(text, kind) {
  statusEl.textContent = text || '';
  statusEl.className = 'status' + (kind ? ' ' + kind : '');
}

function inspectStatus() {
  const tail = needsTargetVersion()
    ? '请选择目标版本'
    : '目标 ' + targetLabel();
  return '已识别；原文件只读不改；' + tail;
}

function updateGo() {
  const hasFile = Boolean(file || androidFile);
  go.disabled = busy || !hasFile;
  goLabel.textContent = busy ? '转换中…'
    : !hasFile ? '请先选择备份'
    : needsTargetVersion() ? '请先选择目标版本'
    : '开始转换';
}

function dismissHints() {
  // 「完成」收起转换按钮上方整行提示（保存位置 + 导入提示），不关闭软件。
  if (openRow) openRow.hidden = true;
  const hints = document.querySelectorAll('.bar-hint, .save-hint, .saved-target');
  for (let i = 0; i < hints.length; i++) hints[i].hidden = true;
  setStatus('', '');
}

function showDoneButton() {
  statusEl.className = 'status ok';
  statusEl.innerHTML = '';
  const done = document.createElement('button');
  done.type = 'button';
  done.className = 'status-done';
  done.textContent = '完成';
  done.addEventListener('click', dismissHints);
  statusEl.appendChild(done);
}

function requireTarget() {
  if (!isRikkaTarget()) return true;
  if (target.value) return true;
  setStatus('请先选择目标版本', 'error');
  // 延后一拍再打开：否则这次点击继续冒泡到 document，会被“点外面关闭”立即收起。
  setTimeout(function () {
    openVersionMenu();
    if (versionTrigger) versionTrigger.focus();
  }, 0);
  return false;
}

function setBusy(value) {
  busy = value;
  updateGo();
}

function setStep(current) {
  const steps = document.querySelectorAll('.step');
  for (let i = 0; i < steps.length; i++) {
    const n = Number(steps[i].getAttribute('data-step'));
    steps[i].classList.toggle('done', n < current);
    steps[i].classList.toggle('active', n === current);
  }
}

function setProgressText(label, pct) {
  progressText.hidden = false;
  if (label != null) progressLabel.textContent = label;
  progressPct.textContent = (pct == null) ? '' : pct + '%';
}

function showProgress(done, total, label) {
  progress.hidden = false;
  if (total > 0) {
    const pct = Math.min(100, Math.round(done * 100 / total));
    progress.classList.remove('indeterminate');
    progressBar.style.width = pct + '%';
    setProgressText(label, pct);
  } else {
    progress.classList.add('indeterminate');
    progressBar.style.width = '100%';
    setProgressText(label || '正在准备…', null);
  }
}

function setProgress(pct, label) {
  progress.hidden = false;
  progress.classList.remove('indeterminate');
  const value = Math.max(0, Math.min(100, pct));
  progressBar.style.width = value + '%';
  setProgressText(label || '', Math.round(value));
}

function hideProgress() {
  progress.hidden = true;
  progressText.hidden = true;
  progress.classList.remove('indeterminate');
  progressBar.style.width = '0';
}

function resetResult() {
  const hints = document.querySelectorAll('.bar-hint, .save-hint, .saved-target');
  for (let i = 0; i < hints.length; i++) hints[i].hidden = false;
  reportCard.hidden = true;
  savedBanner.hidden = true;
  savedBanner.innerHTML = '';
  inspectCard.hidden = true;
  inspectBox.innerHTML = '';
  openRow.hidden = false;
  setStatus('');
  updateGo();
}

function showFile(name, size, note) {
  fileChip.hidden = false;
  drop.classList.add('has-file');
  fileName.textContent = name;
  fileName.title = name;
  fileSize.textContent = fmtSize(size) + (note ? ' · ' + note : '');
  updateGo();
  setStep(2);
}

const APP_META = {
  deepseek: { name: 'DeepSeek', icon: 'D', cls: 'deepseek', img: '__DEEPSEEK_ICON__' },
  chatbox: { name: 'Chatbox', icon: 'C', cls: 'chatbox', img: '__CHATBOX_ICON__' },
  operit: { name: 'Operit', icon: 'O', cls: 'operit', img: '__OPERIT_ICON__' },
  upstream: { name: 'RikkaHub', icon: 'R', cls: 'rikka', img: '__RIKKAHUB_ICON__' },
  cherry: { name: 'Cherry Studio', icon: '🍒', cls: 'cherry', img: '__CHERRY_ICON__' },
  kelivo: { name: 'Kelivo', icon: 'K', cls: 'kelivo', img: '__KELIVO_ICON__' },
  agent: { name: 'RikkaHub agent', icon: 'A', cls: 'agent', img: '__AGENT_ICON__' }
};

function currentAppMeta() {
  return APP_META[profile.value] || APP_META.upstream;
}

function updateVersionTrigger() {
  const meta = /-agent\./.test(target.value || '') ? APP_META.agent : currentAppMeta();
  const icon = $('versionIcon');
  if (icon) {
    if (meta.img) {
      icon.innerHTML = '<img src="' + meta.img + '" alt="">';
    } else {
      icon.textContent = meta.icon;
    }
    icon.className = 'version-icon ' + meta.cls;
  }
  const title = $('versionTitle');
  const sub = $('versionSub');
  if (!title || !sub) return;
  const selected = target.options[target.selectedIndex];
  if (!target.value || !selected) {
    title.textContent = '请选择目标版本';
    sub.textContent = '选择要导入的 ' + meta.name + ' 版本';
  } else {
    const text = selected.textContent || '';
    const cut = text.indexOf(' · ');
    title.textContent = cut >= 0 ? text.slice(0, cut) : text;
    const detail = cut >= 0 ? text.slice(cut + 3) : '';
    sub.textContent = meta.name + (detail ? ' · ' + detail : '');
  }
  document.querySelectorAll('.version-item').forEach(function (item) {
    item.setAttribute('aria-selected',
      item.dataset.value === target.value ? 'true' : 'false');
  });
  updateTargetAttention();
  const saveHint = $('saveHint');
  if (saveHint) saveHint.textContent = '转换完成后' + importShortHint();
  if (importHintBar) importHintBar.textContent = importShortHint();
  updateGo();
}

function renderVersionMenu() {
  if (!versionMenu) return;
  versionMenu.innerHTML = '';
  let count = 0;
  Array.prototype.forEach.call(target.options, function (option) {
    if (!option.value) return;
    const text = option.textContent || '';
    const cut = text.indexOf(' · ');
    const main = cut >= 0 ? text.slice(0, cut) : text;
    const sub = cut >= 0 ? text.slice(cut + 3) : '';
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'version-item';
    button.dataset.value = option.value;
    button.setAttribute('role', 'option');
    const mainEl = document.createElement('span');
    mainEl.className = 'v-main';
    mainEl.textContent = main;
    const subEl = document.createElement('span');
    subEl.className = 'v-sub';
    subEl.textContent = sub;
    const tick = document.createElement('span');
    tick.className = 'v-tick';
    tick.textContent = '✓';
    button.appendChild(mainEl);
    button.appendChild(subEl);
    button.appendChild(tick);
    button.addEventListener('click', function () {
      versionAttentionDismissed = true;
      target.value = option.value;
      target.dispatchEvent(new Event('change', { bubbles: true }));
      closeVersionMenu();
    });
    versionMenu.appendChild(button);
    count += 1;
  });
  if (!count) {
    const empty = document.createElement('div');
    empty.className = 'version-empty';
    empty.textContent = '没有可选的版本';
    versionMenu.appendChild(empty);
  }
  updateVersionTrigger();
}

function openVersionMenu() {
  if (!versionMenu || !versionTrigger) return;
  versionAttentionDismissed = true;
  updateTargetAttention();
  versionMenu.hidden = false;
  versionTrigger.classList.add('open');
  versionTrigger.setAttribute('aria-expanded', 'true');
}

function closeVersionMenu() {
  if (versionMenu) versionMenu.hidden = true;
  if (versionTrigger) {
    versionTrigger.classList.remove('open');
    versionTrigger.setAttribute('aria-expanded', 'false');
  }
}

function toggleVersionMenu() {
  if (!versionMenu) return;
  if (versionMenu.hidden) openVersionMenu(); else closeVersionMenu();
}

function fillTargets(keep) {
  const previous = target.value;
  target.innerHTML = '';
  if (!versionData) {
    renderVersionMenu();
    return;
  }
  function restorePrevious() {
    if (keep && previous && Array.from(target.options).some(function (o) {
      return o.value === previous;
    })) {
      target.value = previous;
    }
  }
  const placeholder = document.createElement('option');
  placeholder.value = '';
  placeholder.disabled = true;
  placeholder.selected = true;
  placeholder.textContent = '请选择目标版本';
  target.appendChild(placeholder);
  const showAll = document.getElementById('showAllVersions').checked;
  const xapp = versionData.xapp_versions && versionData.xapp_versions[profile.value];
  if (xapp && Array.isArray(xapp.versions) && xapp.versions.length) {
    xapp.versions.forEach(function (version, index) {
      const opt = document.createElement('option');
      opt.value = version;
      opt.textContent = version + (profile.value === 'deepseek'
        ? '' : ' · ' + (index === 0 ? '最新版' : '兼容同格式'));
      target.appendChild(opt);
    });
    target.value = (keep && previous && xapp.versions.indexOf(previous) >= 0)
      ? previous : xapp.versions[0];
    renderVersionMenu();
    return;
  }
  if (profile.value === 'agent') {
    const apps = versionData.agent_app_versions || {};
    const targets = versionData.agent_targets || [];
    const newestDb = targets.length ? targets[0] : null;
    targets.forEach(function (v) {
      const known = (apps[String(v)] || []).slice().reverse();
      if (!known.length) {
        if (!showAll) return;
        const empty = document.createElement('option');
        empty.value = String(v);
        empty.textContent = '未发布正式版 · DB' + v;
        target.appendChild(empty);
        return;
      }
      const take = v === newestDb ? known : [known[0]];
      take.forEach(function (app, i) {
        const opt = document.createElement('option');
        opt.value = app;
        opt.textContent = app + (v === newestDb && i === 0 ? ' · 最新版' : '');
        target.appendChild(opt);
      });
    });
    restorePrevious();
    renderVersionMenu();
    return;
  }
  const apps = versionData.app_versions || {};
  const targets = versionData.targets || [];
  const newestDb = targets.length ? targets[0] : null;
  function addOfficial(v, all) {
    const known = (apps[String(v)] || []).slice().reverse(); // 最新在前
    if (!known.length) {
      if (!showAll) return;
      const empty = document.createElement('option');
      empty.value = String(v);
      empty.textContent = '未发布正式版 · DB' + v;
      target.appendChild(empty);
      return;
    }
    const take = all ? known : [known[0]];
    take.forEach(function (app, i) {
      const opt = document.createElement('option');
      opt.value = app;
      opt.textContent = app + (v === newestDb && i === 0 ? ' · 最新版' : '');
      target.appendChild(opt);
    });
  }
  // 先放最新官方版本（3.2.0 / 3.1.2 / 3.1.1），紧跟 agent 的版本，
  // 再列更早的官方数据库版本，避免 agent 被埋到列表最底部。
  if (newestDb !== null) addOfficial(newestDb, true);
  const agentApps = versionData.agent_app_versions || {};
  const agentTargets = versionData.agent_targets || [];
  const newestAgentDb = agentTargets.length ? agentTargets[0] : null;
  agentTargets.forEach(function (v) {
    const known = (agentApps[String(v)] || []).slice().reverse();
    if (!known.length) return;
    const take = v === newestAgentDb ? known : [known[0]];
    take.forEach(function (app) {
      const opt = document.createElement('option');
      opt.value = app;
      opt.textContent = app;
      target.appendChild(opt);
    });
  });
  targets.forEach(function (v) {
    if (v !== newestDb) addOfficial(v, false);
  });
  restorePrevious();
  renderVersionMenu();
}

fetch('/versions').then(function (r) { return r.json(); }).then(function (data) {
  versionData = data;
  fillTargets();
  updateTargetVisibility();
});
profile.addEventListener('change', function () {
  versionAttentionDismissed = false;
  fillTargets();
  updateTargetVisibility();
  highlightTargetPicker();
});
document.querySelectorAll('.app-card').forEach(function (card) {
  card.addEventListener('click', function () {
    if (!card.dataset.app || profile.value === card.dataset.app) return;
    profile.value = card.dataset.app;
    profile.dispatchEvent(new Event('change', { bubbles: true }));
  });
});
document.getElementById('showAllVersions').addEventListener('change', function () {
  fillTargets(true);
});
target.addEventListener('change', updateVersionTrigger);
if (versionTrigger) versionTrigger.addEventListener('click', toggleVersionMenu);
document.addEventListener('click', function (event) {
  if (!versionMenu || versionMenu.hidden) return;
  const picker = $('versionPicker');
  if (picker && picker.contains(event.target)) return;
  closeVersionMenu();
});
document.addEventListener('keydown', function (event) {
  if (event.key === 'Escape') closeVersionMenu();
});

document.querySelectorAll('.opt input').forEach(function (box) {
  const row = box.closest('.opt');
  function sync() { row.classList.toggle('checked', box.checked); }
  box.addEventListener('change', sync);
  sync();
});

function showInspect(data) {
  if (data.source_kind && data.source_kind !== 'rikkahub') {
    showImportedInspect(data);
    return;
  }
  const counts = data.counts || {};
  const known = (versionData && versionData.app_versions) || {};
  const knownList = known[String(data.db_version)] || [];
  const apps = appLabel(knownList);
  const latestApp = knownList.length ? knownList[knownList.length - 1] : '';
  const official = data.branch === 'upstream';

  inspectBox.innerHTML = '';
  const top = document.createElement('div');
  top.className = 'inspect-top';
  const version = document.createElement('span');
  version.className = 'version';
  version.textContent = latestApp || ('DB' + data.db_version);
  const meta = document.createElement('span');
  meta.className = 'version-meta';
  meta.textContent = '数据库 ' + data.db_version
    + (apps ? ' · App ' + apps
      : (data.db_version >= 8 ? ' · 未发布正式版' : ' · App 版本未知'));
  const tag = document.createElement('span');
  tag.className = 'tag' + (official ? '' : ' fork');
  tag.textContent = official ? '官方' : 'fork';
  meta.appendChild(tag);
  top.appendChild(version);
  top.appendChild(meta);
  inspectBox.appendChild(top);

  const stats = document.createElement('div');
  stats.className = 'stats';
  const items = [
    [counts.ConversationEntity != null ? counts.ConversationEntity : '-', '会话'],
    [counts.message_node != null ? counts.message_node : '-', '消息节点'],
    [data.attachments, '附件']
  ];
  items.forEach(function (item) {
    const box = document.createElement('div');
    box.className = 'stat';
    const num = document.createElement('span');
    num.className = 'num';
    num.textContent = String(item[0]);
    const cap = document.createElement('span');
    cap.className = 'cap';
    cap.textContent = item[1];
    box.appendChild(num);
    box.appendChild(cap);
    stats.appendChild(box);
  });
  inspectBox.appendChild(stats);

  const integrity = document.createElement('div');
  integrity.className = 'integrity';
  const text = String(data.integrity || '');
  if (text.indexOf('ok') !== 0) integrity.classList.add('warn');
  integrity.textContent = text || '完整性未检查';
  inspectBox.appendChild(integrity);

  if (data.non_uuid_ids) {
    const uuidWarn = document.createElement('div');
    uuidWarn.className = 'integrity warn';
    uuidWarn.textContent = '有 ' + data.non_uuid_ids + ' 个记录 id 不是 UUID'
      + (data.non_uuid_sample ? '（如 ' + data.non_uuid_sample + '）' : '')
      + '，RikkaHub 3.2.0 起会忽略这些记录';
    inspectBox.appendChild(uuidWarn);
  }

  sourceBadge.textContent = official ? '官方备份' : '第三方备份';
  sourceBadge.className = 'badge' + (official ? ' ok' : ' warn');
  inspectCard.hidden = false;
}

function showImportedInspect(data) {
  const counts = data.counts || {};
  inspectBox.innerHTML = '';
  const top = document.createElement('div');
  top.className = 'inspect-top';
  const version = document.createElement('span');
  version.className = 'version';
  version.textContent = data.source_app || '其他应用';
  const meta = document.createElement('span');
  meta.className = 'version-meta';
  meta.textContent = '聊天记录导入';
  const tag = document.createElement('span');
  tag.className = 'tag fork';
  tag.textContent = '跨应用';
  meta.appendChild(tag);
  top.appendChild(version);
  top.appendChild(meta);
  inspectBox.appendChild(top);

  const stats = document.createElement('div');
  stats.className = 'stats';
  [
    [counts.conversations != null ? counts.conversations : '-', '会话'],
    [counts.messages != null ? counts.messages : '-', '消息'],
    [counts.providers != null ? counts.providers : '-', '供应商']
  ].forEach(function (item) {
    const box = document.createElement('div');
    box.className = 'stat';
    const num = document.createElement('span');
    num.className = 'num';
    num.textContent = String(item[0]);
    const cap = document.createElement('span');
    cap.className = 'cap';
    cap.textContent = item[1];
    box.appendChild(num);
    box.appendChild(cap);
    stats.appendChild(box);
  });
  inspectBox.appendChild(stats);

  const integrity = document.createElement('div');
  integrity.className = 'integrity';
  const warnings = data.warnings || [];
  integrity.textContent = warnings.length
    ? warnings.join('；')
    : (data.integrity || '转换时生成 RikkaHub 数据库并校验');
  if (warnings.length) integrity.classList.add('warn');
  inspectBox.appendChild(integrity);

  sourceBadge.textContent = (data.source_app || '其他应用') + '备份';
  sourceBadge.className = 'badge warn';
  inspectCard.hidden = false;
}

async function inspectFile() {
  if (!file) return;
  setStatus('正在识别备份…', 'busy');
  try {
    const res = await fetch('/inspect', { method: 'POST', body: file });
    const data = await res.json();
    if (!res.ok) {
      const message = data.error || String(res.status);
      setStatus(message.indexOf('识别失败') === 0 ? message : '识别失败：' + message, 'error');
      return;
    }
    showInspect(data);
    setStatus(inspectStatus(), 'ok');
  } catch (e) {
    setStatus('识别失败，但可以直接尝试转换', 'error');
  }
}

function openPicker() {
  if (androidBridge) androidBridge.pickFile();
  else fileInput.click();
}

drop.addEventListener('click', openPicker);
drop.addEventListener('keydown', function (e) {
  if (e.key === 'Enter' || e.key === ' ') {
    e.preventDefault();
    openPicker();
  }
});
drop.addEventListener('dragover', function (e) {
  e.preventDefault();
  drop.classList.add('hover');
});
drop.addEventListener('dragleave', function () { drop.classList.remove('hover'); });
drop.addEventListener('drop', function (e) {
  e.preventDefault();
  drop.classList.remove('hover');
  if (e.dataTransfer && e.dataTransfer.files.length) setFile(e.dataTransfer.files[0]);
});
fileInput.addEventListener('change', function () {
  if (fileInput.files.length) setFile(fileInput.files[0]);
});

function setFile(f) {
  if (!/\.(zip|json|db|sqlite)$/i.test(f.name)) {
    setStatus('请选择备份文件（.zip / .json / .db）', 'error');
    return;
  }
  file = f;
  androidFile = null;
  resetResult();
  versionAttentionDismissed = false;
  showFile(f.name, f.size, '');
  highlightTargetPicker();
  inspectFile();
}

// 安卓原生桥：文件由原生层直接读 content:// 并流式上传，避免 WebView 读成 0 字节。
window.androidOnFile = function (name, size) {
  if (!name || !/\.(zip|json|db|sqlite)$/i.test(name)) {
    setStatus('请选择备份文件（.zip / .json / .db）', 'error');
    return;
  }
  androidFile = { name: name, size: size };
  file = null;
  resetResult();
  const big = size > 300 * 1024 * 1024;
  versionAttentionDismissed = false;
  showFile(name, size, big ? '较大文件，已跳过预检' : '');
  highlightTargetPicker();
  if (big) {
    setStatus('可以直接转换；超过 300MB 默认跳过预检', '');
    return;
  }
  setStatus('正在识别备份…', 'busy');
  try { androidBridge.inspect(); } catch (e) { /* 忽略 */ }
};

window.androidOnInspect = function (text) {
  let data;
  try { data = JSON.parse(text); } catch (e) {
    setStatus('识别失败：返回格式错误', 'error');
    return;
  }
  if (data && data.error) {
    setStatus('识别失败：' + data.error, 'error');
    return;
  }
  showInspect(data);
  setStatus(inspectStatus(), 'ok');
  if (androidFile) {
    fileSize.textContent = fmtSize(androidFile.size);
  }
};

window.androidOnStatus = function (text) {
  setStatus(text || '正在准备…', 'busy');
};

window.androidOnError = function (message) {
  hideProgress();
  setBusy(false);
  setStatus(message || '操作失败', 'error');
};

window.androidOnProgress = function (done, total) {
  setStep(3);
  const label = targetLabel();
  if (total > 0) {
    const uploadPct = Math.floor(done * 100 / total);
    // 上传占整体进度的前 25%，转换从 25% 开始。
    setProgress(Math.min(25, Math.round(uploadPct / 4)),
      '正在上传备份… ' + uploadPct + '%');
    setStatus('正在上传 ' + label + '… ' + uploadPct + '%', 'busy');
  } else {
    showProgress(0, 0, '正在准备上传…');
    setStatus('正在转换到 ' + label + '…', 'busy');
  }
};

window.androidOnConvertProgress = function (pct, label) {
  const value = 25 + Math.max(0, Math.min(100, Number(pct) || 0)) * 0.75;
  setProgress(value, label || '正在转换…');
  setStatus('正在转换到 ' + targetLabel() + '… ' + Math.round(value) + '%', 'busy');
};

window.androidOnBackground = function (allowed) {
  if (bgHint) bgHint.hidden = !!allowed;
};

window.androidOnConvertResult = function (text) {
  hideProgress();
  setBusy(false);
  let data;
  try { data = JSON.parse(text); } catch (e) {
    setStatus('转换失败：返回格式错误', 'error');
    return;
  }
  if (data.error) {
    setStatus(data.error, 'error');
    return;
  }
  const lines = (data.report || []).slice();
  const originalName = androidFile ? androidFile.name : '';
  lines.push('');
  lines.push('原备份未改动：' + (originalName || '（所选文件）'));
  lines.push('软件不会修改原文件：' + (originalName || '所选文件')
    + '；只生成 1 个转换结果（加上原文件一共两个文件）。');
  lines.push('下一步：' + importHint());
  lines.push('如果转换结果有问题，用原备份重新恢复即可。');
  report.textContent = lines.join('\n');
  reportCard.hidden = false;

  savedBanner.hidden = false;
  savedBanner.innerHTML = '';
  const main = document.createElement('div');
  main.className = 'saved-main';
  const icon = document.createElement('span');
  icon.className = 'saved-icon';
  icon.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" ' +
    'stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">' +
    '<path d="m5 12 4 4L19 6"></path></svg>';
  const info = document.createElement('div');
  info.className = 'saved-text';
  const strong = document.createElement('b');
  strong.textContent = '转换完成';
  info.appendChild(strong);
  if (data.saved) {
    const sub = document.createElement('span');
    sub.className = 'saved-sub';
    sub.textContent = '已保存到 ' + data.saved;
    info.appendChild(sub);
  }
  main.appendChild(icon);
  main.appendChild(info);
  savedBanner.appendChild(main);
  openRow.hidden = false;
  if (data.saved) {
    const actions = document.createElement('div');
    actions.className = 'saved-actions';
    const openBtn = document.createElement('button');
    openBtn.type = 'button';
    openBtn.className = 'open-btn';
    openBtn.textContent = '打开所在位置';
    openBtn.addEventListener('click', function () {
      try {
        if (androidBridge && androidBridge.openSaved) androidBridge.openSaved();
        else setStatus('当前版本不支持打开文件管理器', 'error');
      } catch (e) {
        setStatus('打开失败，请到 下载/MemoryDepot 查看', 'error');
      }
    });
    const copyBtn = document.createElement('button');
    copyBtn.type = 'button';
    copyBtn.className = 'copy-btn';
    copyBtn.textContent = '复制路径';
    copyBtn.addEventListener('click', function () { copyText(data.saved); });
    actions.appendChild(openBtn);
    actions.appendChild(copyBtn);
    const targetHint = document.createElement('span');
    targetHint.className = 'saved-target';
    targetHint.textContent = importShortHint();
    actions.appendChild(targetHint);
    savedBanner.appendChild(actions);
  }
  showDoneButton();
  setStep(3);
  document.querySelectorAll('.step').forEach(function (el) { el.classList.add('done'); el.classList.remove('active'); });
  // 转换完成后直接滚到页面最底部，结果和保存入口马上可见。
  setTimeout(function () {
    window.scrollTo({ top: document.body.scrollHeight, behavior: 'smooth' });
  }, 120);
};

function copyText(text) {
  function fallback() {
    const area = document.createElement('textarea');
    area.value = text;
    area.style.position = 'fixed';
    area.style.opacity = '0';
    document.body.appendChild(area);
    area.select();
    try {
      document.execCommand('copy');
      setStatus('路径已复制', 'ok');
    } catch (e) {
      setStatus('复制失败，请手动选择', 'error');
    }
    area.remove();
  }
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(text).then(function () {
      setStatus('路径已复制', 'ok');
    }).catch(fallback);
  } else {
    fallback();
  }
}

go.addEventListener('click', async function () {
  if (busy) return;
  if (androidBridge) {
    if (!androidFile) return;
    if (!requireTarget()) return;
    resetResult();
    setBusy(true);
    setStep(3);
    showProgress(0, 0, '正在上传备份…');
    setStatus('正在转换到 ' + targetLabel() + '…', 'busy');
    try {
      androidBridge.convert(String(targetDbValue()), effectiveProfile(),
        $('reset').checked, $('fork').checked, false,
        selectedAppVersion());
    } catch (e) {
      hideProgress();
      setBusy(false);
      setStatus('启动转换失败', 'error');
    }
    return;
  }
  if (!file) return;
  if (!requireTarget()) return;
  resetResult();
  setBusy(true);
  setStep(3);
  showProgress(0, 0, '正在上传备份…');
  setStatus('正在转换到 ' + targetLabel() + '…', 'busy');
  const poll = setInterval(async function () {
    try {
      const res = await fetch('/progress');
      const st = await res.json();
      if (st && st.running) {
        const value = 25 + (Number(st.percent) || 0) * 0.75;
        setProgress(value, (st.label || '正在转换') + '…');
        setStatus('正在转换到 ' + targetLabel() + '… ' + Math.round(value) + '%', 'busy');
      }
    } catch (e) { /* 忽略 */ }
  }, 900);
  try {
    const url = '/convert?to=' + encodeURIComponent(targetDbValue())
      + '&profile=' + encodeURIComponent(effectiveProfile())
      + '&app_version=' + encodeURIComponent(selectedAppVersion())
      + ($('reset').checked ? '&reset=1' : '')
      + ($('fork').checked ? '&fork=1' : '');
    const res = await fetch(url, { method: 'POST', body: file });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || '转换失败');
    report.textContent = (data.report || []).concat(
      ['', '下一步：' + importHint()]).join('\n');
    reportCard.hidden = false;
    savedBanner.hidden = false;
    savedBanner.innerHTML = '';
    const main = document.createElement('div');
    main.className = 'saved-main';
    const icon = document.createElement('span');
    icon.className = 'saved-icon';
    icon.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" ' +
      'stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">' +
      '<path d="m5 12 4 4L19 6"></path></svg>';
    const info = document.createElement('div');
    info.className = 'saved-text';
    const strong = document.createElement('b');
    strong.textContent = '转换完成';
    info.appendChild(strong);
    if (data.saved) {
      const sub = document.createElement('span');
      sub.className = 'saved-sub';
      sub.textContent = '已保存到 ' + data.saved;
      info.appendChild(sub);
    }
    main.appendChild(icon);
    main.appendChild(info);
    savedBanner.appendChild(main);
    if (data.saved) {
      const actions = document.createElement('div');
      actions.className = 'saved-actions';
      const openBtn = document.createElement('button');
      openBtn.type = 'button';
      openBtn.className = 'open-btn';
      openBtn.textContent = '打开所在位置';
      openBtn.addEventListener('click', function () {
        const token = (data.reveal || '').split('/').pop();
        revealLocation(token);
      });
      const copyBtn = document.createElement('button');
      copyBtn.type = 'button';
      copyBtn.className = 'copy-btn';
      copyBtn.textContent = '复制路径';
      copyBtn.addEventListener('click', function () { copyText(data.saved); });
      actions.appendChild(openBtn);
      actions.appendChild(copyBtn);
      const targetHint = document.createElement('span');
      targetHint.className = 'saved-target';
      targetHint.textContent = importShortHint();
      actions.appendChild(targetHint);
      savedBanner.appendChild(actions);
      openResult.textContent = '打开保存位置 · ' + data.saved;
      openResult.title = data.saved;
    }
    hideProgress();
    setBusy(false);
    showDoneButton();
    document.querySelectorAll('.step').forEach(function (el) {
      el.classList.add('done');
      el.classList.remove('active');
    });
    setTimeout(function () {
      window.scrollTo({ top: document.body.scrollHeight, behavior: 'smooth' });
    }, 120);
  } catch (e) {
    hideProgress();
    setBusy(false);
    setStatus(e.message || '转换失败', 'error');
  } finally {
    clearInterval(poll);
  }
});
</script>
</body>
</html>
"""
