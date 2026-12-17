"""Operit AI 数据库备份 → 统一中间模型。

Operit 的备份是 Room 数据库的 ZIP（app_database + -wal + -shm），
聊天表为 chats / messages / message_variants。供应商配置在应用偏好里，
不在这个数据库备份中，所以只能导入聊天记录。
"""

from __future__ import annotations

import sqlite3
import tempfile
import zipfile
from pathlib import Path

from .. import archive
from .model import (
    ImportedConversation,
    ImportedMessage,
    ImportedResult,
    normalize_role,
    text_part,
)

SOURCE = "Operit"


def is_operit(path: Path) -> bool:
    if zipfile.is_zipfile(path):
        try:
            with zipfile.ZipFile(path) as zf:
                names = zf.namelist()
        except (OSError, zipfile.BadZipFile):
            return False
        return any(
            n.rstrip("/").endswith("app_database")
            or n.rstrip("/").endswith("app_database.db")
            for n in names
        )
    return _db_has_chats(path)


def _db_has_chats(path: Path) -> bool:
    try:
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            names = {row[0] for row in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
        finally:
            con.close()
        return "chats" in names and "messages" in names
    except sqlite3.Error:
        return False


def load(path: Path) -> ImportedResult:
    result = ImportedResult(source=SOURCE, source_name=Path(path).name)
    if not zipfile.is_zipfile(path):
        # 直接传入 app_database 时先复制到临时目录（连同 -wal/-shm），
        # 避免 SQLite 打开 WAL 库时做恢复/checkpoint 改写原备份。
        with tempfile.TemporaryDirectory(prefix="operit-") as tmp:
            root = Path(tmp)
            base = Path(path).name
            for src, suffix in ((Path(path), ""),
                                (Path(str(path) + "-wal"), "-wal"),
                                (Path(str(path) + "-shm"), "-shm")):
                if src.exists():
                    (root / (base + suffix)).write_bytes(src.read_bytes())
            _read_database(root / base, result)
        result.warnings.append("Operit 的供应商配置不包含在数据库备份里，未导入")
        return result

    with tempfile.TemporaryDirectory(prefix="operit-") as tmp:
        root = Path(tmp)
        with zipfile.ZipFile(path) as zf:
            db_entry = None
            for name in zf.namelist():
                base = Path(name).name
                if base in ("app_database", "app_database.db"):
                    db_entry = name
                if base in ("app_database", "app_database.db",
                            "app_database-wal", "app_database-shm",
                            "app_database.db-wal", "app_database.db-shm"):
                    (root / base).write_bytes(archive.read_zip_member(zf, name))
            if db_entry is None:
                raise ValueError("Operit 备份里找不到 app_database")
        target = root / Path(db_entry).name
        _read_database(target, result)
    result.warnings.append("Operit 的供应商配置不包含在数据库备份里，未导入")
    return result


def _read_database(db_path: Path, result: ImportedResult) -> None:
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        tables = {row[0] for row in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        if "chats" not in tables or "messages" not in tables:
            raise ValueError("这不是 Operit 的数据库（缺少 chats/messages）")
        has_variants = "message_variants" in tables
        chats = con.execute(
            "SELECT * FROM chats ORDER BY updatedAt DESC").fetchall()
        for chat in chats:
            chat_id = str(chat["id"])
            rows = con.execute(
                "SELECT * FROM messages WHERE chatId=? "
                "ORDER BY orderIndex ASC, timestamp ASC",
                (chat_id,),
            ).fetchall()
            messages = []
            for row in rows:
                content = row["content"] or ""
                keys = set(row.keys())
                selected = int(row["selectedVariantIndex"] or 0)                     if "selectedVariantIndex" in keys else 0
                if has_variants and selected > 0:
                    variant = con.execute(
                        "SELECT content FROM message_variants "
                        "WHERE chatId=? AND messageTimestamp=? AND variantIndex=?",
                        (chat_id, row["timestamp"], selected),
                    ).fetchone()
                    if variant and variant["content"] is not None:
                        content = variant["content"]
                if not content:
                    continue
                messages.append(ImportedMessage(
                    role=normalize_role(str(row["sender"] or "")),
                    parts=[text_part(str(content))],
                    created_at_ms=int(row["timestamp"] or 0),
                ))
            if not messages:
                continue
            result.conversations.append(ImportedConversation(
                title=str(chat["title"] or "未命名会话"),
                messages=messages,
                created_at_ms=int(chat["createdAt"] or 0),
                updated_at_ms=int(chat["updatedAt"] or 0),
                source_id=chat_id,
            ))
    finally:
        con.close()
