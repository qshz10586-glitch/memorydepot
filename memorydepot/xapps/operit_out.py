"""统一中间模型 → Operit Room 数据库备份 ZIP。

Operit 只支持整库恢复（RoomDatabaseRestoreManager 只校验 ZIP 里有 app_database）。
生成一个 v2 schema 的数据库（chats/messages + 索引），让 Operit 启动时用自己的
Room 迁移链 2→21 升到当前版本。ZIP 里同时放空的 -wal/-shm，满足它的恢复检查。
"""

from __future__ import annotations

import sqlite3
import tempfile
import time
import uuid
import zipfile
from pathlib import Path

from ..atomic import atomic_output
from .model import ImportedResult

DB_NAME = "app_database"


def _stamp() -> str:
    return time.strftime("%Y%m%d_%H%M%S")


def _message_text(message) -> str:
    texts = [str(part["text"]) for part in message.parts
             if part.get("type") == "text" and isinstance(part.get("text"), str)]
    if texts:
        return "\n".join(t for t in texts if t).strip()
    reasoning = [str(part.get("reasoning")) for part in message.parts
                 if part.get("type") == "reasoning" and part.get("reasoning")]
    if reasoning:
        return "\n".join(reasoning).strip()
    labels = [f"[工具 {part.get('toolName') or 'tool'}]"
              for part in message.parts if part.get("type") == "tool"]
    return "\n".join(labels)


def _create_database(path: Path, imported: ImportedResult) -> int:
    conn = sqlite3.connect(str(path))
    try:
        # v2 schema：Operit 的 MIGRATION_1_2 建表形状。
        conn.executescript(
            """
            CREATE TABLE chats (
                id TEXT NOT NULL, title TEXT NOT NULL,
                createdAt INTEGER NOT NULL, updatedAt INTEGER NOT NULL,
                inputTokens INTEGER NOT NULL DEFAULT 0,
                outputTokens INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY(id)
            );
            CREATE TABLE messages (
                messageId INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL,
                chatId TEXT NOT NULL, sender TEXT NOT NULL, content TEXT NOT NULL,
                timestamp INTEGER NOT NULL, orderIndex INTEGER NOT NULL,
                FOREIGN KEY(chatId) REFERENCES chats(id) ON DELETE CASCADE
            );
            CREATE INDEX index_messages_chatId ON messages(chatId);
            """
        )
        count = 0
        for conversation in imported.conversations:
            rows = [(m, _message_text(m)) for m in conversation.messages]
            rows = [(m, text) for m, text in rows if text]
            if not rows:
                continue
            chat_id = str(uuid.uuid4())
            created = int(conversation.created_at_ms or rows[0][0].created_at_ms or 0)
            updated = int(conversation.updated_at_ms or rows[-1][0].created_at_ms or created)
            conn.execute(
                "INSERT INTO chats (id,title,createdAt,updatedAt,inputTokens,outputTokens) "
                "VALUES (?,?,?,?,0,0)",
                (chat_id, conversation.title or "未命名会话", created, updated),
            )
            for index, (message, text) in enumerate(rows):
                sender = "user" if message.role == "user" else "ai"
                conn.execute(
                    "INSERT INTO messages (chatId,sender,content,timestamp,orderIndex) "
                    "VALUES (?,?,?,?,?)",
                    (chat_id, sender, text, int(message.created_at_ms or created), index),
                )
            count += 1
        conn.execute("PRAGMA user_version = 2")
        conn.commit()
        conn.execute("PRAGMA journal_mode=DELETE")
        return count
    finally:
        conn.close()


def write(imported: ImportedResult, out_path: Path, progress=None,
          app_version: str | None = None) -> Path:
    def tick(pct, label):
        if progress:
            try:
                progress(pct, label)
            except Exception:
                pass

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="operit-out-") as tmp:
        database = Path(tmp) / DB_NAME
        tick(15, "生成 Operit 数据库")
        count = _create_database(database, imported)
        if count == 0:
            raise ValueError("没有可导出的聊天记录")
        tick(80, "打包备份")
        with atomic_output(out_path) as tmp_path:
            with zipfile.ZipFile(tmp_path, "w", zipfile.ZIP_DEFLATED) as zf:
                zf.write(database, DB_NAME)
                # Operit 恢复时如果目标目录存在 -wal/-shm 会要求备份里也有；放空文件最稳。
                zf.writestr(f"{DB_NAME}-wal", b"")
                zf.writestr(f"{DB_NAME}-shm", b"")
    imported.notes.append(
        f"导出到 Operit {app_version or '1.12.x'} 数据库备份：{count} 个会话（只含正文）")
    if imported.providers:
        imported.warnings.append(
            "Operit 的供应商配置不在数据库备份里，供应商未导出")
    imported.notes.append(
        "在 Operit 的聊天备份里选择该 ZIP 恢复；整库恢复会替换 Operit 本地聊天记录")
    tick(100, "完成")
    return out_path


def default_output_name() -> str:
    return f"memorydepot_to_operit_{_stamp()}.zip"
