"""30 -> 31：新增 usage_record，并从历史消息回填用量；反向删除。"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime

from .. import db, message


def _parse_ms(value) -> int | None:
    if not isinstance(value, str) or not value:
        return None
    text = value.strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    # 旧消息的 createdAt 是不带时区的本地时间（上游用 SQLite 'utc' 修饰符按设备本地时间换算）。
    # datetime.timestamp() 对 naive datetime 也按本地时区解释，和上游一致。
    return int(parsed.timestamp() * 1000)


def _usage_rows(conn: sqlite3.Connection, ctx) -> list[tuple]:
    rows = []
    conversations = conn.execute(
        "SELECT id, assistant_id, create_at, update_at FROM ConversationEntity"
    ).fetchall()
    for conversation_id, assistant_id, create_at, updated_at in conversations:
        nodes = message.load_nodes(conn, conversation_id, ctx.storage)
        for node in nodes:
            for msg in node.get("messages") or []:
                if str(msg.get("role", "")).lower() != "assistant":
                    continue
                usage = msg.get("usage")
                if not isinstance(usage, dict):
                    continue
                prompt = int(usage.get("promptTokens") or 0)
                completion = int(usage.get("completionTokens") or 0)
                cached = int(usage.get("cachedTokens") or 0)
                if prompt <= 0 and completion <= 0:
                    continue
                created_at = (
                    _parse_ms(msg.get("createdAt"))
                    or int(create_at or updated_at or 0)
                )
                snapshot = msg.get("modelSnapshot") or {}
                rows.append((
                    created_at,
                    "CHAT",
                    None,
                    msg.get("modelId"),
                    snapshot.get("modelId") if isinstance(snapshot, dict) else None,
                    assistant_id,
                    conversation_id,
                    prompt,
                    completion,
                    cached,
                ))
    return rows


def forward(conn, ctx) -> None:
    table = ctx.catalog.get(31).tables.get("usage_record")
    if table is None:
        return
    conn.execute(table.create_sql)
    rows = _usage_rows(conn, ctx)
    if rows:
        conn.executemany(
            'INSERT INTO "usage_record" '
            "(created_at, source, provider_id, model_id, model_name, assistant_id, "
            "conversation_id, prompt_tokens, completion_tokens, cached_tokens) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            rows,
        )
    ctx.report.notes.append(f"30→31：新建 usage_record 并回填 {len(rows)} 条用量")


def reverse(conn, ctx) -> None:
    if "usage_record" not in db.table_names(conn):
        return
    count = conn.execute('SELECT COUNT(*) FROM "usage_record"').fetchone()[0]
    conn.execute('DROP TABLE IF EXISTS "usage_record"')
    ctx.report.dropped_tables.append("usage_record")
    ctx.report.notes.append(
        f"31→30：删除 usage_record（{count} 条用量流水，旧版本不支持）"
    )
