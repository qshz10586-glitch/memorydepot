"""转换总调度：任意源版本 -> 任意目标版本。"""

from __future__ import annotations

import json
import re
import sqlite3
import tempfile
import time
import zipfile
from pathlib import Path, PurePosixPath

from . import __version__, archive, catalog as catalog_mod, db, message, schema, settings as settings_mod
from . import xapps
from .report import Report

# 调度顺序：预检 -> 结构推断 -> 迁移图 -> schema 对齐 -> 自检。
# rev mdx-8f3c1d7a-7f19
from .transforms import TransformContext, down_chain, up_chain


class ConversionError(Exception):
    """无法安全转换。"""


class UpgradeNotNeeded(ConversionError):
    pass


def _counts(conn: sqlite3.Connection) -> dict[str, int]:
    result = {}
    for name in (
        "ConversationEntity", "message_node", "memory_file", "MemoryEntity", "usage_record",
    ):
        if name in db.table_names(conn):
            try:
                result[name] = db.count_rows(conn, name)
            except sqlite3.DatabaseError:
                result[name] = 0
    return result


_UUID_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)


def _non_uuid_ids(conn: sqlite3.Connection) -> tuple[int, str | None]:
    """统计会话/消息节点里不是 UUID 的 id。

    RikkaHub 3.2.0 起按 UUID 解析 id，非 UUID 的会话会被静默过滤掉；
    第三方工具或手工合成的备份经常带 ``conv-1`` 这类字符串 id。
    """
    total = 0
    sample = None
    tables = set(db.table_names(conn))
    for table in ("ConversationEntity", "message_node"):
        if table not in tables:
            continue
        try:
            rows = conn.execute(f'SELECT id FROM "{table}"').fetchall()
        except sqlite3.DatabaseError:
            continue
        for (value,) in rows:
            if isinstance(value, str) and value and not _UUID_RE.match(value):
                total += 1
                if sample is None:
                    sample = f"{table}.id={value!r}"
    return total, sample


def _integrity_ok(integrity: str) -> bool:
    return integrity == "ok" or integrity.startswith("ok (")


def _read_info_tolerant(db_path) -> db.DbInfo:
    """读版本信息，但不要因为 FTS 自定义分词器（libsimple）而误判损坏。

    App 自己带这个扩展，能正常打开；本机 sqlite3 没有它，integrity_check 会抛
    "no such tokenizer"。这里把 tokenizer 类错误视作「表级别损坏未确认」。
    """
    info = db.read_info(db_path)
    if info.integrity_ok:
        return info
    text = info.integrity.lower()
    # 真正的页损坏：明确报 malformed / bad ptr / tree 等，不能放行（交给抢救逻辑）。
    if any(word in text for word in ("malformed", "bad ptr", "corrupt", "tree ")):
        return info
    # FTS5 自定义分词器在本机不可用时，integrity_check 只会给 tokenizer 或
    # 通用的 SQL logic error；有 FTS 表时按「无法校验」放行。
    if "tokenizer" not in text and "sql logic error" not in text:
        return info
    conn = db.connect(db_path)
    try:
        for table in db.table_names(conn):
            sql_row = conn.execute(
                "SELECT sql FROM sqlite_master WHERE name=?", (table,)
            ).fetchone()
            if sql_row and sql_row[0] and "fts5" in sql_row[0].lower():
                info.integrity = "ok (fts 自定义分词器，本机无法校验)"
                break
    finally:
        conn.close()
    return info


def _db_is_ok(db_path) -> db.DbInfo:
    """读取信息；完整性失败不在这里抛错，交给调用方决定是否抢救。"""
    return _read_info_tolerant(db_path)


def _infer_source_version(conn: sqlite3.Connection, catalog: catalog_mod.Catalog) -> tuple[int, list[str]]:
    """identity 对不上时，按表/列结构推断最接近的 upstream 版本。

    返回 (推断版本, 不属于任何 upstream 版本的列)。
    选择标准：在所有「源列集合 ⊇ catalog 列集合」的版本里取最大；
    多余的列视为 fork 独有列。
    """
    source_cols = {
        table: set(db.table_columns(conn, table))
        for table in db.table_names(conn)
    }
    if "ConversationEntity" not in source_cols:
        raise ConversionError("数据库里没有 ConversationEntity，无法识别")

    # 某些表/列只在旧版本存在（MemoryEntity 在 28 被删、truncate_index 在 17 被删、
    # workspaces.shell_enabled 在 23 被删等）。源里出现这些已删除的表/列时，
    # 说明源版本早于删除它的版本，不能当成更高版本（否则会跳过 27→28 等数据迁移）。
    earlier_tables: set[str] = set()
    earlier_cols: set[tuple[str, str]] = set()
    removed_tables_before: dict[int, set[str]] = {}
    removed_cols_before: dict[int, set[tuple[str, str]]] = {}
    # 这些表是迁移时新建并回填数据的（见 transforms/）。schema.align 只能建空表，
    # 不能补回填：推断为这些表已存在的版本时，要求源库里真的有该表，
    # 否则 28→29 / 30→31 的数据迁移会被整体跳过且无任何提示。
    migrated_tables = {"message_node", "memory_file", "memory_consolidation",
                       "translation_history", "usage_record"}
    first_seen: dict[str, int] = {}
    for version in sorted(catalog.versions):
        version_obj = catalog.versions[version]
        tables_now = set(version_obj.tables)
        cols_now = {
            (table_name, col)
            for table_name, table in version_obj.tables.items()
            for col in table.columns
        }
        removed_tables_before[version] = earlier_tables - tables_now
        removed_cols_before[version] = earlier_cols - cols_now
        for table_name in tables_now:
            first_seen.setdefault(table_name, version)
        earlier_tables |= tables_now
        earlier_cols |= cols_now

    best: int | None = None
    known_columns: set[str] = set()
    for version in sorted(catalog.versions):
        version_obj = catalog.versions[version]
        if source_cols.keys() & removed_tables_before[version]:
            continue
        candidate_ok = True
        for table_name, cols in source_cols.items():
            for col in cols:
                if (table_name, col) in removed_cols_before[version]:
                    candidate_ok = False
                    break
            if not candidate_ok:
                break
        if not candidate_ok:
            continue
        for table_name, table in version_obj.tables.items():
            if table_name not in source_cols:
                # 该表是某版本迁移新建并回填的，而源里没有：真实版本一定更早，
                # 不能跳到这个候选（否则迁移被跳过，数据静默丢失）。
                if table_name in migrated_tables and first_seen.get(table_name) == version:
                    candidate_ok = False
                    break
                continue  # 纯加表：允许，align 会补建空表
            if not set(table.columns) <= source_cols[table_name]:
                candidate_ok = False
                break
        if candidate_ok:
            best = version
            for table in version_obj.tables.values():
                known_columns |= set(table.columns)

    if best is None:
        raise ConversionError(
            "数据库结构与任何已知的 upstream 版本都对不上，无法转换"
        )
    # 只报告「与 upstream 共享的表里多出来的列」——这是真正有风险的信息；
    # fork 独有的表会被 align 整体删除并单独记账，FTS 影子表是派生数据，都不列。
    inferred_tables = catalog.versions[best].tables
    extras = sorted(
        col
        for table_name, cols in source_cols.items()
        if table_name in inferred_tables
        for col in cols
        if col not in set(inferred_tables[table_name].columns)
    )
    return best, extras


def _salvage_message_store(conn, db_path, catalog, source_version: int,
                           target_version: int, report: Report):
    """message_node 损坏时，读出可读数据并重建一个干净数据库。

    返回新的连接；不需要抢救时返回原连接；无法重建时返回 None。
    """
    if "message_node" not in db.table_names(conn):
        return conn
    try:
        conn.execute("SELECT count(*) FROM message_node").fetchone()
        return conn
    except sqlite3.DatabaseError:
        pass

    version_obj = catalog.versions.get(source_version) or catalog.get(target_version)
    tables = {
        name: table for name, table in version_obj.tables.items()
        if not name.startswith("message_fts")
    }
    if "message_node" not in tables:
        return None

    new_path = Path(str(db_path) + ".recovered")
    new_path.unlink(missing_ok=True)
    new = sqlite3.connect(str(new_path))
    try:
        for table in tables.values():
            new.execute(table.create_sql)
        new.execute(
            "CREATE TABLE IF NOT EXISTS room_master_table "
            "(id INTEGER PRIMARY KEY, identity_hash TEXT)"
        )
        try:
            identity = conn.execute(
                "SELECT identity_hash FROM room_master_table WHERE id=42"
            ).fetchone()
        except sqlite3.DatabaseError:
            identity = None
        new.execute(
            "INSERT OR REPLACE INTO room_master_table (id, identity_hash) VALUES (42, ?)",
            (identity[0] if identity else "",),
        )

        for name, table in tables.items():
            if name == "message_node":
                continue
            columns = list(table.columns)
            select = ", ".join(f'"{column}"' for column in columns)
            try:
                rows = conn.execute(f'SELECT {select} FROM "{name}"').fetchall()
            except sqlite3.DatabaseError as exc:
                if name in ("ConversationEntity", "MemoryEntity"):
                    return None
                report.warnings.append(f"损坏的表 {name} 已跳过：{exc}")
                continue
            if not rows:
                continue
            insert = (
                f'INSERT INTO "{name}" (' + ",".join(f'"{c}"' for c in columns)
                + ") VALUES (" + ",".join("?" for _ in columns) + ")"
            )
            new.executemany(insert, rows)

        try:
            row = conn.execute(
                "SELECT rowid FROM message_node ORDER BY rowid DESC LIMIT 1"
            ).fetchone()
            max_rowid = int(row[0]) if row else 0
        except sqlite3.DatabaseError:
            max_rowid = 0
        if max_rowid:
            candidates = range(1, max_rowid + 1)
        else:
            rowids: list[int] = []
            try:
                conversation_ids = [
                    r[0] for r in conn.execute("SELECT id FROM ConversationEntity")
                ]
            except sqlite3.DatabaseError:
                return None
            for cid in conversation_ids:
                try:
                    rowids.extend(
                        r[0] for r in conn.execute(
                            "SELECT rowid FROM message_node WHERE conversation_id=?", (cid,)
                        )
                    )
                except sqlite3.DatabaseError:
                    continue
            candidates = sorted(set(rowids))

        insert_node = (
            'INSERT INTO message_node (id, conversation_id, node_index, messages, select_index) '
            "VALUES (?, ?, ?, ?, ?)"
        )
        recovered = 0
        bad_json = 0
        seen: dict[str, set[int]] = {}
        for rid in candidates:
            try:
                row = conn.execute(
                    "SELECT id, conversation_id, node_index, messages, select_index "
                    "FROM message_node WHERE rowid=?", (rid,)
                ).fetchone()
            except sqlite3.DatabaseError:
                continue
            if not row:
                continue
            try:
                value = json.loads(row[3] or "[]")
                if not isinstance(value, list):
                    raise ValueError
            except (TypeError, ValueError):
                bad_json += 1
                continue
            index = int(row[2] or 0)
            indices = seen.setdefault(row[1], set())
            if index in indices:
                continue
            indices.add(index)
            new.execute(insert_node, row)
            recovered += 1

        if recovered == 0:
            return None

        missing = 0
        for indices in seen.values():
            missing += max(indices) + 1 - len(indices)

        for table in tables.values():
            for index in table.indices:
                sql = index.get("create_sql")
                if sql:
                    try:
                        new.execute(sql)
                    except sqlite3.DatabaseError:
                        pass
        try:
            sequence = conn.execute("SELECT name, seq FROM sqlite_sequence").fetchall()
            new.execute("CREATE TABLE IF NOT EXISTS sqlite_sequence(name, seq)")
            new.executemany("INSERT INTO sqlite_sequence(name, seq) VALUES (?, ?)", sequence)
        except sqlite3.DatabaseError:
            pass
        new.execute(f"PRAGMA user_version = {int(source_version)}")
        new.commit()
    finally:
        new.close()

    conn.close()
    db.remove_sidecars(db_path)
    new_path.replace(db_path)

    detail = f"约 {missing} 条无法读取" if missing > 0 else "其余条目完整"
    if bad_json:
        detail += f"，{bad_json} 条格式异常"
    report.warnings.append(
        f"备份数据库损坏：已重建数据库并抢救 {recovered} 条消息节点（{detail}）。"
        "缺失部分的聊天可能不完整"
    )
    report.notes.append("搜索索引因数据库损坏已删除，App 会在使用中重建")
    return db.connect(db_path)


def _inspect_imported(path: str | Path, kind: str, imported, catalog) -> dict:
    used = [c for c in imported.conversations if c.messages]
    return {
        "path": str(Path(path).resolve()),
        "size": Path(path).stat().st_size,
        "source_kind": kind,
        "source_app": imported.source,
        "db_version": None,
        "app_versions": [],
        "branch": "import",
        "integrity": "跨应用导入：转换时生成目标格式并校验",
        "integrity_ok": True,
        "tables": [],
        "counts": {
            "conversations": len(used),
            "messages": sum(len(c.messages) for c in used),
            "providers": len(imported.providers),
        },
        "attachments": 0,
        "warnings": list(imported.warnings),
        "supported_targets": catalog.supported_targets(),
    }


def _unknown_backup_error(path: Path) -> ConversionError:
    """无法识别时的统一报错；裸 RikkaHub 数据库给出针对性提示。"""
    try:
        conn = db.connect(path)
        try:
            names = {row[0] for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
        finally:
            conn.close()
        if "ConversationEntity" in names:
            return ConversionError(
                "选择的是 RikkaHub 的数据库本体（缺少 settings.json）。"
                "请在 RikkaHub 里先「导出备份」生成 ZIP，再转换那个 ZIP。"
            )
    except (sqlite3.Error, OSError):
        pass
    return ConversionError(
        "无法识别这个备份文件。支持 RikkaHub ZIP、DeepSeek ZIP、"
        "Chatbox JSON/ZIP、Cherry Studio ZIP/JSON、Kelivo ZIP、"
        "Operit ZIP/数据库。"
    )


def inspect(path: str | Path, catalog: catalog_mod.Catalog | None = None) -> dict:
    catalog = catalog or catalog_mod.load()
    kind = xapps.detect(path)
    if kind in ("deepseek", "chatbox", "cherry", "kelivo", "operit"):
        kind, imported = xapps.load(path)
        return _inspect_imported(path, kind, imported, catalog)
    if kind == "unknown" and not zipfile.is_zipfile(path):
        raise archive.BackupError(str(_unknown_backup_error(Path(path))))
    with tempfile.TemporaryDirectory(prefix="memorydepot-inspect-") as tmp:
        backup = archive.extract(path, tmp)
        info = _db_is_ok(backup.db_path)
        integrity = info.integrity
        if not _integrity_ok(integrity):
            integrity = "损坏（数据库校验未通过，转换时会尝试抢救）"

        version = info.version
        expected = catalog.versions.get(version)
        if expected is None:
            branch = "unknown"
        elif expected.identity_hash == info.identity_hash:
            branch = "upstream"
        else:
            branch = "fork-or-modified"

        conn = db.connect(backup.db_path)
        try:
            counts = _counts(conn)
            non_uuid, non_uuid_sample = _non_uuid_ids(conn)
        finally:
            conn.close()

        return {
            "path": str(Path(path).resolve()),
            "size": Path(path).stat().st_size,
            "db_version": version,
            "app_versions": catalog.apps_for(version),
            "identity_hash": info.identity_hash,
            "expected_identity_hash": expected.identity_hash if expected else None,
            "branch": branch,
            "integrity": integrity,
            "integrity_ok": _integrity_ok(info.integrity),
            "tables": sorted(info.tables),
            "counts": counts,
            "non_uuid_ids": non_uuid,
            "non_uuid_sample": non_uuid_sample,
            "attachments": len(backup.attachment_entries),
            "supported_targets": catalog.supported_targets(),
        }


def _convert_impl(
    path: str | Path,
    target_version: int,
    output: str | Path | None = None,
    *,
    dry_run: bool = False,
    force: bool = False,
    keep_original: bool = False,
    allow_fork: bool = False,
    reset_settings: bool = False,
    vacuum: bool = True,
    settings_types: dict | None = None,
    drop_unknown_tables: bool | None = None,
    keep_fts: bool = False,
    catalog: catalog_mod.Catalog | None = None,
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

    catalog = catalog or catalog_mod.load()
    target_version = int(target_version)

    if target_version < catalog_mod.MIN_TARGET:
        raise ConversionError(
            f"目标版本下限是 {catalog_mod.MIN_TARGET}（1.0.0 / DB 8）；"
            "0.x 的格式与 1.x 不同，暂不支持。"
        )
    if target_version not in catalog.versions:
        raise ConversionError(
            f"未知目标版本 {target_version}（catalog 支持 "
            f"{catalog.min_version}..{catalog.max_version}）"
        )
    if output is not None and Path(output).resolve() == Path(path).resolve():
        # 原备份全程只读；结果必须写到另一个文件，绝不能覆盖输入。
        raise ConversionError("输出路径不能和原备份相同，原文件必须保持不动")

    target = catalog.get(target_version)
    report = Report(target_version=target_version, target_identity=target.identity_hash)
    if extra_notes:
        report.notes.extend(extra_notes)
    if extra_warnings:
        report.warnings.extend(extra_warnings)

    with tempfile.TemporaryDirectory(prefix="memorydepot-convert-") as tmp:
        tick(1, "解包备份")
        backup = archive.extract(path, tmp)
        tick(8, "读取备份数据库")
        info = _db_is_ok(backup.db_path)
        if backup.duplicates:
            report.warnings.append(
                f"备份包里有 {len(backup.duplicates)} 个重复条目"
                f"（例如 {backup.duplicates[0]}），已按后者覆盖"
            )

        source_version = info.version
        report.source_version = source_version
        report.source_identity = info.identity_hash

        conn_for_infer = db.connect(backup.db_path)
        try:
            non_uuid, non_uuid_sample = _non_uuid_ids(conn_for_infer)
            if non_uuid:
                report.warnings.append(
                    f"源备份里有 {non_uuid} 个会话/消息 id 不是 UUID"
                    f"（例如 {non_uuid_sample}）；RikkaHub 3.2.0 起会忽略这类记录，"
                    "导入后可能看不到对应会话。建议优先使用官方 App 导出的备份。"
                )
            identity_mismatch = (
                source_version in catalog.versions
                and catalog.versions[source_version].identity_hash != info.identity_hash
            )
            if source_version not in catalog.versions or identity_mismatch:
                # fork / 改过版本戳的备份：一律按结构推断等价的 upstream 版本。
                # fork 的版本号语义和 upstream 不同（例如 agent v30 的共享表其实
                # 等于 upstream v24），只信结构，不信版本号。
                inferred, extras = _infer_source_version(conn_for_infer, catalog)
                note = (
                    f"源数据库 identity 与 upstream v{source_version} 不匹配"
                    f"（{info.identity_hash}），按结构推断为 upstream v{inferred} 等价"
                )
                if extras:
                    note += "；检测到非 upstream 列：" + "、".join(extras)
                report.warnings.append(note)
                source_version = inferred
                fork_mode = True
            else:
                fork_mode = False
        finally:
            conn_for_infer.close()
        if source_version < catalog_mod.MIN_TARGET:
            raise ConversionError(
                f"源数据库版本 {source_version} 低于下限 {catalog_mod.MIN_TARGET}；"
                "0.x 的格式与 1.x 不同，暂不支持。"
            )

        if fork_mode and not allow_fork:
            raise ConversionError(
                f"检测到 fork/修改过的备份（identity {info.identity_hash}），"
                f"与 upstream v{source_version} 不一致。"
                "确需尝试请加 --allow-fork（网页版勾选「备份来自 agent 等第三方」）。"
            )

        if source_version == target_version and not force:
            raise UpgradeNotNeeded(
                f"源版本与目标版本相同（{source_version}），无需转换。"
            )

        direction = (
            "up" if source_version < target_version
            else "down" if source_version > target_version
            else "same"
        )
        storage = "message_node" if source_version >= 12 else "nodes"

        conn = db.connect(backup.db_path)
        try:
            if source_version >= 12:
                rebuilt = _salvage_message_store(
                    conn, backup.db_path, catalog, source_version,
                    target_version, report,
                )
                if rebuilt is None:
                    raise ConversionError(
                        "备份数据库损坏，无法重建可用的数据库；请重新导出备份后再试"
                    )
                conn = rebuilt
            report.counts_before = _counts(conn)
            ctx = TransformContext(
                target_version=target_version,
                catalog=catalog,
                storage=storage,
                report=report,
                direction=direction,
            )

            conn.execute("BEGIN")
            try:
                applied_edges = []
                if direction == "up":
                    applied_edges = up_chain(source_version, target_version)
                elif direction == "down":
                    applied_edges = down_chain(source_version, target_version)
                total_edges = len(applied_edges) or 1
                for index, edge in enumerate(applied_edges, 1):
                    tick(12 + 36 * (index - 0.5) / total_edges,
                         f"迁移数据 {index}/{len(applied_edges)}（{edge.name}）")
                    if direction == "up":
                        edge.forward(conn, ctx)
                        report.applied_transforms.append(
                            f"{edge.frm}→{edge.to}:{edge.name}"
                        )
                    else:
                        edge.reverse(conn, ctx)
                        report.applied_transforms.append(
                            f"{edge.to}→{edge.frm}:{edge.name}"
                        )
                tick(48, "转换消息内容")
                conversation_ids = message.conversation_ids(conn)
                message.rewrite_all(
                    conn,
                    conversation_ids,
                    ctx.storage,
                    target_version,
                    catalog,
                    report,
                )
                message.verify_storage(
                    conn, ctx.storage, target_version, conversation_ids, report
                )
                # 附件完整性：消息里 file:// 引用的文件必须在备份包里。
                refs = message.collect_attachment_refs(
                    conn, ctx.storage, conversation_ids
                )
                present = {
                    PurePosixPath(name).name
                    for name in backup.attachment_entries
                    if name.startswith("upload/")
                }
                missing = sorted(refs - present)
                if missing:
                    report.warnings.append(
                        f"消息引用的 {len(missing)} 个附件不在备份包里"
                        f"（例如 {missing[0]}），导入后这些图片/文件会打不开"
                    )
                tick(58, "检查消息与附件")
                tick(60, "对齐数据库结构")
                schema.align(
                    conn, target, catalog, report,
                    # 搜索索引一律不保留：App 打开数据库时会建好空表，
                    # integrity_check 扫巨型 FTS 会让导入卡十几分钟。
                    drop_fts=not keep_fts,
                    fast_fts=vacuum,
                    # fork 备份转回上游时，fork 独有的表不属于目标版本，删掉。
                    # fork 转换的中间阶段会显式传 False，保留给后续对齐 fork 目标。
                    drop_unknown=(
                        fork_mode
                        if drop_unknown_tables is None
                        else drop_unknown_tables
                    ),
                )
                # DB35 新增 ConversationEntity.preview：上游 Migration_34_35 会在加列后
                # 回填会话摘要；这里同样在消息已整理为目标格式后回填。
                message.backfill_previews(
                    conn, conversation_ids, ctx.storage, target_version, report
                )
                db.stamp_version(conn, target_version, target.identity_hash)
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
            # VACUUM 会重写整库：既压缩体积，也把删表/删列后的空闲页清掉
            # （避免旧数据残留在输出包里）。500MB 库要十几分钟，批量脚本可关。
            if vacuum:
                tick(75, "压缩数据库（大备份需要几分钟）")
                db.vacuum(conn)
                tick(92, "校验转换结果")
            else:
                tick(90, "校验转换结果")
                report.notes.append("已跳过 VACUUM（--no-vacuum）；输出体积可能偏大")
            # 收尾完整性检查同样容错 FTS 分词器。
            integrity = _read_info_tolerant(backup.db_path).integrity
            if not _integrity_ok(integrity):
                raise ConversionError(f"转换后完整性检查失败：{integrity}")
            report.counts_after = _counts(conn)
        finally:
            conn.close()

        db.remove_sidecars(backup.db_path)

        tick(94, "处理设置")
        settings_data = archive.read_settings(backup)
        settings_data = settings_mod.sanitize(
            settings_data, source_version, target_version, report,
            reset=reset_settings, types=settings_types,
        )
        archive.write_settings(backup, settings_data)

        if dry_run:
            return None, report

        out_path = (
            Path(output) if output
            else Path(path).resolve().parent / archive.default_output_name(target_version)
        )
        if out_path.resolve() == Path(path).resolve():
            raise ConversionError("输出路径不能和原备份相同，原文件必须保持不动")

        source_info = {
            "file": Path(path).name,
            "sha256": archive.sha256_file(path),
            "db_version": source_version,
            "identity_hash": info.identity_hash,
        }
        if source_meta:
            source_info.update(source_meta)
        manifest = {
            "tool": "memorydepot",
            "tool_version": __version__,
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "source": source_info,
            "target": {
                "db_version": target_version,
                "identity_hash": target.identity_hash,
            },
            "report": report.as_dict(),
        }
        tick(96, "打包结果")
        archive.repack(backup, out_path, manifest, keep_original=keep_original)
        report.output_path = str(out_path)
        tick(100, "完成")
        return out_path, report


def convert(
    path: str | Path,
    target_version: int,
    output: str | Path | None = None,
    *,
    dry_run: bool = False,
    force: bool = False,
    keep_original: bool = False,
    allow_fork: bool = False,
    reset_settings: bool = False,
    vacuum: bool = True,
    settings_types: dict | None = None,
    drop_unknown_tables: bool | None = None,
    keep_fts: bool = False,
    catalog: catalog_mod.Catalog | None = None,
    progress=None,
) -> tuple[Path | None, Report]:
    """转换入口：RikkaHub 备份走原流程；其他支持的平台先导入成 v32 再转换。"""
    catalog = catalog or catalog_mod.load()
    # 跨应用来源也会在这里被拦下：输出绝不能覆盖原备份（包括 --profile 导出路径）。
    if output is not None and Path(output).resolve() == Path(path).resolve():
        raise ConversionError("输出路径不能和原备份相同，原文件必须保持不动")
    kind = xapps.detect(path)
    if kind not in ("deepseek", "chatbox", "cherry", "kelivo", "operit"):
        if kind == "unknown" and not zipfile.is_zipfile(path):
            # 文件选择器放开 .db/.sqlite 后，用户可能直接选了 RikkaHub 的数据库本体；
            # 它没有 settings.json，不能整库转换，明确告知用 App 导出的备份 ZIP。
            raise _unknown_backup_error(Path(path))
        return _convert_impl(
            path, target_version, output,
            dry_run=dry_run, force=force, keep_original=keep_original,
            allow_fork=allow_fork, reset_settings=reset_settings, vacuum=vacuum,
            settings_types=settings_types, drop_unknown_tables=drop_unknown_tables,
            keep_fts=keep_fts, catalog=catalog, progress=progress,
        )

    source_path = Path(path)
    kind, imported = xapps.load(source_path)
    if output is None and not dry_run:
        output = source_path.resolve().parent / archive.default_output_name(target_version)
    with tempfile.TemporaryDirectory(prefix="memorydepot-import-") as tmp:
        intermediate = Path(tmp) / "imported-v32.zip"
        xapps.build_backup(
            imported, intermediate, catalog=catalog, source_path=source_path,
        )
        import_note = (
            f"从 {imported.source} 导入："
            f"{len([c for c in imported.conversations if c.messages])} 个会话 / "
            f"{imported.message_count} 条消息 / {len(imported.providers)} 个供应商"
        )
        out, report = _convert_impl(
            intermediate, target_version, output,
            dry_run=dry_run, force=True, keep_original=False,
            allow_fork=False, reset_settings=reset_settings, vacuum=vacuum,
            settings_types=settings_types, drop_unknown_tables=drop_unknown_tables,
            keep_fts=False, catalog=catalog, progress=progress,
            source_meta={
                "file": source_path.name,
                "sha256": archive.sha256_file(source_path),
                "source_app": imported.source,
                "db_version": None,
                "identity_hash": None,
            },
            extra_notes=[import_note],
            extra_warnings=list(imported.warnings),
        )
    return out, report
