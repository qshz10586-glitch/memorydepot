"""把统一中间模型合成为 RikkaHub v32 备份（供 RikkaHub 目标继续按版本转换）。"""

from __future__ import annotations

import json
import sqlite3
import tempfile
import time
from pathlib import Path

from .. import archive, db
from .model import (
    DEFAULT_ASSISTANT_ID,
    ImportedResult,
    new_id,
)

TARGET_VERSION = 32


def _provider_json(provider) -> dict | None:
    if not provider.api_key and not provider.models:
        return None
    kind = provider.kind if provider.kind in ("openai", "google", "claude") else "openai"
    models = []
    seen = set()
    for model in provider.models:
        model = (model or "").strip()
        if not model or model in seen:
            continue
        seen.add(model)
        models.append({"modelId": model, "displayName": model, "id": new_id()})
    payload: dict = {
        "type": kind,
        "id": new_id(),
        "enabled": True,
        "name": provider.name or "导入的供应商",
        "models": models,
    }
    if kind == "openai":
        payload.update({
            "apiKey": provider.api_key or "",
            "baseUrl": provider.base_url or "https://api.openai.com/v1",
            "chatCompletionsPath": provider.chat_path or "/chat/completions",
            "useResponseApi": False,
            "includeHistoryReasoning": True,
            "responsesPath": "/responses",
        })
    elif kind == "google":
        payload.update({
            "apiKey": provider.api_key or "",
            "baseUrl": provider.base_url or "https://generativelanguage.googleapis.com/v1beta",
        })
    else:
        payload.update({
            "apiKey": provider.api_key or "",
            "baseUrl": provider.base_url or "https://api.anthropic.com/v1",
            "promptCaching": False,
            "promptCacheTtl": "5m",
        })
    return payload


def _plan_assistants(imported: ImportedResult, providers: list[dict]) -> tuple[dict, dict[str, str]]:
    first_model_id = None
    for provider in providers:
        if provider.get("models"):
            first_model_id = provider["models"][0]["id"]
            break
    assistants = []
    key_map: dict[str, str] = {}
    for item in imported.assistants:
        assistant_id = new_id()
        entry = {
            "id": assistant_id,
            "name": item.name or "助手",
            "systemPrompt": item.system_prompt or "",
        }
        if first_model_id:
            entry["chatModelId"] = first_model_id
        key_map[item.key] = assistant_id
        assistants.append(entry)
    if not assistants:
        entry = {
            "id": DEFAULT_ASSISTANT_ID,
            "name": f"{imported.source} 导入" if imported.source else "导入",
            "systemPrompt": "",
        }
        if first_model_id:
            entry["chatModelId"] = first_model_id
        assistants.append(entry)
    settings = {
        "assistantId": assistants[0]["id"],
        "assistants": assistants,
    }
    if providers:
        settings["providers"] = providers
    if first_model_id:
        settings["chatModelId"] = first_model_id
    return settings, key_map


def _assistant_for(conversation, key_map: dict[str, str], default_id: str) -> str:
    key = getattr(conversation, "assistant_key", "")
    if key and key in key_map:
        return key_map[key]
    if key_map:
        return next(iter(key_map.values()))
    return default_id


def _create_database(path: Path, imported: ImportedResult, catalog,
                     key_map: dict[str, str], default_id: str) -> None:
    target = catalog.get(TARGET_VERSION)
    conn = sqlite3.connect(str(path))
    try:
        for table in target.tables.values():
            conn.execute(table.create_sql)

        conversations = [c for c in imported.conversations if c.messages]
        skipped_empty = len(imported.conversations) - len(conversations)
        if skipped_empty:
            imported.warnings.append(f"{skipped_empty} 个会话没有可读消息，已跳过")

        for conversation in conversations:
            # RikkaHub 的 ConversationEntity.id 必须是 UUID；不能沿用来源应用的字符串 id。
            conversation_id = new_id()
            assistant_id = _assistant_for(conversation, key_map, default_id)
            created = conversation.created_at_ms or _first_time(conversation)
            updated = conversation.updated_at_ms or _last_time(conversation) or created
            conn.execute(
                "INSERT OR REPLACE INTO ConversationEntity "
                "(id, assistant_id, title, nodes, create_at, update_at, suggestions, "
                " is_pinned, custom_system_prompt, mode_injection_ids, lorebook_ids, "
                " workspace_cwd, folder_id, config) "
                "VALUES (?, ?, ?, '[]', ?, ?, '[]', 0, '', '[]', '[]', '', '', '')",
                (
                    conversation_id,
                    assistant_id,
                    conversation.title or "未命名会话",
                    int(created or 0),
                    int(updated or 0),
                ),
            )
            for index, message in enumerate(conversation.messages):
                conn.execute(
                    "INSERT OR REPLACE INTO message_node "
                    "(id, conversation_id, node_index, messages, select_index) "
                    "VALUES (?, ?, ?, ?, 0)",
                    (
                        new_id(),
                        conversation_id,
                        index,
                        json.dumps([message.to_rikkahub()], ensure_ascii=False),
                    ),
                )

        db.stamp_version(conn, TARGET_VERSION, target.identity_hash)
        conn.commit()
        conn.execute("PRAGMA journal_mode=DELETE")
    finally:
        conn.close()


def _first_time(conversation) -> int:
    times = [m.created_at_ms for m in conversation.messages if m.created_at_ms]
    return min(times) if times else int(time.time() * 1000)


def _last_time(conversation) -> int:
    times = [m.created_at_ms for m in conversation.messages if m.created_at_ms]
    return max(times) if times else int(time.time() * 1000)


def build_backup(imported: ImportedResult, out_zip: Path, *,
                 catalog, source_path: Path | None = None) -> Path:
    """生成一个 v32 的 RikkaHub 备份 ZIP。"""
    out_zip = Path(out_zip)
    out_zip.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="memorydepot-xapp-") as tmp:
        root = Path(tmp)
        database = root / db.DB_NAME
        providers = [p for p in (_provider_json(item) for item in imported.providers) if p]
        settings, key_map = _plan_assistants(imported, providers)
        _create_database(database, imported, catalog, key_map, settings["assistantId"])
        (root / archive.SETTINGS_NAME).write_text(
            json.dumps(settings, ensure_ascii=False),
            encoding="utf-8",
        )
        backup = archive.Backup(
            path=Path(source_path) if source_path else out_zip,
            root=root,
            entries=[archive.SETTINGS_NAME, db.DB_NAME],
        )
        manifest = {
            "tool": "memorydepot",
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "imported_from": imported.source,
            "source_name": imported.source_name,
            "conversations": len([c for c in imported.conversations if c.messages]),
            "messages": imported.message_count,
            "providers": len(imported.providers),
        }
        archive.repack(backup, out_zip, manifest)
    return out_zip
