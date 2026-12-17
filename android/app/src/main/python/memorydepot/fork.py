"""fork 目标（目前支持 rikkahub-agent）。

思路：
1. fork 的共享表结构与某个 upstream 版本等价（例如 agent v27..v30 ↔ upstream v24），
   先按该 upstream 版本正常转换，消息/记忆/用量都走同一套迁移；
2. 再把表结构对齐到 fork 的 schema（补 fork 独有列、建 fork 独有表）；
3. 写入 fork 的 user_version + identity hash。
"""

from __future__ import annotations

import sqlite3
import tempfile
import time
from pathlib import Path

from . import (
    __version__, archive, catalog as catalog_mod, convert as convert_mod,
    db, message, schema, settings as settings_mod, xapps,
)
from .report import Report

FORK_CATALOG = catalog_mod.DATA_DIR / "catalog_agent.json"
FORK_NAME = "rikkahub-agent"
# 只承诺已从源码核对过 settings 类型清单的版本：
# 30 = 2.4.5/2.4.10/2.4.16-agent，31 = 2.5.1-agent。
SUPPORTED_TARGETS = (30, 31)


def supported_targets(fork_catalog) -> list[int]:
    return [v for v in SUPPORTED_TARGETS if v in fork_catalog.versions]


def equivalent_upstream(fork_catalog, upstream_catalog, fork_version: int) -> int:
    """找共享表列集合完全包含于 fork 目标的最大 upstream 版本。"""
    av = fork_catalog.get(fork_version)
    best: int | None = None
    for u in sorted(upstream_catalog.versions):
        uv = upstream_catalog.get(u)
        ok = True
        for table_name, table in uv.tables.items():
            if table_name not in av.tables:
                ok = False
                break
            if not set(table.columns) <= set(av.tables[table_name].columns):
                ok = False
                break
        if ok:
            best = u
    if best is None:
        raise convert_mod.ConversionError(
            f"agent v{fork_version} 找不到等价的 upstream 版本"
        )
    return best


def convert_to_fork(
    path,
    fork_version: int,
    output=None,
    *,
    allow_fork: bool = False,
    reset_settings: bool = False,
    keep_original: bool = False,
    vacuum: bool = True,
    dry_run: bool = False,
    upstream_catalog=None,
    fork_catalog=None,
    progress=None,
    source_meta: dict | None = None,
    extra_notes: list[str] | None = None,
    extra_warnings: list[str] | None = None,
) -> tuple[Path | None, Report]:
    def tick(pct: float, label: str) -> None:
        if progress is None:
            return
        try:
            progress(max(0.0, min(100.0, float(pct))), label)
        except Exception:
            pass

    def upstream_progress(pct: float, label: str) -> None:
        tick(pct * 0.45, "上游转换：" + label)

    upstream = upstream_catalog or catalog_mod.load()
    fork = fork_catalog or catalog_mod.load(FORK_CATALOG)
    fork_version = int(fork_version)
    if output is not None and Path(output).resolve() == Path(path).resolve():
        raise convert_mod.ConversionError("输出路径不能和原备份相同，原文件必须保持不动")
    kind = xapps.detect(path)
    if kind in ("deepseek", "chatbox", "cherry", "kelivo", "operit"):
        kind, imported = xapps.load(Path(path))
        source_path = Path(path)
        if output is None:
            output = source_path.resolve().parent / (
                f"rikkahub_backup_agent_v{fork_version}_"
                f"{time.strftime('%Y%m%d_%H%M%S')}.zip")
        with tempfile.TemporaryDirectory(prefix="memorydepot-agent-import-") as tmp:
            intermediate = Path(tmp) / "imported-v32.zip"
            xapps.build_backup(
                imported, intermediate, catalog=upstream, source_path=source_path)
            import_note = (
                f"从 {imported.source} 导入："
                f"{len([c for c in imported.conversations if c.messages])} 个会话 / "
                f"{imported.message_count} 条消息 / {len(imported.providers)} 个供应商")
            out, report = convert_to_fork(
                intermediate, fork_version, output,
                allow_fork=False, reset_settings=reset_settings,
                keep_original=False, vacuum=vacuum, dry_run=dry_run,
                upstream_catalog=upstream, fork_catalog=fork,
                source_meta={
                    "file": source_path.name,
                    "sha256": archive.sha256_file(source_path),
                    "source_app": imported.source,
                },
                extra_notes=[import_note],
                extra_warnings=list(imported.warnings),
            )
        return out, report
    if fork_version not in fork.versions:
        raise convert_mod.ConversionError(
            f"agent 目录里没有版本 {fork_version}（支持 "
            f"{fork.min_version}..{fork.max_version}）"
        )
    if fork_version not in SUPPORTED_TARGETS:
        supported = " / ".join(f"DB{v}" for v in SUPPORTED_TARGETS)
        raise convert_mod.ConversionError(
            f"agent 目标目前只支持 {supported}（对应 "
            "2.4.5–2.4.16-agent / 2.5.1-agent）；"
            "更早的 agent 版本类型清单未核对，暂不写入。"
        )
    if output is not None and Path(output).resolve() == Path(path).resolve():
        raise convert_mod.ConversionError("输出路径不能和原备份相同，原文件必须保持不动")
    up_ver = equivalent_upstream(fork, upstream, fork_version)
    target = fork.get(fork_version)

    with tempfile.TemporaryDirectory(prefix="memorydepot-fork-") as tmp:
        stage1 = Path(tmp) / "stage1.zip"
        _, report = convert_mod.convert(
            path,
            up_ver,
            stage1,
            force=True,
            allow_fork=allow_fork,
            reset_settings=reset_settings,
            vacuum=False,
            settings_types=settings_mod.agent_types_for(fork_version),
            # 中间阶段保留搜索索引：第二阶段统一移除时会用「摘 schema + VACUUM」
            # 的快速路径，比在这里逐行 DROP 几百 MB 的 FTS 快得多。
            keep_fts=True,
            # 中间阶段保留 fork 独有表：源本身是 agent 时，这些表的数据要留给
            # 第二阶段对齐 agent 目标，不能在这里删掉。
            drop_unknown_tables=False,
            catalog=upstream,
            progress=upstream_progress,
        )
        if extra_notes:
            report.notes.extend(extra_notes)
        if extra_warnings:
            report.warnings.extend(extra_warnings)
        if dry_run:
            report.target_version = fork_version
            report.target_identity = target.identity_hash
            report.notes.append(
                f"fork 目标：{FORK_NAME} v{fork_version}"
                f"（共享表等价 upstream v{up_ver}），dry-run 未写文件"
            )
            return None, report
        # 第一阶段只是中间产物，去掉它「跳过 VACUUM」的提示，避免误导。
        report.notes = [
            note for note in report.notes if not note.startswith("已跳过 VACUUM")
        ]

        work = Path(tmp) / "work"
        work.mkdir()
        tick(46, "读取中间结果")
        backup = archive.extract(stage1, work)
        conn = db.connect(backup.db_path)
        try:
            conn.execute("BEGIN")
            try:
                tick(50, "对齐 fork 表结构")
                schema.align(
                    conn, target, fork, report, drop_fts=True, fast_fts=vacuum
                )
                message.verify_storage(
                    conn,
                    "message_node" if up_ver >= 12 else "nodes",
                    up_ver,
                    message.conversation_ids(conn),
                    report,
                )
                db.stamp_version(conn, fork_version, target.identity_hash)
                tick(72, "写入版本信息")
                conn.execute("COMMIT")
            except BaseException:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise
            db.checkpoint(conn)
            db.set_journal_delete(conn)
            if vacuum:
                tick(75, "压缩数据库（大备份需要几分钟）")
                db.vacuum(conn)
            tick(90, "校验转换结果")
            info = convert_mod._read_info_tolerant(backup.db_path)
            if not convert_mod._integrity_ok(info.integrity):
                raise convert_mod.ConversionError(
                    f"fork 目标完整性检查失败：{info.integrity}"
                )
        finally:
            conn.close()
        db.remove_sidecars(backup.db_path)

        report.target_version = fork_version
        report.target_identity = target.identity_hash
        report.notes.append(
            f"fork 目标：{FORK_NAME} v{fork_version}"
            f"（共享表等价 upstream v{up_ver}，已建 fork 独有表/列）"
        )

        out_path = (
            Path(output) if output
            else Path(path).resolve().parent
            / f"rikkahub_backup_agent_v{fork_version}_{time.strftime('%Y%m%d_%H%M%S')}.zip"
        )
        if out_path.resolve() == Path(path).resolve():
            raise convert_mod.ConversionError("输出路径不能和原备份相同")
        source_info = {
            "file": Path(path).name,
            "sha256": archive.sha256_file(path),
        }
        if source_meta:
            source_info.update(source_meta)
        manifest = {
            "tool": "memorydepot",
            "tool_version": __version__,
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "profile": FORK_NAME,
            "source": source_info,
            "target": {
                "profile": FORK_NAME,
                "db_version": fork_version,
                "identity_hash": target.identity_hash,
                "equivalent_upstream_version": up_ver,
            },
            "report": report.as_dict(),
        }
        tick(95, "打包结果")
        archive.repack(backup, out_path, manifest, keep_original=keep_original)
        report.output_path = str(out_path)
        tick(100, "完成")
        return out_path, report
