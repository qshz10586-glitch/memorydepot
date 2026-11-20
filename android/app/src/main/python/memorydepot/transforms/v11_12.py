"""11 -> 12：ConversationEntity.nodes 大字段拆成 message_node 表。

反向则把 message_node 行按 node_index 拼回 nodes JSON。
"""

from __future__ import annotations

from .. import message


def forward(conn, ctx) -> None:
    ids = message.conversation_ids(conn)
    for conversation_id in ids:
        nodes = message.load_nodes(conn, conversation_id, "nodes")
        converted = message.convert_nodes(nodes, ctx.target_version)
        message.save_nodes(conn, conversation_id, converted, "message_node", ctx.catalog)
    ctx.storage = "message_node"
    ctx.report.notes.append(f"11→12：{len(ids)} 个会话的 nodes 拆进 message_node")


def reverse(conn, ctx) -> None:
    ids = message.conversation_ids(conn)
    for conversation_id in ids:
        nodes = message.load_nodes(conn, conversation_id, "message_node")
        converted = message.convert_nodes(nodes, ctx.target_version)
        message.save_nodes(conn, conversation_id, converted, "nodes", ctx.catalog)
    ctx.storage = "nodes"
    ctx.report.notes.append(f"12→11：{len(ids)} 个会话的 message_node 拼回 nodes")
