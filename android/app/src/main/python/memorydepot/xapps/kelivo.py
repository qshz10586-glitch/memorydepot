"""Kelivo 备份 ZIP → 统一中间模型。

Kelivo 备份结构：manifest.json + database/kelivo.db + settings.json。
消息正文在 message_rows，结构化 part 在 message_part_rows（按 revision_id 关联）。
时间戳统一以微秒存储。
"""

from __future__ import annotations

import json
import sqlite3
import tempfile
import zipfile
from pathlib import Path

from .. import archive
from .model import (
    ImportedAssistant,
    ImportedConversation,
    ImportedMessage,
    ImportedProvider,
    ImportedResult,
    image_part,
    normalize_role,
    reasoning_part,
    text_part,
)

SOURCE = "Kelivo"


def is_kelivo(path: Path) -> bool:
    if zipfile.is_zipfile(path):
        try:
            with zipfile.ZipFile(path) as zf:
                names = zf.namelist()
        except (OSError, zipfile.BadZipFile):
            return False
        has_db = any(name.rstrip("/").endswith("kelivo.db") for name in names)
        return has_db and "manifest.json" in names
    return _is_kelivo_db(path)


def _is_kelivo_db(path: Path) -> bool:
    try:
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            names = {row[0] for row in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
        finally:
            con.close()
        return "conversation_rows" in names and "message_rows" in names
    except sqlite3.Error:
        return False


def _micro_to_ms(value) -> int:
    try:
        return int(int(value) / 1000)
    except (TypeError, ValueError):
        return 0


def load(path: Path) -> ImportedResult:
    result = ImportedResult(source=SOURCE, source_name=Path(path).name)
    if not zipfile.is_zipfile(path):
        if not _is_kelivo_db(path):
            raise ValueError("这不是 Kelivo 的备份（既不是 ZIP，也不是 kelivo.db）")
        _read_database(path, result)
        result.warnings.append("导入的是 Kelivo 数据库本体，供应商设置未包含")
        return result
    with tempfile.TemporaryDirectory(prefix="kelivo-") as tmp:
        root = Path(tmp)
        with zipfile.ZipFile(path) as zf:
            names = zf.namelist()
            db_name = next(
                (n for n in names if n.rstrip("/").endswith("kelivo.db")), None)
            if db_name is None:
                raise ValueError("Kelivo 备份里找不到 kelivo.db")
            for name in names:
                base = Path(name).name
                if base not in ("kelivo.db", "kelivo.db-wal", "kelivo.db-shm"):
                    continue
                (root / base).write_bytes(archive.read_zip_member(zf, name))
            settings = {}
            if "settings.json" in names:
                raw = archive.read_zip_member(zf, "settings.json")
                try:
                    settings = json.loads(raw)
                except ValueError:
                    result.warnings.append(
                        "Kelivo 的 settings.json 无法解析（可能启用了备份加密），供应商未导入")
            elif "settings.enc" in names or any(n.endswith(".json.enc") for n in names):
                result.warnings.append("Kelivo 备份启用了加密，供应商设置无法读取")
        _read_database(root / Path(db_name).name, result)
        if isinstance(settings, dict):
            result.providers.extend(_providers_from_settings(settings, result))
            _assistants_from_settings(settings, result)
    return result


def _read_database(db_path: Path, result: ImportedResult) -> None:
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        tables = {row[0] for row in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        if "conversation_rows" not in tables or "message_rows" not in tables:
            raise ValueError("Kelivo 数据库缺少 conversation_rows/message_rows")
        has_parts = "message_part_rows" in tables
        conversations = con.execute(
            "SELECT * FROM conversation_rows ORDER BY updated_at DESC"
        ).fetchall()
        for conversation in conversations:
            conversation_id = str(conversation["id"])
            selections = {}
            try:
                selections = json.loads(
                    _get(conversation, "version_selections_json", "{}") or "{}")
            except ValueError:
                selections = {}
            rows = con.execute(
                "SELECT * FROM message_rows WHERE conversation_id=? "
                "ORDER BY message_order ASC, timestamp ASC",
                (conversation_id,),
            ).fetchall()
            parts_by_message: dict[str, list[sqlite3.Row]] = {}
            if has_parts:
                for part in con.execute(
                    "SELECT revision_id, ordinal, kind, payload FROM message_part_rows "
                    "WHERE conversation_id=? ORDER BY ordinal ASC",
                    (conversation_id,),
                ):
                    parts_by_message.setdefault(str(part["revision_id"]), []).append(part)
            messages: list[ImportedMessage] = []
            for row in rows:
                group_id = _get(row, "group_id", None)
                version = int(_get(row, "version", 0) or 0)
                if group_id:
                    wanted = int(selections.get(str(group_id), 0) or 0)
                    if version != wanted:
                        continue
                message_id = str(row["id"])
                parts = []
                for part in parts_by_message.get(message_id, []):
                    kind = str(part["kind"] or "")
                    payload = part["payload"]
                    if kind == "text" and payload:
                        parts.append(text_part(str(payload)))
                    elif kind == "reasoning" and payload:
                        parts.append(reasoning_part(
                            str(payload), _micro_to_ms(_get(row, "timestamp", 0))))
                    elif kind == "image":
                        _kelivo_attachment(payload, result, image=True, parts=parts)
                    elif kind == "file":
                        _kelivo_attachment(payload, result, image=False, parts=parts)
                if not parts:
                    continue
                messages.append(ImportedMessage(
                    role=normalize_role(str(_get(row, "role", "") or "")),
                    parts=parts,
                    created_at_ms=_micro_to_ms(_get(row, "timestamp", 0)),
                ))
            if not messages:
                continue
            result.conversations.append(ImportedConversation(
                title=str(_get(conversation, "title", "") or "未命名会话"),
                messages=messages,
                created_at_ms=_micro_to_ms(_get(conversation, "created_at", 0)),
                updated_at_ms=_micro_to_ms(_get(conversation, "updated_at", 0)),
                source_id=conversation_id,
                assistant_key=str(_get(conversation, "assistant_id", "") or ""),
            ))
    finally:
        con.close()


def _kelivo_attachment(payload, result: ImportedResult, *, image: bool, parts: list) -> None:
    try:
        data = json.loads(payload) if isinstance(payload, str) else payload
    except ValueError:
        return
    if not isinstance(data, dict):
        return
    uri = str(data.get("uri") or "")
    if uri.startswith(("http://", "https://", "data:")):
        if image:
            parts.append(image_part(uri))
    else:
        result.warnings.append("Kelivo 的本地图片/文件附件未导入（路径只在原设备有效）")


def _json_value(value):
    """Kelivo 把若干设置存成 JSON 字符串（prefs.setString(jsonEncode(...))）。"""
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            return None
    return value


def _providers_from_settings(settings: dict, result: ImportedResult) -> list[ImportedProvider]:
    configs = _json_value(settings.get("provider_configs_v1"))
    if not isinstance(configs, dict):
        configs = {}
    providers: list[ImportedProvider] = []
    for key, config in configs.items():
        if not isinstance(config, dict):
            continue
        models = [str(m) for m in (config.get("models") or []) if isinstance(m, str)]
        kind = str(config.get("providerType") or "").lower()
        if "gemini" in kind or "google" in kind:
            rk_kind = "google"
        elif "claude" in kind or "anthropic" in kind:
            rk_kind = "claude"
        else:
            rk_kind = "openai"
        providers.append(ImportedProvider(
            kind=rk_kind,
            name=str(config.get("name") or key),
            base_url=str(config.get("baseUrl") or ""),
            api_key=str(config.get("apiKey") or ""),
            models=models,
            chat_path=str(config.get("chatPath") or "/chat/completions"),
        ))
    return providers


def _assistants_from_settings(settings: dict, result: ImportedResult) -> None:
    assistants = _json_value(settings.get("assistants_v1"))
    if assistants is None:
        assistants = _json_value(settings.get("assistants"))
    if not isinstance(assistants, list):
        return
    for item in assistants:
        if not isinstance(item, dict) or not item.get("id"):
            continue
        result.assistants.append(ImportedAssistant(
            key=str(item["id"]),
            name=str(item.get("name") or "助手"),
            system_prompt=str(item.get("systemPrompt") or ""),
        ))


def _get(row, key, default=None):
    try:
        return row[key]
    except (IndexError, KeyError):
        return default
