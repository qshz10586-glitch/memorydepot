"""按 catalog 的真实 DDL 合成各版本测试备份。"""

from __future__ import annotations

import json
import sqlite3
import zipfile
from pathlib import Path

from memorydepot import catalog as catalog_mod
from memorydepot import db

SETTINGS = {
    "init": True,
    "launchCount": 7,
    "assistants": [{"id": "asst-1", "name": "Test"}],
    "providers": [{"id": "prov-1", "name": "Test"}],
}

SHORT = {
    "Text": "text",
    "Image": "image",
    "Document": "document",
    "Reasoning": "reasoning",
    "Search": "search",
    "ToolCall": "tool_call",
    "ToolResult": "tool_result",
    "Tool": "tool",
    "ServerTool": "server_tool",
}


def part_type(name: str, version: int) -> str:
    if version <= 13:
        return f"me.rerere.ai.ui.UIMessagePart.{name}"
    return SHORT[name]


def assistant_message(version: int) -> dict:
    parts = [{"type": part_type("Text", version), "text": "hello"}]
    if version >= 16:
        parts.append({
            "type": part_type("Tool", version),
            "toolCallId": "tool-1",
            "toolName": "calc",
            "input": json.dumps({"a": 1}),
            "output": [{"type": part_type("Text", version), "text": "42"}],
            "approvalState": {"type": "auto"},
        })
    else:
        parts.append({
            "type": part_type("ToolCall", version),
            "toolCallId": "tool-1",
            "toolName": "calc",
            "arguments": json.dumps({"a": 1}),
            "approvalState": {"type": "auto"},
        })
    return {
        "id": "msg-assistant",
        "role": "assistant",
        "createdAt": "2026-01-01T00:00:00+00:00",
        "modelId": "model-1",
        "usage": {"promptTokens": 10, "completionTokens": 5, "cachedTokens": 0},
        "parts": parts,
    }


def tool_message(version: int) -> dict:
    return {
        "id": "msg-tool",
        "role": "tool",
        "parts": [{
            "type": part_type("ToolResult", version),
            "toolCallId": "tool-1",
            "toolName": "calc",
            "content": 42,
            "arguments": {"a": 1},
        }],
    }


def sample_nodes(version: int) -> list[dict]:
    nodes = [{
        "id": "node-1",
        "messages": [assistant_message(version)],
        "selectIndex": 0,
    }]
    if version <= 15:
        nodes.append({
            "id": "node-2",
            "messages": [tool_message(version)],
            "selectIndex": 0,
        })
    return nodes


def _insert(conn: sqlite3.Connection, table: str, row: dict) -> None:
    columns = set(db.table_columns(conn, table))
    filtered = {key: value for key, value in row.items() if key in columns}
    if not filtered:
        return
    names = ", ".join(f'"{key}"' for key in filtered)
    marks = ", ".join("?" for _ in filtered)
    conn.execute(
        f'INSERT INTO "{table}" ({names}) VALUES ({marks})',
        tuple(filtered.values()),
    )


def create_database(path: Path, version: int, catalog: catalog_mod.Catalog) -> sqlite3.Connection:
    conn = sqlite3.connect(path, isolation_level=None)
    conn.execute("PRAGMA foreign_keys=OFF")
    target = catalog.get(version)
    for table in target.tables.values():
        conn.execute(table.create_sql)
        for index in table.indices:
            if index.get("create_sql"):
                conn.execute(index["create_sql"])
    db.stamp_version(conn, version, target.identity_hash)
    return conn


def seed(conn: sqlite3.Connection, version: int) -> None:
    tables = set(db.table_names(conn))
    nodes = sample_nodes(version)

    row = {
        "id": "conv-1",
        "assistant_id": "asst-1",
        "title": "Hello",
        "nodes": json.dumps(nodes, ensure_ascii=False) if "message_node" not in tables else "[]",
        "create_at": 1000,
        "update_at": 2000,
        "suggestions": "[]",
        "is_pinned": 0,
        "custom_system_prompt": "be nice",
        "mode_injection_ids": "[]",
        "lorebook_ids": "[]",
        "workspace_cwd": "/tmp",
        "folder_id": "",
        "config": "",
        "truncate_index": -1,
        "usage": None,
    }
    _insert(conn, "ConversationEntity", row)

    if "message_node" in tables:
        for index, node in enumerate(nodes):
            _insert(conn, "message_node", {
                "id": node["id"],
                "conversation_id": "conv-1",
                "node_index": index,
                "messages": json.dumps(node["messages"], ensure_ascii=False),
                "select_index": node.get("selectIndex", 0),
            })

    if "memory_file" in tables:
        _insert(conn, "memory_file", {
            "assistant_id": "asst-1",
            "path": "/profile.md",
            "content": (
                "---\nname: profile\ndescription: Who the user is\n---\n\n"
                "- [stated] likes cats\n"
                "- [stated] lives in Shanghai\n"
            ),
            "updated_at": 3000,
        })
    if "MemoryEntity" in tables:
        _insert(conn, "MemoryEntity", {
            "assistant_id": "asst-1",
            "content": "legacy memory",
        })
    if "usage_record" in tables:
        _insert(conn, "usage_record", {
            "created_at": 2000,
            "source": "CHAT",
            "provider_id": "prov-1",
            "model_id": "model-1",
            "model_name": "Test",
            "assistant_id": "asst-1",
            "conversation_id": "conv-1",
            "prompt_tokens": 10,
            "completion_tokens": 5,
            "cached_tokens": 0,
        })
    if "managed_files" in tables:
        _insert(conn, "managed_files", {
            "folder": "upload",
            "relative_path": "upload/hello.txt",
            "display_name": "hello.txt",
            "mime_type": "text/plain",
            "size_bytes": 5,
            "created_at": 1000,
            "updated_at": 2000,
        })


def build_backup(
    directory: Path,
    version: int = 32,
    catalog: catalog_mod.Catalog | None = None,
) -> Path:
    catalog = catalog or catalog_mod.load()
    directory.mkdir(parents=True, exist_ok=True)
    db_path = directory / db.DB_NAME
    for suffix in ("", "-wal", "-shm"):
        existing = Path(str(db_path) + suffix)
        if existing.exists():
            existing.unlink()
    conn = create_database(db_path, version, catalog)
    try:
        seed(conn, version)
    finally:
        conn.close()
    db.remove_sidecars(db_path)

    upload = directory / "upload"
    upload.mkdir(exist_ok=True)
    (upload / "hello.txt").write_text("hello", encoding="utf-8")

    settings = directory / "settings.json"
    settings.write_text(json.dumps(SETTINGS, ensure_ascii=False), encoding="utf-8")

    zip_path = directory / f"backup-v{version}.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(settings, "settings.json")
        zf.write(db_path, db.DB_NAME)
        zf.write(upload / "hello.txt", "upload/hello.txt")
    return zip_path
