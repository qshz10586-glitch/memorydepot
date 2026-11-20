"""界面多语言：语言协商与页面替换。"""

import re
import unittest

from memorydepot import i18n, web


def visible_text(html: str) -> str:
    body = re.sub(r"<script.*?</script>", "", html, flags=re.S)
    body = re.sub(r"<style.*?</style>", "", body, flags=re.S)
    return body


class DetectTest(unittest.TestCase):
    def test_query_wins(self):
        self.assertEqual(i18n.detect("en", "zh", "zh-CN,zh;q=0.9"), "en")

    def test_cookie_second(self):
        self.assertEqual(i18n.detect(None, "en", "zh-CN"), "en")

    def test_accept_language(self):
        self.assertEqual(i18n.detect(None, None, "en-US,en;q=0.9"), "en")
        self.assertEqual(i18n.detect(None, None, "zh-CN,zh;q=0.9"), "zh")

    def test_default_is_chinese(self):
        self.assertEqual(i18n.detect(None, None, None), "zh")
        self.assertEqual(i18n.detect(None, None, "fr-FR,fr"), "en")

    def test_auto_follows_header(self):
        self.assertEqual(i18n.detect("auto", "zh", "en-US"), "en")

    def test_unknown_query_falls_back(self):
        self.assertEqual(i18n.detect("de", None, "en-US"), "en")


class PageTest(unittest.TestCase):
    def test_english_page_has_no_visible_chinese(self):
        page = i18n.localize_page(web.PAGE, "en")
        body = visible_text(page)
        left = [t.strip() for t in re.findall(r">([^<>]+)<", body)
                if re.search(r"[一-鿿]", t)]
        self.assertEqual(left, [], f"untranslated text: {left[:5]}")

    def test_english_page_keeps_no_chinese_literals(self):
        page = i18n.localize_page(web.PAGE, "en")
        left = [s for s in re.findall(r"'([^'\n]{1,120})'", page)
                if re.search(r"[一-鿿]", s)]
        self.assertEqual(left, [], f"untranslated literals: {left[:5]}")

    def test_chinese_page_untouched(self):
        self.assertEqual(i18n.localize_page(web.PAGE, "zh"), web.PAGE)

    def test_switch_link_flips_language(self):
        en = i18n.localize_page(web.PAGE, "en")
        zh = i18n.localize_page(web.PAGE, "zh")
        self.assertIn('<html lang="en">', en)
        self.assertIn('<html lang="zh-CN">', zh)


class MessageTest(unittest.TestCase):
    def test_error_translated(self):
        self.assertEqual(i18n.tr("目标版本无效", "en"), "Target version is invalid")

    def test_unknown_message_kept(self):
        self.assertEqual(i18n.tr("某个新错误", "en"), "某个新错误")
        self.assertEqual(i18n.tr("目标版本无效", "zh"), "目标版本无效")



class ReportTest(unittest.TestCase):
    def test_header_lines(self):
        lines = [
            "源数据库版本：24",
            "目标数据库版本：8",
            "删除的表：GenMediaEntity、favorites",
            "转换前：ConversationEntity 1",
        ]
        out = i18n.localize_report(lines, "en")
        self.assertEqual(out[0], "Source DB version: 24")
        self.assertEqual(out[1], "Target DB version: 8")
        self.assertEqual(out[2], "Dropped tables: GenMediaEntity, favorites")
        self.assertEqual(out[3], "Before: ConversationEntity 1")

    def test_transform_lines(self):
        out = i18n.localize_report(["16→15：1 个会话的工具消息拆回 TOOL 节点"], "en")
        self.assertEqual(out[0], "16→15: split tool messages of 1 conversation(s) back into TOOL nodes")

    def test_unknown_line_kept(self):
        out = i18n.localize_report(["某个没见过的提示"], "en")
        self.assertEqual(out[0], "某个没见过的提示")

    def test_chinese_report_untouched(self):
        lines = ["源数据库版本：24"]
        self.assertEqual(i18n.localize_report(lines, "zh"), lines)
    def test_report_notes_keep_numbers(self):
        out = i18n.localize_report([
            "· 按目标版本重写 1 个会话的消息格式",
            "· 结构自检：1 个会话 / 3 个 part，0 个异常",
        ], "en")
        self.assertIn("1 conversation", out[0])
        self.assertEqual(out[1], "· Structure check: 1 conversation(s) / 3 part(s), 0 anomaly(ies)")

    def test_report_translation_has_no_chinese(self):
        lines = [
            "源数据库版本：24",
            "· 12→11：1 个会话的 message_node 拼回 nodes",
            "! 源备份里有 2 个会话/消息 id 不是 UUID（例如 ConversationEntity.id='conv-1'）；"
            "RikkaHub 3.2.0 起会忽略这类记录，导入后可能看不到对应会话。"
            "建议优先使用官方 App 导出的备份。",
        ]
        out = i18n.localize_report(lines, "en")
        self.assertFalse(any(re.search(r"[一-鿿]", x) for x in out), out)

    def test_composed_error_keeps_detail(self):
        out = i18n.tr("转换失败：BadZipFile: boom", "en")
        self.assertEqual(out, "Conversion failed: BadZipFile: boom")

    def test_unrecognized_file_translated(self):
        msg = ("无法识别这个备份文件。支持 RikkaHub ZIP、DeepSeek ZIP、Chatbox JSON/ZIP、"
               "Cherry Studio ZIP/JSON、Kelivo ZIP、Operit ZIP/数据库。")
        out = i18n.tr(msg, "en")
        self.assertTrue(out.startswith("Unrecognized backup file."))
        self.assertNotRegex(out, r"[一-鿿]")


class SafetyTest(unittest.TestCase):
    """译文会替换进 HTML 文本和 JS 字符串，禁止出现引号/尖括号/反斜杠。"""

    def test_no_markup_chars_in_translations(self):
        for zh, en in i18n.EN.items():
            for ch in "'\"<>\\":
                self.assertNotIn(ch, en, f"unsafe char {ch!r} in {zh!r} -> {en!r}")

    def test_no_markup_chars_in_patterns(self):
        for pattern, repl in i18n._REPORT_PATTERNS + i18n._MESSAGE_PATTERNS:
            for ch in "'\"<>":
                self.assertNotIn(ch, repl, f"unsafe char {ch!r} in {repl!r}")

    def test_settings_notes_translated(self):
        lines = [
            "· 目标是 1.x：去掉 32 个 1.0 没有的设置键（a, b）",
            "· 目标是 1.x：displaySetting 只保留 1.0 的 4 个键",
            "· 目标是 DB8：删掉 3 个不支持的搜索服务（x）",
            "· 目标是 DB8：providers 的 reasoningLevel 'max' 降为 'xhigh'",
            "· 目标是 DB8：清掉失效的 selectedService",
            "· 目标是 1.x：删掉 2 个 1.0 不支持的 provider 类型（y）",
        ]
        out = i18n.localize_report(lines, "en")
        self.assertFalse(any(re.search(r"[一-鿿]", x) for x in out), out)
        self.assertIn("settings keys", out[0])
        self.assertIn("search services", out[2])
        self.assertIn("reasoningLevel", out[3])

    def test_pattern_group_references_valid(self):
        for pattern, repl in i18n._REPORT_PATTERNS + i18n._MESSAGE_PATTERNS:
            pattern.sub(repl, "")  # 分组引用不合法会在这里抛 PatternError

    def test_export_notes_translated(self):
        lines = [
            "导出到 DeepSeek Markdown：1 个会话 / 1 条消息（仅正文）",
            "提示：DeepSeek Markdown 省略了 1 条工具调用内容",
            "在 Chatbox 的「数据与备份 → 导入备份」里选择该 ZIP（目标 Chatbox 1.24.3）；",
            "在 Kelivo 的「备份与恢复 → Import from Chatbox」里选择该 ZIP（目标 Kelivo 1.3.5）（选 Merge 可保留本地数据）",
        ]
        out = i18n.localize_report(lines, "en")
        self.assertFalse(any(re.search(r"[一-鿿]", x) for x in out), out)
        self.assertTrue(out[1].startswith("Note: "))


if __name__ == "__main__":
    unittest.main()
