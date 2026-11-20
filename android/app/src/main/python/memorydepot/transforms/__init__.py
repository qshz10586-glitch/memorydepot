"""双向迁移图。只登记改过数据形状的边；纯加列/加表由 schema.align 处理。"""

from __future__ import annotations

from .base import Migration, TransformContext
from . import v11_12, v15_16, v27_28, v28_29, v29_30, v30_31

MIGRATIONS: list[Migration] = [
    Migration(11, 12, "message_node", v11_12.forward, v11_12.reverse),
    Migration(15, 16, "tool_parts", v15_16.forward, v15_16.reverse),
    Migration(27, 28, "memory_files", v27_28.forward, v27_28.reverse),
    Migration(28, 29, "memory_consolidation", v28_29.forward, v28_29.reverse),
    Migration(29, 30, "translation_history", v29_30.forward, v29_30.reverse),
    Migration(30, 31, "usage_record", v30_31.forward, v30_31.reverse),
]


def up_chain(source: int, target: int) -> list[Migration]:
    if source >= target:
        return []
    return sorted(
        (edge for edge in MIGRATIONS if edge.up_crosses(source, target)),
        key=lambda edge: edge.frm,
    )


def down_chain(source: int, target: int) -> list[Migration]:
    if source <= target:
        return []
    return sorted(
        (edge for edge in MIGRATIONS if edge.down_crosses(source, target)),
        key=lambda edge: edge.frm,
        reverse=True,
    )


__all__ = ["MIGRATIONS", "up_chain", "down_chain", "Migration", "TransformContext"]
