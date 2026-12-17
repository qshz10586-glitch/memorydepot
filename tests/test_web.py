from __future__ import annotations

import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import zipfile
from http.server import ThreadingHTTPServer
from pathlib import Path

from memorydepot import catalog as catalog_mod
from memorydepot import db, fork, xapps
from memorydepot.web import Handler
from tests import fixtures


class WebTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = catalog_mod.load()
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.server.catalog = cls.catalog
        cls.server.agent_catalog = catalog_mod.load(fork.FORK_CATALOG)
        cls.server.outputs = {}
        cls._save_tmp = tempfile.TemporaryDirectory(prefix="memorydepot-web-save-")
        cls.server.save_dir = Path(cls._save_tmp.name)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls._save_tmp.cleanup()

    def test_versions(self):
        with urllib.request.urlopen(self.base + "/versions", timeout=10) as resp:
            data = json.loads(resp.read())
        self.assertIn(27, data["targets"])
        self.assertEqual(data["targets"], sorted(data["targets"], reverse=True))
        versions = data["xapp_versions"]
        self.assertEqual(versions["deepseek"]["versions"], ["Markdown"])
        self.assertEqual(versions["chatbox"]["versions"][0], "1.25.0")
        self.assertEqual(versions["cherry"]["versions"][0], "2.2.8")
        self.assertEqual(versions["operit"]["versions"][0], "1.12.2")
        self.assertEqual(versions["kelivo"]["versions"][0], "1.3.10")
        # RikkaHub / agent 用应用版本号显示，不再暴露 v32 这种内部命名。
        self.assertEqual(data["target_labels"]["35"], "3.4.0")
        self.assertEqual(data["target_labels"]["32"], "3.2.0")
        self.assertEqual(data["agent_target_labels"]["31"], "2.5.1-agent.1")
        self.assertEqual(data["agent_target_labels"]["30"], "2.4.16-agent.0")

    def test_convert_and_download(self):
        with tempfile.TemporaryDirectory(prefix="memorydepot-web-test-") as tmp:
            source = fixtures.build_backup(Path(tmp) / "src", 32, self.catalog)
            payload = source.read_bytes()
            request = urllib.request.Request(
                self.base + "/convert?to=27",
                data=payload,
                headers={"Content-Type": "application/zip"},
                method="POST",
            )
            with urllib.request.urlopen(request, timeout=60) as resp:
                result = json.loads(resp.read())
            self.assertTrue(result["download"])
            self.assertTrue(result["reveal"].startswith("/reveal/"))
            self.assertTrue(any("27" in line for line in result["report"]))
            # 桌面版结果必须已经落在保存目录里，而不是只给一个下载链接。
            saved = Path(result["saved"])
            self.assertTrue(saved.is_file())
            self.assertEqual(saved.parent, self.server.save_dir)

            with urllib.request.urlopen(self.base + result["download"], timeout=30) as resp:
                data = resp.read()
            self.assertEqual(saved.read_bytes(), data)
            out = Path(tmp) / "out.zip"
            out.write_bytes(data)
            with zipfile.ZipFile(out) as zf:
                self.assertIn("rikka_hub.db", zf.namelist())

    def test_deepseek_convert_output_name_and_format(self):
        with tempfile.TemporaryDirectory(prefix="memorydepot-web-ds-") as tmp:
            tmp_path = Path(tmp)
            session_id = "22222222-2222-4222-8222-222222222222"
            session = {
                "id": session_id,
                "title": "DeepSeek UI 测试",
                "pinned": False,
                "current_message_id": 2,
                "inserted_at": "2026-11-17T10:00:00.000Z",
                "updated_at": "2026-11-17T10:00:02.000Z",
                "messages": [
                    {"id": 1, "parent_id": None, "role": "USER",
                     "status": "FINISHED", "thinking_enabled": False,
                     "search_enabled": False, "accumulated_token_usage": 0,
                     "inserted_at": "2026-11-17T10:00:00.000Z",
                     "fragments": [{"type": "REQUEST", "content": "测试问题"}]},
                    {"id": 2, "parent_id": 1, "role": "ASSISTANT",
                     "status": "FINISHED", "thinking_enabled": False,
                     "search_enabled": False, "accumulated_token_usage": 0,
                     "inserted_at": "2026-11-17T10:00:02.000Z",
                     "fragments": [{"type": "RESPONSE", "content": "测试回答"}]},
                ],
            }
            index = [{"id": session_id, "title": session["title"],
                      "pinned": False, "message_count": 2,
                      "inserted_at": session["inserted_at"],
                      "updated_at": session["updated_at"]}]
            source = tmp_path / "deepseek_data-2026-11-17.zip"
            with zipfile.ZipFile(source, "w", compression=zipfile.ZIP_STORED) as zf:
                zf.writestr("manifest.json",
                            json.dumps({"export_format_version": 3}))
                zf.writestr(f"chat_sessions/{session_id}.json",
                            json.dumps(session, ensure_ascii=False))
                zf.writestr("chat_session_index.json",
                            json.dumps(index, ensure_ascii=False))
            request = urllib.request.Request(
                self.base + "/convert?profile=deepseek&app_version=3",
                data=source.read_bytes(),
                headers={"Content-Type": "application/zip"},
                method="POST",
            )
            with urllib.request.urlopen(request, timeout=60) as resp:
                result = json.loads(resp.read())
            saved = Path(result["saved"])
            self.assertTrue(saved.is_file())
            self.assertTrue(saved.name.startswith("memorydepot_to_deepseek_"))
            self.assertEqual(saved.suffix, ".md")
            text = saved.read_text(encoding="utf-8")
            self.assertIn("## 用户", text)
            self.assertIn("测试问题", text)
            self.assertIn("## 助手", text)
            self.assertIn("测试回答", text)

    def test_inspect_rejects_non_backup_with_friendly_error(self):
        import urllib.error
        request = urllib.request.Request(
            self.base + "/inspect",
            data=b"this is not a zip",
            headers={"Content-Type": "application/zip"},
            method="POST",
        )
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(request, timeout=30)
        self.assertEqual(ctx.exception.code, 400)
        payload = json.loads(ctx.exception.read())
        self.assertIn("无法识别", payload["error"])
        self.assertNotIn("未预期错误", payload["error"])

    def test_page_app_order_and_cherry(self):
        with urllib.request.urlopen(self.base + "/", timeout=10) as resp:
            html = resp.read().decode("utf-8")
        self.assertIn("Cherry Studio", html)
        order = ["chatbox", "operit", "upstream", "cherry", "kelivo"]
        positions = [html.index(f'class="app-card" data-app="{app}"')
                     for app in order]
        self.assertEqual(positions, sorted(positions))
        self.assertIn("app-picker", html)
        self.assertIn("会导出 Cherry Studio 2.x 备份 ZIP", html)
        self.assertIn('id="versionTrigger"', html)
        self.assertIn('id="versionMenu"', html)
        self.assertIn('class="check"', html)
        # 普通用户反馈：版本选择在折叠线以下。页面必须会自动滚过去，
        # 未选版本时按钮也要直接提示，而不是只写“开始转换”。
        self.assertIn("function highlightTargetPicker", html)
        self.assertIn("needsTargetVersion", html)
        self.assertIn("请先选择目标版本", html)
        self.assertIn("target-pulse", html)
        self.assertIn("field.attention", html)
        self.assertNotIn("scrollToTargetPicker", html)
        # 填充前后版式必须一致：不能再用 picked 状态改布局。
        self.assertNotIn("body.picked", html)
        self.assertIn("versionAttentionNeeded", html)
        self.assertNotIn("copyRow", html)
        self.assertNotIn("confirmDisableCopy", html)
        self.assertIn("原文件只读不改", html)
        self.assertIn("软件不会修改原文件", html)
        self.assertIn("IMPORT_HINTS", html)
        self.assertIn("下一步：", html)
        self.assertIn("打开 Chatbox", html)
        self.assertIn("status-done", html)
        self.assertNotIn("closeApp", html)
        self.assertIn("dismissHints", html)
        self.assertNotIn("下载转换后的备份", html)
        self.assertIn("revealLocation", html)
        self.assertIn("打开所在位置", html)
        self.assertIn("openRow", html)
        self.assertIn("importHintBar", html)
        self.assertIn("drop-text", html)
        self.assertIn("height: 112px", html)
        self.assertIn("data:image/png;base64,", html)
        for token in ("__MEMORYDEPOT_ICON__", "__MEMORYDEPOT_FAVICON__",
                      "__DEEPSEEK_ICON__", "__CHATBOX_ICON__", "__OPERIT_ICON__",
                      "__RIKKAHUB_ICON__", "__CHERRY_ICON__", "__KELIVO_ICON__",
                      "__AGENT_ICON__"):
            self.assertNotIn(token, html)
        self.assertIn("RikkaHub agent", html)
        self.assertNotIn('class="app-card" data-app="agent"', html)
        self.assertIn("支持 DeepSeek / Chatbox / Operit / RikkaHub", html)
        self.assertLess(html.index('data-app="deepseek"'), html.index('data-app="chatbox"'))
        self.assertIn("RikkaHub 0.9.4–3.4.0", html)
        self.assertIn("RikkaHub agent 2.4.5–2.5.1", html)
        self.assertNotIn("agent v30", html)

    def test_inspect_endpoint(self):
        with tempfile.TemporaryDirectory(prefix="memorydepot-web-test-") as tmp:
            source = fixtures.build_backup(Path(tmp) / "src", 24, self.catalog)
            request = urllib.request.Request(
                self.base + "/inspect",
                data=source.read_bytes(),
                headers={"Content-Type": "application/zip"},
                method="POST",
            )
            with urllib.request.urlopen(request, timeout=60) as resp:
                data = json.loads(resp.read())
            self.assertEqual(data["db_version"], 24)
            self.assertEqual(data["branch"], "upstream")
            self.assertEqual(data["counts"]["ConversationEntity"], 1)

    def _make_fork(self, source: Path, root: Path) -> Path:
        with zipfile.ZipFile(source) as zf:
            payload = {name: zf.read(name) for name in zf.namelist()}
        db_path = root / "fork.db"
        db_path.write_bytes(payload[db.DB_NAME])
        conn = db.connect(db_path)
        try:
            conn.execute(
                "UPDATE room_master_table SET identity_hash='feedfacefeedfacefeedfacefeedface'"
            )
            conn.execute("CREATE TABLE fork_only (id TEXT NOT NULL PRIMARY KEY)")
            conn.commit()
        finally:
            conn.close()
        payload[db.DB_NAME] = db_path.read_bytes()
        out = root / "fork.zip"
        with zipfile.ZipFile(out, "w") as zf:
            for name, data in payload.items():
                zf.writestr(name, data)
        return out

    def test_fork_source_needs_flag(self):
        """网页默认拒绝 fork 备份；勾选 fork=1 后转换并清掉 fork 独有表。"""
        with tempfile.TemporaryDirectory(prefix="memorydepot-web-fork-") as tmp:
            root = Path(tmp)
            source = fixtures.build_backup(root / "src", 24, self.catalog)
            fork = self._make_fork(source, root)

            request = urllib.request.Request(
                self.base + "/convert?to=32",
                data=fork.read_bytes(),
                headers={"Content-Type": "application/zip"},
                method="POST",
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(request, timeout=60)
            self.assertEqual(ctx.exception.code, 400)
            self.assertIn("fork", json.loads(ctx.exception.read())["error"])

            request = urllib.request.Request(
                self.base + "/convert?to=32&fork=1",
                data=fork.read_bytes(),
                headers={"Content-Type": "application/zip"},
                method="POST",
            )
            with urllib.request.urlopen(request, timeout=120) as resp:
                result = json.loads(resp.read())
            with urllib.request.urlopen(self.base + result["download"], timeout=30) as resp:
                blob = resp.read()
            out = root / "out.zip"
            out.write_bytes(blob)
            with tempfile.TemporaryDirectory(prefix="memorydepot-web-out-") as unpack:
                with zipfile.ZipFile(out) as zf:
                    zf.extractall(unpack)
                info = db.read_info(Path(unpack) / db.DB_NAME)
                self.assertEqual(info.version, 32)
                conn = db.connect(Path(unpack) / db.DB_NAME)
                try:
                    self.assertNotIn("fork_only", db.table_names(conn))
                finally:
                    conn.close()


if __name__ == "__main__":
    unittest.main()
