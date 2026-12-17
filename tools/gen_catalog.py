"""从上游 app/schemas/*.json 生成 data/catalog.json。

只保存版本号、identityHash、建表 SQL 与列信息这些“接口元数据”，
不复制上游 Kotlin 代码。上游加新 schema 后重跑本脚本即可。
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

RAW_URL = (
    "https://raw.githubusercontent.com/{repo}/{branch}/"
    "app/schemas/me.rerere.rikkahub.data.db.AppDatabase/{version}.json"
)
PROXIES = ["http://127.0.0.1:7910", "http://127.0.0.1:7897", "http://127.0.0.1:7890", None]


def _download(url: str, timeout: int) -> bytes:
    last_error: Exception | None = None
    for proxy in PROXIES:
        handlers = []
        if proxy:
            handlers.append(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
        else:
            handlers.append(urllib.request.ProxyHandler({}))
        opener = urllib.request.build_opener(*handlers)
        request = urllib.request.Request(url, headers={"User-Agent": "memorydepot-catalog/0.1"})
        try:
            with opener.open(request, timeout=timeout) as response:
                return response.read()
        except Exception as exc:  # noqa: BLE001 - 逐个代理重试
            last_error = exc
    raise RuntimeError(f"下载失败：{url}（最后错误：{last_error}）")


def _load_schema(version: int, cache_dir: Path, timeout: int, refresh: bool,
                 repo: str, branch: str) -> dict:
    cache = cache_dir / f"{version}.json"
    if cache.exists() and not refresh:
        return json.loads(cache.read_text(encoding="utf-8"))
    data = _download(
        RAW_URL.format(version=version, repo=repo, branch=branch), timeout
    )
    parsed = json.loads(data)
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(parsed, ensure_ascii=False), encoding="utf-8")
    return parsed


def _columns(entity: dict) -> dict:
    pk = set(entity.get("primaryKey", {}).get("columnNames", []))
    return {
        field["columnName"]: {
            "type": field.get("affinity", ""),
            "not_null": bool(field.get("notNull", False)),
            "default": field.get("defaultValue"),
            "primary_key": field["columnName"] in pk,
        }
        for field in entity.get("fields", [])
    }


def build_catalog(min_version: int, max_version: int, cache_dir: Path, timeout: int,
                  refresh: bool, repo: str, branch: str) -> tuple[dict, list[int]]:
    versions: dict[str, dict] = {}
    missing: list[int] = []
    for version in range(min_version, max_version + 1):
        try:
            schema = _load_schema(version, cache_dir, timeout, refresh, repo, branch)
        except Exception as exc:  # noqa: BLE001
            print(f"  跳过 v{version}：{exc}", file=sys.stderr)
            missing.append(version)
            continue
        database = schema.get("database", {})
        tables = {}
        for entity in database.get("entities", []):
            name = entity["tableName"]
            create_sql = entity["createSql"].replace("${TABLE_NAME}", name)
            indices = []
            for index in entity.get("indices", []):
                indices.append({
                    "name": index["name"],
                    "unique": bool(index.get("unique", False)),
                    "column_names": index.get("columnNames", []),
                    "create_sql": index.get("createSql", "").replace("${TABLE_NAME}", name),
                })
            tables[name] = {
                "create_sql": create_sql,
                "columns": _columns(entity),
                "indices": indices,
            }
        versions[str(version)] = {
            "identity_hash": database.get("identityHash", ""),
            "tables": tables,
        }
        print(f"  v{version}: {len(tables)} 张表")
    return {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "source": f"https://github.com/{repo}/tree/{branch}/app/schemas",
        "versions": versions,
    }, missing


def main(argv=None) -> int:
    root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser()
    parser.add_argument("--min-version", type=int, default=1)
    parser.add_argument("--max-version", type=int, default=35)
    parser.add_argument("--cache", default=str(root / "data" / "schemas"))
    parser.add_argument("--out", default=str(root / "data" / "catalog.json"))
    parser.add_argument("--timeout", type=int, default=20)
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--repo", default="rikkahub/rikkahub")
    parser.add_argument("--branch", default="master")
    parser.add_argument("--allow-missing", action="store_true",
                        help="个别版本下载失败时仍写出 catalog（不推荐）")
    parser.add_argument("--force-shrink", action="store_true",
                        help="允许写出比现有 catalog 更少/更旧的版本集合")
    args = parser.parse_args(argv)

    catalog, missing = build_catalog(
        args.min_version, args.max_version, Path(args.cache), args.timeout,
        args.refresh, args.repo, args.branch,
    )
    out = Path(args.out)
    new_versions = {int(key) for key in catalog["versions"]}
    if missing and not args.allow_missing:
        raise SystemExit(
            f"有 {len(missing)} 个版本下载失败：{missing[:10]}"
            f"{'…' if len(missing) > 10 else ''}；未写出 {out}。"
            "请检查网络后重试，或确认无误后加 --allow-missing。"
        )
    if out.exists() and not args.force_shrink:
        try:
            existing = json.loads(out.read_text(encoding="utf-8"))
            old_max = max((int(key) for key in existing.get("versions", {})), default=0)
        except (ValueError, OSError):
            old_max = 0
        if new_versions and max(new_versions) < old_max:
            raise SystemExit(
                f"拒绝写入：新的 catalog 最高版本 {max(new_versions)} 低于现有 {old_max}。"
                "如果不是有意缩减，请把 --max-version 调到当前最高版本；"
                "确认要缩减可加 --force-shrink。"
            )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(catalog, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"写出 {out}（{len(catalog['versions'])} 个版本）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
