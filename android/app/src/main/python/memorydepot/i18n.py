"""界面多语言：跟随系统语言，中文为源语言，英文为译文。

页面是 web.py 里的一整段 HTML/JS 字符串，直接逐条加 data-i18n 属性改动面太大，
这里采用「按语言精确替换」：文本节点、placeholder/title/aria-label 属性、JS 字符串
字面量分别做整串匹配替换，不做子串替换，避免把长句拆坏。
"""

from __future__ import annotations

import re

SUPPORTED = ("zh", "en")
DEFAULT = "zh"

# 中文 → 英文。键必须与页面里的字面量完全一致（含首尾空格）。
EN: dict[str, str] = {
    # 品牌与标题
    "枫": "F",
    "枫桥": "Fengqiao",
    "枫桥 · MemoryDepot": "Fengqiao · MemoryDepot",
    "AI 聊天备份转换：在不同应用和版本之间搬运对话、记忆与附件。原备份只读，结果另存为新文件。":
        "AI chat backup converter: move conversations, memory and attachments between apps "
        "and versions. The original backup stays read-only; the result is saved separately.",
    # 步骤条
    "选备份": "Choose backup",
    "定版本": "Pick version",
    "转换保存": "Convert & save",
    # 上传区
    "拖入备份 ZIP，或点击选择": "Drop a backup ZIP, or tap to choose",
    "支持 DeepSeek / Chatbox / Operit / RikkaHub（含 agent）/ Cherry Studio / Kelivo 备份":
        "Supports backups from DeepSeek / Chatbox / Operit / RikkaHub (incl. agent) / "
        "Cherry Studio / Kelivo",
    "选择备份文件": "Choose a backup file",
    "请选择备份文件（.zip / .json / .db）": "Choose a backup file (.zip / .json / .db)",
    "原备份只读": "Original stays read-only",
    "原备份只读，不会被修改；转换结果另存为新文件。":
        "Your original backup is never modified; the result is saved as a new file.",
    "文件不会上传": "Files are never uploaded",
    "结果另存新文件": "Result saved separately",
    "★ GitHub 仓库 · 点个 Star": "★ GitHub repo · Star it",
    # 目标应用 / 版本
    "目标应用": "Target app",
    "目标版本": "Target version",
    "请选择目标版本": "Choose a target version",
    "请先选择目标版本": "Choose a target version first",
    "选择要导入的 RikkaHub 版本": "Choose the RikkaHub version to import into",
    "显示中间版本（没有正式版号的版本，普通用户不用管）":
        "Show intermediate builds (no public release number; most users can ignore this)",
    "重置设置，目标版本读不懂新设置时使用":
        "Reset settings, for when the target version cannot read newer settings",
    "只迁移聊天记录": "Migrate chat history only",
    "备份来自第三方": "Third-party backup",
    "官方 RikkaHub": "Official RikkaHub",
    "官方": "Official",
    "官方备份": "Official backup",
    "第三方备份": "Third-party backup",
    "数据库整库恢复": "Whole-database restore",
    "历史备份 ZIP": "Historical backup ZIP",
    "V2 备份 ZIP": "V2 backup ZIP",
    "2.x 备份 ZIP": "2.x backup ZIP",
    "agent 等 fork 备份，按表结构推断等价版本":
        "fork backups such as agent; equivalent version inferred from the schema",
    "0.9.4–3.4.0 · 含 agent": "0.9.4–3.4.0 · incl. agent",
    # 保存位置与底部栏
    "保存位置": "Save location",
    "打开": "Open",
    "更改": "Change",
    "打开保存位置": "Open save location",
    "打开保存位置 · 下载/MemoryDepot": "Open save location · Download/MemoryDepot",
    "打开保存位置 · ": "Open save location · ",
    "去对应软件导入": "Import in the target app",
    "转换完成后去对应软件导入": "After converting, import the file in the target app",
    "转换完成后去": "After converting, go to",
    "发送": "to send",
    # 后台运行
    "允许后台运行": "Allow background running",
    "转换时可以切到后台继续跑。建议先允许后台运行，避免系统中途暂停。":
        "You can switch apps while it converts. Allow background running so the system "
        "does not pause it.",
    # 状态与按钮
    "开始转换": "Start conversion",
    "转换中…": "Converting…",
    "请先选择备份": "Choose a backup first",
    "已完成": "Done",
    "恢复默认": "Reset to default",
    "查看转换报告": "View conversion report",
    "转换结果": "Conversion result",
    "完成": "Done",
    "操作失败": "Operation failed",
    # 进度与状态文案
    "正在上传备份…": "Uploading backup…",
    "正在上传备份… ": "Uploading backup… ",
    "正在上传 ": "Uploading ",
    "正在准备…": "Preparing…",
    "正在准备上传…": "Preparing upload…",
    "正在识别备份…": "Inspecting backup…",
    "正在转换": "Converting",
    "正在转换…": "Converting…",
    "正在转换到 ": "Converting to ",
    "已保存到 ": "Saved to ",
    "转换完成": "Conversion complete",
    "转换失败": "Conversion failed",
    "转换失败：返回格式错误": "Conversion failed: malformed response",
    "启动转换失败": "Failed to start conversion",
    "识别失败": "Could not detect the backup",
    "识别失败：": "Could not detect the backup: ",
    "识别失败：返回格式错误": "Could not detect the backup: malformed response",
    "识别失败，但可以直接尝试转换":
        "Could not detect the backup, but you can still try converting",
    "已识别；原文件只读不改；": "Detected; the original file stays read-only; ",
    "目标 ": "Target ",
    "下一步：": "Next: ",
    "原备份未改动：": "Original backup untouched: ",
    "软件不会修改原文件：": "The app never modifies the original file: ",
    "；只生成 1 个转换结果（加上原文件一共两个文件）。":
        "; only one converted file is created (two files in total, including the original).",
    "如果转换结果有问题，用原备份重新恢复即可。":
        "If anything looks wrong, restore from the original backup.",
    "路径已复制": "Path copied",
    "复制失败，请手动选择": "Copy failed, please select the text manually",
    "复制路径": "Copy path",
    "打开所在位置": "Show in folder",
    "打开失败，请到 下载/MemoryDepot 查看":
        "Could not open it; look in Download/MemoryDepot",
    "打开失败，请到“下载/MemoryDepot”查看":
        'Could not open it; look in Download/MemoryDepot',
    "当前版本不支持打开文件管理器": "This version cannot open a file manager",
    "（所选文件）": "(selected file)",
    "所选文件": "selected file",
    # 统计与报告
    "会话": "Conversations",
    "消息": "Messages",
    "消息节点": "Message nodes",
    "附件": "Attachments",
    "供应商": "Providers",
    "数据库": "Database",
    "版本": "Version",
    "目标": "Target",
    "支持": "Supported",
    "有": "Yes",
    "备份": "Backup",
    "其他应用": "Other apps",
    "兼容同格式": "Same format",
    "跨应用": "Cross-app",
    "聊天记录导入": "Chat import",
    "转换时生成 RikkaHub 数据库并校验": "Builds a RikkaHub database and verifies it",
    "可以直接转换；超过 300MB 默认跳过预检":
        "Can convert directly; pre-check is skipped above 300 MB by default",
    "完整性未检查": "Integrity not checked",
    "较大文件，已跳过预检": "Large file: pre-check skipped",
    "（如": "(e.g. ",
    "个版本）": " versions)",
    "个记录 id 不是 UUID": "record ids are not UUIDs",
    "，RikkaHub 3.2.0 起会忽略这些记录":
        "; RikkaHub 3.2.0 and later ignore these records",
    "· App 版本未知": "· App version unknown",
    "· 最新版": "· Latest",
    "· 未发布正式版": "· Unreleased",
    "未发布正式版 · DB": "Unreleased · DB",
    "最新版": "Latest",
    "没有可选的版本": "No versions available",
    " · App 版本未知": " · App version unknown",
    " · 未发布正式版": " · Unreleased",
    " 个版本）": " versions)",
    " 个记录 id 不是 UUID": " record ids are not UUIDs",
    "数据库 ": "Database ",
    " 版本": " version",
    "支持 ": "Supported ",
    "（如 ": "(e.g. ",
    "有 ": "There are ",
    "选择要导入的 ": "Choose the ",
    "转换完成后": "After converting, ",
    "从 Chatbox 导入": "Import from Chatbox",
    "最新在前": "Newest first",
    "源备份": "Source backup",
    " · 最新版": " · Latest",
    "去对应应用导入": "Import in the target app",
    "下载/MemoryDepot": "Download/MemoryDepot",
    "not found": "not found",
    "上传中断，文件不完整": "Upload interrupted; the file is incomplete",
    "已有转换在进行，请等它完成后再试":
        "Another conversion is running; wait for it to finish and try again",
    "文件为空或过大": "The file is empty or too large",
    "文件已过期或不存在": "The file has expired or does not exist",
    "目标版本无效": "Target version is invalid",
    "请求长度无效": "Invalid request length",
    "无法识别这个备份文件。支持 RikkaHub ZIP、DeepSeek ZIP、Chatbox JSON/ZIP、"
    "Cherry Studio ZIP/JSON、Kelivo ZIP、Operit ZIP/数据库。":
        "Unrecognized backup file. Supported: RikkaHub ZIP, DeepSeek ZIP, Chatbox JSON/ZIP, "
        "Cherry Studio ZIP/JSON, Kelivo ZIP, Operit ZIP/database.",
    "无法识别的备份格式（支持 DeepSeek / Chatbox / Cherry Studio / Kelivo / Operit）":
        "Unrecognized backup format (supports DeepSeek / Chatbox / Cherry Studio / Kelivo / Operit)",
    "无法识别的备份格式": "Unrecognized backup format",
    "数据库里没有 ConversationEntity，无法识别":
        "No ConversationEntity in the database; cannot recognize it",
    "保存位置里同名文件太多，请先清理后再试":
        "Too many files with the same name in the save folder; clean it up and try again",
    # 导入提示（长句）
    "打开 DeepSeek 对话，上传或粘贴这个 .md 文件（DeepSeek 没有历史导入入口）":
        "Open a DeepSeek chat and upload or paste this .md file "
        "(DeepSeek has no history import)",
    "打开 Chatbox →「设置 → 数据与备份 → 导入备份」，选择这个文件":
        "Open Chatbox → Settings → Data & Backup → Import backup, then choose this file",
    "打开 Operit → 聊天备份 → 导入/整库恢复，选择这个文件":
        "Open Operit → Chat backup → Import / restore whole database, then choose this file",
    "打开 RikkaHub →「设置 → 数据备份 → 从文件导入」，选择这个文件":
        "Open RikkaHub → Settings → Data backup → Import from file, then choose this file",
    "打开 Cherry Studio →「设置 → 数据 → 恢复」，选择这个文件":
        "Open Cherry Studio → Settings → Data → Restore, then choose this file",
    "打开 Kelivo →「备份与恢复 → 从 Chatbox 导入」，选择这个文件":
        "Open Kelivo → Backup & restore → Import from Chatbox, then choose this file",
    "打开 RikkaHub agent →「设置 → 数据备份 → 从文件导入」，选择这个文件":
        "Open RikkaHub agent → Settings → Data backup → Import from file, then choose this file",
    "打开对应应用，用它的备份导入功能选择这个文件":
        "Open the target app and pick this file with its backup import feature",
    "去 DeepSeek 发送": "Send to DeepSeek",
    "去 Chatbox 导入": "Import into Chatbox",
    "去 Operit 导入": "Import into Operit",
    "去 RikkaHub 导入": "Import into RikkaHub",
    "去 Cherry Studio 导入": "Import into Cherry Studio",
    "去 Kelivo 导入": "Import into Kelivo",
    "去 RikkaHub agent 导入": "Import into RikkaHub agent",
    # 转换说明
    "会导出 Chatbox V2 备份 ZIP，可直接在 Chatbox 的「数据与备份」里导入。":
        "Exports a Chatbox V2 backup ZIP that imports directly from the Chatbox Data & Backup screen.",
    "会导出 Chatbox V2 备份 ZIP；在 Kelivo 的「从 Chatbox 导入」里选择它。":
        "Exports a Chatbox V2 backup ZIP; pick it in Kelivo via Import from Chatbox.",
    "会导出 Cherry Studio 2.x 备份 ZIP，在「设置 → 数据 → 恢复」里导入。":
        "Exports a Cherry Studio 2.x backup ZIP; import it from Settings → Data → Restore.",
    "会导出 Markdown 对话记录（.md）；DeepSeek 没有历史导入入口，直接把文件发给对话。":
        "Exports a Markdown transcript (.md). DeepSeek has no history import, so send the "
        "file to the conversation directly.",
    "会导出 Operit 数据库备份 ZIP，在 Operit 的聊天备份里整库恢复。":
        "Exports an Operit database backup ZIP; restore it from the Operit chat backup screen.",
}

_LANG_TAG = re.compile(r"^[A-Za-z]{2,3}")


def normalize(tag: str | None) -> str | None:
    """把 zh-CN / en_US / EN 之类归一成 zh / en；不支持返回 None。"""
    if not tag:
        return None
    m = _LANG_TAG.match(tag.strip())
    if not m:
        return None
    code = m.group(0).lower()
    return code if code in SUPPORTED else ("zh" if code in ("zh", "cmn") else None)


def from_accept_language(value: str | None) -> str | None:
    """Accept-Language 里有中文就用中文，否则一律用英文。

    非中文用户（法语、日语……）应看到英文，而不是回到中文。
    """
    if not value:
        return None
    first_known = None
    for part in value.split(","):
        tag = part.split(";")[0].strip()
        if not tag or tag == "*":
            continue
        code = tag.split("-")[0].lower()
        if code in ("zh", "cmn"):
            return "zh"
        if first_known is None:
            first_known = "en" if code in SUPPORTED else "en"
    return first_known


def detect(query_lang: str | None, cookie_lang: str | None,
           accept_language: str | None) -> str:
    """优先级：显式 ?lang= → cookie → Accept-Language → 默认中文。"""
    if query_lang:
        if query_lang.strip().lower() in ("auto", ""):
            return from_accept_language(accept_language) or DEFAULT
        lang = normalize(query_lang)
        if lang:
            return lang
    lang = normalize(cookie_lang)
    if lang:
        return lang
    return from_accept_language(accept_language) or DEFAULT


def _replace_text_nodes(html: str, src: str, dst: str) -> str:
    pattern = re.compile(r">(\s*)" + re.escape(src) + r"(\s*)<")
    return pattern.sub(lambda m: ">" + m.group(1) + dst + m.group(2) + "<", html)


def localize_page(html: str, lang: str) -> str:
    """把整页中文替换成目标语言。非英文原样返回。"""
    if lang != "en":
        return html
    out = html
    out = out.replace('<html lang="zh-CN">', '<html lang="en">')
    for zh, en in EN.items():
        out = _replace_text_nodes(out, zh, en)
        out = out.replace('placeholder="' + zh + '"', 'placeholder="' + en + '"')
        out = out.replace('title="' + zh + '"', 'title="' + en + '"')
        out = out.replace('aria-label="' + zh + '"', 'aria-label="' + en + '"')
        out = out.replace('"' + zh + '"', '"' + en + '"')
        out = out.replace("'" + zh + "'", "'" + en + "'")
    return out


def tr(text: str, lang: str) -> str:
    """翻译服务端返回的单条文案（错误提示等）。"""
    if lang != "en":
        return text
    exact = EN.get(text)
    if exact is not None:
        return exact
    if text.startswith("上游转换："):
        return "Upstream conversion: " + tr(text[len("上游转换："):], lang)
    for pattern, repl in _MESSAGE_PATTERNS:
        new, count = pattern.subn(repl, text)
        if count:
            # 组合错误（如「转换失败：{exc}」）的变量体本身可能还是一条完整错误文案；
            # 先把它整体抠出来递归翻译，翻译不了再按中文片段逐段尝试。
            return _translate_cjk_segments(new, lang)
    # /inspect 的 warnings 与转换报告共用同一批文案模板。
    for pattern, repl in _REPORT_PATTERNS:
        new, count = pattern.subn(repl, text)
        if count:
            new = new.replace("、", ", ")
            for zh_term, en_term in _REPORT_TERMS.items():
                new = new.replace(zh_term, en_term)
            return new
    return text


def _translate_cjk_segments(text: str, lang: str, depth: int = 1) -> str:
    """组合错误翻译后变量体里可能还残留中文。

    优先把第一个冒号后的完整剩余部分整体重走一遍 tr()（子模式更具体，能整条命中）；
    不行再贪心找最长中文残留子串；最后按连续中文块拆开翻。限一层防嵌套失控。
    """
    if depth <= 0 or not re.search(r"[一-鿿]", text):
        return text
    # 1) 变量体整体重试（"Conversion failed: {inner}" -> tr(inner)）
    for sep in (": ", "："):
        index = text.find(sep)
        if index > 0:
            tail = text[index + len(sep):]
            if re.search(r"[一-鿿]", tail):
                translated_tail = tr(tail, lang)
                if translated_tail != tail:
                    return _translate_cjk_segments(
                        text[:index + len(sep)] + translated_tail, lang, depth - 1)
            break
    # 2) 贪心找最长中文残留子串
    spans = [
        (m.start(), m.end())
        for m in re.finditer(r"[一-鿿][一-鿿0-9（）()．.\s；;、，,/×：:…·—－+\-]*[一-鿿。]|[一-鿿]+", text)
    ]
    if spans:
        start, end = max(spans, key=lambda s: s[1] - s[0])
        candidate = text[start:end]
        translated = tr(candidate, lang)
        if translated != candidate:
            return _translate_cjk_segments(
                text[:start] + translated + text[end:], lang, depth - 1)
    # 3) 按连续中文块拆开翻
    parts = re.split(r"([一-鿿][一-鿿　-〿＀-￯（）…；、，]*)", text)
    out = []
    for part in parts:
        if part and re.search(r"[一-鿿]", part):
            out.append(tr(part, lang))
        else:
            out.append(part)
    return "".join(out)


# 转换报告是拼出来的长句，按模板匹配翻译；匹配不到的原样保留。
_REPORT_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"^源数据库版本：(\d+)$"), r"Source DB version: \1"),
    (re.compile(r"^目标数据库版本：(\d+)$"), r"Target DB version: \1"),
    (re.compile(r"^源 identity：(.+)$"), r"Source identity: \1"),
    (re.compile(r"^目标 identity：(.+)$"), r"Target identity: \1"),
    (re.compile(r"^执行的断点转换：(.*)$"), r"Applied step transforms: \1"),
    (re.compile(r"^删除的表：(.*)$"), r"Dropped tables: \1"),
    (re.compile(r"^新建的表：(.*)$"), r"Created tables: \1"),
    (re.compile(r"^删除的列：(.*)$"), r"Dropped columns: \1"),
    (re.compile(r"^补上的列：(.*)$"), r"Added columns: \1"),
    (re.compile(r"^保留的未知表：(.*)$"), r"Preserved unknown tables: \1"),
    (re.compile(r"^转换前：(.*)$"), r"Before: \1"),
    (re.compile(r"^转换后：(.*)$"), r"After: \1"),
    (re.compile(r"^输出：(.*)$"), r"Output: \1"),
    (re.compile(r"^(\d+)→(\d+)：(\d+) 个会话的 nodes 拆进 message_node$"),
     r"\1→\2: split nodes of \3 conversation(s) into message_node"),
    (re.compile(r"^(\d+)→(\d+)：(\d+) 个会话的 message_node 拼回 nodes$"),
     r"\1→\2: merged message_node of \3 conversation(s) back into nodes"),
    (re.compile(r"^(\d+)→(\d+)：(\d+) 个会话的工具消息合并进助手消息$"),
     r"\1→\2: merged tool messages of \3 conversation(s) into assistant messages"),
    (re.compile(r"^(\d+)→(\d+)：(\d+) 个会话的工具消息拆回 TOOL 节点$"),
     r"\1→\2: split tool messages of \3 conversation(s) back into TOOL nodes"),
    (re.compile(r"^(\d+)→(\d+)：(\d+) 个助手的 MemoryEntity 合并成 (.+)$"),
     r"\1→\2: merged MemoryEntity of \3 assistant(s) into \4"),
    (re.compile(r"^(\d+)→(\d+)：从 memory_file 还原 (\d+) 条记忆$"),
     r"\1→\2: restored \3 memories from memory_file"),
    (re.compile(r"^28→29：新建 memory_consolidation 并回填已有会话$"),
     "28→29: created memory_consolidation and backfilled existing conversations"),
    (re.compile(r"^29→28：删除 memory_consolidation$"), "29→28: dropped memory_consolidation"),
    (re.compile(r"^29→30：新建 translation_history$"), "29→30: created translation_history"),
    (re.compile(r"^30→29：删除 translation_history$"), "30→29: dropped translation_history"),
    (re.compile(r"^30→31：新建 usage_record 并回填 (\d+) 条用量$"),
     r"30→31: created usage_record and backfilled \1 usage rows"),
    (re.compile(r"^已为 (\d+) 个会话回填 preview 会话摘要$"),
     r"Backfilled preview summaries for \1 conversation(s)"),
    (re.compile(r"^从 (.+) 导入：(\d+) 个会话 / (\d+) 条消息 / (\d+) 个供应商$"),
     r"Imported from \1: \2 conversation(s) / \3 message(s) / \4 provider(s)"),
    (re.compile(r"^31→30：删除 usage_record（(\d+) 条用量流水，旧版本不支持）$"),
     r"31→30: dropped usage_record (\1 usage rows; unsupported in the older version)"),
    (re.compile(r"^DeepSeek 备份只包含聊天记录，不含供应商/API Key，供应商未导入$"),
     "DeepSeek backups contain chat history only; providers/API keys were not imported"),
    (re.compile(r"^DeepSeek 备份里的图片/文件原件未导入（目标应用无法直接引用）$"),
     "Images/files inside the DeepSeek backup were not imported (the target app "
     "cannot reference them)"),
    (re.compile(r"^chat_session_index\.json 解析失败：(.+)$"),
     r"Failed to parse chat_session_index.json: \1"),
    (re.compile(r"^fork 目标：(.+) v(\d+)（共享表等价 upstream v(\d+)），dry-run 未写文件$"),
     r"Fork target: \1 v\2 (shared tables equal upstream v\3); dry run wrote nothing"),
    (re.compile(r"^fork 目标：(.+) v(\d+)（共享表等价 upstream v(\d+)，已建 fork 独有表/列）$"),
     r"Fork target: \1 v\2 (shared tables equal upstream v\3; fork-only tables/columns built)"),
    (re.compile(r"^(.+) 不是会话对象，已跳过$"), r"Skipped \1: not a conversation object"),
    (re.compile(r"^(.+) 没有可导入的消息，已跳过$"), r"Skipped \1: no importable messages"),
    (re.compile(r"^(.+) 解析失败：(.+)$"), r"Failed to parse \1: \2"),
    (re.compile(r"^按目标版本重写 (\d+) 个会话的消息格式$"),
     r"Rewrote the message format of \1 conversation(s) for the target version"),
    (re.compile(r"^结构自检：(\d+) 个会话 / (\d+) 个 part，(\d+) 个异常$"),
     r"Structure check: \1 conversation(s) / \2 part(s), \3 anomaly(ies)"),
    (re.compile(r"^移除 settings 里的 init 运行期标记$"),
     "Removed init runtime markers from settings"),
    (re.compile(r"^1\.x 没有 searchServices 结构，搜索服务走目标版本默认值$"),
     "1.x has no searchServices structure; search services use the target version defaults"),
    (re.compile(r"^settings\.json 已按目标版本清洗；若旧版本仍遇到不认识的枚举值，导入会报错，"
                r"把报错信息发回来可以针对性处理。$"),
     "settings.json was cleaned for the target version. If an older version still hits "
     "an unknown enum value, the import will fail; send us the error message and we can "
     "handle it."),
    (re.compile(r"^保留搜索索引（FTS）$"), "Kept the search index (FTS)"),
    (re.compile(r"^备份包里有 (\d+) 个重复条目（例如 (.+)），已按后者覆盖$"),
     r"The archive has \1 duplicate entries (e.g. \2); the later one wins"),
    (re.compile(r"^备份数据库损坏：已重建数据库并抢救 (\d+) 条消息节点（(.+)）。缺失部分的聊天可能不完整$"),
     r"Backup database was corrupted: rebuilt it and recovered \1 message nodes (\2). "
     r"Chats in the missing part may be incomplete"),
    (re.compile(r"^已跳过 VACUUM（--no-vacuum）；输出体积可能偏大$"),
     "Skipped VACUUM (--no-vacuum); the output may be larger"),
    (re.compile(r"^损坏的表 (.+) 已跳过：(.+)$"), r"Skipped corrupted table \1: \2"),
    (re.compile(r"^搜索索引因数据库损坏已删除，App 会在使用中重建$"),
     "Removed the search index because the database was corrupted; the app rebuilds it"),
    (re.compile(r"^旧版本没有 (.+) 的结构，已丢弃$"),
     r"Dropped \1: this structure does not exist in the older version"),
    (re.compile(r"^消息引用的 (\d+) 个附件不在备份包里（例如 (.+)），导入后这些图片/文件会打不开$"),
     r"\1 referenced attachment(s) are not in the archive (e.g. \2); those images/files "
     r"will not open after importing"),
    (re.compile(r"^源备份里有 (\d+) 个会话/消息 id 不是 UUID（例如 (.+)）；RikkaHub 3\.2\.0 起会忽略这类记录，"
                r"导入后可能看不到对应会话。建议优先使用官方 App 导出的备份。$"),
     r"\1 conversation/message ids in the source backup are not UUIDs (e.g. \2); "
     r"RikkaHub 3.2.0 and later ignore such records, so those conversations may be "
     r"invisible after importing. Prefer backups exported by the official app."),
    (re.compile(r"^移除搜索索引 (.+) 张表（派生数据；导入后需要搜索历史消息时，在 App 搜索页点右上角刷新按钮重建）$"),
     r"Removed \1 search-index tables (derived data; to search history after importing, "
     r"tap the refresh button on the app search page to rebuild it)"),
    (re.compile(r"^目标是 DB(\d+)：删掉 (\d+) 个不支持的(.*)（(.*)）$"),
     r"Target is DB\1: removed \2 unsupported \3 (\4)"),
    (re.compile(r"^目标是 DB(\d+)：(.*) 的 reasoningLevel '(.+)' 降为 '(.+)'$"),
     r"Target is DB\1: lowered reasoningLevel \3 to \4 for \2"),
    (re.compile(r"^目标是 DB(\d+)：清掉失效的 (.*)$"),
     r"Target is DB\1: removed invalid \2"),
    (re.compile(r"^目标是 1\.x：去掉 (\d+) 个 1\.0 没有的设置键（(.*)）$"),
     r"Target is 1.x: removed \1 settings keys that 1.0 does not have (\2)"),
    (re.compile(r"^目标是 1\.x：displaySetting 只保留 1\.0 的 (\d+) 个键$"),
     r"Target is 1.x: kept only \1 displaySetting keys supported by 1.0"),
    (re.compile(r"^目标是 1\.x：删掉 (\d+) 个 1\.0 不支持的 provider 类型（(.*)）$"),
     r"Target is 1.x: removed \1 provider types unsupported by 1.0 (\2)"),
    # 导出模块（xapps）的提示
    (re.compile(r"^Chatbox 本地图片附件未导入（需要原应用的文件存储）$"),
     "Chatbox local image attachments were not imported; they need the original app storage"),
    (re.compile(r"^Chatbox 格式不带 Copilot/助手列表，助手信息未导出$"),
     "The Chatbox format has no Copilot/assistant list, so assistant info was not exported"),
    (re.compile(r"^Chatbox 的 (.*) 供应商类型暂不支持，未导入$"),
     r"Chatbox provider type \1 is not supported yet; not imported"),
    (re.compile(r"^Cherry Studio 的本地附件未导入（路径只在原设备有效）$"),
     "Cherry Studio local attachments were not imported; their paths only work on the "
     "original device"),
    (re.compile(r"^DeepSeek Markdown 不包含供应商/API Key，供应商未导出$"),
     "DeepSeek Markdown does not include providers/API keys, so providers were not exported"),
    (re.compile(r"^DeepSeek Markdown 省略了 (\d+) 条工具调用内容$"),
     r"DeepSeek Markdown omitted \1 tool-call entries"),
    (re.compile(r"^DeepSeek Markdown 省略了 (\d+) 条思考内容以控制文件长度$"),
     r"DeepSeek Markdown omitted \1 reasoning entries to keep the file short"),
    (re.compile(r"^DeepSeek 备份只包含聊天记录，不含供应商/API Key，供应商未导入$"),
     "DeepSeek backups contain chat history only; providers/API keys were not imported"),
    (re.compile(r"^DeepSeek 没有历史导入入口：在 DeepSeek 对话框上传这个 \.md 文件，"
                r"或打开后复制内容发送$"),
     "DeepSeek has no history import: upload this .md file in a DeepSeek chat, or open it "
     "and paste the content"),
    (re.compile(r"^Kelivo 备份启用了加密，供应商设置无法读取$"),
     "The Kelivo backup is encrypted, so provider settings could not be read"),
    (re.compile(r"^Kelivo 的 settings\.json 无法解析（可能启用了备份加密），供应商未导入$"),
     "Kelivo settings.json could not be parsed (the backup may be encrypted); providers "
     "were not imported"),
    (re.compile(r"^Kelivo 的本地图片/文件附件未导入（路径只在原设备有效）$"),
     "Kelivo local image/file attachments were not imported; their paths only work on the "
     "original device"),
    (re.compile(r"^Operit 的供应商配置不包含在数据库备份里，未导入$"),
     "Operit provider settings are not part of its database backup; not imported"),
    (re.compile(r"^Operit 的供应商配置不在数据库备份里，供应商未导出$"),
     "Operit provider settings are not in its database backup; providers were not exported"),
    (re.compile(r"^RikkaHub 备份里的本地附件没有导出（文件只在原设备）$"),
     "Local attachments in the RikkaHub backup were not exported; the files only exist on "
     "the original device"),
    (re.compile(r"^\[附件：(.*)\]$"), r"[Attachment: \1]"),
    (re.compile(r"^copilots\.json 解析失败，助手信息未导入$"),
     "Failed to parse copilots.json; assistant info was not imported"),
    (re.compile(r"^settings\.json 读取失败：(.*)$"), r"Failed to read settings.json: \1"),
    (re.compile(r"^(.*) 个会话没有可读消息，已跳过$"),
     r"Skipped \1 conversation(s): no readable messages"),
    (re.compile(r"^(\d+) 条消息$"), r"\1 messages"),
    (re.compile(r"^(\d+) 条空消息已跳过$"), r"Skipped \1 empty message(s)"),
    (re.compile(r"^供应商和 API Key 已写入 Cherry Studio 的预设供应商$"),
     "Providers and API keys were written into the Cherry Studio preset providers"),
    (re.compile(r"^在 Cherry Studio 2\.x 的「设置 → 数据 → 恢复」里选择该 ZIP；"
                r"恢复会覆盖本机聊天记录，导入前建议先备份$"),
     "Open Settings → Data → Restore in Cherry Studio 2.x and pick this ZIP. Restoring "
     "overwrites local chats, so back them up first"),
    (re.compile(r"^在 Operit 的聊天备份里选择该 ZIP 恢复；整库恢复会替换 Operit 本地聊天记录$"),
     "Restore this ZIP from the Operit chat backup screen. A whole-database restore "
     "replaces the local Operit chats"),
    (re.compile(r"^导入会替换目标应用里的同名设置和凭据，导入前建议先在目标应用里备份一次$"),
     "Importing replaces settings and credentials with the same name in the target app; "
     "back it up first"),
    (re.compile(r"^导入的是 Kelivo 数据库本体，供应商设置未包含$"),
     "This is the Kelivo database itself; provider settings are not included"),
    (re.compile(r"^导出到 Chatbox V2 备份：(\d+) 个会话、(\d+) 个供应商$"),
     r"Exported a Chatbox V2 backup: \1 conversation(s), \2 provider(s)"),
    (re.compile(r"^导出到 Chatbox V2 备份：(\d+) 个会话（没有可导出的供应商，未写入设置）$"),
     r"Exported a Chatbox V2 backup: \1 conversation(s); no providers to export, so no "
     r"settings were written"),
    (re.compile(r"^导出到 Cherry Studio (.*) 备份：(\d+) 个会话$"),
     r"Exported a Cherry Studio \1 backup: \2 conversation(s)"),
    (re.compile(r"^导出到 DeepSeek Markdown：(\d+) 个会话 / (\d+) 条消息（仅正文）$"),
     r"Exported to DeepSeek Markdown: \1 conversation(s) / \2 message(s), body text only"),
    (re.compile(r"^导出到 Operit (.*) 数据库备份：(\d+) 个会话（只含正文）$"),
     r"Exported an Operit \1 database backup: \2 conversation(s), body text only"),
    (re.compile(r"^来源里有多个 (.*) 供应商，Chatbox 内置槽位只保留最后一个；"
                r"其余同类供应商的密钥未导出$"),
     r"The source has multiple \1 providers; the Chatbox built-in slot keeps only the last "
     r"one, so the other keys were not exported"),
    (re.compile(r"^来源里有多个 (.*) 供应商，Cherry 预设槽位只保留最后一个；"
                r"其余同类供应商的密钥未导出$"),
     r"The source has multiple \1 providers; the Cherry preset slot keeps only the last "
     r"one, so the other keys were not exported"),
    (re.compile(r"^在 Chatbox 的「数据与备份 → 导入备份」里选择该 ZIP"
                r"（目标 Chatbox ([0-9.]+)）(.*)$"),
     r"Pick this ZIP from Data and Backup → Import backup in Chatbox "
     r"(target Chatbox \1)\2"),
    (re.compile(r"^在 Kelivo 的「备份与恢复 → Import from Chatbox」里选择该 ZIP"
                r"（目标 Kelivo ([0-9.]+)）（选 Merge 可保留本地数据）$"),
     r"Pick this ZIP from Backup and restore → Import from Chatbox in Kelivo "
     r"(target Kelivo \1); choose Merge to keep local data"),
    (re.compile(r"^settings\.json 已重置为空对象；目标 App 会使用默认设置。"
                r"聊天记录、记忆和附件仍然保留。$"),
     "settings.json was reset to an empty object; the target app will use default settings. "
     "Chats, memory and attachments are kept."),
    (re.compile(r"^源数据库 identity 与 upstream v(\d+) 不匹配（(.+)），"
                r"按结构推断为 upstream v(\d+) 等价；检测到非 upstream 列：(.*)$"),
     r"Source database identity does not match upstream v\1 (\2); inferred as upstream "
     r"v\3 equivalent; non-upstream columns found: \4"),
    (re.compile(r"^源数据库 identity 与 upstream v(\d+) 不匹配（(.+)），"
                r"按结构推断为 upstream v(\d+) 等价$"),
     r"Source database identity does not match upstream v\1 (\2); inferred as upstream "
     r"v\3 equivalent"),
]

# 报告模板里残留的服务名称（含 settings.py 拼警告用的「类型」后缀变体）。
_REPORT_TERMS = {
    "provider 类型": "provider types",
    "搜索服务类型": "search service types",
    "TTS 类型": "TTS types",
    "ASR 类型": "ASR types",
    "媒体生成类型": "media generation types",
    "搜索服务": "search services",
    "TTS 服务": "TTS services",
    "ASR 服务": "ASR services",
    "媒体生成服务": "media generation services",
}


def localize_report(lines: list[str], lang: str) -> list[str]:
    """翻译转换报告；未匹配的行保持原样。"""
    if lang != "en":
        return lines
    out: list[str] = []
    for line in lines:
        prefix = ""
        text = line
        for marker, replacement in (("· ", "· "), ("! ", "! "), ("提示：", "Note: ")):
            if text.startswith(marker):
                prefix, text = replacement, text[len(marker):]
                break
        for pattern, repl in _REPORT_PATTERNS:
            new, count = pattern.subn(repl, text)
            if count:
                text = new
                break
        text = text.replace("、", ", ").replace("，", ", ")
        for zh_term, en_term in _REPORT_TERMS.items():
            text = text.replace(zh_term, en_term)
        out.append(prefix + text)
    return out

# 带变量的错误文案按前缀翻译，变量部分原样保留。
_MESSAGE_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"^写入临时文件失败：(.*)（可能空间不足）$"),
     r"Failed to write a temporary file: \1 (maybe out of space)"),
    (re.compile(r"^打开文件管理器失败：(.*)$"),
     r"Failed to open the file manager: \1"),
    (re.compile(r"^无法创建保存目录：(.*)$"),
     r"Cannot create the save folder: \1"),
    (re.compile(r"^识别失败（未预期错误）：(.*)$"),
     r"Detection failed (unexpected error): \1"),
    (re.compile(r"^转换失败（内部错误）：(.*)$"),
     r"Conversion failed (internal error): \1"),
    (re.compile(r"^转换失败：(.*)$"),
     r"Conversion failed: \1"),
    (re.compile(r"^识别失败：(.*)$"),
     r"Could not detect the backup: \1"),
    (re.compile(r"^检测到 fork/修改过的备份（identity (.*)），与 upstream v(.*) 不一致。"
                r"确需尝试请加 --allow-fork（网页版勾选「备份来自 agent 等第三方」）。$"),
     r"Detected a fork or modified backup (identity \1), inconsistent with upstream v\2. "
     r"To proceed, use --allow-fork or tick Third-party backup on the web page."),
    (re.compile(r"^源版本与目标版本相同（(\d+)），无需转换。$"),
     r"Source and target versions are the same (DB\1); nothing to convert."),
    (re.compile(r"^迁移数据 (\d+)/(\d+)（(.+)）$"),
     r"Migrating data \1/\2 (\3)"),
    (re.compile(r"^备份包包含非法路径：(.*)$"),
     r"The backup contains an invalid path: \1"),
    (re.compile(r"^找不到备份文件：(.*)$"),
     r"Backup file not found: \1"),
    (re.compile(r"^备份解压后约 ([\d.]+) GiB，超过安全上限；请确认备份来源是否可信$"),
     r"The backup expands to about \1 GiB, above the safety limit; "
     r"please verify the backup source"),
    (re.compile(r"^这不是有效的 RikkaHub 备份，缺少：(.*)$"),
     r"Not a valid RikkaHub backup; missing: \1"),
    (re.compile(r"^settings\.json 无法解析：(.*)$"),
     r"Cannot parse settings.json: \1"),
]

EN.update({
    "这不是有效的 ZIP 备份：文件可能损坏、下载不完整，或选择的不是 ZIP 文件":
        "Not a valid ZIP backup: the file may be corrupt, incomplete, or not a ZIP file",
    "跨应用导入：转换时生成目标格式并校验":
        "Cross-app import: builds the target format and verifies it on conversion",
    "ok (fts 自定义分词器，本机无法校验)":
        "ok (FTS custom tokenizer; cannot verify locally)",
    "损坏（数据库校验未通过，转换时会尝试抢救）":
        "Corrupted (database integrity check failed; conversion will attempt rescue)",
    "选择的是 RikkaHub 的数据库本体（缺少 settings.json）。请在 RikkaHub 里先「导出备份」生成 ZIP，再转换那个 ZIP。":
        "You picked the raw RikkaHub database (settings.json is missing). "
        "Export a backup ZIP from RikkaHub first, then convert that ZIP.",
})

# 各模块抛出的错误文案（会通过 /convert、/inspect 的 error 字段返回给用户）。
EN.update({
    "Cherry Studio 备份里找不到 Data/cherrystudio.sqlite":
        "Cannot find Data/cherrystudio.sqlite in the Cherry Studio backup",
    "Cherry Studio 数据库缺少 assistant/topic/message":
        "The Cherry Studio database is missing assistant/topic/message",
    "Cherry Studio 的 data.json 无法解析":
        "Cannot parse the Cherry Studio data.json",
    "DeepSeek 备份的 manifest.json 格式错误":
        "The DeepSeek backup has a malformed manifest.json",
    "DeepSeek 备份里没有可导入的聊天记录":
        "The DeepSeek backup contains no importable chats",
    "DeepSeek 目标输出必须是 .md 文件":
        "DeepSeek output must be a .md file",
    "Kelivo 备份里找不到 kelivo.db":
        "Cannot find kelivo.db in the Kelivo backup",
    "Kelivo 数据库缺少 conversation_rows/message_rows":
        "The Kelivo database is missing conversation_rows/message_rows",
    "Operit 备份里找不到 app_database":
        "Cannot find app_database in the Operit backup",
    "data.json 不是 Cherry Studio 的旧备份":
        "data.json is not an old Cherry Studio backup",
    "settings.json 顶层不是对象":
        "The top level of settings.json is not an object",
    "备份数据库损坏，无法重建可用的数据库；请重新导出备份后再试":
        "The backup database is corrupted and could not be rebuilt; export the backup "
        "again and retry",
    "数据库结构与任何已知的 upstream 版本都对不上，无法转换":
        "The database schema matches no known upstream version; cannot convert",
    "没有可导出的聊天记录":
        "There are no chats to export",
    "缺少 Cherry Studio 模板数据库（data/cherry_template.sqlite）":
        "The Cherry Studio template database is missing (data/cherry_template.sqlite)",
    "输出路径不能和原备份相同":
        "The output path must differ from the original backup",
    "输出路径不能和原备份相同，原文件必须保持不动":
        "The output path must differ from the original backup; the original must stay untouched",
    "这不是 Cherry Studio 的备份":
        "This is not a Cherry Studio backup",
    "这不是 Kelivo 的备份（既不是 ZIP，也不是 kelivo.db）":
        "This is not a Kelivo backup (neither a ZIP nor kelivo.db)",
    "这不是 Operit 的数据库（缺少 chats/messages）":
        "This is not an Operit database (missing chats/messages)",
    "这不是 RikkaHub 数据库：缺少 ConversationEntity":
        "This is not a RikkaHub database: ConversationEntity is missing",
    "会话 id 太长，无法生成备份文件名":
        "The conversation id is too long to build a backup file name",
})

_MESSAGE_PATTERNS += [
    (re.compile(r"^DeepSeek 备份格式版本 (\d+) 暂不支持，只支持 export_format_version (\d+)$"),
     r"DeepSeek backup format version \1 is not supported yet; only "
     r"export_format_version \2 is supported"),
    (re.compile(r"^agent v(\d+) 找不到等价的 upstream 版本$"),
     r"Cannot find an upstream version equivalent to agent v\1"),
    (re.compile(r"^agent 目录里没有版本 (.*)（支持 (.*)\.\.(.*)）$"),
     r"The agent catalog has no version \1 (supports \2..\3)"),
    (re.compile(r"^agent 目标目前只支持 (DB\d+(?: / DB\d+)*)（对应 (.*)）；更早的 agent 版本类型清单未核对，暂不写入。$"),
     r"Agent targets currently support only \1 (i.e. \2); the type list of older agent "
     r"versions has not been verified, so nothing is written for them."),
    (re.compile(r"^catalog 中没有数据库版本 (\d+)$"),
     r"The catalog has no database version \1"),
    (re.compile(r"^fork 目标完整性检查失败：(.*)$"),
     r"Integrity check failed for the fork target: \1"),
    (re.compile(r"^不支持的导出目标：(.*)$"), r"Unsupported export target: \1"),
    (re.compile(r"^找不到 (.*)，先运行 python tools/gen_catalog\.py 生成$"),
     r"Cannot find \1; run python tools/gen_catalog.py first"),
    (re.compile(r"^未知目标版本 (\d+)（catalog 支持 (\d+)\.\.(\d+)）$"),
     r"Unknown target version \1 (the catalog supports \2..\3)"),
    (re.compile(r"^源数据库版本 (\d+) 低于下限 (\d+)；0\.x 的格式与 1\.x 不同，暂不支持。$"),
     r"Source database version \1 is below the minimum \2; the 0.x format differs from "
     r"1.x and is not supported yet."),
    (re.compile(r"^目标版本下限是 (\d+)（1\.0\.0 / DB 8）；0\.x 的格式与 1\.x 不同，暂不支持。$"),
     r"The minimum target version is \1 (1.0.0 / DB 8); the 0.x format differs from 1.x "
     r"and is not supported yet."),
    (re.compile(r"^转换后完整性检查失败：(.*)$"),
     r"Integrity check failed after conversion: \1"),
]

EN.update({
    "rikkahub-agent 各 tag 的 AppDatabase.kt version":
        "the AppDatabase.kt version of each rikkahub-agent tag",
    "从各 tag 的 AppDatabase.kt 读取 version（GitHub API 列 tag + jsDelivr 抓取）；"
    "只列工具支持的 DB8 及以上；未列出的是抓取失败或非稳定 tag":
        "version read from AppDatabase.kt of each tag (GitHub API tag list plus jsDelivr); "
        "only DB8 and newer are listed; missing entries failed to fetch or are unstable tags",
})


def localize_tree(value, lang: str):
    """把 /versions、/inspect 这类接口返回里的文案按语言翻译（递归）。"""
    if lang != "en":
        return value
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            if key in ("note", "format", "integrity") and isinstance(item, str):
                out[key] = tr(item, lang)
            elif key in ("warnings", "notes") and isinstance(item, list):
                out[key] = [tr(x, lang) if isinstance(x, str) else localize_tree(x, lang)
                            for x in item]
            else:
                out[key] = localize_tree(item, lang)
        return out
    if isinstance(value, list):
        return [localize_tree(item, lang) for item in value]
    return value

EN.update({
    "1.12.0 起整库恢复格式一致，数据库会在启动时自动迁移":
        "From 1.12.0 the whole-database restore format is stable; the database migrates "
        "automatically on startup",
    "1.3.3–1.3.10 都通过「从 Chatbox 导入」读取同一种 V2 格式":
        "1.3.3–1.3.10 all read the same V2 format via Import from Chatbox",
    "2.1.9–2.2.8 共用备份格式 7，恢复时按目标版本自动迁移":
        "2.1.9–2.2.8 share backup format 7 and migrate automatically per target version "
        "on restore",
    "1.23.3–1.25.0 都支持 V2 备份导入；1.25.0 导出默认 V3，1.23.5 只有桌面版":
        "1.23.3–1.25.0 all accept V2 backups; 1.25.0 exports V3 by default, "
        "1.23.5 is desktop-only",
    "DeepSeek 只能导出 ZIP，没有导入入口；把 .md 上传或粘贴到对话":
        "DeepSeek can only export ZIP and has no import entry; upload or paste the .md "
        "into a chat",
})

EN.update({
    "准备转换": "Preparing",
    "完成": "Done",
    "无需转换": "Nothing to convert",
    # 转换进度标签（/progress 的 label 与通知栏共用）
    "解包备份": "Unpacking backup",
    "读取备份数据库": "Reading backup database",
    "转换消息内容": "Converting message content",
    "检查消息与附件": "Checking messages and attachments",
    "对齐数据库结构": "Aligning database schema",
    "写入版本信息": "Writing version info",
    "压缩数据库（大备份需要几分钟）": "Compacting database (large backups may take minutes)",
    "校验转换结果": "Verifying conversion result",
    "处理设置": "Processing settings",
    "打包结果": "Packaging result",
    "读取中间结果": "Reading intermediate result",
    "对齐 fork 表结构": "Aligning fork schema",
    "整理会话": "Preparing conversations",
    "写入备份包": "Writing backup archive",
    "准备 Cherry Studio 数据库": "Preparing Cherry Studio database",
    "打包 Cherry Studio 备份": "Packaging Cherry Studio backup",
    "整理 DeepSeek 对话": "Preparing DeepSeek conversations",
    "写入 Markdown": "Writing Markdown",
    "生成 Operit 数据库": "Building Operit database",
    "打包备份": "Packaging backup",
})

EN.update({
    "（": " (",
    "）": ")",
    "）… ": "… ",
    "）…": "…",
    "：": ": ",
    "；": "; ",
    "。": ". ",
    "对话记录 .md": "Chat transcript .md",
    "Chatbox V2 备份 ZIP": "Chatbox V2 backup ZIP",
    "Operit 数据库备份 ZIP": "Operit database backup ZIP",
    "Cherry Studio 2.x 备份 ZIP（格式 7）": "Cherry Studio 2.x backup ZIP (format 7)",
    "Chatbox V2 备份 ZIP（Kelivo「从 Chatbox 导入」）":
        "Chatbox V2 backup ZIP (Kelivo via Import from Chatbox)",
})
