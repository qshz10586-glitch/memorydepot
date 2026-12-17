"""RikkaHub 备份 → 统一中间模型（供导出到 DeepSeek/Chatbox/Cherry/Kelivo/Operit）。"""

from __future__ import annotations

import json
import sqlite3
import tempfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

from .. import archive, db
from .model import (
    ImportedAssistant,
    ImportedConversation,
    ImportedMessage,
    ImportedProvider,
    ImportedResult,
    normalize_role,
)

SOURCE = "RikkaHub"


def is_rikkahub(path: Path) -> bool:
    import zipfile
    try:
        with zipfile.ZipFile(path) as zf:
            names = zf.namelist()
    except Exception:
        return False
    return "settings.json" in names and any(
        n.rstrip("/").endswith(("rikka_hub.db", "rikka_hub")) for n in names)


def _time_ms(value) -> int:
    if value is None:
        return 0
    if isinstance(value, (int, float)):
        return int(value)
    text = str(value).strip()
    if not text:
        return 0
    try:
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        dt = datetime.fromisoformat(text)
        # UIMessage.createdAt 是本地 LocalDateTime；带 Z 的 reasoning 才是 UTC。
        return int(dt.timestamp() * 1000)
    except ValueError:
        return 0


def load(path: Path) -> ImportedResult:
    result = ImportedResult(source=SOURCE, source_name=Path(path).name)
    with tempfile.TemporaryDirectory(prefix="memorydepot-read-") as tmp:
        backup = archive.extract(path, tmp)
        settings = {}
        try:
            settings = archive.read_settings(backup)
            if not isinstance(settings, dict):
                settings = {}
        except Exception as exc:
            result.warnings.append(f"settings.json 读取失败：{exc}")
        _read_settings(settings, result)
        conn = sqlite3.connect(f"file:{backup.db_path}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        try:
            _read_conversations(conn, result)
        finally:
            conn.close()
    return result


def _read_settings(settings: dict, result: ImportedResult) -> None:
    for item in settings.get("assistants") or []:
        if not isinstance(item, dict) or not item.get("id"):
            continue
        result.assistants.append(ImportedAssistant(
            key=str(item["id"]),
            name=str(item.get("name") or "助手"),
            system_prompt=str(item.get("systemPrompt") or ""),
        ))
    for item in settings.get("providers") or []:
        if not isinstance(item, dict):
            continue
        kind = str(item.get("type") or "openai")
        if kind not in ("openai", "google", "claude"):
            continue
        models = []
        for model in item.get("models") or []:
            if isinstance(model, dict) and model.get("modelId"):
                models.append(str(model["modelId"]))
        result.providers.append(ImportedProvider(
            kind=kind,
            name=str(item.get("name") or kind),
            base_url=str(item.get("baseUrl") or ""),
            api_key=str(item.get("apiKey") or ""),
            models=models,
            chat_path=str(item.get("chatCompletionsPath") or "/chat/completions"),
        ))


def _read_conversations(conn: sqlite3.Connection, result: ImportedResult) -> None:
    tables = {row[0] for row in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}
    if "ConversationEntity" not in tables:
        raise ValueError("这不是 RikkaHub 数据库：缺少 ConversationEntity")
    has_nodes_table = "message_node" in tables
    cursor = conn.execute("SELECT * FROM ConversationEntity")
    columns = {d[0] for d in cursor.description or []}
    for row in cursor:
        source_id = str(row["id"])
        assistant_key = str(row["assistant_id"] or "") if "assistant_id" in columns else ""
        messages: list[ImportedMessage] = []
        if has_nodes_table:
            for node in conn.execute(
                    "SELECT messages, select_index FROM message_node "
                    "WHERE conversation_id=? ORDER BY node_index ASC", (source_id,)):
                messages.extend(_node_messages(node["messages"], node["select_index"], result))
        elif "nodes" in columns:
            try:
                raw_nodes = json.loads(row["nodes"] or "[]")
            except ValueError:
                raw_nodes = []
            for node in raw_nodes:
                if isinstance(node, dict):
                    messages.extend(_node_messages(
                        json.dumps(node.get("messages") or []),
                        node.get("selectIndex", 0), result))
        if not messages:
            continue
        created = int(row["create_at"] or 0) if "create_at" in columns else 0
        updated = int(row["update_at"] or 0) if "update_at" in columns else created
        result.conversations.append(ImportedConversation(
            title=str(row["title"] or "未命名会话"),
            messages=messages,
            created_at_ms=created or min(m.created_at_ms for m in messages),
            updated_at_ms=updated or max(m.created_at_ms for m in messages),
            source_id=source_id,
            assistant_key=assistant_key,
        ))


def _node_messages(raw: str, select_index, result: ImportedResult) -> list[ImportedMessage]:
    try:
        messages = json.loads(raw or "[]")
    except ValueError:
        return []
    if not isinstance(messages, list) or not messages:
        return []
    try:
        index = int(select_index or 0)
    except (TypeError, ValueError):
        index = 0
    if not 0 <= index < len(messages):
        # 越界通常意味着备份损坏；按第一条分支处理，避免把多个分支
        # 当成连续消息一起导出（会造成重复/错乱的历史）。
        warning = "消息节点的 selectIndex 越界，已按第一条分支导出"
        if warning not in result.warnings:
            result.warnings.append(warning)
        index = 0
    chosen = [messages[index]]
    output = []
    for message in chosen:
        if not isinstance(message, dict):
            continue
        parts = []
        for part in message.get("parts") or []:
            converted = _convert_part(part, result)
            if converted:
                parts.append(converted)
        if not parts:
            continue
        output.append(ImportedMessage(
            role=normalize_role(str(message.get("role") or "")),
            parts=parts,
            created_at_ms=_time_ms(message.get("createdAt")),
        ))
    return output


def _convert_part(part, result: ImportedResult) -> dict | None:
    if not isinstance(part, dict):
        return None
    kind = str(part.get("type") or "").lower()
    short = kind.rsplit(".", 1)[-1].lower()
    if short == "text":
        text = part.get("text")
        return {"type": "text", "text": text, "metadata": None} if isinstance(text, str) else None
    if short == "reasoning":
        text = part.get("reasoning") or part.get("text")
        if not isinstance(text, str):
            return None
        created = _time_ms(part.get("createdAt"))
        finished = _time_ms(part.get("finishedAt")) or created
        from .model import reasoning_part
        return reasoning_part(text, created, finished)
    if short == "notice":
        title = str(part.get("title") or "").strip()
        body = str(part.get("text") or "")
        return {"type": "text", "text": "\n".join(x for x in (title, body) if x),
                "metadata": None}
    if short in ("image", "video", "audio", "document"):
        url = str(part.get("url") or "")
        if url.startswith(("http://", "https://", "data:")):
            if short == "image":
                return {"type": "image", "url": url, "metadata": None}
            default_mime = {
                "video": "video/*",
                "audio": "audio/*",
                "document": "application/octet-stream",
            }[short]
            return {
                "type": "document",
                "url": url,
                "fileName": str(part.get("fileName") or PurePosixPath(url).name
                                or ("video" if short == "video" else
                                    "audio" if short == "audio" else "附件")),
                "mime": str(part.get("mime") or default_mime),
                "metadata": None,
            }
        result.warnings.append("RikkaHub 备份里的本地附件没有导出（文件只在原设备）")
        return None
    if short == "tool":
        outputs = part.get("output") or []
        text = ""
        if isinstance(outputs, list):
            for item in outputs:
                if isinstance(item, dict) and str(item.get("type") or "").lower().endswith("text"):
                    text += str(item.get("text") or "")
        return {
            "type": "tool",
            "toolCallId": str(part.get("toolCallId") or ""),
            "toolName": str(part.get("toolName") or "tool"),
            "input": str(part.get("input") or ""),
            "output": [{"type": "text", "text": text, "metadata": None}] if text else [],
            "approvalState": {"type": "auto"},
            "metadata": None,
        } if part.get("toolName") else None
    return None
