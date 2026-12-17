# 备份格式与版本断点

## ZIP 结构

```
settings.json               整个 Settings 对象的序列化结果（含 launchCount）
rikka_hub.db                Room 数据库（VACUUM INTO 快照）
rikka_hub-wal               可能存在的 WAL，恢复时会被 checkpoint
rikka_hub-shm               共享内存，恢复时忽略
upload/                     上传的附件
skills/                     技能文件（带子目录，较新版本才有）
fonts/                      字体（较新版本才有）
media_creation/             生成媒体（较新版本才有）
```

1.x 的备份（如 1.8.2 的 `S3Sync`）也是同一套 ZIP：`settings.json` + `rikka_hub.db` + `upload/`。旧版恢复时只认 `settings.json`、数据库文件和 `upload/`，多出来的目录会被忽略。

恢复流程（新版 `BackupManager.stageRestore`）：

1. 解包到 staging，`settings.json` 单独放。
2. `DatabaseBackup.normalize`：打开数据库，checkpoint WAL，`PRAGMA integrity_check`。
3. `AppDatabaseFactory.create` 打开数据库 → Room 按 `user_version` 执行迁移。
4. `settings.json` 先过 `SettingsJsonMigrator`，再反序列化。
5. 发布 staging，重启后生效。

关键点：Room 只按 `user_version` 向上迁移；备份版本高于 App 时会走 downgrade 并报错。

## Room 版本戳

- `PRAGMA user_version`：Room 的 schema 版本。
- `room_master_table`：`id=42` 那一行的 `identity_hash` 是 Room 生成并校验的常量。

两者必须同时匹配目标 App，否则要么触发迁移，要么 identity 校验失败。

## 上游 schema 来源

`app/schemas/me.rerere.rikkahub.data.db.AppDatabase/<version>.json`，每个文件包含：

- `database.version`
- `database.identityHash`
- `database.entities[].createSql`（`${TABLE_NAME}` 占位）
- `entities[].fields` / `indices` / `foreignKeys`

`tools/gen_catalog.py` 把这些整理成 `data/catalog.json`。

## 8..35 的迁移断点

| 迁移 | 实际变化 | 反向处理 |
| --- | --- | --- |
| 8→9 | 删除 `ConversationEntity.usage` | 目标 8 重建该列，数据为空 |
| 9→10 | `ConversationEntity` 加 `is_pinned` | 重建表时删除 |
| 10→11 | 新增 `GenMediaEntity` | 删表 |
| 11→12 | `ConversationEntity.nodes` 拆成 `message_node` | 拼回 nodes JSON |
| 12→13 | 新增 `managed_files` | 删表 |
| 13→14 | 消息 part 的 type 从完整类名改成短名 | 改回完整类名 |
| 14→15 | 新增 `favorites` | 删表 |
| 15→16 | TOOL 节点合并进 ASSISTANT；ToolCall/ToolResult → Tool | 拆回 TOOL 节点与 ToolCall/ToolResult |
| 16→17 | 删除 `ConversationEntity.truncate_index` | 目标 16 重建该列，默认 -1 |
| 17→18 | `GenMediaEntity` 加 `type`、`source_paths` | 重建表时删除 |
| 18→19 | `ConversationEntity` 加 `custom_system_prompt` | 重建表时删除 |
| 19→20 | `ConversationEntity` 加 `lorebook_ids`、`mode_injection_ids` | 重建表时删除 |
| 20→21 | 新增 `workspaces` | 删表 |
| 21→22 | `ConversationEntity` 加 `workspace_cwd` | 重建表时删除 |
| 22→23 | 删除 `workspaces.shell_enabled` | 目标 22 重建该列 |
| 23→24 | 新增 `conversation_folder`；`ConversationEntity` 加 `folder_id` | 删表/删列 |
| 24→25 | `workspaces` 加 `shell_compatibility_mode` | 删列 |
| 25→26 | 新增 `media_creation_session/node/record` | 删表 |
| 26→27 | `ConversationEntity` 加 `config` | 删列 |
| 27→28 | 新增 `memory_file`，删除 `MemoryEntity` | profile 拆回逐条记忆 |
| 28→29 | 新增 `memory_consolidation` 并回填 | 删表 |
| 29→30 | 新增 `translation_history` | 删表 |
| 30→31 | 新增 `usage_record` 并从消息回填 | 删表 |
| 31→32 | `workspaces` 加 `ssh_config`、`type` | 删列 |
| 32→33 | `message_node` 索引从 `(conversation_id)` 换成 `(conversation_id, node_index)`（Migration_32_33） | 换回 `index_message_node_conversation_id` |
| 33→34 | `workspaces` 加 `storage_mounts`（默认 `'[]'`） | 删列 |
| 34→35 | `ConversationEntity` 加 `preview`（默认 `''`），并从最后消息回填摘要（Migration_34_35） | 删列 |

## 消息 part 的版本差异

| 版本 | type 形式 | 支持的 part |
| --- | --- | --- |
| DB 8（1.0.0） | 完整类名 | Text/Image/Document/Reasoning/Search/ToolCall/ToolResult |
| DB 11（1.5.0） | 完整类名 | 同上（仍无 Video/Audio） |
| DB 12（1.8.2） | 完整类名 | 增加 Video/Audio |
| DB 13 | 完整类名 | 同上 |
| DB ≥14 | 短名 | 同上 |
| DB ≥16（2.0.0） | 短名 | 增加 Tool |
| DB 17（2.1.5） | 短名 | 增加 `answered` 审批状态（同 DB17 的 2.1.0 还没有，工具按 DB18 保守放行） |
| DB 24（2.5.0） | 短名 | 增加 ReasoningType |
| DB 25（2.5.1） | 短名 | 增加 ServerTool |
| DB 32（3.2.0） | 短名 | 增加 notice、Tool 的 startedAt |

转换时统一用短名处理，写回目标版本时再转成目标格式。

## 更早的断点（不支持）

- 6→7：`messages` 列表包成 `MessageNode`，并新增 `nodes` 列。
- 0.x 的备份格式与 1.x 不同。
