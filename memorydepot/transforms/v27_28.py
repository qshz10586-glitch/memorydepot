"""27 -> 28：MemoryEntity 合并成 memory_file 的 /profile.md；反向拆回。"""

from __future__ import annotations

import re
import sqlite3
import time

from .. import db
from .base import TransformContext

PROFILE_PATH = "/profile.md"

_LIST_ITEM = re.compile(r"^\s*[-*+]\s+(?:\[stated\]\s*)?(.+?)\s*$", re.I | re.M)
_FRONTMATTER = re.compile(r"\A---\s*\n.*?\n---\s*\n", re.S)


def strip_frontmatter(content: str) -> str:
    return _FRONTMATTER.sub("", content, count=1).strip()


def extract_items(content: str) -> list[str]:
    body = strip_frontmatter(content)
    items = [m.group(1) for m in _LIST_ITEM.finditer(body) if m.group(1).strip()]
    if items:
        return items
    body = body.strip()
    return [body] if body else []


def _build_profile(contents: list[str]) -> str | None:
    lines = []
    for content in contents:
        cleaned = " ".join(line.strip() for line in (content or "").splitlines()).strip()
        if cleaned:
            lines.append(cleaned)
    if not lines:
        return None
    body = "\n".join(f"- [stated] {line}" for line in lines)
    return (
        "---\n"
        "name: profile\n"
        "description: Who the user is\n"
        "---\n\n"
        f"{body}\n"
    )


def forward(conn: sqlite3.Connection, ctx: TransformContext) -> None:
    tables = set(db.table_names(conn))
    target = ctx.catalog.get(28).tables.get("memory_file")
    if "MemoryEntity" not in tables or target is None:
        return

    conn.execute(target.create_sql)
    rows = conn.execute(
        'SELECT assistant_id, content FROM "MemoryEntity" ORDER BY id'
    ).fetchall()
    grouped: dict[str, list[str]] = {}
    for assistant_id, content in rows:
        grouped.setdefault(assistant_id, []).append(content)

    now = int(time.time() * 1000)
    migrated = 0
    for assistant_id, contents in grouped.items():
        profile = _build_profile(contents)
        if profile is None:
            continue
        conn.execute(
            'INSERT OR REPLACE INTO "memory_file" '
            "(assistant_id, path, content, updated_at) VALUES (?, ?, ?, ?)",
            (assistant_id, PROFILE_PATH, profile, now),
        )
        migrated += 1
    ctx.report.notes.append(
        f"27→28：{migrated} 个助手的 MemoryEntity 合并成 {PROFILE_PATH}"
    )


def reverse(conn: sqlite3.Connection, ctx: TransformContext) -> None:
    tables = set(db.table_names(conn))
    if "memory_file" not in tables:
        return
    target = ctx.catalog.get(27).tables.get("MemoryEntity")
    if target is None:
        return
    conn.execute(target.create_sql)

    rows = conn.execute(
        'SELECT assistant_id, path, content FROM "memory_file"'
    ).fetchall()
    restored = 0
    for assistant_id, path, content in rows:
        if path != PROFILE_PATH:
            ctx.report.warnings.append(f"旧版本没有 {path} 的结构，已丢弃")
            continue
        for item in extract_items(content or ""):
            conn.execute(
                'INSERT INTO "MemoryEntity" (assistant_id, content) VALUES (?, ?)',
                (assistant_id, item),
            )
            restored += 1

    ctx.report.notes.append(
        f"28→27：从 memory_file 还原 {restored} 条记忆"
    )
