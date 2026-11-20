"""六应用互转的深度矩阵：6 个来源 × 6 个目标。

来源：RikkaHub v32、Chatbox、Cherry Studio、Kelivo、Operit、DeepSeek
目标：上面六个应用（DeepSeek 目标输出 Markdown）。

除了“能生成文件”，这里还校验会话数、消息数、正文标记、思考内容的保留/
省略规则。RikkaHub/Chatbox/Cherry/Kelivo 支持思考，Operit 和 DeepSeek
Markdown 只保留正文。
"""

from __future__ import annotations

import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from memorydepot import catalog as catalog_mod
from memorydepot import convert, xapps
from memorydepot.xapps.model import (
    ImportedConversation,
    ImportedMessage,
    ImportedResult,
    reasoning_part,
    text_part,
)

TARGETS = ("deepseek", "chatbox", "cherry", "kelivo", "operit", "rikkahub")


def _rich_result() -> ImportedResult:
    result = ImportedResult(source="Fixture", source_name="six-app")
    for index, (title, marker) in enumerate(
        (("会话一 · Emoji 🍁", "RICH_ONE"), ("第二段\n标题", "RICH_TWO"))
    ):
        base = 1700000000000 + index * 100000
        result.conversations.append(ImportedConversation(
            title=title,
            messages=[
                ImportedMessage(role="user", created_at_ms=base, parts=[
                    text_part(f"{marker} 用户\n多行 **Markdown**"),
                ]),
                ImportedMessage(role="assistant", created_at_ms=base + 1000, parts=[
                    reasoning_part(f"{marker} 思考", base + 1000, base + 2000),
                    text_part(f"{marker} 回答"),
                ]),
                ImportedMessage(role="user", created_at_ms=base + 2000, parts=[
                    text_part(f"{marker} 第二条 🚀"),
                ]),
                ImportedMessage(role="assistant", created_at_ms=base + 3000, parts=[
                    text_part(f"{marker} 最终回答\n```py\nprint(1)\n```"),
                ]),
            ],
            created_at_ms=base,
            updated_at_ms=base + 3000,
        ))
    return result


def _deepseek_source(path: Path) -> Path:
    sessions = []
    for index, (title, marker) in enumerate(
        (("DeepSeek 会话一", "DS_ONE"), ("DeepSeek 会话二", "DS_TWO"))
    ):
        base = 1701000000000 + index * 100000
        sessions.append({
            "id": f"{index + 1:08d}-1111-4111-8111-{index + 1:012d}",
            "title": title,
            "pinned": False,
            "current_message_id": 4,
            "inserted_at": "2026-11-17T10:00:00.000Z",
            "updated_at": "2026-11-17T10:00:04.000Z",
            "messages": [
                {"id": 1, "parent_id": None, "role": "USER", "status": "FINISHED",
                 "thinking_enabled": True, "search_enabled": False,
                 "accumulated_token_usage": 1,
                 "inserted_at": "2026-11-17T10:00:00.000Z",
                 "fragments": [{"type": "REQUEST", "content": f"{marker} 用户"}]},
                {"id": 2, "parent_id": 1, "role": "ASSISTANT", "status": "FINISHED",
                 "thinking_enabled": True, "search_enabled": False,
                 "accumulated_token_usage": 2,
                 "inserted_at": "2026-11-17T10:00:01.000Z",
                 "fragments": [
                     {"type": "THINK", "content": f"{marker} 思考", "elapsed_secs": 1.0},
                     {"type": "RESPONSE", "content": f"{marker} 回答"},
                 ]},
                {"id": 3, "parent_id": 2, "role": "USER", "status": "FINISHED",
                 "thinking_enabled": False, "search_enabled": False,
                 "accumulated_token_usage": 3,
                 "inserted_at": "2026-11-17T10:00:02.000Z",
                 "fragments": [{"type": "REQUEST", "content": f"{marker} 第二条"}]},
                {"id": 4, "parent_id": 3, "role": "ASSISTANT", "status": "FINISHED",
                 "thinking_enabled": False, "search_enabled": False,
                 "accumulated_token_usage": 4,
                 "inserted_at": "2026-11-17T10:00:03.000Z",
                 "fragments": [{"type": "RESPONSE", "content": f"{marker} 最终回答"}],
                 }],
        })
    index = [{
        "id": item["id"], "title": item["title"], "pinned": False,
        "message_count": len(item["messages"]),
        "inserted_at": item["inserted_at"], "updated_at": item["updated_at"],
    } for item in sessions]
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_STORED) as zf:
        zf.writestr("manifest.json", json.dumps({"export_format_version": 3}))
        for item in sessions:
            zf.writestr(f"chat_sessions/{item['id']}.json",
                        json.dumps(item, ensure_ascii=False))
        zf.writestr("chat_session_index.json", json.dumps(index, ensure_ascii=False))
    return path


def _text(imported) -> str:
    return "\n".join(
        str(part.get("text") or part.get("reasoning") or "")
        for conversation in imported.conversations
        for message in conversation.messages
        for part in message.parts
    )


class SixAppMatrixTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="six-app-matrix-"))
        self.catalog = catalog_mod.load()
        rich = _rich_result()
        rikka = self.tmp / "rikka-v32.zip"
        xapps.build_backup(rich, rikka, catalog=self.catalog)
        self.sources = {"rikkahub": rikka}
        for target in ("chatbox", "cherry", "kelivo", "operit"):
            out = self.tmp / f"source-{target}.zip"
            xapps.export_to(rikka, target, out)
            self.sources[target] = out
        self.sources["deepseek"] = _deepseek_source(self.tmp / "deepseek-source.zip")

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_six_by_six_content_and_roles(self):
        for source_name, source in self.sources.items():
            expected = ("DS_ONE", "DS_TWO") if source_name == "deepseek" else (
                "RICH_ONE", "RICH_TWO")
            for target_name in TARGETS:
                with self.subTest(source=source_name, target=target_name):
                    suffix = ".md" if target_name == "deepseek" else ".zip"
                    out = self.tmp / f"{source_name}-to-{target_name}{suffix}"
                    if target_name == "rikkahub":
                        convert.convert(source, 32, out, catalog=self.catalog,
                                        force=True)
                    else:
                        xapps.export_to(source, target_name, out)
                    if target_name == "deepseek":
                        text = out.read_text(encoding="utf-8")
                        lines = text.splitlines()
                        self.assertEqual(sum(line.startswith("# ") for line in lines), 2)
                        self.assertEqual(sum(line.startswith("## 用户") for line in lines), 4)
                        self.assertEqual(sum(line.startswith("## 助手") for line in lines), 4)
                        for marker in expected:
                            self.assertIn(marker, text)
                        self.assertNotIn("思考", text)
                        continue
                    back = xapps.load_any(out)
                    self.assertEqual(len(back.conversations), 2)
                    self.assertEqual(back.message_count, 8)
                    text = _text(back)
                    for marker in expected:
                        self.assertIn(marker, text)
                    if source_name != "operit" and target_name in (
                            "chatbox", "cherry", "kelivo", "rikkahub"):
                        self.assertIn("思考", text)
                    else:
                        self.assertNotIn("思考", text)
