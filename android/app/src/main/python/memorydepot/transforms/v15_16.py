"""15 -> 16：TOOL 角色节点合并进前一个 ASSISTANT 节点，
ToolCall / ToolResult 统一成 Tool。反向则拆回。

对应上游 Message.kt 的 migrateToolNodes / migrateToolParts。
"""

from __future__ import annotations

import json
import uuid

from .. import message


def _role(node: dict) -> str | None:
    messages = node.get("messages") or []
    if not messages:
        return None
    return messages[0].get("role")


def _merge(nodes: list[dict]) -> list[dict]:
    out: list[dict] = []
    for node in nodes:
        messages = node.get("messages") or []
        if _role(node) != "tool":
            # 非 TOOL 节点：把内部的旧 ToolCall 迁成 Tool。
            for msg in messages:
                new_parts = []
                for part in msg.get("parts") or []:
                    if part.get("type") == "tool_call":
                        new_parts.append(message.tool_from_call(part, None))
                    else:
                        new_parts.append(part)
                msg["parts"] = new_parts
            out.append(node)
            continue

        results = [
            part
            for msg in messages
            for part in (msg.get("parts") or [])
            if part.get("type") == "tool_result"
        ]
        target = None
        for previous in reversed(out):
            if _role(previous) == "assistant":
                target = previous
                break
        if target is None:
            # 没有可合并的助手消息，保留原节点，避免丢数据。
            out.append(node)
            continue

        by_id = {part.get("toolCallId"): part for part in results}
        for msg in target.get("messages") or []:
            if msg.get("role") != "assistant":
                continue
            new_parts = []
            for part in msg.get("parts") or []:
                if part.get("type") == "tool_call":
                    new_parts.append(
                        message.tool_from_call(part, by_id.get(part.get("toolCallId")))
                    )
                elif part.get("type") == "tool":
                    if not part.get("output"):
                        result = by_id.get(part.get("toolCallId"))
                        if result is not None:
                            part = dict(part)
                            part["output"] = [{
                                "type": "text",
                                "text": json.dumps(
                                    result.get("content"), ensure_ascii=False
                                ),
                            }]
                    new_parts.append(part)
                else:
                    new_parts.append(part)
            msg["parts"] = new_parts
    return out


def _split(nodes: list[dict]) -> list[dict]:
    out: list[dict] = []
    for node in nodes:
        results = []
        for msg in node.get("messages") or []:
            new_parts = []
            for part in msg.get("parts") or []:
                if part.get("type") in ("tool", "server_tool"):
                    call, result = message.tool_to_call(part)
                    new_parts.append(call)
                    if result is not None:
                        results.append(result)
                else:
                    new_parts.append(part)
            msg["parts"] = new_parts
        out.append(node)
        if results:
            out.append({
                "id": str(uuid.uuid4()),
                "messages": [{
                    "id": str(uuid.uuid4()),
                    "role": "tool",
                    "parts": results,
                }],
                "selectIndex": 0,
            })
    return out


def forward(conn, ctx) -> None:
    ids = message.conversation_ids(conn)
    for conversation_id in ids:
        nodes = message.load_nodes(conn, conversation_id, ctx.storage)
        converted = message.convert_nodes(_merge(nodes), ctx.target_version)
        message.save_nodes(conn, conversation_id, converted, ctx.storage, ctx.catalog)
    ctx.report.notes.append(f"15→16：{len(ids)} 个会话的工具消息合并进助手消息")


def reverse(conn, ctx) -> None:
    ids = message.conversation_ids(conn)
    for conversation_id in ids:
        nodes = message.load_nodes(conn, conversation_id, ctx.storage)
        converted = message.convert_nodes(_split(nodes), ctx.target_version)
        message.save_nodes(conn, conversation_id, converted, ctx.storage, ctx.catalog)
    ctx.report.notes.append(f"16→15：{len(ids)} 个会话的工具消息拆回 TOOL 节点")
