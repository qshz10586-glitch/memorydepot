"""版本目录：每个数据库版本的表结构、列信息与 Room identity hash。

catalog.json 由 tools/gen_catalog.py 从上游 app/schemas/*.json 生成，
这里只负责加载与查询。
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DEFAULT_CATALOG = DATA_DIR / "catalog.json"
APP_VERSIONS = DATA_DIR / "app_versions.json"

# 支持的最低版本：1.0.0 对应 DB 8；0.x 格式不同，暂不覆盖。
MIN_TARGET = 8


@dataclass
class Column:
    name: str
    type: str
    not_null: bool
    default: str | None
    primary_key: bool = False


@dataclass
class Table:
    name: str
    create_sql: str
    columns: dict[str, Column] = field(default_factory=dict)
    indices: list[dict] = field(default_factory=list)


@dataclass
class Version:
    version: int
    identity_hash: str
    tables: dict[str, Table] = field(default_factory=dict)

    @property
    def table_names(self) -> set[str]:
        return set(self.tables)


@dataclass
class Catalog:
    versions: dict[int, Version] = field(default_factory=dict)
    generated_at: str | None = None
    app_versions: dict[int, list[str]] = field(default_factory=dict)

    def apps_for(self, db_version: int) -> list[str]:
        return list(self.app_versions.get(int(db_version), []))

    def get(self, version: int) -> Version:
        try:
            return self.versions[int(version)]
        except KeyError as exc:
            raise KeyError(f"catalog 中没有数据库版本 {version}") from exc

    @property
    def max_version(self) -> int:
        return max(self.versions) if self.versions else 0

    @property
    def min_version(self) -> int:
        return min(self.versions) if self.versions else 0

    def supported_targets(self) -> list[int]:
        return sorted(v for v in self.versions if v >= MIN_TARGET)

    def known_room_tables(self) -> set[str]:
        names: set[str] = set()
        for version in self.versions.values():
            names |= version.table_names
        return names


def load(path: str | Path | None = None) -> Catalog:
    catalog_path = Path(path) if path else DEFAULT_CATALOG
    if not catalog_path.exists():
        raise FileNotFoundError(
            f"找不到 {catalog_path}，先运行 python tools/gen_catalog.py 生成"
        )
    raw = json.loads(catalog_path.read_text(encoding="utf-8"))
    versions: dict[int, Version] = {}
    for key, item in raw.get("versions", {}).items():
        tables: dict[str, Table] = {}
        for name, table in item.get("tables", {}).items():
            columns = {
                col_name: Column(
                    name=col_name,
                    type=col.get("type", ""),
                    not_null=bool(col.get("not_null", False)),
                    default=col.get("default"),
                    primary_key=bool(col.get("primary_key", False)),
                )
                for col_name, col in table.get("columns", {}).items()
            }
            tables[name] = Table(
                name=name,
                create_sql=table["create_sql"],
                columns=columns,
                indices=table.get("indices", []),
            )
        versions[int(key)] = Version(
            version=int(key),
            identity_hash=item["identity_hash"],
            tables=tables,
        )
    result = Catalog(versions=versions, generated_at=raw.get("generated_at"))
    if catalog_path.name == "catalog_agent.json":
        result.app_versions = load_app_versions(APP_VERSIONS.with_name("app_versions_agent.json"))
    else:
        result.app_versions = load_app_versions()
    return result


def _version_key(text: str) -> tuple:
    """自然版本排序：1.4.9 在 1.4.10 之前，而不是按字符串比较。"""
    parts = re.findall(r"\d+|[A-Za-z]+", text)
    return tuple((0, int(p)) if p.isdigit() else (1, p.lower()) for p in parts)


def load_app_versions(path: str | Path | None = None) -> dict[int, list[str]]:
    """加载 App 版本 → 数据库版本的对照点（只含人工核对过的版本）。"""
    mapping_path = Path(path) if path else APP_VERSIONS
    if not mapping_path.exists():
        return {}
    raw = json.loads(mapping_path.read_text(encoding="utf-8"))
    result: dict[int, list[str]] = {}
    for point in raw.get("points", []):
        db_version = int(point["db_version"])
        result.setdefault(db_version, []).append(str(point["app_version"]))
    for versions in result.values():
        versions.sort(key=_version_key)
    return result
