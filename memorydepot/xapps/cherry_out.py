"""统一中间模型 → Cherry Studio 2.x 备份 ZIP。

Cherry Studio 2.x 的备份格式（metadata version 7）是直接打包 Data 目录：
``Data/cherrystudio.sqlite`` + ``cache.json`` + ``metadata.json``。
本模块以真实 Cherry Studio 2.1.10 首次启动生成的空库为模板，填入助手/话题/消息/供应商，
再打成同形状的 ZIP，供「设置 → 数据 → 恢复」导入。
"""

from __future__ import annotations

import json
import shutil
import sqlite3
import tempfile
import time
import uuid
import zipfile
from pathlib import Path

from ..atomic import atomic_output
from .model import ImportedResult

SOURCE = "Cherry Studio"

# 与 Cherry Studio 2.1.10 的 LegacyBackupManager.DIRECT_BACKUP_VERSION 一致。
BACKUP_VERSION = 7
APP_VERSION = "2.1.10"

# Cherry Studio 2.x 的端点键是 EndpointType（providers.json / EndpointTypeSchema），
# 不是 openai/anthropic/gemini 这种短名。
_ENDPOINT_BY_KIND = {
    "openai": "openai-chat-completions",
    "claude": "anthropic-messages",
    "google": "google-generate-content",
}
_PROVIDER_BY_KIND = {
    "openai": "openai",
    "claude": "anthropic",
    "google": "gemini",
}
_DEFAULT_SETTINGS = {
    "temperature": 1,
    "enableTemperature": False,
    "topP": 1,
    "enableTopP": False,
    "maxTokens": 4096,
    "enableMaxTokens": False,
    "streamOutput": True,
    "reasoning_effort": "default",
    "mcpMode": "manual",
    "maxToolCalls": 100,
    "enableMaxToolCalls": True,
    "enableWebSearch": False,
    "enableGenerateImage": False,
    "customParameters": [],
}


def _template_path() -> Path:
    root = Path(__file__).resolve().parent.parent.parent
    path = root / "data" / "cherry_template.sqlite"
    if not path.is_file():
        raise ValueError("缺少 Cherry Studio 模板数据库（data/cherry_template.sqlite）")
    return path


def _stamp() -> str:
    return time.strftime("%Y%m%d_%H%M%S")


def _now_ms() -> int:
    return int(time.time() * 1000)


def _uuid() -> str:
    return str(uuid.uuid4())


def _order_key(index: int) -> str:
    # Cherry 用 fractional-indexing 字符串，简单递增键在它自己的排序里也合法。
    return f"a{index:04d}"


def _settings_from_template(con: sqlite3.Connection) -> dict:
    try:
        raw = con.execute("SELECT settings FROM assistant LIMIT 1").fetchone()
    except sqlite3.Error:
        raw = None
    if raw and raw[0]:
        try:
            data = json.loads(raw[0])
            if isinstance(data, dict):
                merged = dict(_DEFAULT_SETTINGS)
                merged.update(data)
                return merged
        except ValueError:
            pass
    return dict(_DEFAULT_SETTINGS)


def _message_parts(message) -> list[dict]:
    parts: list[dict] = []
    for part in message.parts:
        kind = part.get("type")
        if kind == "text":
            text = part.get("text")
            if isinstance(text, str) and text:
                parts.append({"type": "text", "text": text})
        elif kind == "reasoning":
            text = part.get("reasoning")
            if isinstance(text, str) and text:
                parts.append({"type": "reasoning", "text": text})
        elif kind in ("image", "document"):
            url = part.get("url")
            if isinstance(url, str) and url.startswith(("http://", "https://", "data:")):
                media = part.get("mime") or ("image/png" if kind == "image" else "application/octet-stream")
                entry = {"type": "file", "mediaType": media, "url": url}
                name = part.get("fileName")
                if name:
                    entry["filename"] = name
                parts.append(entry)
        elif kind == "tool":
            name = part.get("toolName") or "tool"
            outputs = part.get("output") or []
            text = "\n".join(
                str(item.get("text") or "") for item in outputs
                if isinstance(item, dict) and item.get("type") == "text"
            )
            parts.append({"type": "text", "text": f"[工具 {name}]" + (f"\n{text}" if text else "")})
    return parts


def _searchable_text(parts: list[dict]) -> str:
    return " ".join(
        str(part.get("text") or "") for part in parts
        if part.get("type") == "text" and str(part.get("text") or "").strip()
    )


def _insert_providers(con: sqlite3.Connection, imported: ImportedResult) -> dict[str, str]:
    """把供应商和模型写进预设 user_provider / user_model，返回 kind → 首选模型 id。"""
    now = _now_ms()
    first_model: dict[str, str] = {}
    model_index = 0
    seen_kind: set[str] = set()
    for provider in imported.providers:
        kind = provider.kind if provider.kind in _ENDPOINT_BY_KIND else "openai"
        if kind in seen_kind:
            # Cherry 的预设供应商每种只有一个，多次写会覆盖前一个。
            imported.warnings.append(
                f"来源里有多个 {kind} 供应商，Cherry 预设槽位只保留最后一个；"
                "其余同类供应商的密钥未导出"
            )
        seen_kind.add(kind)
        provider_id = _PROVIDER_BY_KIND[kind]
        endpoint = _ENDPOINT_BY_KIND[kind]
        keys_json = []
        if provider.api_key:
            keys_json.append({
                "id": _uuid(),
                "key": provider.api_key,
                "isEnabled": True,
            })
        endpoint_configs = None
        if provider.base_url:
            endpoint_configs = json.dumps(
                {endpoint: {"baseUrl": provider.base_url}}, ensure_ascii=False)
        con.execute(
            "UPDATE user_provider SET api_keys=?, endpoint_configs=?, "
            "default_chat_endpoint=?, is_enabled=1, updated_at=? WHERE provider_id=?",
            (json.dumps(keys_json), endpoint_configs, endpoint, now, provider_id),
        )
        for model in provider.models:
            model = (model or "").strip()
            if not model:
                continue
            model_pk = f"{provider_id}::{model}"
            con.execute(
                "INSERT OR REPLACE INTO user_model "
                "(id, provider_id, model_id, preset_model_id, name, description, \"group\", "
                " capabilities, input_modalities, output_modalities, endpoint_types, "
                " context_window, max_input_tokens, max_output_tokens, supports_streaming, "
                " reasoning, parameters, pricing, is_enabled, is_hidden, is_deprecated, "
                " order_key, notes, created_at, updated_at, input_modalities_explicit) "
                "VALUES (?, ?, ?, NULL, ?, NULL, NULL, '[]', NULL, NULL, NULL, "
                " NULL, NULL, NULL, 1, NULL, NULL, NULL, 1, 0, 0, ?, NULL, ?, ?, 0)",
                (model_pk, provider_id, model, model, _order_key(model_index), now, now),
            )
            model_index += 1
            first_model.setdefault(kind, model_pk)
    return first_model


def _write_database(path: Path, imported: ImportedResult) -> int:
    shutil.copyfile(_template_path(), path)
    con = sqlite3.connect(str(path))
    try:
        con.execute("PRAGMA foreign_keys=OFF")
        settings = json.dumps(_settings_from_template(con), ensure_ascii=False)
        for table in ("message", "topic", "pin", "assistant", "chat_message_file_ref"):
            try:
                con.execute(f'DELETE FROM "{table}"')
            except sqlite3.Error:
                pass

        now = _now_ms()
        first_model = _insert_providers(con, imported)

        assistants: list[tuple[str, str]] = []
        for assistant in imported.assistants:
            assistants.append((_uuid(), assistant.name or "助手"))
        if not assistants:
            assistants.append((_uuid(), f"{imported.source or '导入'} 导入"))
        assistant_ids = [item[0] for item in assistants]
        key_map: dict[str, str] = {}
        for index, item in enumerate(imported.assistants):
            if item.key:
                key_map[item.key] = assistant_ids[index]

        # 按 kind 选默认模型，没有就沿用模板里的默认模型。
        sort_index = 0
        for (assistant_id, name), item in zip(assistants, list(imported.assistants) + [None]):
            prompt = item.system_prompt if item is not None else ""
            model_id = None
            for kind in ("openai", "claude", "google"):
                if kind in first_model:
                    model_id = first_model[kind]
                    break
            con.execute(
                "INSERT INTO assistant "
                "(id, name, prompt, emoji, description, model_id, group_id, settings, "
                " order_key, created_at, updated_at, deleted_at) "
                "VALUES (?, ?, ?, ?, '', ?, NULL, ?, ?, ?, ?, NULL)",
                (assistant_id, name, prompt, "🍒", model_id, settings,
                 _order_key(sort_index), now, now),
            )
            sort_index += 1

        default_assistant = assistant_ids[0]
        conversations = [item for item in imported.conversations if item.messages]
        if not conversations:
            raise ValueError("没有可导出的聊天记录")

        for topic_index, conversation in enumerate(conversations):
            topic_id = _uuid()
            assistant_id = key_map.get(conversation.assistant_key, default_assistant)
            created = int(conversation.created_at_ms or conversation.messages[0].created_at_ms or now)
            updated = int(conversation.updated_at_ms or conversation.messages[-1].created_at_ms or created)
            root_id = _uuid()
            con.execute(
                "INSERT INTO message "
                "(id, parent_id, topic_id, role, data, searchable_text, status, "
                " siblings_group_id, model_id, message_snapshot, stats, fts_rowid, "
                " created_at, updated_at, deleted_at, compaction_summary) "
                "VALUES (?, NULL, ?, 'root', '{\"parts\":[]}', '', 'success', 0, "
                " NULL, NULL, NULL, NULL, ?, ?, NULL, NULL)",
                (root_id, topic_id, created, created),
            )
            parent_id = root_id
            last_message_id = root_id
            last_time = created
            for message in conversation.messages:
                message_id = _uuid()
                parts = _message_parts(message)
                if not parts:
                    continue
                role = message.role if message.role in ("user", "assistant", "system") else "assistant"
                payload = json.dumps({"parts": parts}, ensure_ascii=False)
                created_ms = int(message.created_at_ms or created)
                con.execute(
                    "INSERT INTO message "
                    "(id, parent_id, topic_id, role, data, searchable_text, status, "
                    " siblings_group_id, model_id, message_snapshot, stats, fts_rowid, "
                    " created_at, updated_at, deleted_at, compaction_summary) "
                    "VALUES (?, ?, ?, ?, ?, ?, 'success', 0, NULL, NULL, NULL, NULL, "
                    " ?, ?, NULL, NULL)",
                    (message_id, parent_id, topic_id, role, payload,
                     _searchable_text(parts), created_ms, created_ms),
                )
                parent_id = message_id
                last_message_id = message_id
                last_time = created_ms
            con.execute(
                "INSERT INTO topic "
                "(id, name, is_name_manually_edited, assistant_id, active_node_id, trace_id, "
                " order_key, last_activity_at, created_at, updated_at, deleted_at) "
                "VALUES (?, ?, 0, ?, ?, NULL, ?, ?, ?, ?, NULL)",
                (topic_id, conversation.title or "未命名会话", assistant_id,
                 last_message_id, _order_key(topic_index), last_time,
                 created, max(updated, last_time)),
            )

        con.commit()
        con.execute("PRAGMA journal_mode=DELETE")
        con.execute("VACUUM")
        return len(conversations)
    finally:
        con.close()


def write(imported: ImportedResult, out_path: Path, progress=None,
          app_version: str | None = None) -> Path:
    def tick(pct, label):
        if progress:
            try:
                progress(pct, label)
            except Exception:
                pass

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tick(10, "准备 Cherry Studio 数据库")

    with tempfile.TemporaryDirectory(prefix="cherry-out-") as tmp:
        root = Path(tmp)
        database = root / "cherrystudio.sqlite"
        count = _write_database(database, imported)
        tick(75, "打包 Cherry Studio 备份")
        metadata = {
            "version": BACKUP_VERSION,
            "timestamp": _now_ms(),
            "appName": "Cherry Studio",
            "appVersion": app_version or APP_VERSION,
            "platform": "win32",
            "arch": "x64",
            "resources": {
                "database": False,
                "cache": True,
                "indexedDB": False,
                "localStorage": False,
                "appClaude": False,
                "data": True,
            },
        }
        with atomic_output(out_path) as tmp_path:
            with zipfile.ZipFile(tmp_path, "w", zipfile.ZIP_DEFLATED) as zf:
                zf.write(database, "Data/cherrystudio.sqlite")
                zf.writestr("cache.json", "{}")
                zf.writestr("metadata.json", json.dumps(metadata, ensure_ascii=False, indent=2))

    imported.notes.append(
        f"导出到 Cherry Studio {app_version or APP_VERSION} 备份：{count} 个会话")
    imported.notes.append(
        "在 Cherry Studio 2.x 的「设置 → 数据 → 恢复」里选择该 ZIP；"
        "恢复会覆盖本机聊天记录，导入前建议先备份")
    if imported.providers:
        imported.notes.append("供应商和 API Key 已写入 Cherry Studio 的预设供应商")
    tick(100, "完成")
    return out_path


def default_output_name() -> str:
    return f"memorydepot_to_cherry_{_stamp()}.zip"
