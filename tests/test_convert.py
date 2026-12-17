from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
import zipfile
from pathlib import Path

from memorydepot import catalog as catalog_mod
from memorydepot import convert as convert_mod
from memorydepot import db
from tests import fixtures


class BaseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = catalog_mod.load()

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="memorydepot-test-")
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def build(self, version=32):
        return fixtures.build_backup(self.tmp / f"src-{version}", version, self.catalog)

    def convert(self, source, target, **kwargs):
        out = self.tmp / f"out-v{target}.zip"
        path, report = convert_mod.convert(
            source, target, out, catalog=self.catalog, **kwargs
        )
        return path, report

    def open_db(self, zip_path, workdir_name="unpacked"):
        root = self.tmp / workdir_name
        root.mkdir(exist_ok=True)
        with zipfile.ZipFile(zip_path) as zf:
            zf.extractall(root)
        return root / db.DB_NAME

    def read_messages(self, db_path):
        conn = db.connect(db_path)
        try:
            tables = set(db.table_names(conn))
            if "message_node" in tables:
                rows = conn.execute(
                    "SELECT messages FROM message_node ORDER BY node_index"
                ).fetchall()
                return [json.loads(row[0]) for row in rows]
            row = conn.execute(
                "SELECT nodes FROM ConversationEntity WHERE id='conv-1'"
            ).fetchone()
            nodes = json.loads(row[0]) if row and row[0] else []
            return [node.get("messages", []) for node in nodes]
        finally:
            conn.close()

    @staticmethod
    def part_types(messages):
        return [
            part.get("type")
            for message in messages
            for part in message.get("parts", [])
        ]

    @staticmethod
    def roles(messages):
        return [message.get("role") for message in messages]


class InspectTest(BaseTest):
    def test_identify_v32(self):
        source = self.build(32)
        result = convert_mod.inspect(source, self.catalog)
        self.assertEqual(result["db_version"], 32)
        self.assertEqual(result["branch"], "upstream")

    def test_inspect_reports_non_uuid_ids(self):
        source = self.build(32)
        result = convert_mod.inspect(source, self.catalog)
        # fixtures 用的是 conv-1 / node-1 这类合成 id
        self.assertGreater(result["non_uuid_ids"], 0)
        self.assertIn("conv-1", result["non_uuid_sample"] or "")

    def test_convert_warns_non_uuid_ids(self):
        source = self.build(32)
        _, report = self.convert(source, 31)
        joined = "\n".join(report.warnings)
        self.assertIn("不是 UUID", joined)
        self.assertIn("conv-1", joined)

    def test_convert_refuses_to_overwrite_source(self):
        source = self.tmp / "chatbox-any.zip"
        source.write_bytes(b"PK\x05\x06" + b"\x00" * 18)
        before = source.read_bytes()
        with self.assertRaises(convert_mod.ConversionError):
            convert_mod.convert(source, 32, source, catalog=self.catalog)
        self.assertEqual(source.read_bytes(), before)


    def test_uuid_ids_do_not_warn(self):
        source = self.build(32)
        root = self.tmp / "uuid-src"
        root.mkdir()
        with zipfile.ZipFile(source) as zf:
            zf.extractall(root)
        db_path = root / db.DB_NAME
        conv_id = "11111111-1111-4111-8111-111111111111"
        node_id = "22222222-2222-4222-8222-222222222222"
        conn = db.connect(db_path)
        try:
            conn.execute("UPDATE ConversationEntity SET id=?", (conv_id,))
            conn.execute("UPDATE message_node SET id=?, conversation_id=?",
                         (node_id, conv_id))
            conn.commit()
        finally:
            conn.close()
        db.remove_sidecars(db_path)
        out_zip = self.tmp / "uuid-src.zip"
        with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.write(root / "settings.json", "settings.json")
            zf.write(db_path, db.DB_NAME)
            zf.write(root / "upload/hello.txt", "upload/hello.txt")
        result = convert_mod.inspect(out_zip, self.catalog)
        self.assertEqual(result["non_uuid_ids"], 0)
        _, report = self.convert(out_zip, 31)
        self.assertNotIn("不是 UUID", "\n".join(report.warnings))
        self.assertEqual(result["integrity"], "ok")
        self.assertEqual(result["counts"]["ConversationEntity"], 1)
        self.assertIn(8, result["supported_targets"])
        self.assertIn(30, result["supported_targets"])
        self.assertIn("2.4.1", self.catalog.apps_for(24))
        self.assertIn("2.5.0", self.catalog.apps_for(24))
        self.assertEqual(result["app_versions"], ["3.1.1", "3.1.2", "3.2.0"])


class AtomicOutputTest(unittest.TestCase):
    def test_success_replaces_target(self):
        from memorydepot.atomic import atomic_output
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "out.zip"
            target.write_bytes(b"old")
            with atomic_output(target) as tmp_path:
                tmp_path.write_bytes(b"new")
                self.assertEqual(target.read_bytes(), b"old")
            self.assertEqual(target.read_bytes(), b"new")
            self.assertEqual(list(Path(tmp).glob("*.tmp")), [])

    def test_failure_keeps_old_target_and_cleans_tmp(self):
        from memorydepot.atomic import atomic_output
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "out.zip"
            target.write_bytes(b"old")
            with self.assertRaises(RuntimeError):
                with atomic_output(target) as tmp_path:
                    tmp_path.write_bytes(b"partial")
                    raise RuntimeError("boom")
            self.assertEqual(target.read_bytes(), b"old")
            self.assertEqual(list(Path(tmp).glob("*.tmp")), [])


class ConvertTest(BaseTest):
    def test_32_to_30_keeps_memory_files(self):
        source = self.build(32)
        out, report = self.convert(source, 30)
        db_path = self.open_db(out)
        info = db.read_info(db_path)
        self.assertEqual(info.version, 30)
        self.assertEqual(info.identity_hash, self.catalog.get(30).identity_hash)
        self.assertTrue(info.integrity_ok)
        self.assertNotIn("usage_record", info.tables)
        self.assertIn("memory_file", info.tables)
        self.assertNotIn("MemoryEntity", info.tables)
        self.assertIn("usage_record", report.dropped_tables)

    def test_32_to_27_restores_memories(self):
        source = self.build(32)
        out, report = self.convert(source, 27)
        db_path = self.open_db(out)
        info = db.read_info(db_path)
        self.assertEqual(info.version, 27)
        self.assertIn("MemoryEntity", info.tables)
        self.assertNotIn("memory_file", info.tables)
        conn = sqlite3.connect(db_path)
        try:
            rows = conn.execute("SELECT content FROM MemoryEntity ORDER BY id").fetchall()
        finally:
            conn.close()
        self.assertEqual([row[0] for row in rows], ["likes cats", "lives in Shanghai"])

    def test_32_to_24_drops_later_columns(self):
        source = self.build(32)
        out, report = self.convert(source, 24)
        db_path = self.open_db(out)
        info = db.read_info(db_path)
        self.assertEqual(info.version, 24)
        expected = set(self.catalog.get(24).tables["ConversationEntity"].columns)
        self.assertEqual(set(info.tables["ConversationEntity"]), expected)
        self.assertTrue(report.dropped_tables or report.dropped_columns)

    def test_32_to_8_full_downgrade(self):
        source = self.build(32)
        out, report = self.convert(source, 8)
        db_path = self.open_db(out)
        info = db.read_info(db_path)
        self.assertEqual(info.version, 8)
        self.assertEqual(info.identity_hash, self.catalog.get(8).identity_hash)
        self.assertTrue(info.integrity_ok)
        self.assertNotIn("message_node", info.tables)
        self.assertNotIn("usage_record", info.tables)
        self.assertIn("MemoryEntity", info.tables)
        self.assertEqual(
            set(info.tables["ConversationEntity"]),
            set(self.catalog.get(8).tables["ConversationEntity"].columns),
        )

        messages_per_node = self.read_messages(db_path)
        self.assertEqual(len(messages_per_node), 2)
        self.assertIn("assistant", self.roles(messages_per_node[0]))
        self.assertIn("tool", self.roles(messages_per_node[1]))
        types = self.part_types(messages_per_node[0])
        self.assertIn("me.rerere.ai.ui.UIMessagePart.ToolCall", types)
        self.assertIn(
            "me.rerere.ai.ui.UIMessagePart.ToolResult",
            self.part_types(messages_per_node[1]),
        )

        conn = sqlite3.connect(db_path)
        try:
            count = conn.execute("SELECT COUNT(*) FROM MemoryEntity").fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(count, 2)

    def test_8_to_32_full_upgrade(self):
        source = self.build(8)
        out, report = self.convert(source, 32)
        db_path = self.open_db(out)
        info = db.read_info(db_path)
        self.assertEqual(info.version, 32)
        self.assertEqual(info.identity_hash, self.catalog.get(32).identity_hash)
        self.assertTrue(info.integrity_ok)
        self.assertIn("message_node", info.tables)
        self.assertIn("memory_file", info.tables)
        self.assertNotIn("MemoryEntity", info.tables)
        self.assertIn("usage_record", info.tables)

        messages_per_node = self.read_messages(db_path)
        self.assertEqual(len(messages_per_node), 1)
        types = self.part_types(messages_per_node[0])
        self.assertIn("tool", types)
        self.assertNotIn("tool_call", types)

        conn = sqlite3.connect(db_path)
        try:
            usage = conn.execute("SELECT COUNT(*) FROM usage_record").fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(usage, 1)

    def test_11_to_12_and_back(self):
        source = self.build(11)
        out12, _ = self.convert(source, 12)
        db12 = self.open_db(out12, "unpacked-12")
        info12 = db.read_info(db12)
        self.assertEqual(info12.version, 12)
        self.assertIn("message_node", info12.tables)
        messages12 = self.read_messages(db12)
        types12 = self.part_types(messages12[0])
        self.assertIn("me.rerere.ai.ui.UIMessagePart.ToolCall", types12)

        out11, _ = self.convert(out12, 11)
        db11 = self.open_db(out11, "unpacked-11")
        info11 = db.read_info(db11)
        self.assertEqual(info11.version, 11)
        self.assertNotIn("message_node", info11.tables)
        messages11 = self.read_messages(db11)
        self.assertEqual(len(messages11), 2)
        self.assertIn(
            "me.rerere.ai.ui.UIMessagePart.ToolResult",
            self.part_types(messages11[1]),
        )

    def test_15_to_16_and_back(self):
        source = self.build(15)
        out16, _ = self.convert(source, 16)
        db16 = self.open_db(out16, "unpacked-16")
        info16 = db.read_info(db16)
        self.assertEqual(info16.version, 16)
        messages16 = self.read_messages(db16)
        self.assertEqual(len(messages16), 1)
        types16 = self.part_types(messages16[0])
        self.assertIn("tool", types16)
        self.assertNotIn("tool_call", types16)

        out15, _ = self.convert(out16, 15)
        db15 = self.open_db(out15, "unpacked-15")
        info15 = db.read_info(db15)
        self.assertEqual(info15.version, 15)
        messages15 = self.read_messages(db15)
        self.assertEqual(len(messages15), 2)
        self.assertIn("tool_call", self.part_types(messages15[0]))
        self.assertIn("tool_result", self.part_types(messages15[1]))

    def test_all_targets_from_32(self):
        source = self.build(32)
        for target in range(8, 33):
            with self.subTest(target=target):
                out = self.tmp / f"all-{target}.zip"
                path, _ = convert_mod.convert(
                    source, target, out, catalog=self.catalog, force=(target == 32)
                )
                db_path = self.open_db(path, f"unpack-all-{target}")
                info = db.read_info(db_path)
                self.assertEqual(info.version, target)
                self.assertEqual(info.identity_hash, self.catalog.get(target).identity_hash)
                self.assertTrue(info.integrity_ok)

    def test_all_targets_from_35(self):
        source = self.build(35)
        for target in range(8, 36):
            with self.subTest(target=target):
                out = self.tmp / f"all35-{target}.zip"
                path, _ = convert_mod.convert(
                    source, target, out, catalog=self.catalog, force=(target == 35)
                )
                db_path = self.open_db(path, f"unpack-all35-{target}")
                info = db.read_info(db_path)
                self.assertEqual(info.version, target)
                self.assertEqual(info.identity_hash, self.catalog.get(target).identity_hash)
                self.assertTrue(info.integrity_ok)

    def test_35_roundtrip_to_8_and_back(self):
        source = self.build(35)
        out, _ = self.convert(source, 8)
        db8 = self.open_db(out, "unpack-35-8")
        self.assertEqual(db.read_info(db8).version, 8)
        self.assertTrue(db.read_info(db8).integrity_ok)
        back, _ = self.convert(out, 35)
        db35 = self.open_db(back, "unpack-35-8-35")
        info = db.read_info(db35)
        self.assertEqual(info.version, 35)
        self.assertEqual(info.identity_hash, self.catalog.get(35).identity_hash)
        self.assertTrue(info.integrity_ok)
        conn = db.connect(db35)
        try:
            columns = [row[1] for row in conn.execute("PRAGMA table_info(ConversationEntity)")]
            preview = conn.execute("SELECT preview FROM ConversationEntity").fetchone()[0]
        finally:
            conn.close()
        self.assertIn("preview", columns)
        self.assertEqual(preview, "hello")

    def test_matrix_to_8(self):
        for source_version in (35, 34, 32, 24, 20, 16, 15, 12, 11):
            with self.subTest(source=source_version):
                source = self.build(source_version)
                out = self.tmp / f"matrix-{source_version}-to-8.zip"
                path, _ = convert_mod.convert(source, 8, out, catalog=self.catalog)
                db_path = self.open_db(path, f"unpack-matrix-{source_version}")
                info = db.read_info(db_path)
                self.assertEqual(info.version, 8)
                self.assertNotIn("message_node", info.tables)
                self.assertTrue(info.integrity_ok)

    def test_matrix_to_32(self):
        for source_version in (8, 11, 12, 15, 16, 20, 24):
            with self.subTest(source=source_version):
                source = self.build(source_version)
                out = self.tmp / f"matrix-{source_version}-to-32.zip"
                path, _ = convert_mod.convert(source, 32, out, catalog=self.catalog)
                db_path = self.open_db(path, f"unpack-matrix-up-{source_version}")
                info = db.read_info(db_path)
                self.assertEqual(info.version, 32)
                self.assertIn("message_node", info.tables)
                self.assertTrue(info.integrity_ok)

    def test_same_version_requires_force(self):
        source = self.build(32)
        with self.assertRaises(convert_mod.UpgradeNotNeeded):
            self.convert(source, 32)
        out, _ = self.convert(source, 32, force=True)
        self.assertTrue(out.is_file())

    def test_zip_contains_manifest_and_attachments(self):
        source = self.build(32)
        out, _ = self.convert(source, 30)
        with zipfile.ZipFile(out) as zf:
            names = set(zf.namelist())
        self.assertIn("settings.json", names)
        self.assertIn(db.DB_NAME, names)
        self.assertIn("upload/hello.txt", names)
        self.assertIn("converter/manifest.json", names)

    def test_dry_run_writes_nothing(self):
        source = self.build(32)
        out = self.tmp / "should-not-exist.zip"
        path, report = convert_mod.convert(
            source, 30, out, dry_run=True, catalog=self.catalog
        )
        self.assertIsNone(path)
        self.assertFalse(out.exists())
        self.assertEqual(report.target_version, 30)

    def test_output_must_not_overwrite_input(self):
        """原备份只读：输出路径等于输入时必须拒绝，原文件保持可读。"""
        source = self.build(24)
        with self.assertRaises(convert_mod.ConversionError):
            convert_mod.convert(source, 32, source, catalog=self.catalog)
        result = convert_mod.inspect(source, self.catalog)
        self.assertEqual(result["db_version"], 24)
        self.assertEqual(result["branch"], "upstream")

    def test_reset_settings(self):
        source = self.build(32)
        out, report = self.convert(source, 8, reset_settings=True)
        with zipfile.ZipFile(out) as zf:
            settings = json.loads(zf.read("settings.json"))
        self.assertEqual(settings, {})
        self.assertTrue(any("重置" in warning for warning in report.warnings))

    def test_db_entry_without_extension(self):
        """真实备份里见过数据库条目叫 rikka_hub（没有 .db）。"""
        source = self.build(24)
        root = self.tmp / "nonsuffix"
        root.mkdir()
        with zipfile.ZipFile(source) as zf:
            names = zf.namelist()
            payload = {name: zf.read(name) for name in names}
        rebuilt = self.tmp / "nonsuffix.zip"
        with zipfile.ZipFile(rebuilt, "w") as zf:
            for name, data in payload.items():
                zf.writestr("rikka_hub" if name == db.DB_NAME else name, data)
        result = convert_mod.inspect(rebuilt, self.catalog)
        self.assertEqual(result["db_version"], 24)
        self.assertEqual(result["branch"], "upstream")

    def _rewrite_db(self, source, *, user_version=None, identity=None, sql=None):
        root = self.tmp / f"rewrite-{user_version}-{identity}"
        root.mkdir()
        with zipfile.ZipFile(source) as zf:
            payload = {name: zf.read(name) for name in zf.namelist()}
        db_path = root / "x.db"
        db_path.write_bytes(payload[db.DB_NAME])
        conn = db.connect(db_path)
        try:
            if user_version is not None:
                conn.execute(f"PRAGMA user_version = {int(user_version)}")
            if identity is not None:
                conn.execute(
                    "UPDATE room_master_table SET identity_hash=? WHERE id=42",
                    (identity,),
                )
            for statement in sql or []:
                conn.execute(statement)
            conn.commit()
        finally:
            conn.close()
        payload[db.DB_NAME] = db_path.read_bytes()
        out = self.tmp / f"rewritten-{user_version}-{identity}.zip"
        with zipfile.ZipFile(out, "w") as zf:
            for name, data in payload.items():
                zf.writestr(name, data)
        return out

    def test_fork_inference(self):
        """fork 把 user_version 改成 0、identity 也变了：按结构推断版本。"""
        source = self.build(24)
        broken = self._rewrite_db(
            source, user_version=0, identity="feedfacefeedfacefeedfacefeedface"
        )
        result = convert_mod.inspect(broken, self.catalog)
        self.assertEqual(result["branch"], "unknown")

        with self.assertRaises(convert_mod.ConversionError):
            self.convert(broken, 32)

        out = self.tmp / "fork-out.zip"
        path, report = convert_mod.convert(
            broken, 32, out, catalog=self.catalog, allow_fork=True
        )
        info = db.read_info(self.open_db(path, "unpacked-fork"))
        self.assertEqual(info.version, 32)
        self.assertTrue(any("推断" in warning for warning in report.warnings))

    def test_fork_inference_from_wrong_upstream_version(self):
        """agent 2.4.16 的备份 stamp 成 30，但共享表其实等于 upstream v24。"""
        source = self.build(24)
        broken = self._rewrite_db(
            source, user_version=30, identity="feedfacefeedfacefeedfacefeedface"
        )
        out = self.tmp / "fork30-out.zip"
        path, report = convert_mod.convert(
            broken, 32, out, catalog=self.catalog, allow_fork=True
        )
        self.assertTrue(any("推断为 upstream v24" in w for w in report.warnings))
        info = db.read_info(self.open_db(path, "unpacked-fork30"))
        self.assertEqual(info.version, 32)
        self.assertTrue(info.integrity_ok)

    def test_fork_only_tables_dropped_on_upstream_target(self):
        """fork 独有的表不属于目标 upstream 版本，必须删掉，不能残留。"""
        source = self.build(24)
        broken = self._rewrite_db(
            source,
            user_version=0,
            identity="feedfacefeedfacefeedfacefeedface",
            sql=[
                "CREATE TABLE fork_jobs (id TEXT NOT NULL PRIMARY KEY, payload TEXT)",
                "INSERT INTO fork_jobs (id, payload) VALUES ('j1', 'x')",
            ],
        )
        out = self.tmp / "fork-tables-out.zip"
        path, report = convert_mod.convert(
            broken, 20, out, catalog=self.catalog, allow_fork=True
        )
        self.assertIn("fork_jobs", report.dropped_tables)
        conn = db.connect(self.open_db(path, "unpacked-fork-tables"))
        try:
            self.assertNotIn("fork_jobs", db.table_names(conn))
        finally:
            conn.close()

    def test_fork_only_tables_kept_for_fork_stage(self):
        """fork 目标的中间阶段要保留 fork 表（数据留给第二阶段）。"""
        source = self.build(24)
        broken = self._rewrite_db(
            source,
            user_version=0,
            identity="feedfacefeedfacefeedfacefeedface",
            sql=[
                "CREATE TABLE fork_jobs (id TEXT NOT NULL PRIMARY KEY, payload TEXT)",
                "INSERT INTO fork_jobs (id, payload) VALUES ('j1', 'x')",
            ],
        )
        out = self.tmp / "fork-keep-out.zip"
        path, _ = convert_mod.convert(
            broken,
            20,
            out,
            catalog=self.catalog,
            allow_fork=True,
            drop_unknown_tables=False,
        )
        conn = db.connect(self.open_db(path, "unpacked-fork-keep"))
        try:
            self.assertIn("fork_jobs", db.table_names(conn))
            row = conn.execute("SELECT payload FROM fork_jobs WHERE id='j1'").fetchone()
            self.assertEqual(row[0], "x")
        finally:
            conn.close()

    def test_polymorphic_type_filter(self):
        """新版本新增的 sealed 子类型旧版不认识，会直接反序列化失败。"""
        source = self.build(32)
        root = self.tmp / "poly"
        root.mkdir()
        with zipfile.ZipFile(source) as zf:
            payload = {name: zf.read(name) for name in zf.namelist()}
        settings = json.loads(payload["settings.json"])
        settings["providers"] = [
            {"id": "p1", "type": "openai"},
            {"id": "p2", "type": "grok"},
            {"id": "p3", "type": "aicore"},
        ]
        settings["searchServices"] = [
            {"type": "tavily"}, {"type": "deepseek"}, {"type": "doubao"},
        ]
        settings["ttsProviders"] = [{"type": "openai"}, {"type": "volcengine"}]
        settings["asrProviders"] = [{"type": "dashscope"}, {"type": "step"}]
        payload["settings.json"] = json.dumps(settings).encode()
        src = self.tmp / "poly.zip"
        with zipfile.ZipFile(src, "w") as zf:
            for name, data in payload.items():
                zf.writestr(name, data)

        out24, _ = self.convert(src, 24)
        with zipfile.ZipFile(out24) as zf:
            s24 = json.loads(zf.read("settings.json"))
        self.assertEqual([p["id"] for p in s24["providers"]], ["p1"])
        # DB24 里的 2.4.16 已支持 doubao；deepseek 搜索 3.0.0(DB30) 才有，被删。
        self.assertEqual(
            [x["type"] for x in s24["searchServices"]], ["tavily", "doubao"]
        )
        self.assertEqual([x["type"] for x in s24["ttsProviders"]], ["openai"])
        # 2.4.1 的 ASR 已支持 step，只有更新版本才有的才该删
        self.assertEqual(
            [x["type"] for x in s24["asrProviders"]], ["dashscope", "step"]
        )

        out32, _ = self.convert(src, 32, force=True)
        with zipfile.ZipFile(out32) as zf:
            s32 = json.loads(zf.read("settings.json"))
        # 32 认识 grok，但不认识 fork 类型 aicore
        self.assertEqual([p["id"] for p in s32["providers"]], ["p1", "p2"])
        self.assertEqual(
            {x["type"] for x in s32["searchServices"]}, {"tavily", "deepseek", "doubao"}
        )
        self.assertEqual(
            {x["type"] for x in s32["ttsProviders"]}, {"openai", "volcengine"}
        )

    def test_fts_removed_for_fast_import(self):
        """转换输出一律移除搜索索引：App 导入时 integrity_check 扫巨型 FTS 会卡很久。

        App 每次打开数据库都会建好空的 FTS 表，用户需要历史搜索时在搜索页刷新重建。
        """
        source = self.build(24)
        root = self.tmp / "fts"
        root.mkdir()
        with zipfile.ZipFile(source) as zf:
            payload = {name: zf.read(name) for name in zf.namelist()}
        db_path = root / "x.db"
        db_path.write_bytes(payload[db.DB_NAME])
        conn = db.connect(db_path)
        try:
            # 用普通表模拟 FTS 表（本机没有 libsimple 分词器，建不了真 FTS5）
            conn.execute("CREATE TABLE message_fts(text TEXT)")
            conn.execute("CREATE TABLE message_fts_rowid(fts_rowid INTEGER PRIMARY KEY, conversation_id TEXT)")
            conn.execute("INSERT INTO message_fts(text) VALUES ('hello')")
        finally:
            conn.close()
        payload[db.DB_NAME] = db_path.read_bytes()
        src = self.tmp / "fts.zip"
        with zipfile.ZipFile(src, "w") as zf:
            for name, data in payload.items():
                zf.writestr(name, data)

        # 消息结构不变也移除（VACUUM 快速路径）
        out_same, report_same = self.convert(src, 24, force=True)
        info_same = db.read_info(self.open_db(out_same, "unpacked-fts-same"))
        self.assertNotIn("message_fts", info_same.tables)
        self.assertNotIn("message_fts_rowid", info_same.tables)
        self.assertTrue(info_same.integrity.startswith("ok"), info_same.integrity)
        self.assertTrue(any("搜索索引" in note for note in report_same.notes))

        # --no-vacuum 时不能只摘 schema（会留 never used 页），应走 DROP
        out_nv, _ = self.convert(src, 24, force=True, vacuum=False)
        info_nv = db.read_info(self.open_db(out_nv, "unpacked-fts-novac"))
        self.assertNotIn("message_fts", info_nv.tables)
        self.assertTrue(info_nv.integrity.startswith("ok"), info_nv.integrity)

        # 24 -> 12 走 15→16 反向拆工具节点：同样移除
        out12, _ = self.convert(src, 12)
        info12 = db.read_info(self.open_db(out12, "unpacked-fts-12"))
        self.assertNotIn("message_fts", info12.tables)

    def test_missing_attachment_warning(self):
        source = self.build(24)
        root = self.tmp / "missing-att"
        root.mkdir()
        with zipfile.ZipFile(source) as zf:
            payload = {name: zf.read(name) for name in zf.namelist()}
        db_path = root / "x.db"
        db_path.write_bytes(payload[db.DB_NAME])
        conn = db.connect(db_path)
        try:
            row = conn.execute(
                "SELECT id, messages FROM message_node LIMIT 1"
            ).fetchone()
            messages = json.loads(row[1])
            messages[0]["parts"].append({
                "type": "image",
                "url": "file:///data/user/0/me.rerere.rikkahub/files/upload/nope.png",
            })
            conn.execute(
                "UPDATE message_node SET messages=? WHERE id=?",
                (json.dumps(messages, ensure_ascii=False), row[0]),
            )
        finally:
            conn.close()
        payload[db.DB_NAME] = db_path.read_bytes()
        src = self.tmp / "missing-att.zip"
        with zipfile.ZipFile(src, "w") as zf:
            for name, data in payload.items():
                zf.writestr(name, data)

        out, report = self.convert(src, 24, force=True)
        self.assertTrue(
            any("附件不在备份包里" in w for w in report.warnings),
            report.warnings,
        )

    def test_duplicate_zip_entry_warning(self):
        source = self.build(24)
        with zipfile.ZipFile(source) as zf:
            payload = {name: zf.read(name) for name in zf.namelist()}
        src = self.tmp / "dup.zip"
        with zipfile.ZipFile(src, "w") as zf:
            for name, data in payload.items():
                zf.writestr(name, data)
            zf.writestr("upload/hello.txt", b"dup")
        out, report = self.convert(src, 24, force=True)
        self.assertTrue(
            any("重复条目" in w for w in report.warnings), report.warnings
        )

    def test_downgrade_to_21_notnull_added_column(self):
        """workspaces.shell_enabled 在 DB21/22 是 NOT NULL 无默认值，重建表要补值。"""
        source = self.build(32)
        out, report = self.convert(source, 21)
        info = db.read_info(self.open_db(out))
        self.assertEqual(info.version, 21)
        self.assertTrue(info.integrity_ok)
        self.assertIn("shell_enabled", info.tables["workspaces"])

    def test_settings_whitelist_for_v1(self):
        source = self.build(32)
        root = self.tmp / "settings-extra"
        root.mkdir()
        with zipfile.ZipFile(source) as zf:
            payload = {name: zf.read(name) for name in zf.namelist()}
        settings = json.loads(payload["settings.json"])
        settings["asrProviders"] = []
        settings["quickMessages"] = []
        settings["searchServices"] = []
        settings["displaySetting"] = {
            "showModelIcon": True,
            "newFancyKey": 1,
        }
        settings["providers"] = [
            {"id": "p1", "type": "openai"},
            {"id": "p2", "type": "brand_new_type"},
        ]
        payload["settings.json"] = json.dumps(settings).encode()
        src = self.tmp / "settings-extra.zip"
        with zipfile.ZipFile(src, "w") as zf:
            for name, data in payload.items():
                zf.writestr(name, data)

        out, report = self.convert(src, 8)
        with zipfile.ZipFile(out) as zf:
            cleaned = json.loads(zf.read("settings.json"))
        self.assertNotIn("asrProviders", cleaned)
        self.assertNotIn("quickMessages", cleaned)
        self.assertNotIn("searchServices", cleaned)
        self.assertIn("assistants", cleaned)
        self.assertEqual(
            cleaned["displaySetting"], {"showModelIcon": True}
        )
        self.assertEqual([p["id"] for p in cleaned["providers"]], ["p1"])

    def test_reasoning_enum_clamp(self):
        """agent #60 的真实事故：'max' 枚举 2.4.16 才有，2.2.6..2.4.15 恢复会崩。"""
        source = self.build(32)
        root = self.tmp / "reasoning-max"
        root.mkdir()
        with zipfile.ZipFile(source) as zf:
            payload = {name: zf.read(name) for name in zf.namelist()}
        settings = json.loads(payload["settings.json"])
        settings["assistants"] = [
            {"id": "a1", "name": "T", "reasoningLevel": "max"},
            {"id": "a2", "name": "T2", "reasoningLevel": "xhigh"},
        ]
        settings["fastModelReasoningLevel"] = "max"
        payload["settings.json"] = json.dumps(settings).encode()
        src = self.tmp / "reasoning-max.zip"
        with zipfile.ZipFile(src, "w") as zf:
            for name, data in payload.items():
                zf.writestr(name, data)

        # 2.4.5（DB24）不认识 max
        out, report = self.convert(src, 24)
        with zipfile.ZipFile(out) as zf:
            cleaned = json.loads(zf.read("settings.json"))
        self.assertEqual(cleaned["assistants"][0]["reasoningLevel"], "xhigh")
        self.assertEqual(cleaned["assistants"][1]["reasoningLevel"], "xhigh")
        self.assertEqual(cleaned["fastModelReasoningLevel"], "xhigh")

        # 2.2.6（DB20）认识 xhigh，保持不变
        out20, _ = self.convert(src, 20)
        with zipfile.ZipFile(out20) as zf:
            cleaned20 = json.loads(zf.read("settings.json"))
        self.assertEqual(cleaned20["assistants"][0]["reasoningLevel"], "xhigh")

        # 1.8.2（DB12）整个字段都没有
        out12, _ = self.convert(src, 12)
        with zipfile.ZipFile(out12) as zf:
            cleaned12 = json.loads(zf.read("settings.json"))
        self.assertNotIn("reasoningLevel", cleaned12["assistants"][0])

        # 目标 32 不动
        out32, _ = self.convert(src, 32, force=True)
        with zipfile.ZipFile(out32) as zf:
            cleaned32 = json.loads(zf.read("settings.json"))
        self.assertEqual(cleaned32["assistants"][0]["reasoningLevel"], "max")

    def test_approval_answered_clamp(self):
        """answered 审批状态 2.2.6 新增；消息 part 里也要降级（message.py 负责）。"""
        source = self.build(32)
        root = self.tmp / "answered"
        root.mkdir()
        with zipfile.ZipFile(source) as zf:
            payload = {name: zf.read(name) for name in zf.namelist()}
        db_path = root / "x.db"
        db_path.write_bytes(payload[db.DB_NAME])
        conn = db.connect(db_path)
        try:
            row = conn.execute(
                "SELECT id, messages FROM message_node LIMIT 1"
            ).fetchone()
            messages = json.loads(row[1])
            for message in messages:
                for part in message.get("parts", []):
                    if part.get("type") == "tool":
                        part["approvalState"] = {"type": "answered", "answer": "ok"}
            conn.execute(
                "UPDATE message_node SET messages=? WHERE id=?",
                (json.dumps(messages, ensure_ascii=False), row[0]),
            )
            conn.execute("COMMIT") if conn.in_transaction else None
        finally:
            conn.close()
        payload[db.DB_NAME] = db_path.read_bytes()
        src = self.tmp / "answered.zip"
        with zipfile.ZipFile(src, "w") as zf:
            for name, data in payload.items():
                zf.writestr(name, data)

        out, _ = self.convert(src, 12)
        with zipfile.ZipFile(out) as zf:
            check = db.connect(
                self.open_db(out, "unpacked-answered")
            )
            try:
                found = 0
                for (mj,) in check.execute("SELECT messages FROM message_node"):
                    for message in json.loads(mj):
                        for part in message.get("parts", []):
                            if part.get("type") in ("tool_call", "tool",
                                                   "me.rerere.ai.ui.UIMessagePart.ToolCall"):
                                state = part.get("approvalState")
                                self.assertNotEqual(
                                    (state or {}).get("type") if isinstance(state, dict) else state,
                                    "answered",
                                )
                                found += 1
                self.assertGreater(found, 0)
            finally:
                check.close()


if __name__ == "__main__":
    unittest.main()
