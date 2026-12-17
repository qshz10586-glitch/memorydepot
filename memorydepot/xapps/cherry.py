"""Cherry Studio 备份 → 统一中间模型。

支持两种桌面备份：

- v2 / 备份格式 7（Cherry Studio 2.x）：ZIP 内是 ``Data/cherrystudio.sqlite``，
  聊天记录在 assistant / topic / message 表，message.data 是 AI SDK UIMessage parts。
- v1 旧格式：ZIP 或 JSON 内是 ``data.json``，聊天记录在 indexedDB.topics /
  message_blocks，助手和供应商在 localStorage["persist:cherry-studio"]。

只读取，不修改原备份。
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
    document_part,
    image_part,
    normalize_role,
    reasoning_part,
    text_part,
)

SOURCE = "Cherry Studio"

_CHERRY_TABLES = {"assistant", "topic", "message"}


def _zip_names(path: Path) -> list[str]:
    try:
        with zipfile.ZipFile(path) as zf:
            return zf.namelist()
    except (OSError, zipfile.BadZipFile):
        return []


def is_cherry(path: Path) -> bool:
    if zipfile.is_zipfile(path):
        names = _zip_names(path)
        if any(name.rstrip("/").endswith("Data/cherrystudio.sqlite") for name in names):
            return True
        if "data.json" in names:
            return _is_legacy_json_bytes(_read_zip_member(path, "data.json"))
        return False
    if _is_cherry_db(path):
        return True
    # 网页上传会把文件统一命名成 backup.zip，不能只靠 .json 后缀判断旧版 data.json。
    try:
        if _looks_like_json(path):
            return _is_legacy_json(path.read_bytes())
    except OSError:
        return False
    return False


def _looks_like_json(path: Path) -> bool:
    try:
        with open(path, "rb") as handle:
            head = handle.read(64).lstrip()
    except OSError:
        return False
    return head.startswith(b"{")


def _read_zip_member(path: Path, member: str) -> bytes:
    try:
        with zipfile.ZipFile(path) as zf:
            return archive.read_zip_member(zf, member)
    except (OSError, KeyError, zipfile.BadZipFile):
        return b""


def _is_legacy_json_bytes(raw: bytes) -> bool:
    try:
        data = json.loads(raw)
    except ValueError:
        return False
    return _legacy_shape(data)


def _is_legacy_json(raw: bytes) -> bool:
    return _is_legacy_json_bytes(raw)


def _legacy_shape(data) -> bool:
    return (
        isinstance(data, dict)
        and isinstance(data.get("localStorage"), dict)
        and isinstance(data.get("indexedDB"), dict)
    )


def _is_cherry_db(path: Path) -> bool:
    try:
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            names = {row[0] for row in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
        finally:
            con.close()
        return _CHERRY_TABLES.issubset(names)
    except sqlite3.Error:
        return False


def load(path: Path) -> ImportedResult:
    path = Path(path)
    result = ImportedResult(source=SOURCE, source_name=path.name)
    if zipfile.is_zipfile(path):
        names = _zip_names(path)
        db_member = next(
            (name for name in names if name.rstrip("/").endswith("Data/cherrystudio.sqlite")),
            None,
        )
        if db_member:
            with tempfile.TemporaryDirectory(prefix="cherry-") as tmp:
                database = Path(tmp) / "cherrystudio.sqlite"
                database.write_bytes(_read_zip_member(path, db_member))
                _read_database(database, result)
            return result
        if "data.json" in names:
            _read_legacy(_read_zip_member(path, "data.json"), result)
            return result
        raise ValueError("Cherry Studio 备份里找不到 Data/cherrystudio.sqlite")
    if _is_cherry_db(path):
        _read_database(path, result)
        return result
    if path.suffix.lower() == ".json" or _looks_like_json(path):
        _read_legacy(path.read_bytes(), result)
        return result
    raise ValueError("这不是 Cherry Studio 的备份")


# ---------------------------------------------------------------------------
# v2：SQLite
# ---------------------------------------------------------------------------


def _read_database(db_path: Path, result: ImportedResult) -> None:
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        tables = {row[0] for row in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        if not _CHERRY_TABLES.issubset(tables):
            raise ValueError("Cherry Studio 数据库缺少 assistant/topic/message")

        assistants: dict[str, sqlite3.Row] = {}
        if "assistant" in tables:
            for row in con.execute(
                "SELECT * FROM assistant WHERE deleted_at IS NULL"
            ):
                assistants[str(row["id"])] = row
                result.assistants.append(ImportedAssistant(
                    key=str(row["id"]),
                    name=str(row["name"] or "助手"),
                    system_prompt=str(row["prompt"] or ""),
                ))

        messages_by_topic: dict[str, list[sqlite3.Row]] = {}
        for row in con.execute(
            "SELECT * FROM message WHERE deleted_at IS NULL "
            "ORDER BY created_at ASC, id ASC"
        ):
            messages_by_topic.setdefault(str(row["topic_id"]), []).append(row)

        for topic in con.execute(
            "SELECT * FROM topic WHERE deleted_at IS NULL ORDER BY updated_at DESC"
        ).fetchall():
            topic_id = str(topic["id"])
            rows = messages_by_topic.get(topic_id, [])
            if not rows:
                continue
            selected = _select_branch(rows, topic["active_node_id"])
            messages: list[ImportedMessage] = []
            for row in selected:
                role = str(row["role"] or "")
                if role == "root":
                    continue
                parts = _parts_from_data(row["data"], result)
                if not parts:
                    continue
                messages.append(ImportedMessage(
                    role=normalize_role(role),
                    parts=parts,
                    created_at_ms=int(row["created_at"] or 0),
                ))
            if not messages:
                continue
            created = int(topic["created_at"] or 0)
            updated = int(topic["updated_at"] or topic["last_activity_at"] or created)
            result.conversations.append(ImportedConversation(
                title=str(topic["name"] or "").strip() or "未命名会话",
                messages=messages,
                created_at_ms=created,
                updated_at_ms=updated,
                source_id=topic_id,
                assistant_key=str(topic["assistant_id"] or ""),
            ))

        _providers_from_db(con, tables, result)
    finally:
        con.close()


def _select_branch(rows: list[sqlite3.Row], active_node_id) -> list[sqlite3.Row]:
    """按 active_node_id 从叶子往上取当前分支；没有就按时间顺序全部取。"""
    by_id = {str(row["id"]): row for row in rows}
    leaf = str(active_node_id or "")
    if leaf and leaf in by_id:
        path: list[sqlite3.Row] = []
        seen: set[str] = set()
        current = leaf
        while current and current in by_id and current not in seen:
            seen.add(current)
            path.append(by_id[current])
            current = str(by_id[current]["parent_id"] or "")
        if path:
            path.reverse()
            return path
    return rows


def _parts_from_data(raw, result: ImportedResult) -> list[dict]:
    try:
        data = json.loads(raw) if isinstance(raw, str) else raw
    except ValueError:
        return []
    if not isinstance(data, dict):
        return []
    parts = data.get("parts")
    if not isinstance(parts, list):
        return []
    out: list[dict] = []
    created = int(data.get("createdAt") or 0)
    for part in parts:
        if not isinstance(part, dict):
            continue
        kind = str(part.get("type") or "")
        if kind == "text":
            text = part.get("text")
            if isinstance(text, str) and text:
                out.append(text_part(text))
        elif kind == "reasoning":
            text = part.get("text") or part.get("reasoning")
            if isinstance(text, str) and text:
                out.append(reasoning_part(text, created))
        elif kind == "file":
            url = str(part.get("url") or part.get("data") or "")
            media = str(part.get("mediaType") or part.get("mimeType") or "")
            name = str(part.get("filename") or part.get("name") or "附件")
            if url.startswith(("http://", "https://", "data:")):
                if media.startswith("image/") or _looks_like_image(name, url):
                    out.append(image_part(url))
                else:
                    out.append(document_part(url, name, media or "application/octet-stream"))
            else:
                result.warnings.append("Cherry Studio 的本地附件未导入（路径只在原设备有效）")
        elif kind.startswith("tool") or kind == "dynamic-tool":
            tool_name = str(part.get("toolName") or kind)
            text = _tool_text(part)
            out.append(text_part(f"[工具 {tool_name}]" + (f"\n{text}" if text else "")))
        elif kind == "data-error":
            message = part.get("data") or {}
            if isinstance(message, dict):
                message = message.get("message") or message.get("content") or ""
            if message:
                out.append(text_part(f"[错误] {message}"))
    return out


def _tool_text(part: dict) -> str:
    for key in ("output", "result", "errorText"):
        value = part.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
        if isinstance(value, list):
            texts = [str(item.get("text") or "") for item in value if isinstance(item, dict)]
            joined = "\n".join(text for text in texts if text).strip()
            if joined:
                return joined
    return ""


def _looks_like_image(name: str, url: str) -> bool:
    lower = f"{name} {url}".lower()
    return any(ext in lower for ext in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"))


def _providers_from_db(con: sqlite3.Connection, tables: set[str],
                       result: ImportedResult) -> None:
    if "user_provider" not in tables:
        return
    models_by_provider: dict[str, list[str]] = {}
    if "user_model" in tables:
        for row in con.execute(
            "SELECT provider_id, model_id, capabilities, is_enabled FROM user_model"
        ):
            if not int(row["is_enabled"] or 0):
                continue
            caps = str(row["capabilities"] or "")
            if "embedding" in caps or "rerank" in caps:
                continue
            models_by_provider.setdefault(str(row["provider_id"]), []).append(
                str(row["model_id"]))
    for row in con.execute("SELECT * FROM user_provider"):
        keys = _api_keys(row["api_keys"])
        if not keys:
            continue
        provider_id = str(row["provider_id"] or "")
        hint = f"{provider_id} {row['preset_provider_id'] or ''} {row['name'] or ''}".lower()
        if any(word in hint for word in ("anthropic", "claude")):
            kind = "claude"
        elif any(word in hint for word in ("gemini", "google")):
            kind = "google"
        else:
            kind = "openai"
        base_url = _base_url(row["endpoint_configs"], kind)
        models = models_by_provider.get(provider_id, [])
        result.providers.append(ImportedProvider(
            kind=kind,
            name=str(row["name"] or provider_id),
            base_url=base_url,
            api_key=keys[0],
            models=models,
        ))


def _api_keys(raw) -> list[str]:
    try:
        data = json.loads(raw) if isinstance(raw, str) else raw
    except ValueError:
        return []
    if not isinstance(data, list):
        return []
    keys: list[str] = []
    for item in data:
        if isinstance(item, dict):
            key = str(item.get("key") or "").strip()
            if key and bool(item.get("isEnabled", True)):
                keys.append(key)
    return keys


def _base_url(raw, kind: str) -> str:
    try:
        data = json.loads(raw) if isinstance(raw, str) else raw
    except ValueError:
        return ""
    if not isinstance(data, dict):
        return ""
    preferred = {
        "openai": ("openai-chat-completions", "openai-responses", "openai"),
        "claude": ("anthropic-messages", "anthropic", "claude"),
        "google": ("google-generate-content", "gemini", "google"),
    }.get(kind, ())
    for key in preferred:
        entry = data.get(key)
        if isinstance(entry, dict) and entry.get("baseUrl"):
            return str(entry["baseUrl"])
    for entry in data.values():
        if isinstance(entry, dict) and entry.get("baseUrl"):
            return str(entry["baseUrl"])
    return ""


# ---------------------------------------------------------------------------
# v1：data.json（localStorage + indexedDB）
# ---------------------------------------------------------------------------


def _read_legacy(raw: bytes, result: ImportedResult) -> None:
    try:
        root = json.loads(raw)
    except ValueError as exc:
        raise ValueError("Cherry Studio 的 data.json 无法解析") from exc
    if not _legacy_shape(root):
        raise ValueError("data.json 不是 Cherry Studio 的旧备份")

    persist = _json_maybe(root["localStorage"].get("persist:cherry-studio"))
    assistants_slice = _json_maybe(persist.get("assistants")) if isinstance(persist, dict) else {}
    llm_slice = _json_maybe(persist.get("llm")) if isinstance(persist, dict) else {}
    assistants = assistants_slice.get("assistants") if isinstance(assistants_slice, dict) else []
    if not isinstance(assistants, list):
        assistants = []

    topic_meta: dict[str, dict] = {}
    for assistant in assistants:
        if not isinstance(assistant, dict):
            continue
        result.assistants.append(ImportedAssistant(
            key=str(assistant.get("id") or ""),
            name=str(assistant.get("name") or "助手"),
            system_prompt=str(assistant.get("prompt") or ""),
        ))
        topics = assistant.get("topics")
        if not isinstance(topics, list):
            continue
        for topic in topics:
            if not isinstance(topic, dict) or not topic.get("id"):
                continue
            meta = dict(topic)
            meta["assistantId"] = str(assistant.get("id") or meta.get("assistantId") or "")
            topic_meta[str(topic["id"])] = meta

    indexed = root.get("indexedDB") or {}
    topics = indexed.get("topics") if isinstance(indexed, dict) else []
    blocks = indexed.get("message_blocks") if isinstance(indexed, dict) else []
    if not isinstance(topics, list):
        topics = []
    block_text = _legacy_blocks(blocks if isinstance(blocks, list) else [])

    for entry in topics:
        if not isinstance(entry, dict):
            continue
        topic_id = str(entry.get("id") or "")
        if not topic_id:
            continue
        raw_messages = entry.get("messages")
        if not isinstance(raw_messages, list):
            continue
        meta = topic_meta.get(topic_id, {})
        messages: list[ImportedMessage] = []
        for item in raw_messages:
            if not isinstance(item, dict):
                continue
            message_id = str(item.get("id") or "")
            content = item.get("content")
            text = content if isinstance(content, str) else ""
            if not text.strip():
                text = block_text.get(message_id, "")
            if not text.strip():
                continue
            created = _parse_ms(item.get("createdAt"))
            messages.append(ImportedMessage(
                role=normalize_role(str(item.get("role") or "user")),
                parts=[text_part(text)],
                created_at_ms=created,
            ))
        if not messages:
            continue
        created_ms = _parse_ms(meta.get("createdAt")) or messages[0].created_at_ms
        updated_ms = _parse_ms(meta.get("updatedAt")) or messages[-1].created_at_ms
        result.conversations.append(ImportedConversation(
            title=str(meta.get("name") or "").strip() or "未命名会话",
            messages=messages,
            created_at_ms=created_ms,
            updated_at_ms=updated_ms,
            source_id=topic_id,
            assistant_key=str(meta.get("assistantId") or ""),
        ))

    providers = llm_slice.get("providers") if isinstance(llm_slice, dict) else []
    if isinstance(providers, list):
        for item in providers:
            if not isinstance(item, dict):
                continue
            api_key = str(item.get("apiKey") or "").strip()
            models = [str(m.get("id") or "") for m in item.get("models") or []
                      if isinstance(m, dict) and m.get("id")]
            if not api_key and not models:
                continue
            raw_type = str(item.get("type") or "").lower()
            if "anthropic" in raw_type or "claude" in raw_type:
                kind = "claude"
            elif "gemini" in raw_type or "google" in raw_type:
                kind = "google"
            else:
                kind = "openai"
            result.providers.append(ImportedProvider(
                kind=kind,
                name=str(item.get("name") or item.get("id") or "导入的供应商"),
                base_url=str(item.get("apiHost") or ""),
                api_key=api_key,
                models=models,
            ))


def _json_maybe(value):
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            return {}
    return value if isinstance(value, dict) else {}


def _legacy_blocks(blocks: list) -> dict[str, str]:
    texts: dict[str, str] = {}
    for block in blocks:
        if not isinstance(block, dict):
            continue
        message_id = str(block.get("messageId") or "")
        if not message_id:
            continue
        kind = str(block.get("type") or "")
        content = str(block.get("content") or "")
        if not content:
            continue
        if kind == "code":
            content = f"```{block.get('language') or ''}\n{content}\n```"
        elif kind == "thinking":
            content = f"<think>\n{content}\n</think>"
        elif kind == "error":
            content = "> Error\n> " + content.replace("\n", "\n> ")
        previous = texts.get(message_id)
        texts[message_id] = f"{previous}\n{content}" if previous else content
    return texts


def _parse_ms(value) -> int:
    if isinstance(value, (int, float)):
        return int(value)
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return 0
        if text.isdigit():
            return int(text)
        try:
            from datetime import datetime
            return int(datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp() * 1000)
        except ValueError:
            return 0
    return 0
