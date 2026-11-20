from __future__ import annotations

import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from memorydepot import catalog as cm
from memorydepot import db, fork
from tests import fixtures


class ForkTargetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.upstream = cm.load()
        cls.agent = cm.load(fork.FORK_CATALOG)

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="memorydepot-fork-test-")
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_output_must_not_overwrite_input(self):
        source = fixtures.build_backup(self.tmp / "src-overwrite", 24, self.upstream)
        with self.assertRaises(fork.convert_mod.ConversionError):
            fork.convert_to_fork(
                source, 31, source,
                vacuum=False,
                upstream_catalog=self.upstream,
                fork_catalog=self.agent,
            )
        self.assertTrue(source.is_file())

    def test_upstream_to_agent_v31(self):
        source = fixtures.build_backup(self.tmp / "src", 32, self.upstream)
        out = self.tmp / "out.zip"
        path, report = fork.convert_to_fork(
            source, 31, out,
            vacuum=False,
            upstream_catalog=self.upstream,
            fork_catalog=self.agent,
        )
        info = db.read_info(self._extract(path))
        self.assertEqual(info.version, 31)
        self.assertEqual(info.identity_hash, self.agent.get(31).identity_hash)
        self.assertIn("scheduled_jobs", info.tables)
        self.assertIn("chat_model_id", info.tables["ConversationEntity"])
        conn = db.connect(self._extract(path))
        try:
            self.assertEqual(
                conn.execute("SELECT COUNT(*) FROM ConversationEntity").fetchone()[0], 1
            )
            self.assertEqual(
                conn.execute("SELECT COUNT(*) FROM message_node").fetchone()[0], 1
            )
        finally:
            conn.close()
        self.assertEqual(report.target_version, 31)
        self.assertTrue(any("fork 目标" in note for note in report.notes))

    def test_upstream_to_agent_v30(self):
        source = fixtures.build_backup(self.tmp / "src2", 24, self.upstream)
        out = self.tmp / "out30.zip"
        path, _ = fork.convert_to_fork(
            source, 30, out,
            vacuum=False,
            upstream_catalog=self.upstream,
            fork_catalog=self.agent,
        )
        info = db.read_info(self._extract(path))
        self.assertEqual(info.version, 30)
        self.assertEqual(info.identity_hash, self.agent.get(30).identity_hash)
        self.assertIn("scheduled_jobs", info.tables)
        self.assertIn("chat_model_id", info.tables["ConversationEntity"])

    def test_fork_target_keeps_agent_provider_types(self):
        """agent 支持 aicore/codex 等自有 provider，不能被 upstream 白名单误删。"""
        source = fixtures.build_backup(self.tmp / "src3", 32, self.upstream)
        root = self.tmp / "props"
        root.mkdir()
        with zipfile.ZipFile(source) as zf:
            payload = {name: zf.read(name) for name in zf.namelist()}
        settings = json.loads(payload["settings.json"])
        settings["providers"] = [
            {"id": "p1", "type": "openai"},
            {"id": "p2", "type": "aicore"},
            {"id": "p3", "type": "grok"},
            {"id": "p4", "type": "chatgpt"},
        ]
        payload["settings.json"] = json.dumps(settings).encode()
        src = self.tmp / "props.zip"
        with zipfile.ZipFile(src, "w") as zf:
            for name, data in payload.items():
                zf.writestr(name, data)
        out = self.tmp / "props-out.zip"
        path, _ = fork.convert_to_fork(
            src, 31, out,
            vacuum=False,
            upstream_catalog=self.upstream,
            fork_catalog=self.agent,
        )
        with zipfile.ZipFile(path) as zf:
            cleaned = json.loads(zf.read("settings.json"))
        ids = [p["id"] for p in cleaned["providers"]]
        self.assertIn("p1", ids)
        self.assertIn("p2", ids)  # agent 自有
        self.assertIn("p3", ids)  # agent 支持 grok
        self.assertNotIn("p4", ids)  # agent 不支持 chatgpt

    def _extract(self, zip_path: Path) -> Path:
        root = Path(tempfile.mkdtemp(dir=self.tmp))
        with zipfile.ZipFile(zip_path) as zf:
            zf.extract("rikka_hub.db", root)
        return root / "rikka_hub.db"


if __name__ == "__main__":
    unittest.main()
