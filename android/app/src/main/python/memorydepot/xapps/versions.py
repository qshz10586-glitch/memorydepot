"""跨应用目标应用的可选版本。

这些版本共用同一种备份格式；保留版本选择是为了让用户明确"要导入到哪个版本"，
并在 Cherry Studio 的备份元数据里写入对应 appVersion。
版本列表只增不删：做过真实验证或曾经列出过的旧版本都保留（新版本排在最前），
方便用户导入到旧版 App。
"""

from __future__ import annotations

APP_VERSIONS: dict[str, dict] = {
    "deepseek": {
        "name": "DeepSeek",
        "versions": ["Markdown"],
        "format": "对话记录 .md",
        "note": "DeepSeek 只能导出 ZIP，没有导入入口；把 .md 上传或粘贴到对话",
    },
    "chatbox": {
        "name": "Chatbox",
        "versions": ["1.25.0", "1.24.4", "1.24.3", "1.24.2", "1.23.4", "1.23.3"],
        "format": "Chatbox V2 备份 ZIP",
        "note": "1.23.3–1.25.0 都支持 V2 备份导入；1.25.0 导出默认 V3，1.23.5 只有桌面版",
    },
    "operit": {
        "name": "Operit",
        "versions": ["1.12.2", "1.12.1", "1.12.0"],
        "format": "Operit 数据库备份 ZIP",
        "note": "1.12.0 起整库恢复格式一致，数据库会在启动时自动迁移",
    },
    "cherry": {
        "name": "Cherry Studio",
        "versions": ["2.2.8", "2.2.7", "2.2.6", "2.2.5", "2.2.3", "2.2.0", "2.1.10", "2.1.9"],
        "format": "Cherry Studio 2.x 备份 ZIP（格式 7）",
        "note": "2.1.9–2.2.8 共用备份格式 7，恢复时按目标版本自动迁移",
    },
    "kelivo": {
        "name": "Kelivo",
        "versions": ["1.3.10", "1.3.9", "1.3.8", "1.3.7", "1.3.6", "1.3.5", "1.3.4", "1.3.3"],
        "format": "Chatbox V2 备份 ZIP（Kelivo「从 Chatbox 导入」）",
        "note": "1.3.3–1.3.10 都通过「从 Chatbox 导入」读取同一种 V2 格式",
    },
}


def latest(app: str) -> str:
    entry = APP_VERSIONS.get(app)
    return entry["versions"][0] if entry else ""


def label(app: str) -> str:
    entry = APP_VERSIONS.get(app)
    return entry["name"] if entry else app


def normalize(app: str, version: str | None) -> str:
    """把用户选的版本收敛到已知版本列表；未知版本回落到最新版。"""
    entry = APP_VERSIONS.get(app)
    if not entry:
        return version or ""
    value = (version or "").strip()
    if value in entry["versions"]:
        return value
    return entry["versions"][0]
