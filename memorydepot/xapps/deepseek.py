"""DeepSeek 历史备份（deepseek_data-*.zip，export_format_version 3）→ 统一中间模型。

结构：
- manifest.json（必须是 ZIP 第一项）
- chat_sessions/<session_id>.json（消息树，parent_id 串成树）
- chat_session_index.json（会话索引）
- chat_sessions/<session_id>_files/...（图片原件，可选）
- user.json（账号信息，导入时忽略）

DeepSeek 的导入要求根消息是 USER、父子角色交替，并按 current_message_id
选择当前分支。这里只读取当前分支，其他分支不导入。
"""

from __future__ import annotations

import json
import re
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from .. import archive
from .model import (
    ImportedConversation,
    ImportedMessage,
    ImportedResult,
    normalize_role,
    reasoning_part,
    text_part,
)

SOURCE = "DeepSeek"
SUPPORTED_VERSION = 3

_TIME_RE = re.compile(
    r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d+))?Z$"
)
_SKIP_FRAGMENTS = {
    "TIP", "CONTENT_RISK", "PARTIAL_FILE_READ", "TOOL_SEARCH", "TOOL_OPEN",
    "TOOL_FIND", "READ_LINK", "TOOL_IMAGE_SEARCH",
}


def is_deepseek(path: Path) -> bool:
    if not zipfile.is_zipfile(path):
        return False
    try:
        with zipfile.ZipFile(path) as zf:
            names = {name.rstrip("/") for name in zf.namelist()}
            if "manifest.json" not in names:
                return False
            manifest = json.loads(archive.read_zip_member(zf, "manifest.json"))
            if not isinstance(manifest, dict) or "export_format_version" not in manifest:
                return False
            if not isinstance(manifest["export_format_version"], int):
                return False
            return (
                "chat_session_index.json" in names
                or any(name.startswith("chat_sessions/") and name.endswith(".json")
                       for name in names)
            )
    except (OSError, ValueError, KeyError, zipfile.BadZipFile):
        return False


def _parse_time(value) -> int:
    if not isinstance(value, str):
        return 0
    match = _TIME_RE.match(value)
    if not match:
        return 0
    try:
        base = datetime.strptime(match.group(1), "%Y-%m-%dT%H:%M:%S")
    except ValueError:
        return 0
    millis = int((match.group(2) or "0")[:3].ljust(3, "0"))
    return int(base.replace(tzinfo=timezone.utc).timestamp() * 1000) + millis


def _session_files(names: set[str]) -> dict[str, str]:
    files = {}
    for name in names:
        if not name.startswith("chat_sessions/") or not name.endswith(".json"):
            continue
        rest = name[len("chat_sessions/"):]
        if "/" in rest or not rest:
            continue
        files[rest[:-5]] = name
    return files


def _selected_messages(session: dict) -> list[dict]:
    messages = [m for m in (session.get("messages") or []) if isinstance(m, dict)]
    by_id: dict[int, dict] = {}
    for message in messages:
        message_id = message.get("id")
        if isinstance(message_id, int) and message_id >= 0:
            by_id[message_id] = message
    if not by_id:
        return []
    current = session.get("current_message_id")
    start = by_id.get(current) if isinstance(current, int) else None
    if start is None:
        start = by_id[max(by_id)]
    selected: list[dict] = []
    seen: set[int] = set()
    node = start
    while node is not None:
        message_id = node.get("id")
        if message_id in seen:
            break
        seen.add(message_id)
        selected.append(node)
        parent = node.get("parent_id")
        node = by_id.get(parent) if isinstance(parent, int) else None
    return list(reversed(selected))


def _parts_from_message(message: dict, timestamp: int,
                        result: ImportedResult) -> list[dict]:
    parts: list[dict] = []
    skipped: set[str] = set()
    for fragment in message.get("fragments") or []:
        if not isinstance(fragment, dict):
            continue
        kind = str(fragment.get("type") or "")
        content = fragment.get("content")
        if kind in ("REQUEST", "RESPONSE", "TEMPLATE_RESPONSE"):
            if isinstance(content, str) and content:
                parts.append(text_part(content))
        elif kind == "THINK":
            if isinstance(content, str) and content:
                parts.append(reasoning_part(content, timestamp, timestamp))
        elif kind == "FILE":
            files = fragment.get("files") or []
            names = [str(item.get("file_name") or "附件")
                     for item in files if isinstance(item, dict)]
            if names:
                parts.append(text_part("附件：" + "、".join(names)))
                result.warnings.append(
                    "DeepSeek 备份里的图片/文件原件未导入（目标应用无法直接引用）")
        elif kind in _SKIP_FRAGMENTS:
            skipped.add(kind)
        elif kind:
            skipped.add(kind)
    if skipped:
        result.warnings.append(
            "DeepSeek 的 " + " / ".join(sorted(skipped)) + " 片段未导入")
    return parts


def _load_session(session: dict, fallback: dict, name: str,
                  result: ImportedResult) -> ImportedConversation | None:
    messages: list[ImportedMessage] = []
    base_time = _parse_time(session.get("inserted_at")) or _parse_time(
        fallback.get("inserted_at"))
    for index, raw in enumerate(_selected_messages(session)):
        role = normalize_role(str(raw.get("role") or ""))
        timestamp = _parse_time(raw.get("inserted_at"))
        if not timestamp:
            timestamp = base_time + index * 1000
        parts = _parts_from_message(raw, timestamp, result)
        if not parts:
            continue
        messages.append(ImportedMessage(role=role, parts=parts,
                                        created_at_ms=timestamp))
    if not messages:
        result.warnings.append(f"{name} 没有可导入的消息，已跳过")
        return None
    created = (base_time or messages[0].created_at_ms
               or min(m.created_at_ms for m in messages)
               or int(datetime.now(timezone.utc).timestamp() * 1000))
    updated = (_parse_time(session.get("updated_at"))
               or _parse_time(fallback.get("updated_at"))
               or max(m.created_at_ms for m in messages))
    title = session.get("title")
    if not isinstance(title, str) or not title:
        title = fallback.get("title")
    if not isinstance(title, str) or not title:
        title = "未命名会话"
    return ImportedConversation(
        title=title,
        messages=messages,
        created_at_ms=created,
        updated_at_ms=max(created, updated),
        source_id=str(session.get("id") or fallback.get("id") or ""),
    )


def load(path: Path) -> ImportedResult:
    result = ImportedResult(source=SOURCE, source_name=Path(path).name)
    with zipfile.ZipFile(path) as zf:
        try:
            manifest = json.loads(archive.read_zip_member(zf, "manifest.json"))
        except (KeyError, ValueError):
            manifest = {}
        if not isinstance(manifest, dict):
            raise ValueError("DeepSeek 备份的 manifest.json 格式错误")
        version = manifest.get("export_format_version")
        if version != SUPPORTED_VERSION:
            raise ValueError(
                f"DeepSeek 备份格式版本 {version!r} 暂不支持，只支持 "
                f"export_format_version {SUPPORTED_VERSION}")
        names = {name.rstrip("/") for name in zf.namelist()}
        files = _session_files(names)
        index = []
        if "chat_session_index.json" in names:
            try:
                payload = json.loads(archive.read_zip_member(zf, "chat_session_index.json"))
                if isinstance(payload, list):
                    index = [item for item in payload if isinstance(item, dict)]
            except ValueError as exc:
                result.warnings.append(f"chat_session_index.json 解析失败：{exc}")
        order: list[tuple[str, str]] = []
        seen: set[str] = set()
        for item in index:
            session_id = str(item.get("id") or "")
            if session_id and session_id in files and session_id not in seen:
                order.append((session_id, files[session_id]))
                seen.add(session_id)
        for session_id, name in files.items():
            if session_id not in seen:
                order.append((session_id, name))
        for session_id, name in order:
            try:
                session = json.loads(archive.read_zip_member(zf, name))
            except (KeyError, ValueError) as exc:
                result.warnings.append(f"{name} 解析失败：{exc}")
                continue
            if not isinstance(session, dict):
                result.warnings.append(f"{name} 不是会话对象，已跳过")
                continue
            fallback = next(
                (item for item in index if str(item.get("id") or "") == session_id), {})
            conversation = _load_session(session, fallback, name, result)
            if conversation:
                result.conversations.append(conversation)
    if not result.conversations:
        raise ValueError("DeepSeek 备份里没有可导入的聊天记录")
    result.notes.append(
        "DeepSeek 备份只包含聊天记录，不含供应商/API Key，供应商未导入")
    return result
