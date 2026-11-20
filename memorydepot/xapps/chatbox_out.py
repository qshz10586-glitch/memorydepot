"""统一中间模型 → Chatbox V2 备份 ZIP（Chatbox 和 Kelivo 都原生支持）。

V2 容器：manifest.json + settings.json + sessions/<id>/session.json。
manifest 为每个会话/配置文件记录 path、size、SHA-256，Chatbox/Kelivo 导入时会校验。
"""

from __future__ import annotations

import hashlib
import json
import time
import uuid
import zipfile
from pathlib import Path
from urllib.parse import quote

from .. import __version__
from ..atomic import atomic_output
from .model import ImportedResult

SOURCE = "Chatbox"


def _stamp() -> str:
    return time.strftime("%Y%m%d_%H%M%S")


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime())


def _session_path(session_id: str) -> str:
    encoded = quote(session_id, safe="")
    for char in ".!'()*":
        encoded = encoded.replace(char, f"%{ord(char):02X}")
    if not encoded or len(encoded) > 200:
        raise ValueError("会话 id 太长，无法生成备份文件名")
    return f"sessions/{encoded}/session.json"


def _part_to_chatbox(part: dict) -> dict | None:
    kind = part.get("type")
    if kind == "text":
        text = part.get("text")
        return {"type": "text", "text": text} if isinstance(text, str) else None
    if kind == "reasoning":
        text = part.get("reasoning")
        return {"type": "reasoning", "text": text} if isinstance(text, str) else None
    if kind == "image":
        url = part.get("url")
        if isinstance(url, str) and url.startswith(("http://", "https://", "data:")):
            return {"type": "image", "url": url}
        return None
    if kind == "document":
        url = part.get("url") or ""
        name = part.get("fileName") or "附件"
        if isinstance(url, str) and url.startswith(("http://", "https://")):
            return {"type": "text", "text": f"[{name}]({url})"}
        return None
    if kind == "tool":
        tool_name = part.get("toolName") or "tool"
        outputs = part.get("output") or []
        text = "\n".join(
            str(item.get("text") or "") for item in outputs
            if isinstance(item, dict) and item.get("type") == "text")
        label = f"[工具 {tool_name}]"
        return {"type": "text", "text": label + ("\n" + text if text else "")}
    return None


def _message_to_chatbox(message) -> dict | None:
    parts = [p for p in (_part_to_chatbox(part) for part in message.parts) if p]
    if not parts:
        return None
    role = message.role if message.role in ("user", "assistant", "system", "tool") else "assistant"
    return {
        "id": str(uuid.uuid4()),
        "role": role,
        "timestamp": int(message.created_at_ms or 0),
        "contentParts": parts,
    }


def _provider_settings(imported: ImportedResult) -> dict:
    providers: dict[str, dict] = {}
    custom: list[dict] = []
    warned: set[str] = set()
    builtin = {"openai": "openai", "google": "gemini", "claude": "claude"}
    for index, item in enumerate(imported.providers):
        if not item.api_key and not item.models:
            continue
        key = builtin.get(item.kind)
        if key is None:
            key = f"custom-provider-{index}"
            custom.append({
                "id": key,
                "name": item.name or f"Custom {index + 1}",
                "isCustom": True,
                "type": "gemini" if item.kind == "google"
                        else "claude" if item.kind == "claude" else "openai",
            })
        elif key in providers and key not in warned:
            # Chatbox 的内置供应商每种只有一个槽位，多个同类只能保留最后一个。
            warned.add(key)
            imported.warnings.append(
                f"来源里有多个 {item.kind} 供应商，Chatbox 内置槽位只保留最后一个；"
                "其余同类供应商的密钥未导出"
            )
        models = [{"modelId": model} for model in item.models if model]
        entry = {"apiKey": item.api_key or "", "models": models}
        if item.base_url:
            entry["apiHost"] = item.base_url
        if item.chat_path:
            entry["apiPath"] = item.chat_path
        providers[key] = entry
    settings: dict = {"providers": providers}
    if custom:
        settings["customProviders"] = custom
    return settings


def _descriptor(path: str, data: bytes) -> dict:
    return {
        "path": path,
        "size": len(data),
        "checksum": {
            "algorithm": "sha256",
            "value": hashlib.sha256(data).hexdigest(),
        },
    }


def write(imported: ImportedResult, out_path: Path, progress=None,
          target: str = "chatbox", app_version: str | None = None) -> Path:
    def tick(pct, label):
        if progress:
            try:
                progress(pct, label)
            except Exception:
                pass

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tick(10, "整理会话")
    conversations = [c for c in imported.conversations if c.messages]
    if not conversations:
        raise ValueError("没有可导出的聊天记录")

    sessions: list[tuple[str, bytes, dict]] = []
    skipped_messages = 0
    for index, conversation in enumerate(conversations):
        session_id = str(uuid.uuid4())
        messages = []
        for message in conversation.messages:
            converted = _message_to_chatbox(message)
            if converted:
                messages.append(converted)
            else:
                skipped_messages += 1
        if not messages:
            continue
        created = int(conversation.created_at_ms or messages[0]["timestamp"] or 0)
        session = {
            "id": session_id,
            "name": conversation.title or "未命名会话",
            "type": "chat",
            "starred": False,
            "hidden": False,
            "messages": messages,
            "settings": {},
        }
        meta = {
            "id": session_id,
            "name": conversation.title or "未命名会话",
            "type": "chat",
            "starred": False,
            "hidden": False,
            "sortOrder": index,
            "createdAt": created,
        }
        path = _session_path(session_id)
        sessions.append((path, json.dumps(session, ensure_ascii=False).encode("utf-8"), meta))
        if (index + 1) % 20 == 0:
            tick(10 + 70 * (index + 1) / len(conversations), "整理会话")

    settings_obj = _provider_settings(imported)
    provider_count = len(settings_obj.get("providers", {}))
    include_settings = provider_count > 0
    settings_bytes = (json.dumps(settings_obj, ensure_ascii=False)
                      .encode("utf-8") if include_settings else b"")
    settings_desc = _descriptor("settings.json", settings_bytes) if include_settings else None

    export_items = ["conversations"]
    if include_settings:
        export_items.append("setting")
        if any(item.api_key for item in imported.providers):
            export_items.append("key")

    manifest = {
        "format": "chatbox-backup",
        "formatVersion": 2,
        "exportedAt": _now(),
        "application": {
            "name": "Chatbox",
            "version": __version__,
            "platform": "android",
        },
        "exportItems": export_items,
        "data": ({"settings": settings_desc} if settings_desc else {}),
        "sessions": [
            {**_descriptor(path, data), "id": meta["id"],
             "meta": meta, "resourceIds": []}
            for path, data, meta in sessions
        ],
        "resources": [],
        "warnings": [],
        "stats": {
            "sessionCount": len(sessions),
            "resourceCount": 0,
            "deduplicatedResourceCount": 0,
            "warningCount": 0,
        },
    }
    tick(85, "写入备份包")
    with atomic_output(out_path) as tmp_path:
        with zipfile.ZipFile(tmp_path, "w", zipfile.ZIP_DEFLATED) as zf:
            if include_settings:
                zf.writestr("settings.json", settings_bytes)
            for path, data, _meta in sessions:
                zf.writestr(path, data)
            zf.writestr("manifest.json",
                        json.dumps(manifest, ensure_ascii=False).encode("utf-8"))
    if include_settings:
        imported.notes.append(
            f"导出到 Chatbox V2 备份：{len(sessions)} 个会话、{provider_count} 个供应商")
        imported.notes.append(
            "导入会替换目标应用里的同名设置和凭据，导入前建议先在目标应用里备份一次")
    else:
        imported.notes.append(
            f"导出到 Chatbox V2 备份：{len(sessions)} 个会话（没有可导出的供应商，未写入设置）")
    if skipped_messages:
        imported.notes.append(f"{skipped_messages} 条空消息已跳过")
    if imported.assistants:
        imported.notes.append("Chatbox 格式不带 Copilot/助手列表，助手信息未导出")
    target_name = "Kelivo" if target == "kelivo" else "Chatbox"
    version_note = f"（目标 {target_name} {app_version}）" if app_version else ""
    imported.notes.append(
        f"在 Chatbox 的「数据与备份 → 导入备份」里选择该 ZIP{version_note}；"
        if target != "kelivo" else
        f"在 Kelivo 的「备份与恢复 → Import from Chatbox」里选择该 ZIP{version_note}"
        "（选 Merge 可保留本地数据）")
    tick(100, "完成")
    return out_path


def default_output_name(target: str = "chatbox") -> str:
    prefix = "memorydepot_to_kelivo" if target == "kelivo" else "memorydepot_to_chatbox"
    return f"{prefix}_{_stamp()}.zip"
