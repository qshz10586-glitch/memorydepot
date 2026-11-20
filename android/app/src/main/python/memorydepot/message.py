"""消息 JSON 的跨版本兼容处理。

- 1.x（DB <= 13）的 UIMessagePart 没有 @SerialName，type 是完整类名；
- 2.0（DB 16）起 type 变成 text/image/... 这种短名；
- Tool part 在 DB 16 才出现，ServerTool 更晚。

内部统一用短名处理，写回目标版本时再按目标格式转换。
"""

from __future__ import annotations

import json
import uuid
from pathlib import PurePosixPath

from . import db

PART_ALIASES = {
    "Text": "text",
    "UIMessagePart.Text": "text",
    "me.rerere.ai.ui.UIMessagePart.Text": "text",
    "Image": "image",
    "UIMessagePart.Image": "image",
    "me.rerere.ai.ui.UIMessagePart.Image": "image",
    "Video": "video",
    "UIMessagePart.Video": "video",
    "me.rerere.ai.ui.UIMessagePart.Video": "video",
    "Audio": "audio",
    "UIMessagePart.Audio": "audio",
    "me.rerere.ai.ui.UIMessagePart.Audio": "audio",
    "Document": "document",
    "UIMessagePart.Document": "document",
    "me.rerere.ai.ui.UIMessagePart.Document": "document",
    "Reasoning": "reasoning",
    "UIMessagePart.Reasoning": "reasoning",
    "me.rerere.ai.ui.UIMessagePart.Reasoning": "reasoning",
    "Search": "search",
    "UIMessagePart.Search": "search",
    "me.rerere.ai.ui.UIMessagePart.Search": "search",
    "ToolCall": "tool_call",
    "UIMessagePart.ToolCall": "tool_call",
    "me.rerere.ai.ui.UIMessagePart.ToolCall": "tool_call",
    "ToolResult": "tool_result",
    "UIMessagePart.ToolResult": "tool_result",
    "me.rerere.ai.ui.UIMessagePart.ToolResult": "tool_result",
    "Tool": "tool",
    "UIMessagePart.Tool": "tool",
    "me.rerere.ai.ui.UIMessagePart.Tool": "tool",
    "ServerTool": "server_tool",
    "UIMessagePart.ServerTool": "server_tool",
    "me.rerere.ai.ui.UIMessagePart.ServerTool": "server_tool",
}

SHORT_TO_FQN = {
    "text": "me.rerere.ai.ui.UIMessagePart.Text",
    "image": "me.rerere.ai.ui.UIMessagePart.Image",
    "video": "me.rerere.ai.ui.UIMessagePart.Video",
    "audio": "me.rerere.ai.ui.UIMessagePart.Audio",
    "document": "me.rerere.ai.ui.UIMessagePart.Document",
    "reasoning": "me.rerere.ai.ui.UIMessagePart.Reasoning",
    "search": "me.rerere.ai.ui.UIMessagePart.Search",
    "tool_call": "me.rerere.ai.ui.UIMessagePart.ToolCall",
    "tool_result": "me.rerere.ai.ui.UIMessagePart.ToolResult",
    "tool": "me.rerere.ai.ui.UIMessagePart.Tool",
    "server_tool": "me.rerere.ai.ui.UIMessagePart.ServerTool",
}


def _text_part(text: str) -> dict:
    return {"type": "text", "text": text}


def _try_json(value):
    if isinstance(value, (dict, list, int, float, bool)) or value is None:
        return value
    if not isinstance(value, str):
        return value
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return value


def _output_content(output) -> object:
    """把 Tool.output（Text part 列表）还原成 JsonElement。"""
    texts = []
    if isinstance(output, list):
        for part in output:
            if isinstance(part, dict) and isinstance(part.get("text"), str):
                texts.append(part["text"])
    if not texts:
        return ""
    if len(texts) == 1:
        return _try_json(texts[0])
    return [_try_json(text) for text in texts]


def normalize_part(part):
    if not isinstance(part, dict):
        return part
    part = dict(part)
    kind = part.get("type")
    if isinstance(kind, str) and kind in PART_ALIASES:
        part["type"] = PART_ALIASES[kind]
    output = part.get("output")
    if isinstance(output, list):
        part["output"] = [normalize_part(item) for item in output]
    return part


def normalize_message(message):
    if not isinstance(message, dict):
        return message
    message = dict(message)
    role = message.get("role")
    if isinstance(role, str):
        message["role"] = role.lower()
    parts = message.get("parts")
    if isinstance(parts, list):
        message["parts"] = [normalize_part(part) for part in parts]
    return message


def normalize_messages(messages) -> list:
    if not isinstance(messages, list):
        return []
    return [normalize_message(message) for message in messages]


def _input_text(value) -> str:
    """Tool 的 input/arguments 在不同来源里可能是字符串或 JSON 对象。"""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    try:
        return json.dumps(value, ensure_ascii=False)
    except (TypeError, ValueError):
        return str(value)


def _finalize_part(part: dict, target_version: int) -> dict:
    if not isinstance(part, dict):
        return _finalize_part(_text_part(f"[异常 part: {part!r}]"[:200]), target_version)
    part = dict(part)
    kind = part.get("type", "text")

    # 1.0 没有 Video/Audio，用 Document 保留链接。
    if target_version <= 11 and kind in ("video", "audio"):
        url = str(part.get("url") or "")
        name = PurePosixPath(url).name or ("video" if kind == "video" else "audio")
        metadata = part.get("metadata")
        part = {
            "type": "document",
            "url": url,
            "fileName": name,
            "mime": "video/*" if kind == "video" else "audio/*",
        }
        if metadata:
            part["metadata"] = metadata
        kind = "document"

    # 旧版本没有 answered 这个审批状态。
    if target_version < 24:
        approval = part.get("approvalState")
        if isinstance(approval, dict) and approval.get("type") == "answered":
            part["approvalState"] = {"type": "approved"}
        elif approval == "answered":
            part["approvalState"] = "approved"

    # 只在较新版本存在的字段，旧版本忽略；这里主动去掉，减少旧序列化器踩坑。
    if target_version < 32:
        part.pop("reasoningType", None)
        part.pop("startedAt", None)
        part.pop("finishedAt", None)

    # 目标版本很旧时 type 用完整类名。
    if target_version <= 13 and kind in SHORT_TO_FQN:
        part["type"] = SHORT_TO_FQN[kind]
    else:
        part["type"] = kind

    output = part.get("output")
    if isinstance(output, list):
        part["output"] = [_finalize_part(item, target_version) for item in output]
    return part


def _tool_to_call(part: dict) -> tuple[dict, dict | None]:
    tool_call_id = str(part.get("toolCallId") or "")
    tool_name = str(part.get("toolName") or "")
    if part.get("type") == "server_tool":
        arguments = _input_text(part.get("input"))
        content = part.get("output")
        approval = {"type": "auto"}
    else:
        arguments = _input_text(part.get("input"))
        output = part.get("output")
        content = _output_content(output) if output else None
        approval = part.get("approvalState", {"type": "auto"})

    call = {
        "type": "tool_call",
        "toolCallId": tool_call_id,
        "toolName": tool_name,
        "arguments": arguments,
        "approvalState": approval,
    }
    if part.get("metadata"):
        call["metadata"] = part["metadata"]

    if content is None:
        return call, None
    result = {
        "type": "tool_result",
        "toolCallId": tool_call_id,
        "toolName": tool_name,
        "content": content,
        "arguments": _try_json(arguments),
    }
    if part.get("metadata"):
        result["metadata"] = part["metadata"]
    return call, result


def _tool_from_call(part: dict, result: dict | None) -> dict:
    tool = {
        "type": "tool",
        "toolCallId": part.get("toolCallId", ""),
        "toolName": part.get("toolName", ""),
        "input": _input_text(part.get("arguments")),
        "output": [],
        "approvalState": part.get("approvalState", {"type": "auto"}),
    }
    if result is not None:
        tool["output"] = [_text_part(json.dumps(result.get("content"), ensure_ascii=False))]
    if part.get("metadata"):
        tool["metadata"] = part["metadata"]
    return tool


def _server_tool_to_tool(part: dict) -> dict:
    output = part.get("output")
    return {
        "type": "tool",
        "toolCallId": str(part.get("toolCallId") or ""),
        "toolName": str(part.get("toolName") or ""),
        "input": _input_text(part.get("input")),
        "output": [_text_part(json.dumps(output, ensure_ascii=False))] if output is not None else [],
        "approvalState": {"type": "auto"},
        "metadata": part.get("metadata", {}),
    }


def convert_message(message: dict, target_version: int) -> tuple[dict, list[dict]]:
    """返回 (目标消息, 需要放到 TOOL 节点的 ToolResult 列表)。"""
    message = normalize_message(message)
    results: list[dict] = []
    parts = message.get("parts")
    if not isinstance(parts, list):
        return _finalize_message(message, target_version), results

    new_parts = []
    for part in parts:
        kind = part.get("type")

        if kind == "tool" and target_version <= 15:
            call, result = _tool_to_call(part)
            new_parts.append(_finalize_part(call, target_version))
            if result:
                results.append(_finalize_part(result, target_version))
            continue

        if kind == "server_tool" and target_version < 32:
            if target_version >= 16:
                new_parts.append(_finalize_part(_server_tool_to_tool(part), target_version))
            else:
                call, result = _tool_to_call(part)
                new_parts.append(_finalize_part(call, target_version))
                if result:
                    results.append(_finalize_part(result, target_version))
            continue

        if kind not in SHORT_TO_FQN and kind not in PART_ALIASES:
            new_parts.append(_finalize_part(_text_part(f"[不支持的 part: {kind}]"), target_version))
            continue

        new_parts.append(_finalize_part(part, target_version))

    message = dict(message)
    message["parts"] = new_parts
    return _finalize_message(message, target_version), results


def _finalize_message(message: dict, target_version: int) -> dict:
    message = dict(message)
    # 1.0 的 UIMessage 没有 usage/finishedAt，旧版本会忽略未知键；
    # 这里保留，避免新版字段在目标版本被误判为必填。
    return message


def convert_node(node: dict, target_version: int) -> tuple[dict, list[dict]]:
    if not isinstance(node, dict):
        node = {"id": str(uuid.uuid4()), "messages": [], "selectIndex": 0}
    messages = node.get("messages") or []
    converted = []
    extra_results: list[dict] = []
    for message in messages:
        if not isinstance(message, dict):
            message = {
                "id": str(uuid.uuid4()),
                "role": "assistant",
                "parts": [_text_part(f"[异常消息: {message!r}]"[:200])],
            }
        new_message, results = convert_message(message, target_version)
        converted.append(new_message)
        extra_results.extend(results)
    node = dict(node)
    node["messages"] = converted
    return node, extra_results


def convert_nodes(nodes: list[dict], target_version: int) -> list[dict]:
    result: list[dict] = []
    for node in nodes:
        node, results = convert_node(node, target_version)
        result.append(node)
        if results:
            result.append({
                "id": str(uuid.uuid4()),
                "messages": [{
                    "id": str(uuid.uuid4()),
                    "role": "tool",
                    "parts": results,
                }],
                "selectIndex": 0,
            })
    return result


def load_nodes(conn, conversation_id: str, storage: str) -> list[dict]:
    if storage == "message_node" and "message_node" in db.table_names(conn):
        rows = conn.execute(
            'SELECT id, messages, select_index FROM "message_node" '
            "WHERE conversation_id=? ORDER BY node_index",
            (conversation_id,),
        ).fetchall()
        nodes = []
        for row in rows:
            try:
                messages = json.loads(row[1] or "[]")
            except (TypeError, ValueError):
                messages = []
            nodes.append({
                "id": row[0],
                "messages": normalize_messages(messages),
                "selectIndex": int(row[2] or 0),
            })
        return nodes

    row = conn.execute(
        "SELECT nodes FROM ConversationEntity WHERE id=?", (conversation_id,)
    ).fetchone()
    try:
        nodes = json.loads(row[0] or "[]") if row else []
    except (TypeError, ValueError):
        nodes = []
    return [
        {
            "id": node.get("id") or str(uuid.uuid4()),
            "messages": normalize_messages(node.get("messages") or []),
            "selectIndex": int(node.get("selectIndex") or 0),
        }
        for node in nodes
    ]


def save_nodes(conn, conversation_id: str, nodes: list[dict], storage: str, catalog) -> None:
    if storage == "nodes":
        conn.execute(
            "UPDATE ConversationEntity SET nodes=? WHERE id=?",
            (json.dumps(nodes, ensure_ascii=False), conversation_id),
        )
        return

    if "message_node" not in db.table_names(conn):
        conn.execute(catalog.get(12).tables["message_node"].create_sql)
    conn.execute(
        'DELETE FROM "message_node" WHERE conversation_id=?', (conversation_id,)
    )
    for index, node in enumerate(nodes):
        messages = node.get("messages") or []
        select_index = int(node.get("selectIndex") or 0)
        if select_index < 0 or select_index >= len(messages):
            select_index = 0
        conn.execute(
            'INSERT INTO "message_node" (id, conversation_id, node_index, messages, select_index) '
            "VALUES (?, ?, ?, ?, ?)",
            (
                node.get("id") or str(uuid.uuid4()),
                conversation_id,
                index,
                json.dumps(messages, ensure_ascii=False),
                select_index,
            ),
        )
    conn.execute(
        "UPDATE ConversationEntity SET nodes='[]' WHERE id=?", (conversation_id,)
    )


def conversation_ids(conn) -> list[str]:
    return [row[0] for row in conn.execute("SELECT id FROM ConversationEntity").fetchall()]


def allowed_part_types(target_version: int) -> set[str]:
    allowed = {"text", "image", "document", "reasoning", "search",
               "tool_call", "tool_result"}
    if target_version >= 12:
        allowed |= {"video", "audio"}
    if target_version >= 16:
        allowed |= {"tool"}
    if target_version >= 32:
        allowed |= {"server_tool"}
    return allowed


def collect_attachment_refs(conn, storage: str, ids) -> set[str]:
    """收集消息里 file:// 引用到的附件文件名（不含目录）。"""
    names: set[str] = set()
    for conversation_id in ids:
        for node in load_nodes(conn, conversation_id, storage):
            for msg in node.get("messages") or []:
                if not isinstance(msg, dict):
                    continue
                for part in msg.get("parts") or []:
                    if not isinstance(part, dict):
                        continue
                    url = part.get("url")
                    if isinstance(url, str) and url.startswith("file://"):
                        name = PurePosixPath(url).name
                        if name:
                            names.add(name)
    return names


def verify_storage(conn, storage: str, target_version: int, ids, report) -> list[str]:
    """转换后按目标版本自检消息结构，防止转换逻辑漏网。"""
    allowed = allowed_part_types(target_version)
    roles = {"system", "user", "assistant", "tool"}
    issues: list[str] = []
    parts_total = 0
    for conversation_id in ids:
        nodes = load_nodes(conn, conversation_id, storage)
        for node in nodes:
            if not isinstance(node, dict):
                issues.append(f"{conversation_id}: 节点不是对象")
                continue
            for msg in node.get("messages") or []:
                if not isinstance(msg, dict):
                    issues.append(f"{conversation_id}: 消息不是对象")
                    continue
                role = str(msg.get("role", "")).lower()
                if role not in roles:
                    issues.append(f"{conversation_id}: 未知角色 {role!r}")
                parts = msg.get("parts")
                if not isinstance(parts, list):
                    issues.append(f"{conversation_id}: parts 不是数组")
                    continue
                for part in parts:
                    if not isinstance(part, dict):
                        issues.append(f"{conversation_id}: part 不是对象")
                        continue
                    parts_total += 1
                    kind = part.get("type")
                    short = PART_ALIASES.get(kind, kind)
                    if short not in allowed:
                        issues.append(
                            f"{conversation_id}: 目标 DB{target_version} 不支持的 "
                            f"part 类型 {kind!r}"
                        )
    report.notes.append(
        f"结构自检：{len(ids)} 个会话 / {parts_total} 个 part，"
        f"{len(issues)} 个异常"
    )
    for issue in issues[:20]:
        report.warnings.append("结构异常：" + issue)
    return issues


def rewrite_all(conn, conversation_id_list, storage: str, target_version: int, catalog, report) -> None:
    changed = 0
    for conversation_id in conversation_id_list:
        nodes = load_nodes(conn, conversation_id, storage)
        converted = convert_nodes(nodes, target_version)
        if converted != nodes:
            save_nodes(conn, conversation_id, converted, storage, catalog)
            changed += 1
    if changed:
        report.notes.append(f"按目标版本重写 {changed} 个会话的消息格式")


# 供 transforms 复用
tool_to_call = _tool_to_call
tool_from_call = _tool_from_call

