"""跨应用互转：DeepSeek / RikkaHub / Chatbox / Cherry / Kelivo / Operit。"""

from __future__ import annotations

import zipfile
from pathlib import Path

from . import (chatbox, chatbox_out, cherry, cherry_out, deepseek,
               deepseek_out, kelivo, operit, operit_out, rikkahub)
from .model import (
    ImportedAssistant,
    ImportedConversation,
    ImportedMessage,
    ImportedProvider,
    ImportedResult,
)
from .rikkahub_out import build_backup
from .versions import APP_VERSIONS, normalize as normalize_app_version

__all__ = [
    "ImportedAssistant",
    "ImportedConversation",
    "ImportedMessage",
    "ImportedProvider",
    "ImportedResult",
    "build_backup",
    "detect",
    "export_to",
    "load",
    "source_label",
]

_LABELS = {
    "deepseek": "DeepSeek",
    "chatbox": "Chatbox",
    "cherry": "Cherry Studio",
    "kelivo": "Kelivo",
    "operit": "Operit",
}

_CACHE: dict[tuple[str, float, int], tuple[str, ImportedResult]] = {}


def _rikkahub_zip(path: Path) -> bool:
    try:
        with zipfile.ZipFile(path) as zf:
            names = {name.rstrip("/") for name in zf.namelist()}
    except (OSError, zipfile.BadZipFile):
        return False
    has_db = any(
        name == "rikka_hub.db" or name.endswith("/rikka_hub.db") or name == "rikka_hub"
        for name in names
    )
    return "settings.json" in names and has_db


def detect(path: str | Path) -> str:
    path = Path(path)
    if not path.is_file():
        return "unknown"
    if deepseek.is_deepseek(path):
        return "deepseek"
    if chatbox.is_chatbox(path):
        return "chatbox"
    if cherry.is_cherry(path):
        return "cherry"
    if kelivo.is_kelivo(path):
        return "kelivo"
    if operit.is_operit(path):
        return "operit"
    if _rikkahub_zip(path):
        return "rikkahub"
    return "unknown"


def source_label(kind: str) -> str:
    return _LABELS.get(kind, "RikkaHub")


def load(path: str | Path) -> tuple[str, ImportedResult]:
    path = Path(path)
    stat = path.stat()
    key = (str(path.resolve()), stat.st_mtime, stat.st_size)
    cached = _CACHE.get(key)
    if cached is not None:
        return cached
    kind = detect(path)
    if kind == "deepseek":
        imported = deepseek.load(path)
    elif kind == "chatbox":
        imported = chatbox.load(path)
    elif kind == "cherry":
        imported = cherry.load(path)
    elif kind == "kelivo":
        imported = kelivo.load(path)
    elif kind == "operit":
        imported = operit.load(path)
    else:
        raise ValueError("无法识别的备份格式（支持 DeepSeek / Chatbox / Cherry Studio / Kelivo / Operit）")
    _CACHE.clear()
    _CACHE[key] = (kind, imported)
    return kind, imported


EXPORT_TARGETS = ("deepseek", "chatbox", "operit", "cherry", "kelivo")


def load_any(path: str | Path) -> ImportedResult:
    """读取任意支持的来源（RikkaHub 或跨应用），返回统一模型。"""
    path = Path(path)
    kind = detect(path)
    if kind == "rikkahub":
        return rikkahub.load(path)
    if kind in ("deepseek", "chatbox", "cherry", "kelivo", "operit"):
        _, imported = load(path)
        return imported
    raise ValueError("无法识别的备份格式")


def export_to(source_path: str | Path, target_app: str,
              out_path: str | Path | None = None,
              progress=None, app_version: str | None = None) -> tuple[Path, ImportedResult]:
    """把任意来源导出成 DeepSeek/Chatbox/Cherry/Kelivo/Operit 备份。

    ``app_version`` 是目标应用要导入的版本（已验证版本列表之一，新版本在前）；格式相同时只影响
    Cherry 的元数据与报告文字。
    """
    target_app = (target_app or "").lower()
    if target_app not in EXPORT_TARGETS:
        raise ValueError(f"不支持的导出目标：{target_app}")
    app_version = normalize_app_version(target_app, app_version)
    source = Path(source_path)
    imported = load_any(source)
    if out_path is None:
        base = source.resolve().parent
        if target_app in ("chatbox", "kelivo"):
            name = chatbox_out.default_output_name(target_app)
        elif target_app == "cherry":
            name = cherry_out.default_output_name()
        elif target_app == "deepseek":
            name = deepseek_out.default_output_name()
        else:
            name = operit_out.default_output_name()
        out_path = base / name
    out_path = Path(out_path)
    if out_path.resolve() == source.resolve():
        raise ValueError("输出路径不能和原备份相同，原文件必须保持不动")
    if target_app in ("chatbox", "kelivo"):
        chatbox_out.write(imported, out_path, progress=progress,
                          target=target_app, app_version=app_version)
    elif target_app == "cherry":
        cherry_out.write(imported, out_path, progress=progress,
                         app_version=app_version)
    elif target_app == "deepseek":
        deepseek_out.write(imported, out_path, progress=progress,
                           app_version=app_version)
    else:
        operit_out.write(imported, out_path, progress=progress,
                         app_version=app_version)
    return out_path, imported
