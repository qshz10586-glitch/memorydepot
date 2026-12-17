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

# ProviderSetting 的 sealed 子类型按版本（上游 ProviderSetting.kt 逐 tag 核对）：
# 3.1.0（DB31）新增 chatgpt/grok；更早版本只有 openai/google/claude。
PROVIDER_TYPES_V31 = V1_PROVIDER_TYPES | {"chatgpt", "grok"}

# 搜索引擎 sealed 类型按版本（上游 SearchService.kt 逐 tag 核对）：
# 2.1.0(DB17) grok；2.2.0(DB18) tinyfish；2.3.0(DB23) custom_js；
# 2.4.0/2.4.16(DB24) serper、custom、doubao、global；3.0.0(DB30) deepseek；
# 3.4.0(DB35) kimi。2.0.x 及更早为基础 14 种。
SEARCH_TYPES_V20 = {
    "bing_local", "bocha", "brave", "exa", "firecrawl", "jina", "linkup",
    "metaso", "ollama", "perplexity", "rikkahub", "searxng", "tavily", "zhipu",
}
SEARCH_TYPES_V217 = SEARCH_TYPES_V20 | {"grok"}
SEARCH_TYPES_V218 = SEARCH_TYPES_V217 | {"tinyfish"}
SEARCH_TYPES_V223 = SEARCH_TYPES_V218 | {"custom_js"}
SEARCH_TYPES_V224 = SEARCH_TYPES_V223 | {"serper", "custom", "doubao", "global"}
SEARCH_TYPES_V300 = SEARCH_TYPES_V224 | {"deepseek"}
SEARCH_TYPES_V304 = SEARCH_TYPES_V300 | {"kimi"}

# TTS / ASR 的 sealed 类型（TTSProviderSetting.kt / ASRProviderSetting.kt 逐 tag 核对）：
# TTS：2.0.x(DB16) 6 种；2.1.5+ 加 mimo/xai；2.4.x(DB24) 加 elevenlabs/fish-audio/step；
#      2.5.6(DB25) 加 volcengine；3.3.0(DB34) 加 deepseek。
# ASR：2.2.0(DB18) 起 3 种；2.4.0(DB24) 加 mimo/step；3.3.0(DB34) 加 deepseek。
TTS_TYPES_V16 = {"gemini", "groq", "minimax", "openai", "qwen", "system"}
TTS_TYPES_V217 = TTS_TYPES_V16 | {"mimo", "xai"}
TTS_TYPES_V224 = TTS_TYPES_V217 | {"elevenlabs", "fish-audio", "step"}
TTS_TYPES_V256 = TTS_TYPES_V224 | {"volcengine"}
TTS_TYPES_V304 = TTS_TYPES_V256 | {"deepseek"}
ASR_TYPES_V218 = {"dashscope", "openai_realtime", "volcengine"}
ASR_TYPES_V224 = ASR_TYPES_V218 | {"mimo", "step"}
ASR_TYPES_V304 = ASR_TYPES_V224 | {"deepseek"}

# mediaGenerationProviders：3.0.0(DB30) 5 种；3.3.2(DB34) 加 apimart。
MEDIAGEN_TYPES_V300 = {"aliyun", "minimax", "openai", "openrouter", "volcengine"}
MEDIAGEN_TYPES_V304 = MEDIAGEN_TYPES_V300 | {"apimart"}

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
    (18, SEARCH_TYPES_V218),
    (23, SEARCH_TYPES_V223),
    (24, SEARCH_TYPES_V224),
    (30, SEARCH_TYPES_V300),
    (35, SEARCH_TYPES_V304),
]
_TTS_TABLE = [
    (0, TTS_TYPES_V16),
    (17, TTS_TYPES_V217),
    (24, TTS_TYPES_V224),
    (25, TTS_TYPES_V256),
    (34, TTS_TYPES_V304),
]
_ASR_TABLE = [
    (0, ASR_TYPES_V218),
    (24, ASR_TYPES_V224),
    (34, ASR_TYPES_V304),
]
_MEDIAGEN_TABLE = [
    (30, MEDIAGEN_TYPES_V300),
    (34, MEDIAGEN_TYPES_V304),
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
# - 字段与 'xhigh' 值在 2.2.0（DB18）起确定存在（2.1.12 已有但同 DB17 的 2.1.0 没有）；
# - 'max' 值 2.4.9 新增，但 2.4.0–2.4.8 同为 DB24 且不认识；不能按 DB 区分，
#   因此保守地到 DB25 才放行 'max'（DB24 目标降为 xhigh）。
REASONING_FIELD_MIN = 18   # DB18 = 2.2.0
REASONING_MAX_MIN = 25     # DB25 = 2.5.1+（DB24 内 2.4.9 才支持 max，保守取 25）
V1_REASONING = {"off", "auto", "low", "medium", "high"}
V226_REASONING = V1_REASONING | {"xhigh"}

# ToolApprovalState 'answered' 2.1.5 出现；2.1.0–2.1.4 同为 DB17 且不认识，
# 因此按 DB18（2.2.0）保守放行。与 message.ANSWERED_MIN 保持一致。
ANSWERED_MIN = 18  # DB18 = 2.2.0


def _clamp_reasoning(value, target_version: int, report, where: str):
    """把 reasoningLevel 字符串收敛到目标版本认识的枚举。"""
    if not isinstance(value, str):
        return value
    known = V1_REASONING if target_version < REASONING_FIELD_MIN else (
        V226_REASONING if target_version < REASONING_MAX_MIN else None
    )
    if known is None or value in known:
        return value
    if value == "max" and target_version >= REASONING_FIELD_MIN:
        replacement = "xhigh"
    else:
        replacement = "auto"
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
        PROVIDER_TYPES_V31 if target_version >= 31 else V1_PROVIDER_TYPES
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
            override.get("mediagen") or _types_for(target_version, _MEDIAGEN_TABLE),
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
