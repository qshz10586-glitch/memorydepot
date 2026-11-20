"""把数据库表结构对齐到目标版本。

策略：不做逐列 ALTER，而是对列集合有差异的表整体重建。
Room 的 identity hash 是写死在 App 里的常量，运行时不重新计算，
所以只要列集合、表集合与目标版本一致，再把 hash/版本号写对，目标 App 就能直接打开。
"""

from __future__ import annotations

import re
import sqlite3

from . import db
from .catalog import Catalog, Table, Version


class SchemaError(Exception):
    pass


def _quoted(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _replace_table_name(create_sql: str, new_name: str) -> str:
    """把 Room 生成的 CREATE 语句里的表名换成临时表名。"""
    pattern = re.compile(r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?[`\"]([^`\"]+)[`\"]", re.I)
    match = pattern.search(create_sql)
    if not match:
        raise SchemaError(f"无法解析建表语句：{create_sql[:80]}")
    old = match.group(0)
    new = old.replace(match.group(1), new_name)
    return create_sql.replace(old, new, 1)


def _create_table(conn: sqlite3.Connection, table: Table) -> None:
    conn.execute(table.create_sql)


def _fill_literal(column) -> str:
    """目标版本新增、旧库没有、且 NOT NULL 无默认值时用的占位值。"""
    affinity = (column.type or "").upper()
    if "INT" in affinity:
        return "0"
    if any(token in affinity for token in ("REAL", "FLOA", "DOUB", "NUM")):
        return "0"
    if "BLOB" in affinity:
        return "X''"
    return "''"


def _rebuild_table(
    conn: sqlite3.Connection,
    table: Table,
    current_columns: list[str],
) -> tuple[list[str], list[str]]:
    """按目标 DDL 重建表，保留两边都有的列。

    返回 (新增列, 删除列)。
    """
    target_columns = list(table.columns)
    common = [col for col in target_columns if col in current_columns]
    added = [col for col in target_columns if col not in current_columns]
    removed = [col for col in current_columns if col not in target_columns]

    tmp = f"__converter_{table.name}"
    conn.execute(f"DROP TABLE IF EXISTS {_quoted(tmp)}")
    conn.execute(_replace_table_name(table.create_sql, tmp))
    if common:
        insert_columns = list(common)
        select_exprs = [_quoted(col) for col in common]
        # 新增列里 NOT NULL 且没有默认值的，必须显式给值，否则 INSERT 会失败。
        for col in added:
            column = table.columns[col]
            if column.not_null and column.default is None:
                insert_columns.append(col)
                select_exprs.append(_fill_literal(column))
        cols = ", ".join(_quoted(col) for col in insert_columns)
        exprs = ", ".join(select_exprs)
        conn.execute(
            f"INSERT INTO {_quoted(tmp)} ({cols}) SELECT {exprs} FROM {_quoted(table.name)}"
        )
    conn.execute(f"DROP TABLE {_quoted(table.name)}")
    conn.execute(f"ALTER TABLE {_quoted(tmp)} RENAME TO {_quoted(table.name)}")
    return added, removed


def _unlink_fts_tables(conn: sqlite3.Connection, names: set[str]) -> None:
    """只从 schema 摘掉 FTS 表，不逐行删内容。

    DROP TABLE 对几百 MB 的 FTS5 索引要扫全表（实测 560MB 库 90 秒以上）；
    摘掉 sqlite_master 里的 6 个条目是 O(1)，随后由调用方 VACUUM 回收空闲页。
    必须保证之后会 VACUUM，否则文件里残留的页会让 integrity_check 报
    "Page N: never used"，App 会拒绝导入。
    """
    conn.execute("PRAGMA writable_schema=ON")
    try:
        for name in names:
            conn.execute("DELETE FROM sqlite_master WHERE name = ?", (name,))
    finally:
        conn.execute("PRAGMA writable_schema=OFF")


def align(
    conn: sqlite3.Connection,
    target: Version,
    catalog: Catalog,
    report,
    drop_fts: bool = True,
    drop_unknown: bool = False,
    fast_fts: bool = False,
) -> None:
    known = catalog.known_room_tables()
    current_tables = set(db.table_names(conn))
    target_tables = target.table_names
    # room_master_table 由 db.stamp_version 单独处理，不参与表结构对齐。
    current_tables.discard(db.ROOM_MASTER_TABLE)

    # FTS 虚拟表及其影子表不在 Room schema 里，且依赖 App 内置的
    # libsimple 分词器。搜索索引是派生数据：App 每次打开数据库都会建好空表，
    # 需要的话在 App 搜索页点刷新即可重建。保留旧索引会让 App 导入时的
    # integrity_check 从头扫一遍巨型索引（实测 560MB 库导入卡 18 分钟以上），
    # 所以默认一律移除；消息只改了 JSON 字段时也一样，优先保证导入能完成。
    fts_tables = {
        name for name in current_tables
        if name == "message_fts" or name.startswith("message_fts")
    }
    if drop_fts:
        if fts_tables:
            if fast_fts:
                _unlink_fts_tables(conn, fts_tables)
            else:
                for name in sorted(fts_tables):
                    conn.execute(f"DROP TABLE IF EXISTS {_quoted(name)}")
            current_tables.difference_update(fts_tables)
            report.notes.append(
                f"移除搜索索引 {len(fts_tables)} 张表（派生数据；导入后需要搜索历史消息时，"
                "在 App 搜索页点右上角刷新按钮重建）"
            )
    elif fts_tables:
        for name in fts_tables:
            current_tables.discard(name)
        report.notes.append("保留搜索索引（FTS）")

    # 1. 删掉不属于目标版本的索引，尤其是会被删列/重建的表上的索引。
    target_index_names = {
        index["name"]
        for table in target.tables.values()
        for index in table.indices
    }
    for name, table_name in db.index_names(conn):
        if name in target_index_names:
            continue
        if table_name in target_tables or table_name in known:
            conn.execute(f"DROP INDEX IF EXISTS {_quoted(name)}")

    # 2. 删掉目标版本没有的 Room 表。未知表（例如 App 自己建的 FTS 表）默认保留；
    #    fork 备份转回上游时 drop_unknown=True，fork 独有表也要删掉（FTS/内部表除外）。
    internal_tables = {"sqlite_sequence", "android_metadata", "sqlite_stat1"}
    for table_name in sorted(current_tables - target_tables):
        if table_name in known or (
            drop_unknown
            and table_name not in internal_tables
            and not table_name.startswith("message_fts")
        ):
            conn.execute(f"DROP TABLE {_quoted(table_name)}")
            report.dropped_tables.append(table_name)
        else:
            report.preserved_tables.append(table_name)

    # 3. 列集合有差异的表整体重建。
    for table_name in sorted(current_tables & target_tables):
        table = target.tables[table_name]
        current_columns = db.table_columns(conn, table_name)
        if current_columns == list(table.columns):
            continue
        added, removed = _rebuild_table(conn, table, current_columns)
        report.rebuilt_tables.append(table_name)
        report.added_columns.extend(f"{table_name}.{col}" for col in added)
        report.dropped_columns.extend(f"{table_name}.{col}" for col in removed)

    # 4. 创建目标版本新增的表。
    for table_name in sorted(target_tables - current_tables):
        _create_table(conn, target.tables[table_name])
        report.created_tables.append(table_name)

    # 5. 先删掉目标同名索引再重建，避免源库同名但定义不同的索引被
    #    CREATE INDEX IF NOT EXISTS 跳过（Room 不校验索引，但查询会受影响）。
    for name in sorted(target_index_names):
        conn.execute(f"DROP INDEX IF EXISTS {_quoted(name)}")
    for table in target.tables.values():
        for index in table.indices:
            sql = index.get("create_sql")
            if sql:
                conn.execute(sql)

    # 6. 校验列集合，防止重建过程中出错却静默通过。
    for table_name in target_tables:
        expected = set(target.tables[table_name].columns)
        actual = set(db.table_columns(conn, table_name))
        if expected != actual:
            raise SchemaError(
                f"表 {table_name} 对齐失败：缺少 {sorted(expected - actual)}，"
                f"多出 {sorted(actual - expected)}"
            )

    validate(conn, target)


def validate(conn: sqlite3.Connection, target: Version) -> None:
    """校验目标版本的列类型与索引确实存在。

    Room 运行时不重新计算 schema，只比对 identity hash；
    所以这里多校一道，避免出现“hash 对了、查询却因为列类型/索引不对而炸”的情况。
    """
    for table_name, table in target.tables.items():
        rows = conn.execute(f'PRAGMA table_info({_quoted(table_name)})').fetchall()
        actual_types = {row[1]: (row[2] or "").upper() for row in rows}
        expected_types = {
            name: (column.type or "").upper()
            for name, column in table.columns.items()
        }
        if set(actual_types) != set(expected_types):
            raise SchemaError(
                f"表 {table_name} 列集合校验失败："
                f"{sorted(set(expected_types) - set(actual_types))} 缺失，"
                f"{sorted(set(actual_types) - set(expected_types))} 多余"
            )
        mismatch = {
            name: (expected_types[name], actual_types[name])
            for name in expected_types
            if expected_types[name] != actual_types[name]
        }
        if mismatch:
            raise SchemaError(f"表 {table_name} 列类型不一致：{mismatch}")

        index_rows = conn.execute(
            f'PRAGMA index_list({_quoted(table_name)})'
        ).fetchall()
        actual_indices = {
            row[1] for row in index_rows
            if not str(row[1]).startswith("sqlite_autoindex")
        }
        expected_indices = {index["name"] for index in table.indices}
        missing = expected_indices - actual_indices
        if missing:
            raise SchemaError(f"表 {table_name} 缺少索引：{sorted(missing)}")
