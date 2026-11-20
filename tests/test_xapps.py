"""跨应用导入测试：Chatbox / Kelivo / Operit → RikkaHub 备份。"""

from __future__ import annotations

import json
import sqlite3
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from memorydepot import catalog as catalog_mod, convert, db, xapps  # noqa: E402
from memorydepot.xapps.model import (  # noqa: E402
    ImportedAssistant,
    ImportedConversation,
    ImportedMessage,
    ImportedProvider,
    ImportedResult,
    text_part,
)


class XAppImportTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="xapp-test-"))
        self.catalog = catalog_mod.load()

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def convert(self, source: Path, target: int) -> Path:
        out = self.tmp / f"{source.stem}-v{target}.zip"
        convert.convert(source, target, out, force=True, catalog=self.catalog)
        return out

    def read(self, archive_path: Path):
        with tempfile.TemporaryDirectory() as tmp:
            with zipfile.ZipFile(archive_path) as zf:
                zf.extract("rikka_hub.db", tmp)
                settings = json.loads(zf.read("settings.json"))
            conn = sqlite3.connect(Path(tmp) / "rikka_hub.db")
            try:
                version = conn.execute("PRAGMA user_version").fetchone()[0]
                conversations = conn.execute(
                    "SELECT count(*) FROM ConversationEntity").fetchone()[0]
                has_nodes = conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='message_node'"
                ).fetchone()
                nodes = (conn.execute("SELECT count(*) FROM message_node").fetchone()[0]
                         if has_nodes else None)
                integrity = conn.execute("PRAGMA integrity_check(1)").fetchone()[0]
                texts = []
                if has_nodes:
                    for (raw,) in conn.execute("SELECT messages FROM message_node"):
                        for message in json.loads(raw):
                            for part in message.get("parts", []):
                                if part.get("type") == "text":
                                    texts.append(part["text"])
            finally:
                conn.close()
        return version, conversations, nodes, integrity, texts, settings

    def test_detects_renamed_backup_zip(self):
        source = self.make_chatbox_json()
        disguised = self.tmp / "backup.zip"
        disguised.write_bytes(source.read_bytes())
        self.assertEqual(xapps.detect(disguised), "chatbox")
        info = convert.inspect(disguised, catalog=self.catalog)
        self.assertEqual(info["source_kind"], "chatbox")
        self.assertEqual(info["counts"]["conversations"], 1)

    def test_chatbox_v1_import(self):
        source = self.make_chatbox_json()
        out = self.convert(source, 32)
        version, conversations, nodes, integrity, texts, settings = self.read(out)
        self.assertEqual(version, 32)
        self.assertEqual(conversations, 1)
        self.assertEqual(nodes, 3)
        self.assertEqual(integrity, "ok")
        self.assertIn("你好，Chatbox", texts)
        provider = settings["providers"][0]
        self.assertEqual(provider["baseUrl"], "https://api.example.com/v1")
        self.assertEqual(provider["apiKey"], "sk-test-chatbox")
        self.assertEqual([m["modelId"] for m in provider["models"]], ["gpt-test"])

    def test_chatbox_v2_zip(self):
        source = self.make_chatbox_json()
        payload = json.loads(source.read_text(encoding="utf-8"))
        archive = self.tmp / "chatbox-v2.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("manifest.json", json.dumps({
                "format": "chatbox-backup", "formatVersion": 2,
            }))
            zf.writestr("settings.json", json.dumps(payload["settings"]))
            zf.writestr("sessions/s1/session.json",
                        json.dumps(payload["session:s1"]))
        self.assertEqual(xapps.detect(archive), "chatbox")
        out = self.convert(archive, 8)
        version, conversations, nodes, integrity, texts, _ = self.read(out)
        self.assertEqual(version, 8)
        self.assertEqual(conversations, 1)
        self.assertEqual(integrity, "ok")
        # v8 的消息在 ConversationEntity.nodes 里，文本内容应与 v32 一致。
        with tempfile.TemporaryDirectory() as tmp:
            with zipfile.ZipFile(out) as zf:
                zf.extract("rikka_hub.db", tmp)
            conn = sqlite3.connect(Path(tmp) / "rikka_hub.db")
            try:
                raw = conn.execute("SELECT nodes FROM ConversationEntity").fetchone()[0]
            finally:
                conn.close()
        self.assertIn("你好，Chatbox", raw)

    def test_export_refuses_to_overwrite_source(self):
        payload = json.loads(self.make_chatbox_json().read_text(encoding="utf-8"))
        archive = self.tmp / "chatbox-v2-src.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("manifest.json", json.dumps({
                "format": "chatbox-backup", "formatVersion": 2,
            }))
            zf.writestr("settings.json", json.dumps(payload["settings"]))
            zf.writestr("sessions/s1/session.json",
                        json.dumps(payload["session:s1"]))
        before = archive.read_bytes()
        with self.assertRaises(ValueError):
            xapps.export_to(archive, "chatbox", archive)
        self.assertEqual(archive.read_bytes(), before)

    def test_kelivo_zip_import(self):
        source = self.make_kelivo_zip()
        self.assertEqual(xapps.detect(source), "kelivo")
        out = self.convert(source, 32)
        version, conversations, nodes, integrity, texts, settings = self.read(out)
        self.assertEqual(version, 32)
        self.assertEqual(conversations, 1)
        self.assertEqual(nodes, 3)
        self.assertEqual(integrity, "ok")
        self.assertIn("Kelivo 你好", texts)
        self.assertEqual(settings["assistants"][0]["name"], "Kelivo 助手")
        self.assertEqual(settings["providers"][0]["apiKey"], "sk-test-kelivo")

    def test_operit_zip_import(self):
        source = self.make_operit_zip()
        self.assertEqual(xapps.detect(source), "operit")
        out = self.convert(source, 32)
        version, conversations, nodes, integrity, texts, settings = self.read(out)
        self.assertEqual(version, 32)
        self.assertEqual(conversations, 1)
        self.assertEqual(nodes, 3)
        self.assertEqual(integrity, "ok")
        self.assertIn("Operit 你好", texts)
        self.assertIn("Operit 备选回复", texts)
        self.assertEqual(settings.get("providers", []), [])

    def test_export_to_chatbox_v2_and_back(self):
        source = self.make_chatbox_json()
        target = self.tmp / "to-chatbox.zip"
        xapps.export_to(source, "chatbox", target)
        with zipfile.ZipFile(target) as zf:
            manifest = json.loads(zf.read("manifest.json"))
            self.assertEqual(manifest["formatVersion"], 2)
            self.assertEqual(manifest["stats"]["sessionCount"], 1)
            for item in manifest["sessions"]:
                data = zf.read(item["path"])
                self.assertEqual(len(data), item["size"])
                import hashlib
                self.assertEqual(hashlib.sha256(data).hexdigest(),
                                 item["checksum"]["value"])
        back = xapps.load_any(target)
        self.assertEqual(len(back.conversations), 1)
        self.assertEqual([p.get("text") for p in back.conversations[0].messages[0].parts],
                         ["你好，Chatbox"])

    def test_export_to_operit_and_back(self):
        source = self.make_chatbox_json()
        target = self.tmp / "to-operit.zip"
        xapps.export_to(source, "operit", target)
        with zipfile.ZipFile(target) as zf:
            self.assertIn("app_database", zf.namelist())
            self.assertIn("app_database-wal", zf.namelist())
        back = xapps.load_any(target)
        self.assertEqual(len(back.conversations), 1)
        texts = ["".join(p.get("text", "") for p in m.parts if p.get("type") == "text")
                 for m in back.conversations[0].messages]
        self.assertEqual(texts, ["你好，Chatbox", "你好，我是助手", "第二条消息"])

    def test_memorydepot_to_chatbox_and_operit(self):
        source = self.make_chatbox_json()
        rikka = self.convert(source, 32)
        chatbox_zip = self.tmp / "memorydepot-to-chatbox.zip"
        xapps.export_to(rikka, "chatbox", chatbox_zip)
        back = xapps.load_any(chatbox_zip)
        self.assertEqual(len(back.conversations), 1)
        self.assertIn("你好，Chatbox",
                      [p.get("text") for p in back.conversations[0].messages[0].parts])
        operit_zip = self.tmp / "memorydepot-to-operit.zip"
        xapps.export_to(rikka, "operit", operit_zip)
        back2 = xapps.load_any(operit_zip)
        self.assertEqual(len(back2.conversations), 1)

    def test_chatbox_export_without_providers_omits_settings(self):
        source = self.make_operit_zip()
        target = self.tmp / "no-provider-chatbox.zip"
        xapps.export_to(source, "chatbox", target)
        with zipfile.ZipFile(target) as zf:
            names = zf.namelist()
            manifest = json.loads(zf.read("manifest.json"))
        self.assertNotIn("settings.json", names)
        self.assertEqual(manifest["data"], {})
        self.assertEqual(manifest["exportItems"], ["conversations"])

    def test_kelivo_output_name(self):
        from memorydepot.xapps import chatbox_out
        self.assertTrue(
            chatbox_out.default_output_name("kelivo").startswith("memorydepot_to_kelivo_"))
        self.assertTrue(
            chatbox_out.default_output_name("chatbox").startswith("memorydepot_to_chatbox_"))

    def test_uuid_required_fields(self):
        source = self.make_chatbox_json()
        out = self.convert(source, 32)
        with tempfile.TemporaryDirectory() as tmp:
            with zipfile.ZipFile(out) as zf:
                zf.extract("rikka_hub.db", tmp)
            conn = sqlite3.connect(Path(tmp) / "rikka_hub.db")
            try:
                conversation_id = conn.execute(
                    "SELECT id FROM ConversationEntity").fetchone()[0]
                assistant_id = conn.execute(
                    "SELECT assistant_id FROM ConversationEntity").fetchone()[0]
                node_ids = [row[0] for row in conn.execute("SELECT id FROM message_node")]
            finally:
                conn.close()
        for value in [conversation_id, assistant_id, *node_ids]:
            self.assertRegex(value, r"^[0-9a-f-]{36}$")

    def test_export_to_cherry_and_back(self):
        source = self.make_chatbox_json()
        target = self.tmp / "to-cherry.zip"
        xapps.export_to(source, "cherry", target)
        with zipfile.ZipFile(target) as zf:
            names = zf.namelist()
            metadata = json.loads(zf.read("metadata.json"))
            with tempfile.TemporaryDirectory() as tmp:
                zf.extract("Data/cherrystudio.sqlite", tmp)
                conn = sqlite3.connect(Path(tmp) / "Data" / "cherrystudio.sqlite")
                try:
                    topics = conn.execute("SELECT count(*) FROM topic").fetchone()[0]
                    roots = conn.execute(
                        "SELECT count(*) FROM message WHERE role='root'").fetchone()[0]
                    messages = conn.execute(
                        "SELECT count(*) FROM message WHERE role!='root'").fetchone()[0]
                finally:
                    conn.close()
        self.assertIn("Data/cherrystudio.sqlite", names)
        self.assertIn("cache.json", names)
        self.assertEqual(metadata["version"], 7)
        self.assertFalse(metadata["resources"]["indexedDB"])
        self.assertEqual((topics, roots, messages), (1, 1, 3))

        back = xapps.load_any(target)
        self.assertEqual(xapps.detect(target), "cherry")
        self.assertEqual(len(back.conversations), 1)
        texts = ["".join(p.get("text", "") for p in m.parts if p.get("type") == "text")
                 for m in back.conversations[0].messages]
        self.assertEqual(texts, ["你好，Chatbox", "你好，我是助手", "第二条消息"])
        self.assertEqual(back.conversations[0].title, "Chatbox 测试")

    def test_cherry_legacy_json_import(self):
        source = self.make_cherry_legacy_json()
        self.assertEqual(xapps.detect(source), "cherry")
        imported = xapps.load_any(source)
        self.assertEqual(len(imported.conversations), 1)
        self.assertEqual(imported.conversations[0].title, "Cherry 旧备份")
        texts = [p.get("text") for p in imported.conversations[0].messages[0].parts]
        self.assertEqual(texts, ["旧格式你好"])
        self.assertEqual(len(imported.providers), 1)
        self.assertEqual(imported.providers[0].api_key, "sk-cherry")

    def test_cherry_to_rikkahub(self):
        source = self.make_cherry_legacy_json()
        out = self.convert(source, 32)
        version, conversations, nodes, integrity, texts, settings = self.read(out)
        self.assertEqual(version, 32)
        self.assertEqual(conversations, 1)
        self.assertEqual(nodes, 1)
        self.assertEqual(integrity, "ok")
        self.assertIn("旧格式你好", texts)

    def test_cherry_export_without_models_leaves_model_empty(self):
        source = self.make_operit_zip()
        target = self.tmp / "cherry-no-model.zip"
        xapps.export_to(source, "cherry", target)
        with zipfile.ZipFile(target) as zf:
            with tempfile.TemporaryDirectory() as tmp:
                zf.extract("Data/cherrystudio.sqlite", tmp)
                conn = sqlite3.connect(Path(tmp) / "Data" / "cherrystudio.sqlite")
                try:
                    model_ids = [row[0] for row in conn.execute(
                        "SELECT model_id FROM assistant")]
                finally:
                    conn.close()
        self.assertEqual(model_ids, [None])

    def test_xapp_versions(self):
        self.assertEqual(xapps.normalize_app_version("chatbox", "1.23.4"), "1.23.4")
        self.assertEqual(xapps.normalize_app_version("chatbox", "9.9.9"), "1.24.3")
        self.assertEqual(xapps.normalize_app_version("cherry", None), "2.2.0")
        self.assertEqual(xapps.normalize_app_version("kelivo", "1.3.3"), "1.3.3")
        source = self.make_chatbox_json()
        target = self.tmp / "cherry-219.zip"
        xapps.export_to(source, "cherry", target, app_version="2.1.9")
        with zipfile.ZipFile(target) as zf:
            metadata = json.loads(zf.read("metadata.json"))
        self.assertEqual(metadata["appVersion"], "2.1.9")
        self.assertEqual(metadata["version"], 7)

    def test_cherry_output_name(self):
        from memorydepot.xapps import cherry_out
        self.assertTrue(cherry_out.default_output_name().startswith("memorydepot_to_cherry_"))

    # ---- fixtures -------------------------------------------------
    def make_chatbox_json(self) -> Path:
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
            "settings": {
                "providers": {
                    "openai": {
                        "apiKey": "sk-test-chatbox",
                        "apiHost": "https://api.example.com/v1",
                        "models": [{"modelId": "gpt-test"}],
                    }
                }
            },
        }
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        return path

    def make_kelivo_zip(self) -> Path:
        db_path = self.tmp / "kelivo.db"
        con = sqlite3.connect(db_path)
        con.executescript(
            """
            CREATE TABLE conversation_rows (
                id TEXT PRIMARY KEY, title TEXT NOT NULL, created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL, is_pinned INTEGER NOT NULL DEFAULT 0,
                version_selections_json TEXT NOT NULL DEFAULT '{}',
                assistant_id TEXT);
            CREATE TABLE message_rows (
                id TEXT PRIMARY KEY, conversation_id TEXT NOT NULL, role TEXT NOT NULL,
                timestamp INTEGER NOT NULL, message_order INTEGER NOT NULL,
                version INTEGER NOT NULL DEFAULT 0, group_id TEXT, model_id TEXT);
            CREATE TABLE message_part_rows (
                part_id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id TEXT NOT NULL, revision_id TEXT NOT NULL,
                ordinal INTEGER NOT NULL, kind TEXT NOT NULL, payload TEXT NOT NULL,
                created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL);
            """
        )
        base = 1700000000000000
        con.execute(
            "INSERT INTO conversation_rows (id,title,created_at,updated_at,assistant_id) "
            "VALUES (?,?,?,?,?)",
            ("k1", "Kelivo 测试", base, base + 3_000_000, "asst-k"),
        )
        for order, (message_id, role, kind, payload) in enumerate([
            ("km1", "user", "text", "Kelivo 你好"),
            ("km2", "assistant", "reasoning", "Kelivo 想一想"),
            ("km2", "assistant", "text", "Kelivo 回复"),
            ("km3", "user", "text", "Kelivo 第二条"),
        ]):
            if not con.execute(
                    "SELECT 1 FROM message_rows WHERE id=?", (message_id,)).fetchone():
                con.execute(
                    "INSERT INTO message_rows (id,conversation_id,role,timestamp,"
                    "message_order) VALUES (?,?,?,?,?)",
                    (message_id, "k1", role, base + order * 1000, order),
                )
            con.execute(
                "INSERT INTO message_part_rows (conversation_id,revision_id,ordinal,"
                "kind,payload,created_at,updated_at) VALUES (?,?,?,?,?,?,?)",
                ("k1", message_id, order, kind, payload, base, base),
            )
        con.commit()
        con.close()
        settings = {
            "provider_configs_v1": {
                "p1": {"name": "Kelivo Provider", "apiKey": "sk-test-kelivo",
                       "baseUrl": "https://kelivo.example.com/v1",
                       "models": ["kelivo-model"], "providerType": "openai"}
            },
            "assistants": [{"id": "asst-k", "name": "Kelivo 助手",
                            "systemPrompt": "你是 Kelivo 助手"}],
        }
        path = self.tmp / "kelivo.zip"
        with zipfile.ZipFile(path, "w") as zf:
            zf.writestr("manifest.json", "{}")
            zf.writestr("database/kelivo.db", db_path.read_bytes())
            zf.writestr("settings.json", json.dumps(settings))
        db_path.unlink()
        return path

    def make_cherry_legacy_json(self) -> Path:
        path = self.tmp / "cherry-data.json"
        persist = {
            "assistants": json.dumps({
                "assistants": [{
                    "id": "a1",
                    "name": "Cherry 助手",
                    "prompt": "你是助手",
                    "topics": [{
                        "id": "t1",
                        "name": "Cherry 旧备份",
                        "assistantId": "a1",
                        "createdAt": "2026-01-01T00:00:00.000Z",
                        "updatedAt": "2026-01-01T00:01:00.000Z",
                    }],
                }],
            }, ensure_ascii=False),
            "llm": json.dumps({
                "providers": [{
                    "id": "p1",
                    "name": "OpenAI",
                    "type": "openai",
                    "apiHost": "https://api.openai.com",
                    "apiKey": "sk-cherry",
                    "models": [{"id": "gpt-4o"}],
                }],
            }, ensure_ascii=False),
        }
        payload = {
            "version": 3,
            "localStorage": {"persist:cherry-studio": json.dumps(persist, ensure_ascii=False)},
            "indexedDB": {
                "topics": [{
                    "id": "t1",
                    "messages": [{
                        "id": "m1",
                        "role": "user",
                        "content": "旧格式你好",
                        "createdAt": "2026-01-01T00:00:01.000Z",
                    }],
                }],
                "message_blocks": [],
                "files": [],
            },
        }
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        return path

    def make_operit_zip(self) -> Path:
        db_path = self.tmp / "app_database"
        con = sqlite3.connect(db_path)
        con.executescript(
            """
            CREATE TABLE chats (
                id TEXT PRIMARY KEY, title TEXT NOT NULL,
                createdAt INTEGER NOT NULL, updatedAt INTEGER NOT NULL,
                pinned INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE messages (
                messageId INTEGER PRIMARY KEY AUTOINCREMENT, chatId TEXT NOT NULL,
                sender TEXT NOT NULL, content TEXT NOT NULL, timestamp INTEGER NOT NULL,
                orderIndex INTEGER NOT NULL,
                selectedVariantIndex INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE message_variants (
                variantId INTEGER PRIMARY KEY AUTOINCREMENT, chatId TEXT NOT NULL,
                messageTimestamp INTEGER NOT NULL, variantIndex INTEGER NOT NULL,
                content TEXT NOT NULL);
            """
        )
        con.execute(
            "INSERT INTO chats (id,title,createdAt,updatedAt) VALUES (?,?,?,?)",
            ("o1", "Operit 测试", 1700000000000, 1700000020000),
        )
        for order, (sender, content) in enumerate([
            ("user", "Operit 你好"), ("ai", "Operit 回复"), ("user", "Operit 第二条"),
        ]):
            con.execute(
                "INSERT INTO messages (chatId,sender,content,timestamp,orderIndex) "
                "VALUES (?,?,?,?,?)",
                ("o1", sender, content, 1700000000000 + order * 1000, order),
            )
        con.execute(
            "INSERT INTO message_variants (chatId,messageTimestamp,variantIndex,content) "
            "VALUES (?,?,?,?)", ("o1", 1700000001000, 1, "Operit 备选回复"),
        )
        con.execute(
            "UPDATE messages SET selectedVariantIndex=1 WHERE chatId='o1' AND orderIndex=1")
        con.commit()
        con.close()
        path = self.tmp / "operit.zip"
        with zipfile.ZipFile(path, "w") as zf:
            zf.write(db_path, "app_database")
        db_path.unlink()
        return path


if __name__ == "__main__":
    unittest.main()
