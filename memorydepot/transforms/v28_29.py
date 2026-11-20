"""28 -> 29：新增 memory_consolidation 表，并把已有会话标记为已整理。"""

from __future__ import annotations

from .. import db


def forward(conn, ctx) -> None:
    table = ctx.catalog.get(29).tables.get("memory_consolidation")
    if table is None:
        return
    conn.execute(table.create_sql)
    conn.execute(
        'INSERT OR IGNORE INTO "memory_consolidation" (conversation_id, consolidated_at) '
        "SELECT id, update_at FROM ConversationEntity"
    )
    ctx.report.notes.append("28→29：新建 memory_consolidation 并回填已有会话")


def reverse(conn, ctx) -> None:
    if "memory_consolidation" not in db.table_names(conn):
        return
    conn.execute('DROP TABLE IF EXISTS "memory_consolidation"')
    ctx.report.dropped_tables.append("memory_consolidation")
    ctx.report.notes.append("29→28：删除 memory_consolidation")
