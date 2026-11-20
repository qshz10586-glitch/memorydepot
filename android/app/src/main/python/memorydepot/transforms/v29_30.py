"""29 -> 30：新增 translation_history 表（旧备份没有可迁移的数据）。"""

from __future__ import annotations

from .. import db


def forward(conn, ctx) -> None:
    table = ctx.catalog.get(30).tables.get("translation_history")
    if table is None:
        return
    conn.execute(table.create_sql)
    ctx.report.notes.append("29→30：新建 translation_history")


def reverse(conn, ctx) -> None:
    if "translation_history" not in db.table_names(conn):
        return
    conn.execute('DROP TABLE IF EXISTS "translation_history"')
    ctx.report.dropped_tables.append("translation_history")
    ctx.report.notes.append("30→29：删除 translation_history")
