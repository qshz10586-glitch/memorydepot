"""settings.json 的跨版本清洗。

RikkaHub 各版本都用 kotlinx.serialization 且 ignoreUnknownKeys=true，
顶层多出来的键会被忽略；真正会炸的是「旧版本认识的键里出现了新枚举值」。
对 1.x 目标（DB <= 13）按 1.0.0 就存在的键做白名单，能去掉大部分新增嵌套对象。
"""

from __future__ import annotations

# 1.0.0 Settings 的顶层键。目标是 1.x 时只保留这些，
# 其余（ttsProviders、s3Config、quickMessages 等）都是后来加的。
V1_SETTINGS_KEYS = {
    "dynamicColor",
    "themeId",
    "themeType",
    "displaySetting",
    "enableWebSearch",
    "chatModelId",
    "titleModelId",
    "titlePrompt",
    "translateModeId",
    "translatePrompt",
    "suggestionModelId",
    "suggestionPrompt",
    "assistantId",
    "providers",
    "assistants",
    "searchServiceOptions",
    "searchCommonOptions",
    "mcpServers",
    "webDavConfig",
    # 备份容器自己的字段，保留
    "launchCount",
}

# 1.0.0 DisplaySetting 的全部键。新版的 userAvatar/字体/滚动等键旧版不认识，
# 且可能带旧版没有的嵌套枚举（如 Avatar 子类型），目标 1.x 时只保留这些。
V1_DISPLAY_KEYS = {
    "showModelIcon",
    "showTokenUsage",
    "autoCloseThinking",
    "showUpdates",
    "showMessageJumper",
}

# 1.0.0 ProviderSetting 只有这三种 sealed 子类型；其它类型旧版反序列化会直接崩。
V1_PROVIDER_TYPES = {"openai", "google", "claude"}

# ProviderSetting 的 sealed 子类型按版本（上游源码逐 tag 核对）：
# 3.1.1 新增 chatgpt/grok；更早版本只有 openai/google/claude。
PROVIDER_TYPES_V32 = V1_PROVIDER_TYPES | {"chatgpt", "grok"}

# 搜索引擎 sealed 类型按版本（SearchService.kt）。
SEARCH_TYPES_V20 = {
    "bing_local", "bocha", "brave", "exa", "firecrawl", "jina", "linkup",
    "metaso", "ollama", "perplexity", "rikkahub", "searxng", "tavily", "zhipu",
}
SEARCH_TYPES_V217 = SEARCH_TYPES_V20 | {"grok"}
SEARCH_TYPES_V226 = SEARCH_TYPES_V217 | {"custom_js"}
SEARCH_TYPES_V241 = SEARCH_TYPES_V226 | {"serper"}
SEARCH_TYPES_V256 = SEARCH_TYPES_V241 | {"custom", "doubao", "global"}
SEARCH_TYPES_V300 = SEARCH_TYPES_V256 | {"deepseek"}

# TTS / ASR 的 sealed 类型（TTSProviderSetting.kt / ASRProviderSetting.kt）。
TTS_TYPES_V226 = {"gemini", "groq", "mimo", "minimax", "openai", "qwen", "system", "xai"}
TTS_TYPES_V241 = TTS_TYPES_V226 | {"elevenlabs", "fish-audio", "step"}
TTS_TYPES_V256 = TTS_TYPES_V241 | {"volcengine"}
ASR_TYPES_V226 = {"dashscope", "openai_realtime", "volcengine"}
ASR_TYPES_V241 = ASR_TYPES_V226 | {"mimo", "step"}

# mediaGenerationProviders 3.0/3.1.1 相同。
MEDIAGEN_TYPES_V300 = {"aliyun", "minimax", "openai", "openrouter", "volcengine"}

# rikkahub-agent 的 sealed 类型（从其源码逐 tag 核对）。
AGENT_PROVIDER_TYPES = {
    "aicore", "claude", "codex", "gemini_oauth", "google", "grok",
    "local_litert", "local_llamacpp", "openai",
}
AGENT_SEARCH_TYPES_V245 = {
    "bing_local", "bocha", "brave", "custom_js", "duckduckgo", "exa",
    "firecrawl", "grok", "jina", "linkup", "metaso", "ollama", "perplexity",
    "rikkahub", "searxng", "serper", "tavily", "tinyfish", "zhipu",
}
AGENT_SEARCH_TYPES_V251 = AGENT_SEARCH_TYPES_V245 | {
    "custom", "doubao", "global",
}
AGENT_TTS_TYPES = {
    "elevenlabs", "fish-audio", "gemini", "groq", "mimo", "minimax",
    "openai", "qwen", "step", "system", "xai",
}
AGENT_ASR_TYPES = {"dashscope", "mimo", "openai_realtime", "step", "volcengine"}
AGENT_MEDIAGEN_TYPES = {"aliyun", "minimax", "openai", "openrouter", "volcengine"}

# (最低数据库版本, 候选集合) —— 类型覆盖直接传 dict，见 sanitize(types=...)。
AGENT_SETTINGS_TYPES = {
    30: {
        "provider": AGENT_PROVIDER_TYPES,
        "search": AGENT_SEARCH_TYPES_V245,
        "tts": AGENT_TTS_TYPES,
        "asr": AGENT_ASR_TYPES,
        "mediagen": AGENT_MEDIAGEN_TYPES,
    },
    31: {
        "provider": AGENT_PROVIDER_TYPES,
        "search": AGENT_SEARCH_TYPES_V251,
        "tts": AGENT_TTS_TYPES,
        "asr": AGENT_ASR_TYPES,
        "mediagen": AGENT_MEDIAGEN_TYPES,
    },
}


def agent_types_for(fork_version: int) -> dict:
    types = AGENT_SETTINGS_TYPES[30]
    for threshold, candidate in AGENT_SETTINGS_TYPES.items():
        if fork_version >= threshold:
            types = candidate
    return types
_SEARCH_TABLE = [
    (0, SEARCH_TYPES_V20),
    (17, SEARCH_TYPES_V217),
    (20, SEARCH_TYPES_V226),
    (24, SEARCH_TYPES_V241),
    (25, SEARCH_TYPES_V256),
    (30, SEARCH_TYPES_V300),
]
_TTS_TABLE = [
    (0, TTS_TYPES_V226),
    (24, TTS_TYPES_V241),
    (25, TTS_TYPES_V256),
]
_ASR_TABLE = [
    (0, ASR_TYPES_V226),
    (24, ASR_TYPES_V241),
]


def _types_for(target_version: int, table) -> set[str]:
    known = table[0][1]
    for threshold, types in table:
        if target_version >= threshold:
            known = types
    return known


def _filter_polymorphic(settings, key, known, label, target_version, report) -> None:
    items = settings.get(key)
    if not isinstance(items, list):
        return
    kept, removed = [], []
    for item in items:
        kind = item.get("type") if isinstance(item, dict) else None
        if kind is None or kind in known:
            kept.append(item)
        else:
            removed.append(str(kind))
    if removed:
        report.warnings.append(
            f"目标是 DB{target_version}：删掉 {len(removed)} 个不支持的{label}"
            f"（{', '.join(sorted(set(removed)))}）"
        )
    settings[key] = kept

# ReasoningLevel 枚举的版本边界（从上游源码逐 tag 核对）：
# - 字段本身 2.2.6 才进 Assistant；'max' 值 2.4.16 新增（2.2.6..2.4.15 不认识会崩）。
REASONING_FIELD_MIN = 20   # DB20 = 2.2.6
REASONING_MAX_MIN = 25     # DB25 = 2.4.16（2.4.x 系列为 DB24，2.5.x 起为 DB25）
V1_REASONING = {"off", "auto", "low", "medium", "high"}
V226_REASONING = V1_REASONING | {"xhigh"}

# ToolApprovalState 'answered' 2.2.6 新增（1.8.2/2.0.0 不认识会崩）。
ANSWERED_MIN = 20  # DB20 = 2.2.6


def _clamp_reasoning(value, target_version: int, report, where: str):
    """把 reasoningLevel 字符串收敛到目标版本认识的枚举。"""
    if not isinstance(value, str):
        return value
    known = V1_REASONING if target_version < REASONING_FIELD_MIN else (
        V226_REASONING if target_version < REASONING_MAX_MIN else None
    )
    if known is None or value in known:
        return value
    replacement = "xhigh" if value == "max" else "auto"
    report.notes.append(
        f"目标是 DB{target_version}：{where} 的 reasoningLevel '{value}' 降为 '{replacement}'"
    )
    return replacement


def _clean_assistants_for_version(assistants, target_version: int, report) -> None:
    if not isinstance(assistants, list):
        return
    for assistant in assistants:
        if not isinstance(assistant, dict):
            continue
        if target_version < REASONING_FIELD_MIN:
            # 1.x/2.0/2.1 没有 reasoningLevel 字段，多出的键虽被忽略，但值本身
            # 可能含后续版本枚举；直接删掉最稳。
            assistant.pop("reasoningLevel", None)
            continue
        if "reasoningLevel" in assistant:
            assistant["reasoningLevel"] = _clamp_reasoning(
                assistant["reasoningLevel"], target_version, report, "assistant"
            )


def sanitize(
    settings: dict,
    source_version: int,
    target_version: int,
    report,
    reset: bool = False,
    types: dict | None = None,
) -> dict:
    if not isinstance(settings, dict):
        raise ValueError("settings.json 顶层不是对象")

    if reset:
        report.warnings.append(
            "settings.json 已重置为空对象；目标 App 会使用默认设置。"
            "聊天记录、记忆和附件仍然保留。"
        )
        return {}

    # init 是 @Transient 的运行期标记，正常备份不会包含；万一有且为 true，
    # 新版恢复流程会 require(!settings.init) 直接拒绝。
    if "init" in settings:
        settings.pop("init")
        report.notes.append("移除 settings 里的 init 运行期标记")

    assistants = settings.get("assistants")
    providers = settings.get("providers")
    if isinstance(assistants, list):
        report.counts_before.setdefault("assistants", len(assistants))
    if isinstance(providers, list):
        report.counts_before.setdefault("providers", len(providers))

    if target_version <= 13:
        dropped = sorted(set(settings) - V1_SETTINGS_KEYS)
        settings = {
            key: value for key, value in settings.items() if key in V1_SETTINGS_KEYS
        }
        if dropped:
            report.notes.append(
                f"目标是 1.x：去掉 {len(dropped)} 个 1.0 没有的设置键"
                f"（{('、'.join(dropped[:8])) + ('…' if len(dropped) > 8 else '')}）"
            )

        display = settings.get("displaySetting")
        if isinstance(display, dict):
            keep = {k: v for k, v in display.items() if k in V1_DISPLAY_KEYS}
            if len(keep) != len(display):
                report.notes.append(
                    f"目标是 1.x：displaySetting 只保留 1.0 的 {len(keep)} 个键"
                )
            settings["displaySetting"] = keep

        providers = settings.get("providers")
        if isinstance(providers, list):
            kept, removed = [], []
            for provider in providers:
                kind = provider.get("type") if isinstance(provider, dict) else None
                if kind is None or kind in V1_PROVIDER_TYPES:
                    kept.append(provider)
                else:
                    removed.append(str(kind))
            if removed:
                report.warnings.append(
                    f"目标是 1.x：删掉 {len(removed)} 个 1.0 不支持的 provider 类型"
                    f"（{', '.join(sorted(set(removed)))}）"
                )
            settings["providers"] = kept

        if "searchServiceOptions" not in settings:
            # 新版把这个键改名成了 searchServices 列表；1.x 没有就用默认。
            report.notes.append("1.x 没有 searchServices 结构，搜索服务走目标版本默认值")

    # 多态枚举过滤对所有目标版本生效：
    # 新版本新增的 sealed 子类型（provider/搜索/TTS/ASR/媒体生成）旧版不认识，
    # 反序列化会直接抛异常，必须按目标版本的白名单裁掉。
    # types 是 fork 目标传进来的覆盖集合（例如 agent 支持 aicore/codex 等）。
    override = types or {}
    provider_known = override.get("provider") or (
        PROVIDER_TYPES_V32 if target_version >= 32 else V1_PROVIDER_TYPES
    )
    _filter_polymorphic(
        settings, "providers", provider_known, "provider 类型", target_version, report
    )
    _filter_polymorphic(
        settings, "searchServices",
        override.get("search") or _types_for(target_version, _SEARCH_TABLE),
        "搜索服务类型", target_version, report,
    )
    if target_version >= 14:
        _filter_polymorphic(
            settings, "ttsProviders",
            override.get("tts") or _types_for(target_version, _TTS_TABLE),
            "TTS 类型", target_version, report,
        )
        _filter_polymorphic(
            settings, "asrProviders",
            override.get("asr") or _types_for(target_version, _ASR_TABLE),
            "ASR 类型", target_version, report,
        )
    if target_version >= 30:
        _filter_polymorphic(
            settings, "mediaGenerationProviders",
            override.get("mediagen") or MEDIAGEN_TYPES_V300,
            "媒体生成类型", target_version, report,
        )

    # 选中项可能指向被过滤掉的 provider：清掉/夹紧，避免旧版读越界或空引用。
    for key, list_key in (
        ("selectedTTSProviderId", "ttsProviders"),
        ("selectedASRProviderId", "asrProviders"),
    ):
        if key not in settings:
            continue
        items = settings.get(list_key)
        ids = {item.get("id") for item in items} if isinstance(items, list) else set()
        if settings.get(key) not in ids:
            settings.pop(key, None)
            report.notes.append(f"目标是 DB{target_version}：清掉失效的 {key}")
    services = settings.get("searchServices")
    if isinstance(services, list):
        try:
            selected = int(settings.get("searchServiceSelected") or 0)
        except (TypeError, ValueError):
            selected = 0
        settings["searchServiceSelected"] = (
            min(selected, len(services) - 1) if services else 0
        )

    # 枚举降级对所有降级方向生效（含 2.x→2.x，例如 2.5→2.4.15 的 'max'）。
    _clean_assistants_for_version(settings.get("assistants"), target_version, report)
    for key in ("chatModelReasoningLevel", "fastModelReasoningLevel",
                "memoryModelReasoningLevel", "translateThinkingBudget"):
        if key == "translateThinkingBudget":
            continue
        if key in settings and isinstance(settings[key], str):
            settings[key] = _clamp_reasoning(settings[key], target_version, report, key)

    if target_version < source_version:
        report.warnings.append(
            "settings.json 已按目标版本清洗；若旧版本仍遇到不认识的枚举值，"
            "导入会报错，把报错信息发回来可以针对性处理。"
        )
    return settings
