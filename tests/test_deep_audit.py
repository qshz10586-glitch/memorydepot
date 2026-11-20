"""深审修复的回归测试：覆盖导出参数、覆盖保护、dry-run 和消息保真。"""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from memorydepot import catalog as catalog_mod
from memorydepot import cli, convert, message
from memorydepot.xapps import rikkahub


def chatbox_source(path: Path) -> Path:
    payload = {
        "configVersion": 15,
        "chat-sessions-list": [{"id": "s1", "name": "导出测试"}],
        "session:s1": {
            "id": "s1",
            "name": "导出测试",
            "messages": [{
                "id": "m1", "role": "user", "timestamp": 1700000000000,
                "contentParts": [{"type": "text", "text": "你好"}],
            }],
        },
    }
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path


class DeepAuditTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="deep-audit-"))

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_invalid_zip_raises_friendly_error(self):
        from memorydepot import archive
        bad = self.tmp / "bad.zip"
        bad.write_bytes(b"not a zip at all")
        with self.assertRaises(archive.BackupError) as ctx:
            convert.inspect(bad, catalog_mod.load())
        self.assertIn("无法识别", str(ctx.exception))
        with self.assertRaises(convert.ConversionError) as ctx:
            convert.convert(bad, 32, self.tmp / "out.zip")
        self.assertIn("无法识别", str(ctx.exception))

    def test_zip_path_traversal_is_rejected(self):
        from memorydepot import archive
        for name in ("../escape.txt", "C:/escape.txt", "/absolute.txt"):
            with self.subTest(name=name):
                bad = self.tmp / "traversal.zip"
                with zipfile.ZipFile(bad, "w") as zf:
                    zf.writestr(name, "x")
                with self.assertRaises(archive.BackupError):
                    archive.extract(bad, self.tmp / "out")

    def test_export_refuses_overwrite_and_keeps_bytes(self):
        source = chatbox_source(self.tmp / "chatbox.json")
        before = source.read_bytes()
        with self.assertRaises(ValueError):
            from memorydepot import xapps
            xapps.export_to(source, "chatbox", source)
        self.assertEqual(source.read_bytes(), before)

    def test_cli_dry_run_export_writes_nothing(self):
        source = chatbox_source(self.tmp / "chatbox.json")
        before = sorted(p.name for p in self.tmp.iterdir())
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = cli.main(["convert", str(source), "--profile", "chatbox", "--dry-run"])
        self.assertEqual(code, 0)
        self.assertIn("dry-run", out.getvalue())
        self.assertEqual(sorted(p.name for p in self.tmp.iterdir()), before)

    def test_message_preserves_metadata_when_video_becomes_document(self):
        part = {"type": "video", "url": "https://x.test/a.mp4", "metadata": {"k": "v"}}
        final = message._finalize_part(part, 11)
        self.assertTrue(final["type"].endswith("Document"))
        self.assertEqual(final["metadata"], {"k": "v"})

    def test_tool_input_dict_is_json_not_python_repr(self):
        part = {"type": "tool", "toolCallId": "t1", "toolName": "calc",
                "input": {"a": 1}, "output": []}
        call, _ = message._tool_to_call(part)
        self.assertEqual(call["arguments"], '{"a": 1}')

    def test_server_tool_string_input_not_double_encoded(self):
        part = {"type": "server_tool", "toolCallId": "t2", "toolName": "web",
                "input": '{"q":"x"}', "output": None}
        tool = message._server_tool_to_tool(part)
        self.assertEqual(tool["input"], '{"q":"x"}')

    def test_rikkahub_invalid_select_index_uses_first_branch(self):
        result = type("R", (), {"warnings": []})()
        raw = json.dumps([
            {"role": "user", "parts": [{"type": "text", "text": "first"}]},
            {"role": "user", "parts": [{"type": "text", "text": "second"}]},
        ])
        messages = rikkahub._node_messages(raw, 5, result)
        self.assertEqual(len(messages), 1)
        self.assertIn("selectIndex", result.warnings[0])


class WebAppVersionTest(unittest.TestCase):
    """必须真的把 app_version 传给导出器，而不是永远用最新版。"""

    @classmethod
    def setUpClass(cls):
        import threading
        from http.server import ThreadingHTTPServer
        from memorydepot.web import Handler
        cls.catalog = catalog_mod.load()
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.server.catalog = cls.catalog
        cls.server.outputs = {}
        cls._save_tmp = tempfile.TemporaryDirectory(prefix="web-version-save-")
        cls.server.save_dir = Path(cls._save_tmp.name)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls._save_tmp.cleanup()

    def test_convert_uses_requested_app_version(self):
        import urllib.request
        from tests import fixtures
        with tempfile.TemporaryDirectory(prefix="web-version-") as tmp:
            source = fixtures.build_backup(Path(tmp) / "src", 32, self.catalog)
            req = urllib.request.Request(
                self.base + "/convert?to=0&profile=cherry&app_version=2.1.9",
                data=source.read_bytes(),
                headers={"Content-Type": "application/zip"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=120) as resp:
                result = json.loads(resp.read())
            with urllib.request.urlopen(self.base + result["download"], timeout=60) as resp:
                data = resp.read()
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                meta = json.loads(zf.read("metadata.json"))
            self.assertEqual(meta["appVersion"], "2.1.9")


if __name__ == "__main__":
    unittest.main()
