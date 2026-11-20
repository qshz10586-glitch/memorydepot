"""迁移图的基本类型。

每条边代表上游一个版本迁移（from -> to），同时提供正向和反向实现。
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import Callable


@dataclass
class TransformContext:
    target_version: int
    catalog: object
    storage: str          # "message_node" 或 "nodes"
    report: object
    direction: str        # "up" / "down" / "same"


@dataclass
class Migration:
    frm: int
    to: int
    name: str
    forward: Callable[[sqlite3.Connection, TransformContext], None]
    reverse: Callable[[sqlite3.Connection, TransformContext], None]

    def up_crosses(self, source: int, target: int) -> bool:
        return source <= self.frm and target >= self.to

    def down_crosses(self, source: int, target: int) -> bool:
        return source >= self.to and target <= self.frm
