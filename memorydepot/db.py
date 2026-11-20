"""SQLite 读写与状态检查。

只做底层操作，不理解业务语义。
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

DB_NAME = "rikka_hub.db"
WAL_NAME = DB_NAME + "-wal"
SHM_NAME = DB_NAME + "-shm"
ROOM_MASTER_TABLE = "room_master_table"
ROOM_MASTER_ID = 42


@dataclass
class DbInfo:
    version: int
    identity_hash: str | None
    integrity: str
    tables: dict[str, list[str]] = field(default_factory=dict)

    @property
    def integrity_ok(self) -> bool:
        return self.integrity == "ok"


def connect(path: str | Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path), isolation_level=None)
    conn.row_factory = sqlite3.Row
    # 降级过程中会删表、删列，外键约束会挡住操作；备份恢复本身也只依赖完整性检查。
    conn.execute("PRAGMA foreign_keys=OFF")
    return conn


def table_names(conn: sqlite3.Connection) -> list[str]:
    rows = conn.execute(
        "SELECT name FROM sqlite_master "
        "WHERE type='table' AND name NOT LIKE 'sqlite_%'"
    ).fetchall()
    return [row[0] for row in rows]


def _quote_ident(name: str) -> str:
    """把表名安全地放进 SQL 标识符位置（备份里的表名来自不可信文件）。"""
    return '"' + str(name).replace('"', '""') + '"'


def table_columns(conn: sqlite3.Connection, table: str) -> list[str]:
    rows = conn.execute(f'PRAGMA table_info({_quote_ident(table)})').fetchall()
    return [row[1] for row in rows]


def index_names(conn: sqlite3.Connection) -> list[tuple[str, str]]:
    """返回 (索引名, 所属表名)，排除 SQLite 自动索引。"""
    rows = conn.execute(
        "SELECT name, tbl_name FROM sqlite_master "
        "WHERE type='index' AND sql IS NOT NULL AND name NOT LIKE 'sqlite_%'"
    ).fetchall()
    return [(row[0], row[1]) for row in rows]


def read_identity(conn: sqlite3.Connection) -> str | None:
    try:
        row = conn.execute(
            f"SELECT identity_hash FROM {ROOM_MASTER_TABLE} WHERE id=?",
            (ROOM_MASTER_ID,),
        ).fetchone()
    except sqlite3.Error:
        return None
    return row[0] if row else None


def read_info(path: str | Path) -> DbInfo:
    conn = connect(path)
    try:
        version = int(conn.execute("PRAGMA user_version").fetchone()[0])
        try:
            integrity = str(conn.execute("PRAGMA integrity_check").fetchone()[0])
        except sqlite3.Error as exc:  # 极端损坏时 integrity_check 本身也可能报错
            integrity = f"error: {exc}"
        tables = {name: table_columns(conn, name) for name in table_names(conn)}
        return DbInfo(
            version=version,
            identity_hash=read_identity(conn),
            integrity=integrity,
            tables=tables,
        )
    finally:
        conn.close()


def count_rows(conn: sqlite3.Connection, table: str) -> int:
    try:
        return int(conn.execute(
            f'SELECT COUNT(*) FROM {_quote_ident(table)}').fetchone()[0])
    except sqlite3.Error:
        return 0


def checkpoint(conn: sqlite3.Connection) -> None:
    conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")


def set_journal_delete(conn: sqlite3.Connection) -> None:
    conn.execute("PRAGMA journal_mode=DELETE")


def vacuum(conn: sqlite3.Connection) -> None:
    conn.execute("VACUUM")


def remove_sidecars(db_path: str | Path) -> None:
    db_path = Path(db_path)
    for suffix in ("-wal", "-shm"):
        sidecar = Path(str(db_path) + suffix)
        if sidecar.exists():
            sidecar.unlink()


def stamp_version(conn: sqlite3.Connection, version: int, identity_hash: str) -> None:
    """把 Room 的版本号与 identity hash 改成目标值。

    Room 打开数据库时只比对 room_master_table 里的 hash 与自身常量；
    只要表结构已经是目标版本的形状，就能直接打开而不触发迁移。
    """
    conn.execute(
        f"CREATE TABLE IF NOT EXISTS {ROOM_MASTER_TABLE} "
        "(id INTEGER PRIMARY KEY, identity_hash TEXT)"
    )
    conn.execute(
        f"INSERT OR REPLACE INTO {ROOM_MASTER_TABLE} (id, identity_hash) VALUES (?, ?)",
        (ROOM_MASTER_ID, identity_hash),
    )
    conn.execute(f"PRAGMA user_version = {int(version)}")
