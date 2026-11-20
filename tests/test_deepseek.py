"""DeepSeek 历史备份（export_format_version 3）读写与六应用矩阵测试。"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from memorydepot import catalog as catalog_mod, convert, db, fork, xapps  # noqa: E402
from memorydepot.cli import build_parser  # noqa: E402
from memorydepot.xapps import deepseek_out  # noqa: E402
from memorydepot.xapps.model import (  # noqa: E402
    ImportedConversation,
    ImportedMessage,
    ImportedResult,
    text_part,
)


def _all_text(imported) -> str:
    values = []
    for conversation in imported.conversations:
        for message in conversation.messages:
            for part in message.parts:
                values.append(str(part.get("text") or part.get("reasoning") or ""))
    return "\n".join(values)


class DeepSeekTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="deepseek-test-"))
        self.catalog = catalog_mod.load()

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def deepseek_fixture(self) -> Path:
        sessions = [{
            "id": "11111111-1111-4111-8111-111111111111",
            "title": "DeepSeek 测试",
            "pinned": True,
            "current_message_id": 5,
            "inserted_at": "2026-11-17T10:00:00.000Z",
            "updated_at": "2026-11-17T10:01:00.000Z",
            "messages": [
                {"id": 1, "parent_id": None, "role": "USER", "status": "FINISHED",
                 "thinking_enabled": True, "search_enabled": False,
                 "accumulated_token_usage": 10,
                 "inserted_at": "2026-11-17T10:00:00.000Z",
                 "fragments": [{"type": "REQUEST", "content": "问题一"}]},
                {"id": 2, "parent_id": 1, "role": "ASSISTANT", "status": "FINISHED",
                 "thinking_enabled": True, "search_enabled": False,
                 "accumulated_token_usage": 20,
                 "inserted_at": "2026-11-17T10:00:01.000Z",
                 "fragments": [
                     {"type": "THINK", "content": "旧分支思考", "elapsed_secs": 1.0},
                     {"type": "RESPONSE", "content": "旧分支回答"},
                 ]},
                {"id": 3, "parent_id": 1, "role": "ASSISTANT", "status": "FINISHED",
                 "thinking_enabled": True, "search_enabled": False,
                 "accumulated_token_usage": 30,
                 "inserted_at": "2026-11-17T10:00:02.000Z",
                 "fragments": [
                     {"type": "THINK", "content": "新分支思考", "elapsed_secs": None},
                     {"type": "RESPONSE", "content": "新分支回答"},
                 ]},
                {"id": 4, "parent_id": 3, "role": "USER", "status": "FINISHED",
                 "thinking_enabled": False, "search_enabled": False,
                 "accumulated_token_usage": 40,
                 "inserted_at": "2026-11-17T10:00:03.000Z",
                 "fragments": [{"type": "REQUEST", "content": "问题二"}]},
                {"id": 5, "parent_id": 4, "role": "ASSISTANT", "status": "FINISHED",
                 "thinking_enabled": False, "search_enabled": False,
                 "accumulated_token_usage": 50,
                 "inserted_at": "2026-11-17T10:00:04.000Z",
                 "fragments": [{"type": "RESPONSE", "content": "回答二"}]},
            ],
        }]
        index = [{
            "id": sessions[0]["id"], "title": sessions[0]["title"], "pinned": True,
            "message_count": 5,
            "inserted_at": sessions[0]["inserted_at"],
            "updated_at": sessions[0]["updated_at"],
        }]
        path = self.tmp / "deepseek_data-2026-11-17.zip"
        with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_STORED) as zf:
            zf.writestr("manifest.json", json.dumps({"export_format_version": 3}))
            zf.writestr(
                f"chat_sessions/{sessions[0]['id']}.json",
                json.dumps(sessions[0], ensure_ascii=False))
            zf.writestr("chat_session_index.json",
                        json.dumps(index, ensure_ascii=False))
        return path

    def chatbox_fixture(self) -> Path:
        path = self.tmp / "chatbox.json"
        payload = {
            "configVersion": 15,
            "chat-sessions-list": [
                {"id": "s1", "name": "Chatbox 测试", "createdAt": 1700000000000}
            ],
            "session:s1": {
                "id": "s1", "name": "Chatbox 测试",
                "messages": [
                    {"id": "m1", "role": "user", "timestamp": 1700000000000,
                     "contentParts": [{"type": "text", "text": "你好，Chatbox"}]},
                    {"id": "m2", "role": "assistant", "timestamp": 1700000001000,
                     "contentParts": [
                         {"type": "reasoning", "text": "先想一想"},
                         {"type": "text", "text": "你好，我是助手"},
                     ]},
                    {"id": "m3", "role": "user", "timestamp": 1700000002000,
                     "contentParts": [{"type": "text", "text": "第二条消息"}]},
                ],
            },
        }
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        return path

    def assert_deepseek_markdown(self, path: Path, *fragments: str) -> str:
        self.assertEqual(path.suffix, ".md")
        text = path.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# "))
        self.assertIn("## ", text)
        for fragment in fragments:
            self.assertIn(fragment, text)
        return text

    def test_detects_and_selects_current_branch(self):
        source = self.deepseek_fixture()
        self.assertEqual(xapps.detect(source), "deepseek")
        kind, imported = xapps.load(source)
        self.assertEqual(kind, "deepseek")
        self.assertEqual(len(imported.conversations), 1)
        self.assertEqual(imported.message_count, 4)
        text = _all_text(imported)
        self.assertIn("问题一", text)
        self.assertIn("新分支回答", text)
        self.assertIn("新分支思考", text)
        self.assertIn("回答二", text)
        self.assertNotIn("旧分支", text)
        self.assertNotIn("旧分支思考", text)

    def test_deepseek_to_chatbox_and_back(self):
        source = self.deepseek_fixture()
        target = self.tmp / "to-chatbox.zip"
        xapps.export_to(source, "chatbox", target)
        back = xapps.load_any(target)
        self.assertEqual(back.message_count, 4)
        self.assertIn("新分支回答", _all_text(back))

    def test_chatbox_to_deepseek_markdown(self):
        source = self.chatbox_fixture()
        target = self.tmp / "to-deepseek.md"
        _, imported = xapps.export_to(source, "deepseek", target)
        text = self.assert_deepseek_markdown(
            target, "你好，Chatbox", "## 助手", "你好，我是助手", "第二条消息")
        # 默认只保留正文，思考内容省略并在报告里说明。
        self.assertNotIn("先想一想", text)
        self.assertTrue(any("省略了 1 条思考内容" in w for w in imported.warnings))

    def test_assistant_only_markdown_keeps_content(self):
        imported = ImportedResult(source="Test")
        imported.conversations.append(ImportedConversation(
            title="只有助手",
            messages=[ImportedMessage(
                role="assistant", parts=[text_part("助手的回答")],
                created_at_ms=1700000000000)],
            created_at_ms=1700000000000,
            updated_at_ms=1700000000000,
        ))
        target = self.tmp / "assistant-only.md"
        deepseek_out.write(imported, target)
        text = self.assert_deepseek_markdown(target, "## 助手", "助手的回答")
        self.assertNotIn("导入的历史对话", text)

    def test_rejects_unsupported_format_version(self):
        target = self.tmp / "deepseek-v4.zip"
        with zipfile.ZipFile(target, "w") as zf:
            zf.writestr("manifest.json", json.dumps({"export_format_version": 4}))
            zf.writestr("chat_sessions/x.json", "{}")
            zf.writestr("chat_session_index.json", "[]")
        self.assertEqual(xapps.detect(target), "deepseek")
        with self.assertRaisesRegex(ValueError, "暂不支持"):
            xapps.load(target)

    def test_cli_accepts_deepseek_profile(self):
        args = build_parser().parse_args([
            "convert", "x.zip", "--profile", "deepseek", "-o", "y.md",
        ])
        self.assertEqual(args.profile, "deepseek")

    def test_deepseek_to_agent_target(self):
        source = self.deepseek_fixture()
        out = self.tmp / "to-agent.zip"
        path, report = fork.convert_to_fork(
            source, 31, out, vacuum=False,
            upstream_catalog=self.catalog,
            fork_catalog=catalog_mod.load(fork.FORK_CATALOG),
        )
        self.assertTrue(path.is_file())
        with tempfile.TemporaryDirectory() as tmp:
            with zipfile.ZipFile(path) as zf:
                zf.extract("rikka_hub.db", tmp)
            info = db.read_info(Path(tmp) / "rikka_hub.db")
        self.assertEqual(info.version, 31)
        self.assertIn("scheduled_jobs", info.tables)

    def test_all_sources_to_all_targets(self):
        deepseek = self.deepseek_fixture()
        chatbox = self.chatbox_fixture()
        rikkahub = self.tmp / "rikkahub-v32.zip"
        convert.convert(chatbox, 32, rikkahub, catalog=self.catalog)
        sources = {
            "deepseek": deepseek,
            "chatbox": chatbox,
            "rikkahub": rikkahub,
            "kelivo": self.tmp / "kelivo-src.zip",
            "operit": self.tmp / "operit-src.zip",
            "cherry": self.tmp / "cherry-src.zip",
        }
        for name in ("kelivo", "operit", "cherry"):
            xapps.export_to(chatbox, name, sources[name])
        expected = "你好，Chatbox"
        targets = ["deepseek", "chatbox", "cherry", "kelivo", "operit"]
        for source_name, source in sources.items():
            for target_name in targets:
                suffix = ".md" if target_name == "deepseek" else ".zip"
                out = self.tmp / f"{source_name}-to-{target_name}{suffix}"
                xapps.export_to(source, target_name, out)
                if target_name == "deepseek":
                    text = self.assert_deepseek_markdown(out)
                    wanted = "问题一" if source_name == "deepseek" else expected
                    self.assertIn(wanted, text,
                                  f"{source_name} -> {target_name}")
                    continue
                loaded = xapps.load_any(out)
                self.assertGreater(loaded.message_count, 0,
                                   f"{source_name} -> {target_name}")
                text = _all_text(loaded)
                if source_name == "deepseek":
                    self.assertIn("问题一", text,
                                  f"deepseek -> {target_name}")
                else:
                    self.assertIn(expected, text,
                                  f"{source_name} -> {target_name}")
            out = self.tmp / f"{source_name}-to-rikkahub.zip"
            convert.convert(source, 32, out, force=True, catalog=self.catalog)
            loaded = xapps.load_any(out)
            self.assertGreater(loaded.message_count, 0,
                               f"{source_name} -> rikkahub")
