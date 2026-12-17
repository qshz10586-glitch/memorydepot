"""Chatbox 备份/导出 → 统一中间模型。

支持：
- V1 单文件 JSON（chat-sessions-list + session:<id>）
- V2 ZIP（sessions/<dir>/session.json）
- V3 ZIP（sessions/*.jsonl 行记录）
供应商从 settings.json / V1 的 settings 对象里尽力提取。
"""

from __future__ import annotations

import json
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
    tool_part,
)

SOURCE = "Chatbox"

DEFAULT_BASE_URLS = {
    "openai": "https://api.openai.com/v1",
    "openai-responses": "https://api.openai.com/v1",
    "azure": "",
    "deepseek": "https://api.deepseek.com",
    "moonshot": "https://api.moonshot.cn/v1",
    "siliconflow": "https://api.siliconflow.cn/v1",
    "groq": "https://api.groq.com/openai/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "ollama": "http://localhost:11434/v1",
    "lm-studio": "http://localhost:1234/v1",
    "perplexity": "https://api.perplexity.ai",
    "xai": "https://api.x.ai/v1",
    "chatglm-6b": "https://open.bigmodel.cn/api/paas/v4",
    "qwen": "https://dashscope.aliyuncs.com/compatible-mode/v1",
    "minimax": "https://api.minimax.chat/v1",
    "volcengine": "https://ark.cn-beijing.volces.com/api/v3",
    "mistral-ai": "https://api.mistral.ai/v1",
    "tencent-hunyuan": "https://api.hunyuan.cloud.tencent.com/v1",
}


def is_chatbox(path: Path) -> bool:
    if zipfile.is_zipfile(path):
        try:
            with zipfile.ZipFile(path) as zf:
                names = zf.namelist()
                if "manifest.json" not in names:
                    return False
                manifest = json.loads(archive.read_zip_member(zf, "manifest.json"))
            return manifest.get("format") == "chatbox-backup"
        except (OSError, ValueError, KeyError, zipfile.BadZipFile):
            return False
    try:
        with Path(path).open("r", encoding="utf-8-sig", errors="replace") as handle:
            head = handle.read(8192)
    except OSError:
        return False
    return (
        "chat-sessions-list" in head
        or '"session:' in head
        or ('"configVersion"' in head and '"messages"' in head)
    )


def load(path: Path) -> ImportedResult:
    result = ImportedResult(source=SOURCE, source_name=Path(path).name)
    if zipfile.is_zipfile(path):
        _load_zip(Path(path), result)
    else:
        payload = json.loads(Path(path).read_text(encoding="utf-8-sig"))
        _load_v1(payload, result)
    _fallback_times(result)
    return result


def _load_v1(payload: dict, result: ImportedResult) -> None:
    meta = {
        item.get("id"): item
        for item in payload.get("chat-sessions-list", [])
        if isinstance(item, dict) and item.get("id")
    }
    settings = payload.get("settings") if isinstance(payload.get("settings"), dict) else {}
    result.providers.extend(_providers_from_settings(settings, result))
    _assistants_from_copilots(settings.get("myCopilots"), result)
    for key, value in payload.items():
        if not key.startswith("session:") or not isinstance(value, dict):
            continue
        session_id = value.get("id") or key.split(":", 1)[1]
        info = meta.get(session_id, {})
        conversation = _conversation_from_session(value, session_id, info, result)
        if conversation:
            result.conversations.append(conversation)


def _load_zip(path: Path, result: ImportedResult) -> None:
    with zipfile.ZipFile(path) as zf:
        names = zf.namelist()
        try:
            manifest = json.loads(archive.read_zip_member(zf, "manifest.json"))
        except (KeyError, ValueError):
            manifest = {}
        version = manifest.get("formatVersion")
        settings = {}
        for candidate in ("settings.json",):
            if candidate in names:
                try:
                    settings = json.loads(archive.read_zip_member(zf, candidate))
                except ValueError:
                    pass
        if isinstance(settings, dict):
            result.providers.extend(_providers_from_settings(settings, result))
        if "copilots.json" in names:
            try:
                _assistants_from_copilots(json.loads(archive.read_zip_member(zf, "copilots.json")), result)
            except ValueError:
                result.warnings.append("copilots.json 解析失败，助手信息未导入")
        if "credentials.json" in names:
            try:
                credentials = json.loads(archive.read_zip_member(zf, "credentials.json"))
            except ValueError:
                credentials = None
            if isinstance(credentials, dict):
                _merge_credentials(result.providers, credentials)

        session_files = [
            name for name in names
            if name.startswith("sessions/") and name.endswith((".json", ".jsonl"))
        ]
        for name in session_files:
            try:
                raw = archive.read_zip_member(zf, name)
            except KeyError:
                continue
            if name.endswith(".jsonl"):
                _load_v3_session(raw, name, result)
            else:
                try:
                    payload = json.loads(raw)
                except ValueError as exc:
                    result.warnings.append(f"{name} 解析失败：{exc}")
                    continue
                conversation = _conversation_from_session(payload, payload.get("id", ""), {}, result)
                if conversation:
                    result.conversations.append(conversation)


def _load_v3_session(raw: bytes, name: str, result: ImportedResult) -> None:
    session = None
    rows: dict[str, dict] = {}
    order: list[str] = []
    for line in raw.decode("utf-8", "replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if record.get("type") == "session" and isinstance(record.get("session"), dict):
            session = record["session"]
        elif record.get("type") == "message" and isinstance(record.get("message"), dict):
            row = record["message"]
            message_id = row.get("messageId")
            if message_id:
                rows[message_id] = row
                order.append(message_id)
    if not session:
        return
    selected = _selected_rows(rows, order, str(session.get("activeThreadId") or "") or None)
    messages = []
    for row in selected:
        message = row.get("message")
        if not isinstance(message, dict):
            continue
        if row.get("kind") == "summary":
            continue
        converted = _message_from_chatbox(message, row.get("createdAt"), result)
        if converted:
            messages.append(converted)
    if not messages:
        return
    result.conversations.append(
        ImportedConversation(
            title=str(session.get("name") or "未命名会话"),
            messages=messages,
            created_at_ms=int(messages[0].created_at_ms or 0),
            updated_at_ms=int(messages[-1].created_at_ms or 0),
            source_id=str(session.get("id") or ""),
            assistant_key=str(session.get("copilotId") or ""),
        )
    )


def _selected_rows(rows: dict[str, dict], order: list[str],
                   active_thread_id: str | None = None) -> list[dict]:
    """按 activeChildId 走当前选中的分支；V3 优先使用 session.activeThreadId。"""
    if not rows:
        return []
    threads: dict[str, list[dict]] = {}
    for message_id in order:
        row = rows[message_id]
        threads.setdefault(str(row.get("threadId") or ""), []).append(row)
    active_thread = None
    if active_thread_id and active_thread_id in threads:
        active_thread = active_thread_id
    else:
        for thread_id, items in threads.items():
            if any(item.get("parentMessageId") is None for item in items):
                active_thread = thread_id
                break
    if active_thread is None:
        return [rows[key] for key in order]
    by_id = {str(row.get("messageId")): row for row in threads[active_thread]}
    roots = [row for row in threads[active_thread] if row.get("parentMessageId") is None]
    if not roots:
        return [rows[key] for key in order]
    current = roots[0]
    selected = []
    seen = set()
    while current is not None:
        message_id = str(current.get("messageId"))
        if message_id in seen:
            break
        seen.add(message_id)
        selected.append(current)
        child_id = current.get("activeChildId")
        current = by_id.get(str(child_id)) if child_id else None
    return selected or [rows[key] for key in order]


def _conversation_from_session(session: dict, session_id: str,
                               info: dict, result: ImportedResult) -> ImportedConversation | None:
    raw_messages = session.get("messages")
    if not isinstance(raw_messages, list):
        return None
    messages = []
    for raw in raw_messages:
        if not isinstance(raw, dict):
            continue
        message = _message_from_chatbox(raw, raw.get("timestamp"), result)
        if message:
            messages.append(message)
    if not messages:
        return None
    created = int(info.get("createdAt") or messages[0].created_at_ms or 0)
    updated = max(int(m.created_at_ms or 0) for m in messages) or created
    return ImportedConversation(
        title=str(session.get("name") or info.get("name") or "未命名会话"),
        messages=messages,
        created_at_ms=created,
        updated_at_ms=updated,
        source_id=str(session.get("id") or session_id),
        assistant_key=str(session.get("copilotId") or ""),
    )


def _message_from_chatbox(raw: dict, timestamp, result: ImportedResult) -> ImportedMessage | None:
    role = normalize_role(str(raw.get("role") or ""))
    parts = []
    content_parts = raw.get("contentParts")
    if not isinstance(content_parts, list):
        content_parts = []
        content = raw.get("content")
        if isinstance(content, str) and content:
            content_parts.append({"type": "text", "text": content})
    for part in content_parts:
        if not isinstance(part, dict):
            continue
        kind = part.get("type")
        if kind == "text":
            text = part.get("text")
            if isinstance(text, str) and text:
                parts.append(text_part(text))
        elif kind == "reasoning":
            text = part.get("text")
            if isinstance(text, str) and text:
                parts.append(reasoning_part(text, int(raw.get("timestamp") or 0)))
        elif kind == "image":
            url = part.get("url")
            if isinstance(url, str) and url.startswith(("http://", "https://", "data:")):
                parts.append(image_part(url))
            else:
                result.warnings.append("Chatbox 本地图片附件未导入（需要原应用的文件存储）")
        elif kind == "tool-call":
            args = part.get("args")
            tool_input = json.dumps(args, ensure_ascii=False) if isinstance(args, (dict, list)) else str(args or "")
            outputs = []
            if part.get("result") is not None:
                result_text = part.get("result")
                if not isinstance(result_text, str):
                    result_text = json.dumps(result_text, ensure_ascii=False)
                outputs.append(text_part(result_text))
            parts.append(tool_part(
                str(part.get("toolCallId") or ""),
                str(part.get("toolName") or "tool"),
                tool_input,
                outputs,
            ))
    # Chatbox 旧版导出会把远程图片投影到消息顶层 pictures（[{url}]），
    # 没有对应 contentParts 时也要读出来，否则只有图片的消息会整条丢失。
    pictures = raw.get("pictures")
    if isinstance(pictures, list):
        for picture in pictures:
            url = picture.get("url") if isinstance(picture, dict) else picture
            if isinstance(url, str) and url.startswith(("http://", "https://", "data:")):
                if not any(p.get("type") == "image" and p.get("url") == url for p in parts):
                    parts.append(image_part(url))
            elif isinstance(picture, dict) and picture.get("storageKey"):
                result.warnings.append("Chatbox 本地图片附件未导入（需要原应用的文件存储）")
    if not parts:
        reasoning = raw.get("reasoningContent")
        if isinstance(reasoning, str) and reasoning:
            parts.append(reasoning_part(reasoning, int(raw.get("timestamp") or 0)))
    if not parts:
        return None
    created = int(timestamp or 0) or int(raw.get("timestamp") or 0)
    return ImportedMessage(role=role, parts=parts, created_at_ms=created)


def _providers_from_settings(settings: dict, result: ImportedResult) -> list[ImportedProvider]:
    providers: list[ImportedProvider] = []
    custom = {}
    for item in settings.get("customProviders") or []:
        if isinstance(item, dict) and item.get("id"):
            custom[str(item["id"])] = item
    mapping = settings.get("providers")
    if isinstance(mapping, dict):
        skip = {"chatbox-ai", "azure", "bedrock", "vercel-ai-gateway",
                "openai-responses"}
        for key, value in mapping.items():
            if not isinstance(value, dict):
                continue
            if str(key) in skip:
                result.warnings.append(
                    f"Chatbox 的 {key} 供应商类型暂不支持，未导入")
                continue
            models = []
            for model in value.get("models") or []:
                if isinstance(model, dict) and model.get("modelId"):
                    models.append(str(model["modelId"]))
                elif isinstance(model, str):
                    models.append(model)
            definition = custom.get(str(key), {})
            if not models:
                for model in definition.get("modelOptions") or []:
                    if isinstance(model, str):
                        models.append(model)
            name = definition.get("name") or str(value.get("name") or key)
            kind, base_url = _provider_kind(str(key), definition, value)
            api_key = value.get("apiKey") or definition.get("key") or ""
            providers.append(ImportedProvider(
                kind=kind, name=str(name), base_url=str(
                    value.get("apiHost") or definition.get("host") or base_url or ""),
                api_key=str(api_key), models=models,
                chat_path=str(value.get("apiPath") or definition.get("path") or "/chat/completions"),
            ))
    if not providers:
        providers.extend(_flat_providers(settings))
    return providers


def _flat_providers(settings: dict) -> list[ImportedProvider]:
    """非常老的 Chatbox（v10 之前）把密钥平铺在 settings 顶层。"""
    mapping = [
        ("openai", "OpenAI", "openaiKey", "apiHost", "model"),
        ("claude", "Claude", "claudeApiKey", "claudeApiHost", "claudeModel"),
        ("gemini", "Gemini", "geminiAPIKey", "geminiAPIHost", "geminiModel"),
        ("deepseek", "DeepSeek", "deepseekAPIKey", None, "deepseekModel"),
        ("groq", "Groq", "groqAPIKey", None, "groqModel"),
        ("siliconflow", "SiliconFlow", "siliconCloudKey", None, "siliconCloudModel"),
        ("perplexity", "Perplexity", "perplexityApiKey", None, "perplexityModel"),
        ("xai", "xAI", "xAIKey", None, "xAIModel"),
    ]
    providers = []
    for key, name, key_field, host_field, model_field in mapping:
        api_key = settings.get(key_field)
        host = settings.get(host_field) if host_field else None
        if not api_key and not host:
            continue
        kind = "google" if key == "gemini" else "claude" if key == "claude" else "openai"
        models = []
        model = settings.get(model_field)
        if isinstance(model, str) and model:
            models.append(model)
        providers.append(ImportedProvider(
            kind=kind, name=name,
            base_url=str(host or DEFAULT_BASE_URLS.get(key, "")),
            api_key=str(api_key or ""), models=models,
        ))
    for index, item in enumerate(settings.get("customProviders") or []):
        if not isinstance(item, dict):
            continue
        models = [m for m in (item.get("modelOptions") or []) if isinstance(m, str)]
        if isinstance(item.get("model"), str):
            models.append(item["model"])
        providers.append(ImportedProvider(
            kind="openai", name=str(item.get("name") or f"Custom {index + 1}"),
            base_url=str(item.get("host") or ""), api_key=str(item.get("key") or ""),
            models=list(dict.fromkeys(models)),
            chat_path=str(item.get("path") or "/chat/completions"),
        ))
    return providers


def _provider_kind(key: str, definition: dict, value: dict) -> tuple[str, str]:
    kind = str(definition.get("type") or "").lower()
    if "gemini" in key or kind == "gemini":
        return "google", DEFAULT_BASE_URLS.get("gemini", "")
    if "claude" in key or kind == "claude":
        return "claude", DEFAULT_BASE_URLS.get("claude", "https://api.anthropic.com/v1")
    return "openai", DEFAULT_BASE_URLS.get(key, "")


def _merge_credentials(providers: list[ImportedProvider], credentials: dict) -> None:
    for provider in providers:
        for key, value in credentials.items():
            if str(key) == provider.name or str(value) == provider.api_key:
                continue
    # V3 的 credentials.json 结构随版本变化：只处理明显的 apiKey 映射。
    for key, value in credentials.items():
        if not isinstance(value, dict):
            continue
        api_key = value.get("apiKey") or value.get("api_key") or value.get("key")
        if not api_key:
            continue
        for provider in providers:
            if provider.name == key:
                provider.api_key = str(api_key)


def _fallback_times(result: ImportedResult) -> None:
    for conversation in result.conversations:
        if not conversation.created_at_ms:
            times = [m.created_at_ms for m in conversation.messages if m.created_at_ms]
            conversation.created_at_ms = min(times) if times else 0
        if not conversation.updated_at_ms:
            times = [m.created_at_ms for m in conversation.messages if m.created_at_ms]
            conversation.updated_at_ms = max(times) if times else conversation.created_at_ms


def _assistants_from_copilots(value, result: ImportedResult) -> None:
    if isinstance(value, dict):
        items = list(value.values())
    elif isinstance(value, list):
        items = value
    else:
        return
    for item in items:
        if not isinstance(item, dict):
            continue
        key = item.get("id")
        if not key:
            continue
        result.assistants.append(ImportedAssistant(
            key=str(key),
            name=str(item.get("name") or "助手"),
            system_prompt=str(
                item.get("systemPrompt") or item.get("prompt") or ""),
        ))
