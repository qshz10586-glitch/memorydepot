"""转换报告：人类可读文本 + 机器可读 JSON。"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field

from . import db


@dataclass
class Report:
    source_version: int = 0
    target_version: int = 0
    source_identity: str | None = None
    target_identity: str | None = None
    applied_transforms: list[str] = field(default_factory=list)
    dropped_tables: list[str] = field(default_factory=list)
    created_tables: list[str] = field(default_factory=list)
    rebuilt_tables: list[str] = field(default_factory=list)
    added_columns: list[str] = field(default_factory=list)
    dropped_columns: list[str] = field(default_factory=list)
    preserved_tables: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    counts_before: dict[str, int] = field(default_factory=dict)
    counts_after: dict[str, int] = field(default_factory=dict)
    output_path: str | None = None

    def current_tables(self, conn: sqlite3.Connection) -> set[str]:
        return set(db.table_names(conn))

    def as_dict(self) -> dict:
        return {
            "source_version": self.source_version,
            "target_version": self.target_version,
            "source_identity": self.source_identity,
            "target_identity": self.target_identity,
            "applied_transforms": self.applied_transforms,
            "dropped_tables": self.dropped_tables,
            "created_tables": self.created_tables,
            "rebuilt_tables": self.rebuilt_tables,
            "added_columns": self.added_columns,
            "dropped_columns": self.dropped_columns,
            "preserved_tables": self.preserved_tables,
            "notes": self.notes,
            "warnings": self.warnings,
            "counts_before": self.counts_before,
            "counts_after": self.counts_after,
            "output_path": self.output_path,
        }

    def to_text(self) -> str:
        lines = [
            f"源数据库版本：{self.source_version}",
            f"目标数据库版本：{self.target_version}",
            f"源 identity：{self.source_identity or '无'}",
            f"目标 identity：{self.target_identity}",
        ]
        if self.applied_transforms:
            lines.append("执行的断点转换：" + "、".join(self.applied_transforms))
        if self.dropped_tables:
            lines.append("删除的表：" + "、".join(self.dropped_tables))
        if self.created_tables:
            lines.append("新建的表：" + "、".join(self.created_tables))
        if self.dropped_columns:
            lines.append("删除的列：" + "、".join(self.dropped_columns))
        if self.added_columns:
            lines.append("补上的列：" + "、".join(self.added_columns))
        if self.preserved_tables:
            lines.append("保留的未知表：" + "、".join(self.preserved_tables))
        for note in self.notes:
            lines.append("· " + note)
        for warning in self.warnings:
            lines.append("! " + warning)
        if self.counts_before:
            lines.append(
                "转换前："
                + "，".join(f"{k} {v}" for k, v in self.counts_before.items())
            )
        if self.counts_after:
            lines.append(
                "转换后："
                + "，".join(f"{k} {v}" for k, v in self.counts_after.items())
            )
        if self.output_path:
            lines.append("输出：" + self.output_path)
        return "\n".join(lines)
