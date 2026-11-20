"""跨应用导入的统一中间模型。"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone

DEFAULT_ASSISTANT_ID = "0950e2dc-9bd5-4801-afa3-aa887aa36b4e"


def new_id() -> str:
    return str(uuid.uuid4())


def local_time(epoch_ms: float | int | None) -> str:
    """RikkaHub 的 UIMessage.createdAt 是本地 LocalDateTime，不带时区。"""
    if not epoch_ms:
        epoch_ms = 0
    dt = datetime.fromtimestamp(float(epoch_ms) / 1000.0)
    return dt.isoformat(timespec="microseconds")


def utc_instant(epoch_ms: float | int | None) -> str:
    """UIMessagePart.Reasoning 的时间戳是 Instant，带 Z。"""
    if not epoch_ms:
        epoch_ms = 0
    dt = datetime.fromtimestamp(float(epoch_ms) / 1000.0, tz=timezone.utc)
    return dt.isoformat(timespec="microseconds").replace("+00:00", "Z")


@dataclass
class ImportedMessage:
    role: str
    parts: list[dict] = field(default_factory=list)
    created_at_ms: int = 0

    def to_rikkahub(self) -> dict:
        return {
            "id": new_id(),
            "role": self.role,
            "parts": self.parts or [text_part("")],
            "annotations": [],
            "createdAt": local_time(self.created_at_ms),
            "finishedAt": None,
            "modelId": None,
            "usage": None,
            "translation": None,
        }


@dataclass
class ImportedConversation:
    title: str
    messages: list[ImportedMessage] = field(default_factory=list)
    created_at_ms: int = 0
    updated_at_ms: int = 0
    source_id: str = ""
    assistant_key: str = ""


@dataclass
class ImportedAssistant:
    key: str
    name: str
    system_prompt: str = ""


@dataclass
class ImportedProvider:
    kind: str  # openai / google / claude
    name: str
    base_url: str = ""
    api_key: str = ""
    models: list[str] = field(default_factory=list)
    chat_path: str = "/chat/completions"


@dataclass
class ImportedResult:
    source: str
    conversations: list[ImportedConversation] = field(default_factory=list)
    providers: list[ImportedProvider] = field(default_factory=list)
    assistants: list[ImportedAssistant] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    source_name: str = ""

    @property
    def message_count(self) -> int:
        return sum(len(c.messages) for c in self.conversations)


def text_part(text: str) -> dict:
    return {"type": "text", "text": text, "metadata": None}


def reasoning_part(text: str, created_ms: int, finished_ms: int | None = None) -> dict:
    return {
        "type": "reasoning",
        "reasoning": text,
        "createdAt": utc_instant(created_ms),
        "finishedAt": utc_instant(finished_ms or created_ms),
        "metadata": None,
    }


def image_part(url: str) -> dict:
    return {"type": "image", "url": url, "metadata": None}


def document_part(url: str, file_name: str, mime: str = "application/octet-stream") -> dict:
    return {
        "type": "document",
        "url": url,
        "fileName": file_name,
        "mime": mime,
        "metadata": None,
    }


def tool_part(tool_call_id: str, tool_name: str, tool_input: str,
              outputs: list[dict] | None = None) -> dict:
    return {
        "type": "tool",
        "toolCallId": tool_call_id or new_id(),
        "toolName": tool_name or "tool",
        "input": tool_input if isinstance(tool_input, str) else "",
        "output": outputs or [],
        "approvalState": {"type": "auto"},
        "metadata": None,
    }


def normalize_role(role: str) -> str:
    value = (role or "").strip().lower()
    if value in ("assistant", "ai", "bot", "model"):
        return "assistant"
    if value in ("system", "developer"):
        return "system"
    if value in ("tool", "function"):
        return "tool"
    return "user"
