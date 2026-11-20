"""统一中间模型 → DeepSeek 对话 Markdown（.md）。

DeepSeek 只能导出 ZIP，没有历史导入入口，所以这里不再生成官方备份，
而是生成一份可直接上传或粘贴到 DeepSeek 对话的 Markdown 记录。

排版原则（参考常见的 LLM transcript 格式）：
- 每个会话一个 H1 标题，跟一行日期/消息数；
- 每条消息一个 H2 角色标题（用户/助手/系统），正文原样保留 Markdown；
- 默认省略思考内容和工具调用，避免文件过长；省略数量写进导出报告。

这样模型能明确识别会话边界和说话人，同时比 JSON/HTML 少大量结构开销。
"""

from __future__ import annotations

import time
from datetime import datetime
from pathlib import Path

from ..atomic import atomic_output
from .model import ImportedResult

SOURCE = "DeepSeek"


def _stamp() -> str:
    return time.strftime("%Y%m%d_%H%M%S")


def _date(ms: int) -> str:
    if not ms:
        return ""
    return datetime.fromtimestamp(int(ms) / 1000.0).strftime("%Y-%m-%d")


def _role(role: str) -> str:
    return {
        "user": "用户",
        "assistant": "助手",
        "system": "系统",
        "tool": "工具",
    }.get(role, "其他")


def _message_text(message) -> tuple[str, bool, bool]:
    """返回 (正文, 是否有思考, 是否有工具内容)。"""
    texts: list[str] = []
    has_thinking = False
    has_tool = False
    for part in message.parts:
        kind = part.get("type")
        if kind == "text":
            value = part.get("text")
            if isinstance(value, str) and value.strip():
                texts.append(value.strip())
        elif kind == "reasoning":
            has_thinking = True
        elif kind in ("image", "document"):
            url = part.get("url")
            name = part.get("fileName") or "附件"
            if isinstance(url, str) and url.startswith(("http://", "https://")):
                texts.append(
                    f"[{name}]({url})" if kind == "document" else f"[图片]({url})")
            else:
                texts.append(f"[附件：{name}]")
        elif kind == "tool":
            has_tool = True
    return "\n\n".join(texts).strip(), has_thinking, has_tool


def _conversation_markdown(conversation) -> tuple[str, int, int, int]:
    sections: list[str] = []
    written = 0
    thinking_count = 0
    tool_count = 0
    for message in conversation.messages:
        text, thinking, tool = _message_text(message)
        thinking_count += int(thinking)
        tool_count += int(tool)
        if not text:
            continue
        sections.append(f"## {_role(message.role)}\n\n{text}")
        written += 1
    if not sections:
        return "", 0, thinking_count, tool_count
    title = (conversation.title or "未命名会话").replace("\n", " ").strip()
    lines = [f"# {title}"]
    meta = []
    date = _date(conversation.created_at_ms)
    if date:
        meta.append(date)
    meta.append(f"{written} 条消息")
    lines.append("")
    lines.append("> " + " · ".join(meta))
    lines.append("")
    lines.append("\n\n".join(sections))
    return "\n".join(lines).rstrip() + "\n", written, thinking_count, tool_count


def write(imported: ImportedResult, out_path: Path, progress=None,
          app_version: str | None = None) -> Path:
    def tick(pct, label):
        if progress:
            try:
                progress(pct, label)
            except Exception:
                pass

    out_path = Path(out_path)
    if out_path.suffix.lower() not in (".md", ".markdown", ".txt"):
        raise ValueError("DeepSeek 目标输出必须是 .md 文件")
    tick(10, "整理 DeepSeek 对话")
    parts: list[str] = []
    conversations = 0
    messages = 0
    thinking_count = 0
    tool_count = 0
    for conversation in imported.conversations:
        body, count, thinking, tool = _conversation_markdown(conversation)
        thinking_count += thinking
        tool_count += tool
        if not body:
            continue
        parts.append(body)
        conversations += 1
        messages += count
    if not parts:
        raise ValueError("没有可导出的聊天记录")
    text = "\n\n---\n\n".join(parts)
    tick(80, "写入 Markdown")
    with atomic_output(out_path) as tmp_path:
        tmp_path.write_text(text, encoding="utf-8", newline="\n")
    if thinking_count:
        imported.warnings.append(
            f"DeepSeek Markdown 省略了 {thinking_count} 条思考内容以控制文件长度")
    if tool_count:
        imported.warnings.append(
            f"DeepSeek Markdown 省略了 {tool_count} 条工具调用内容")
    imported.notes.append(
        f"导出到 DeepSeek Markdown：{conversations} 个会话 / {messages} 条消息（仅正文）")
    imported.notes.append(
        "DeepSeek 没有历史导入入口：在 DeepSeek 对话框上传这个 .md 文件，"
        "或打开后复制内容发送")
    if imported.providers:
        imported.warnings.append(
            "DeepSeek Markdown 不包含供应商/API Key，供应商未导出")
    tick(100, "完成")
    return out_path


def default_output_name() -> str:
    return f"memorydepot_to_deepseek_{_stamp()}.md"
