"""2026-12-18 严格审计修复的回归测试。"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import tempfile
import unittest
import zipfile
from pathlib import Path

from memorydepot import i18n, message, settings as settings_mod, xapps
from memorydepot.xapps import chatbox as chatbox_mod
from memorydepot.xapps import cherry_out, kelivo as kelivo_mod, operit as operit_mod


class MessageAuditTest(unittest.TestCase):
    def test_notice_preserved_on_new_targets_and_degraded_elsewhere(self):
        notice = {"type": "notice", "title": "T", "text": "hello notice",
                  "metadata": None}
        msg = {"id": "m1", "role": "assistant", "parts": [notice]}
        kept, _ = message.convert_message(msg, 35)
        self.assertEqual(kept["parts"][0]["type"], "notice")
        self.assertEqual(kept["parts"][0]["text"], "hello notice")
        self.assertIn("notice", message.allowed_part_types(32))
        self.assertNotIn("notice", message.allowed_part_types(31))
        degraded, _ = message.convert_message(msg, 31)
        self.assertEqual(degraded["parts"][0]["type"], "text")
        self.assertIn("hello notice", degraded["parts"][0]["text"])

    def test_server_tool_threshold_is_db25(self):
        part = {"type": "server_tool", "toolCallId": "t1", "toolName": "search",
                "input": "{}", "output": {"ok": True}, "metadata": {}}
        msg = {"id": "m1", "role": "assistant", "parts": [part]}
        kept, _ = message.convert_message(msg, 25)
        self.assertEqual(kept["parts"][0]["type"], "server_tool")
        converted, _ = message.convert_message(msg, 24)
        self.assertEqual(converted["parts"][0]["type"], "tool")
        self.assertIn("server_tool", message.allowed_part_types(25))
        self.assertNotIn("server_tool", message.allowed_part_types(24))

    def test_reasoning_fields_follow_their_own_versions(self):
        part = {
            "type": "reasoning", "reasoning": "think",
            "createdAt": "2026-01-01T00:00:00Z",
            "finishedAt": "2026-01-01T00:00:01Z",
            "reasoningType": "summary_text",
        }
        msg = {"id": "m1", "role": "assistant", "parts": [part]}
        v24, _ = message.convert_message(msg, 24)
        self.assertIn("reasoningType", v24["parts"][0])
        self.assertIn("finishedAt", v24["parts"][0])
        v23, _ = message.convert_message(msg, 23)
        self.assertNotIn("reasoningType", v23["parts"][0])
        # finishedAt 在 1.x 就有，不能被剥掉
        self.assertIn("finishedAt", v23["parts"][0])

    def test_tool_started_at_threshold_is_db32(self):
        part = {"type": "tool", "toolCallId": "t", "toolName": "run",
                "input": "{}", "output": [], "startedAt": "2026-01-01T00:00:00Z"}
        msg = {"id": "m1", "role": "assistant", "parts": [part]}
        v32, _ = message.convert_message(msg, 32)
        self.assertIn("startedAt", v32["parts"][0])
        v31, _ = message.convert_message(msg, 31)
        self.assertNotIn("startedAt", v31["parts"][0])

    def test_answered_threshold_is_db18(self):
        part = {"type": "tool", "toolCallId": "t", "toolName": "ask",
                "input": "{}", "output": [],
                "approvalState": {"type": "answered", "answer": "yes"}}
        msg = {"id": "m1", "role": "assistant", "parts": [part]}
        v18, _ = message.convert_message(msg, 18)
        self.assertEqual(v18["parts"][0]["approvalState"]["type"], "answered")
        v17, _ = message.convert_message(msg, 17)
        self.assertEqual(v17["parts"][0]["approvalState"], {"type": "approved"})

    def test_compute_preview_matches_upstream_rules(self):
        nodes = [
            {"selectIndex": 0, "messages": [
                {"role": "user", "parts": [{"type": "text", "text": "earlier"}]}]},
            {"selectIndex": 1, "messages": [
                {"role": "assistant", "parts": [{"type": "text", "text": "wrong branch"}]},
                {"role": "assistant", "parts": [
                    {"type": "text", "text": "**Bold** `code`\n# Heading\nline [link](x)"}]},
            ]},
            {"selectIndex": 0, "messages": [
                {"role": "assistant", "parts": [{"type": "image", "url": "http://x/y.png"}]}]},
        ]
        preview = message.compute_preview(nodes)
        self.assertEqual(preview, "Bold code Heading line link")
        # 跳过上下文检查点消息，回到更早的有文字消息
        nodes_checkpoint = [
            {"selectIndex": 0, "messages": [
                {"role": "assistant", "parts": [{"type": "text", "text": "real answer"}]}]},
            {"selectIndex": 0, "messages": [
                {"role": "assistant", "isContextCheckpoint": True,
                 "parts": [{"type": "text", "text": "summary"}]}]},
        ]
        self.assertEqual(message.compute_preview(nodes_checkpoint), "real answer")
        long_nodes = [{"selectIndex": 0, "messages": [
            {"role": "user", "parts": [{"type": "text", "text": "x" * 300}]}]}]
        self.assertEqual(len(message.compute_preview(long_nodes)), 100)


class SettingsAuditTest(unittest.TestCase):
    def _sanitize(self, settings: dict, target: int) -> dict:
        from memorydepot.report import Report
        return settings_mod.sanitize(settings, 35, target, Report())

    def test_new_enum_thresholds(self):
        base = {"assistants": [], "providers": []}
        s17 = self._sanitize({**base, "searchServices": [
            {"type": "tinyfish"}, {"type": "custom_js"}]}, 17)
        self.assertEqual([x["type"] for x in s17["searchServices"]], [])
        s18 = self._sanitize({**base, "searchServices": [{"type": "tinyfish"}]}, 18)
        self.assertEqual([x["type"] for x in s18["searchServices"]], ["tinyfish"])
        s23 = self._sanitize({**base, "searchServices": [{"type": "custom_js"}]}, 23)
        self.assertEqual([x["type"] for x in s23["searchServices"]], ["custom_js"])
        s24 = self._sanitize({**base, "searchServices": [
            {"type": "doubao"}, {"type": "global"}, {"type": "custom"}, {"type": "serper"}]}, 24)
        self.assertEqual(len(s24["searchServices"]), 4)
        s34 = self._sanitize({**base, "searchServices": [{"type": "kimi"}]}, 34)
        self.assertEqual(s34["searchServices"], [])
        s35 = self._sanitize({**base, "searchServices": [{"type": "kimi"}]}, 35)
        self.assertEqual([x["type"] for x in s35["searchServices"]], ["kimi"])
        # provider chatgpt/grok 从 DB31 开始
        self.assertEqual(self._sanitize({**base, "providers": [{"type": "grok"}]}, 30)["providers"], [])
        self.assertEqual(len(self._sanitize({**base, "providers": [{"type": "grok"}]}, 31)["providers"]), 1)

    def test_tts_asr_mediagen_thresholds(self):
        base = {"assistants": [], "providers": []}
        self.assertEqual(self._sanitize({**base, "ttsProviders": [{"type": "xai"}]}, 16)["ttsProviders"], [])
        self.assertEqual(len(self._sanitize({**base, "ttsProviders": [{"type": "xai"}]}, 17)["ttsProviders"]), 1)
        self.assertEqual(self._sanitize({**base, "ttsProviders": [{"type": "deepseek"}]}, 33)["ttsProviders"], [])
        self.assertEqual(len(self._sanitize({**base, "ttsProviders": [{"type": "deepseek"}]}, 34)["ttsProviders"]), 1)
        self.assertEqual(self._sanitize({**base, "asrProviders": [{"type": "deepseek"}]}, 33)["asrProviders"], [])
        self.assertEqual(len(self._sanitize({**base, "asrProviders": [{"type": "deepseek"}]}, 34)["asrProviders"]), 1)
        self.assertEqual(self._sanitize({**base, "mediaGenerationProviders": [
            {"type": "apimart"}]}, 33)["mediaGenerationProviders"], [])
        self.assertEqual(len(self._sanitize({**base, "mediaGenerationProviders": [
            {"type": "apimart"}]}, 34)["mediaGenerationProviders"]), 1)

    def test_reasoning_clamp_never_emits_unsupported_xhigh(self):
        from memorydepot.report import Report
        # DB<18 根本没有 reasoningLevel 字段：assistant 上直接删掉；
        # 顶层的 reasoningLevel 字符串降级时也不能把 max 降成旧版不认识的 xhigh。
        r16 = settings_mod.sanitize({"assistants": [{"reasoningLevel": "max"}],
                                     "providers": [], "chatModelReasoningLevel": "max"},
                                    35, 16, Report())
        self.assertNotIn("reasoningLevel", r16["assistants"][0])
        self.assertEqual(r16["chatModelReasoningLevel"], "auto")
        r18 = settings_mod.sanitize({"assistants": [{"reasoningLevel": "max"}],
                                     "providers": []}, 35, 18, Report())
        self.assertEqual(r18["assistants"][0]["reasoningLevel"], "xhigh")
        r25 = settings_mod.sanitize({"assistants": [{"reasoningLevel": "max"}],
                                     "providers": []}, 35, 25, Report())
        self.assertEqual(r25["assistants"][0]["reasoningLevel"], "max")


class XappsAuditTest(unittest.TestCase):
    def test_kelivo_settings_json_strings(self):
        from memorydepot.xapps.model import ImportedResult
        settings = {
            "provider_configs_v1": json.dumps({
                "p1": {"name": "Prov", "apiKey": "k", "baseUrl": "https://x/v1",
                       "providerType": "openai", "models": ["m1"]}}),
            "assistants_v1": json.dumps([
                {"id": "a1", "name": "Asst", "systemPrompt": "sys"}]),
        }
        result = ImportedResult(source="Kelivo")
        providers = kelivo_mod._providers_from_settings(settings, result)
        kelivo_mod._assistants_from_settings(settings, result)
        self.assertEqual(len(providers), 1)
        self.assertEqual(providers[0].base_url, "https://x/v1")
        self.assertEqual(providers[0].api_key, "k")
        self.assertEqual([a.key for a in result.assistants], ["a1"])
        self.assertEqual(result.assistants[0].system_prompt, "sys")

    def test_chatbox_v3_prefers_active_thread(self):
        rows = {
            "a1": {"messageId": "a1", "threadId": "thread-archived",
                   "parentMessageId": None, "activeChildId": None,
                   "message": {"role": "user", "contentParts": [{"type": "text", "text": "old"}]}},
            "b1": {"messageId": "b1", "threadId": "thread-active",
                   "parentMessageId": None, "activeChildId": None,
                   "message": {"role": "user", "contentParts": [{"type": "text", "text": "new"}]}},
        }
        selected = chatbox_mod._selected_rows(rows, ["a1", "b1"], "thread-active")
        self.assertEqual([r["messageId"] for r in selected], ["b1"])

    def test_chatbox_legacy_pictures(self):
        from memorydepot.xapps.model import ImportedResult
        result = ImportedResult(source="Chatbox")
        message_data = chatbox_mod._message_from_chatbox(
            {"role": "user", "contentParts": [], "pictures": [{"url": "https://x/y.png"}]},
            1000, result)
        self.assertIsNotNone(message_data)
        self.assertEqual(message_data.parts[0]["type"], "image")
        self.assertEqual(message_data.parts[0]["url"], "https://x/y.png")

    def test_cherry_legacy_json_detected_without_json_suffix(self):
        from memorydepot import xapps as xapps_mod
        payload = {"localStorage": {}, "indexedDB": {}}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "backup.zip"
            path.write_text(json.dumps(payload), encoding="utf-8")
            self.assertTrue(xapps_mod.detect(path) == "cherry")

    def test_cherry_out_endpoint_type_and_default_endpoint(self):
        from memorydepot.xapps.model import (
            ImportedConversation, ImportedMessage, ImportedProvider, ImportedResult,
            text_part)
        result = ImportedResult(source="Test")
        result.providers.append(ImportedProvider(
            kind="openai", name="P", base_url="https://api.example.com/v1",
            api_key="sk-x", models=["gpt-4o"]))
        result.conversations.append(ImportedConversation(
            title="C", messages=[ImportedMessage(role="user", parts=[text_part("hi")],
                                                 created_at_ms=1000)],
            created_at_ms=1000, updated_at_ms=1000))
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "cherry.zip"
            cherry_out.write(result, out, app_version="2.2.8")
            with zipfile.ZipFile(out) as zf:
                data = zf.read("Data/cherrystudio.sqlite")
            db_path = Path(tmp) / "c.db"
            db_path.write_bytes(data)
            con = sqlite3.connect(db_path)
            try:
                row = con.execute(
                    "SELECT endpoint_configs, default_chat_endpoint FROM user_provider "
                    "WHERE provider_id='openai'").fetchone()
            finally:
                con.close()
        self.assertIsNotNone(row)
        configs = json.loads(row[0])
        self.assertIn("openai-chat-completions", configs)
        self.assertEqual(configs["openai-chat-completions"]["baseUrl"],
                         "https://api.example.com/v1")
        self.assertEqual(row[1], "openai-chat-completions")

    def test_operit_direct_db_is_not_modified(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "app_database"
            con = sqlite3.connect(db_path)
            con.execute("CREATE TABLE chats (id TEXT PRIMARY KEY, title TEXT, "
                        "createdAt INTEGER, updatedAt INTEGER)")
            con.execute("CREATE TABLE messages (id TEXT, chatId TEXT, sender TEXT, "
                        "content TEXT, timestamp INTEGER, orderIndex INTEGER, "
                        "selectedVariantIndex INTEGER)")
            con.execute("INSERT INTO chats VALUES ('c1','Chat',1000,1000)")
            con.execute("INSERT INTO messages VALUES ('m1','c1','user','hi',1000,0,0)")
            con.commit()
            con.close()
            before = hashlib.sha256(db_path.read_bytes()).hexdigest()
            result = operit_mod.load(db_path)
            after = hashlib.sha256(db_path.read_bytes()).hexdigest()
            self.assertEqual(before, after)
            self.assertEqual(len(result.conversations), 1)


class I18nAuditTest(unittest.TestCase):
    def test_upgrade_not_needed_message(self):
        en = i18n.tr("源版本与目标版本相同（32），无需转换。", "en")
        self.assertEqual(en, "Source and target versions are the same (DB32); nothing to convert.")
        self.assertNotIn("--force", en)

    def test_progress_labels_and_dynamic(self):
        self.assertEqual(i18n.tr("解包备份", "en"), "Unpacking backup")
        self.assertEqual(i18n.tr("迁移数据 1/2（tool_parts）", "en"),
                         "Migrating data 1/2 (tool_parts)")
        self.assertEqual(i18n.tr("上游转换：转换消息内容", "en"),
                         "Upstream conversion: Converting message content")

    def test_inspect_tree_localized(self):
        data = {
            "integrity": "跨应用导入：转换时生成目标格式并校验",
            "warnings": ["Operit 的供应商配置不包含在数据库备份里，未导入"],
        }
        out = i18n.localize_tree(data, "en")
        self.assertFalse(any("一" <= ch <= "鿿" for ch in out["integrity"] + out["warnings"][0]))

    def test_fork_support_message_format(self):
        from memorydepot import convert as convert_mod, fork
        with self.assertRaises(convert_mod.ConversionError) as ctx:
            fork.convert_to_fork("nonexistent.zip", 24)
        self.assertIn("DB30 / DB31", str(ctx.exception))
        en = i18n.tr(str(ctx.exception), "en")
        self.assertIn("DB30 / DB31", en)
        self.assertNotIn("(", en.split("DB30")[0][-5:])

    def test_fork_inference_requires_migrated_tables(self):
        """v28 结构的 fork（identity 被改）不能被推成 v31：缺的迁移表说明真实版本更早。"""
        import sqlite3 as sql3
        from memorydepot import convert as convert_mod, db as db_mod
        from tests import fixtures as fx
        catalog = fx.catalog_mod.load()
        with tempfile.TemporaryDirectory() as tmp:
            # 建 v28 结构（含 memory_file，不含 memory_consolidation/translation_history/usage_record）
            db_path = Path(tmp) / "rikka_hub.db"
            con = fx.create_database(db_path, 28, catalog)
            con.execute("INSERT INTO ConversationEntity (id, assistant_id, title, nodes, "
                        "create_at, update_at) VALUES ('c1','a','t','[]',1,2)")
            con.commit()
            con.close()
            source = Path(tmp) / "fork28.zip"
            with zipfile.ZipFile(source, "w") as zf:
                zf.write(db_path, "rikka_hub.db")
                zf.writestr("settings.json", "{}")
            out = Path(tmp) / "out35.zip"
            convert_mod.convert(source, 35, out, catalog=catalog, allow_fork=True)
            # 验证推断成了 28：报告里有 28→29 的断点转换
            import json as js
            with zipfile.ZipFile(out) as zf:
                manifest = js.loads(zf.read("converter/manifest.json"))
            report_text = str(manifest.get("report", {}))
            self.assertIn("28→29", report_text)
            self.assertIn("30→31", report_text)

    def test_notice_degrade_empty_content_dropped(self):
        part = {"type": "notice", "title": "", "text": ""}
        msg = {"id": "m1", "role": "assistant", "parts": [part]}
        degraded, _ = message.convert_message(msg, 31)
        self.assertEqual(degraded["parts"], [])

    def test_raw_rikka_db_gets_friendly_error(self):
        from memorydepot import convert as convert_mod
        from tests import fixtures as fx
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "rikka_hub.db"
            con = fx.create_database(db_path, 35, fx.catalog_mod.load())
            con.close()
            with self.assertRaises(convert_mod.ConversionError) as ctx:
                convert_mod.convert(db_path, 8)
            self.assertIn("settings.json", str(ctx.exception))
            self.assertIn("导出备份", str(ctx.exception))
            # inspect 路径同样给出针对性提示
            with self.assertRaises(convert_mod.archive.BackupError) as ctx2:
                convert_mod.inspect(db_path)
            self.assertIn("导出备份", str(ctx2.exception))

    def test_report_terms_type_variants_translated(self):
        out = i18n.localize_report(
            ["! 目标是 DB17：删掉 1 个不支持的搜索服务类型（kimi）"], "en")
        self.assertEqual(out[0],
                         "! Target is DB17: removed 1 unsupported search service types (kimi)")
        out2 = i18n.tr("转换失败：目标版本下限是 8（1.0.0 / DB 8）；0.x 的格式与 1.x 不同，暂不支持。", "en")
        self.assertNotRegex(out2, r"[一-鿿]")
        self.assertIn("minimum target version", out2)


if __name__ == "__main__":
    unittest.main()
