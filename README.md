# 枫桥 · MemoryDepot

[![Release](https://img.shields.io/github/v/release/qshz10586-glitch/memorydepot?label=download&color=4f6ef7)](https://github.com/qshz10586-glitch/memorydepot/releases/latest)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Android-6b7280.svg)](#支持的格式与方向)
[![Offline](https://img.shields.io/badge/100%25-offline-16a34a.svg)](#转换会不会把聊天记录上传到网上)

开源、离线、跨平台的 AI 聊天记录备份转换器。一边把 RikkaHub 的备份在数据库版本
8–35 之间升/降级（解决新版备份导不进旧版 App 的「数据库版本过高」报错），一边在
RikkaHub、Chatbox、Cherry Studio、Kelivo、Operit、DeepSeek 六个应用之间搬运聊天记录。
Windows 和 Android 都能跑，所有处理都在本机完成，备份不会上传到任何服务器。

![界面](docs/screenshot-desktop.png)

## 一分钟上手

| 平台 | 下载 | 用法 |
| --- | --- | --- |
| Windows 10/11 | [MemoryDepot.exe](https://github.com/qshz10586-glitch/memorydepot/releases/latest/download/MemoryDepot.exe) | 免安装，双击打开本地网页 |
| Android 7.0+（64 位） | [MemoryDepot-v0.0.2.apk](https://github.com/qshz10586-glitch/memorydepot/releases/latest/download/MemoryDepot-v0.0.2.apk) | 手机上直接转换，不需要电脑 |

选备份 ZIP → 选目标应用/版本 → 转换 → 按提示导入目标 App。原备份只读，结果另存新文件。

> MemoryDepot is an open-source, offline converter for AI chat backups. It converts
> RikkaHub backup databases between schema versions 8–35 (upgrade or downgrade, so a
> backup made by a newer app can still be restored into an older one), and moves chat
> history between RikkaHub, Chatbox, Cherry Studio, Kelivo, Operit and DeepSeek.
> It runs on Windows and Android; everything is processed locally, nothing is uploaded.

## 这个工具能干什么

- 界面支持中英文，跟随系统语言：中文系统显示中文，其它语言显示英文；
  页面右上角可以手动切换（会记住选择）。
- 换手机、换设备时迁移聊天记录：RikkaHub、Chatbox、Cherry Studio、Kelivo、Operit
  之间互转，DeepSeek 的记录可以导出成 Markdown 带走。
- RikkaHub 降级：新版 App 导出的备份，导入旧版（1.x / 2.x）时提示数据库版本过高，
  先转成对应版本再导入。
- RikkaHub 升级：旧备份转成新版本数据库，绕开迁移链报错。
- rikkahub-agent：把 upstream 备份转成 agent 分支能导入的包（agent DB30 / DB31）。
- 跨应用搬家：Chatbox 导出 → RikkaHub、RikkaHub → Cherry Studio、Cherry Studio →
  Kelivo 等六种应用之间的组合都支持，共 36 种方向。
- DeepSeek：官方导出的历史备份 ZIP 转成通用格式；反过来把其它应用的记录导出成
  Markdown，直接粘给 DeepSeek 对话。

## 常见问题

### RikkaHub 提示「数据库版本过高」、备份导入失败怎么办

新版 RikkaHub 的备份数据库版本比目标 App 高，Room 不支持降级，导入会直接报错。
用本工具把备份转换到目标 App 对应的数据库版本再导入：网页界面里选「目标版本」，
命令行是 `python -m memorydepot convert backup.zip --to 8`。

### RikkaHub 旧备份在新版 App 里导入报错、会话丢失怎么办

旧备份按数据库版本写成对应结构即可；转换后会把 `user_version` 和
`room_master_table.identity_hash` 一起对齐到目标版本，避免 App 重放迁移撞列名。

### 怎么把 RikkaHub 的聊天记录搬到 Chatbox / Cherry Studio / Kelivo / Operit

选择来源备份，目标应用选对应卡片（不填目标数据库版本），生成目标应用能直接导入的
备份文件；反过来（Chatbox/Cherry/Kelivo/Operit → RikkaHub）选题对应的 RikkaHub 版本即可。

### Chatbox / Cherry Studio / Kelivo / Operit / DeepSeek 的备份能导入 RikkaHub 吗

可以。工具自动识别来源格式（ZIP 或 JSON），再按目标 RikkaHub 版本重建数据库。

### DeepSeek 聊天记录怎么导出、怎么做备份

DeepSeek 官方只提供导出、没有历史导入入口，导出的是 `export_format_version: 3`
的 ZIP。本工具既能读这份 ZIP 转成其它应用的格式，也能把其它应用的记录导出成
Markdown（H1 会话标题 + H2 角色轮次），直接粘到 DeepSeek 对话框里。

### 转换会不会把聊天记录上传到网上

不会。程序只在本机读写文件，网页界面只监听 `127.0.0.1`，手机端也是本地处理。
备份里通常带 API Key，建议始终在本地转换，不要用在线转换站。

### 支持哪些系统、怎么安装

Windows 免安装 exe、Android APK（arm64-v8a / x86_64），另外还有 Python 命令行和
本地网页界面。Android 端保存到 `下载/MemoryDepot`。

### 转换会丢数据吗

原备份只读不改，输出始终是新文件。降级时旧版本没有的表、列、字段会在转换报告里
逐项列出，不会静默丢弃。

## 关键词

RikkaHub 备份转换、RikkaHub 备份降级、RikkaHub 数据库版本过高、RikkaHub 导入失败、
RikkaHub 3.4.0 备份、RikkaHub 换手机迁移、Chatbox 备份导入导出、Cherry Studio 备份迁移、
Kelivo 导入、Operit 备份恢复、DeepSeek 聊天记录导出、DeepSeek 转 Markdown、
AI 聊天记录迁移、聊天记录跨应用转换、聊天记录恢复、SQLite 数据库降级、Room 迁移、
本地离线转换、无需上传、开源、Windows、Android、APK、
AI chat backup converter, chat history migration, rikkahub backup, rikkahub database
version too high, chatbox backup, cherry studio backup, kelivo, operit, deepseek export,
sqlite schema migration, offline, privacy, open source。

---

## 支持的格式与方向

多平台 AI 聊天备份转换：在 DeepSeek、RikkaHub、Chatbox、Cherry Studio、Kelivo、Operit
之间搬运聊天记录。RikkaHub 部分支持原生（upstream）备份数据库版本 8–35 双向转换，
也支持把 upstream 备份转换成 **rikkahub-agent** 可导入的包（agent DB30 / DB31）。

工具会自动识别来源、重建目标应用的备份，并把能映射的供应商配置一起带过去。
Chatbox 和 Kelivo 共用 Chatbox V2 备份格式（Kelivo 用自带的「从 Chatbox 导入」）；
Operit 导出/导入的是它的 Room 数据库备份；Cherry Studio 导入支持 2.x 直备 SQLite
和旧版 data.json，导出的是 2.x 的 `Data/cherrystudio.sqlite` 备份 ZIP。
DeepSeek 的**来源**是官方 `export_format_version: 3` 历史备份 ZIP
（`manifest.json` + `chat_sessions/*.json` + `chat_session_index.json`）；
DeepSeek 本身只能导出、没有历史导入入口，所以**目标是 Markdown `.md`**，
生成后直接在 DeepSeek 对话框上传或粘贴，不再生成无法导入的 ZIP。
0.x 与橘瓣等其它格式暂不支持。

当前公开版本为 **0.0.2**（versionCode 5，2026-12-19；0.0.1 于 2026-11-21 首发，12-18 更新到
RikkaHub 3.4.0 / DB35、Chatbox 1.25.0、Cherry Studio 2.2.8、Kelivo 1.3.10）；
3.x 是内部迭代版本号，开源发布时已归零。
本工具 v3.19 起改名为 **枫桥 / MemoryDepot**，Android 包名也从
`com.rikka.backupconverter` 换成 `com.memorydepot.converter`。换包名等于换了一个
新 App，旧版不能覆盖升级，需要卸载后重装；旧 App 的本地设置和保存位置不会自动带过来，
重装后重新选一次保存位置即可。被转换的 RikkaHub / Chatbox / Cherry Studio / Kelivo /
Operit / DeepSeek 格式名不受影响。

## 为什么需要

RikkaHub 的备份里带的是整个 SQLite 数据库。恢复时 App 按数据库里的 `user_version` 从旧版本迁移到当前版本：

- 旧备份 → 新 App：Room 自带迁移链，能导入。
- 新备份 → 旧 App：Room 遇到降级直接报错，导入失败。
- 跨分支：版本号语义不一致，会重放迁移、撞列名，或缺少对方独有的表。

本工具在备份层面重建目标版本的数据库：按迁移图正向/反向处理改过数据形状的步骤，把表结构对齐到目标版本，最后写入 `user_version` 和 `room_master_table.identity_hash`。

## 用法

```bash
# 查看备份信息
python -m memorydepot inspect backup.zip

# 降级到 1.x（数据库版本 8，约 App 1.0.0）
python -m memorydepot convert backup.zip --to 8

# 升级到当前版本（数据库版本 35，对应 RikkaHub 3.4.0）
python -m memorydepot convert backup.zip --to 35

# 指定输出；--dry-run 只算不写
python -m memorydepot convert backup.zip --to 16 -o out.zip --dry-run

# 目标版本读不懂新版设置时：只迁移聊天记录/记忆/附件，设置重置为空
python -m memorydepot convert backup.zip --to 8 --reset-settings

# 批量/自己会再校验时：跳过 VACUUM，快很多（输出体积偏大）
python -m memorydepot convert backup.zip --to 24 --no-vacuum

# 转换成 rikkahub-agent 可导入的包（--to 填 agent 的数据库版本）
python -m memorydepot convert backup.zip --profile agent --to 31

# 从 DeepSeek / Chatbox / Cherry Studio / Kelivo / Operit 导入（自动识别来源）
python -m memorydepot convert deepseek_data-2026-11-17.zip --to 32
python -m memorydepot convert chatbox-export.json --to 32
python -m memorydepot convert cherry-studio-backup.zip --to 32
python -m memorydepot convert kelivo_backup.zip --to 32
python -m memorydepot convert operit-backup.zip --to 32

# 导出到其它应用（不填 --to）
python -m memorydepot convert backup.zip --profile deepseek  # DeepSeek 对话 Markdown（.md）
python -m memorydepot convert backup.zip --profile chatbox   # Chatbox V2 ZIP
python -m memorydepot convert backup.zip --profile cherry    # Cherry Studio 2.x 备份 ZIP
python -m memorydepot convert backup.zip --profile kelivo    # 同上，给 Kelivo 的「从 Chatbox 导入」
python -m memorydepot convert backup.zip --profile operit    # Operit 数据库备份 ZIP

# 本地网页界面（拖拽文件）
python -m memorydepot serve --port 8765 --open
```

导出时可以指定目标应用版本（`--app-version`，网页上是版本选择器）。
每个目标应用列出对应版本（版本列表只增不删：做过验证的旧版本都保留，新版本排在最前）；DeepSeek 导出 Markdown `.md`：

| 目标应用 | 支持版本 | 格式 |
| --- | --- | --- |
| DeepSeek | Markdown | 对话记录 `.md`（上传/粘贴到 DeepSeek 对话） |
| Chatbox | 1.25.0 / 1.24.4 / 1.24.3 / 1.24.2 / 1.23.4 / 1.23.3 | Chatbox V2 ZIP（1.23.5 只有桌面版；1.25.0 导出默认 V3） |
| Cherry Studio | 2.2.8 / 2.2.7 / 2.2.6 / 2.2.5 / 2.2.3 / 2.2.0 / 2.1.10 / 2.1.9 | 备份格式 7（`Data/cherrystudio.sqlite`） |
| Kelivo | 1.3.10 / 1.3.9 / 1.3.8 / 1.3.7 / 1.3.6 / 1.3.5 / 1.3.4 / 1.3.3 | Chatbox V2 ZIP（走 Kelivo「从 Chatbox 导入」） |
| Operit | 1.12.2 / 1.12.1 / 1.12.0 | Operit 数据库备份 ZIP（启动时自动迁移） |

格式相同时导出的内容一致；版本号用于 Cherry 备份元数据和报告文字。DeepSeek 目标固定为 Markdown 对话记录。

网页里如果备份来自 rikkahub-agent 等第三方，勾选「备份来自 agent 等第三方」，
工具会按表结构推断等价的上游版本再转换（命令行对应 `--allow-fork`）。

Windows 下可以双击 `_scripts/start_gui.vbs`，隐藏控制台启动本地页面。

## 打包成 Windows exe

入口是 `_scripts/app_entry.py`：双击弹出小窗口并自动打开网页，关闭窗口即退出；
端口被占用会自动换（8765–8784）。打包命令（PyInstaller）：

```bash
python -m PyInstaller --noconfirm --clean --onefile --windowed \
  --name MemoryDepot \
  --icon "<项目绝对路径>/branding/final-icon/icon.ico" \
  --add-data "<项目绝对路径>/data;data" \
  --distpath dist --workpath build --specpath build _scripts/app_entry.py
```

`--add-data` 必须用绝对路径（spec 在 build/ 下时相对路径会被带偏）。
产物 `dist/MemoryDepot.exe`。打包后自带两个自检参数：

```bash
MemoryDepot.exe --selftest 结果.json [样本备份.zip] [目标版本]
MemoryDepot.exe --guitest 结果.json
```

`--selftest` 检查版本目录/首页，并可用真实备份跑一次转换；
`--guitest` 无窗口验证 tkinter 打包是否完整（不弹窗、不抢焦点）。

## 真实世界兼容（2026-11-03 用真实备份验证）

- 有的备份数据库条目叫 `rikka_hub`（没有 `.db`），工具会自动识别并统一改名。
- 备份里的搜索索引（FTS）使用 App 内置的 `simple` 分词器，本机校验会误报损坏；
  工具会识别这种情况并放行，转换时删除 FTS 表（派生数据，App 使用中重建）。
- rikkahub-agent 等 fork 的备份 `user_version` 可能是 0、identity 与官方不一致：
  `--allow-fork`（网页勾选「备份来自 agent 等第三方」）下会按表/列结构推断等价的
  upstream 版本；转回上游时 fork 独有表（scheduled_jobs、agent_runs、ssh_hosts 等）
  一并删除并写入报告；转 agent 目标时这些表的数据保留。
- 目标 1.x 时，settings 按 1.0.0 的顶层键做白名单，去掉后来新增的设置键（实测可砍掉 30+ 个）。
- 真实 142MB 备份验证：97 会话 / 50996 消息节点，24→8→24 往返后 56964 条文本完全一致。
- **电脑上 Android 11 模拟器 + 官方 APK 实测（2026-11-03）**：
  - RikkaHub 1.8.2 打开转换后的 v12 数据库：会话列表与消息正文正常。
  - 1.8.2 打开转换后的 v8 数据库并自行迁移：日志 `Migration_11_12: 97 conversations, 51585 nodes, 0 skipped`。
  - RikkaHub 3.1.1 打开转换后的 v32 数据库（含 agent fork 转出的包）：会话正常显示。
  - 模拟器里 App 内的文件选择器点击无响应（DocumentsUI 环境问题），所以 settings.json 的真实反序列化尚未在真机跑过；数据库兼容性已实测。
- **热门版本矩阵实测（2026-11-05，详见 `_analysis/矩阵报告.md`）**：
  按下载量选 7 个官方版本（1.8.2/2.1.7/2.2.6/2.3.4/2.4.5/2.5.6/3.1.1），
  16 个「目标版本 × 官方 APK」组合全部实测打开成功，0 兼容性失败。
  最长链路 v12 库在 2.1.7 跑完 5 步迁移（含 51585 节点逐条重写）后升 3.1.1 再迁 15 步，
  最终 97 会话完整、identity 与官方 v32 一致。
- **真实备份全版本扫描**：2 个真实备份 × DB8–32 共 50 个组合全部通过
  （`_analysis/全版本扫描.md`）。
- **upstream → agent 实测（2026-11-05，详见 `_analysis/agent目标实测.md`）**：
  用官方 agent v2.5.1-agent.1（x86_64 APK）打开转换后的 DB31，
  97 会话全部显示、消息正文完整渲染、无 Room/迁移报错。
- **2026-12-18 全量矩阵与客户端实测（`_analysis/full_matrix_1218.json`）**：
  DB8–35 源×目标 784/784 通过；六应用（含 agent 来源）× 25 个目标 175/175 通过。
  真实客户端：Chatbox 1.25.0 导入 2 会话 / 8 消息（Skipped 0）；Kelivo 1.3.10 导入
  Providers 0 / Assistants 2 / Conversations 2 / Messages 8；Cherry Studio 2.2.8 恢复后
  2 个 topic、消息与思考内容齐全；RikkaHub 3.4.0（arm64）打开 DB35 备份（user_version=35、
  integrity ok、会话列表显示「第二段 标题」）。

## 支持矩阵

| 源版本 | 目标版本 | 状态 |
| --- | --- | --- |
| 8..35 | 8..35 | 双向转换，合成样本 + 真实备份全量扫描通过 |
| 任意 upstream | agent DB30 / DB31 | 支持（`--profile agent`），模拟器实测 |
| DeepSeek 历史备份（export_format_version 3） | RikkaHub 8..35 | 聊天记录、思考导入；备份不含供应商/API Key |
| Chatbox 备份（V1 JSON / V2 / V3 ZIP） | RikkaHub 8..35 | 聊天记录导入；OpenAI 兼容供应商尽力映射 |
| Cherry Studio 2.x 备份（Data/cherrystudio.sqlite） | RikkaHub 8..35 | 聊天记录、助手、供应商映射 |
| Cherry Studio 旧备份（data.json） | RikkaHub 8..35 | 聊天记录、助手、供应商映射 |
| Kelivo 备份（ZIP + kelivo.db） | RikkaHub 8..35 | 聊天记录、助手、供应商尽力映射 |
| Operit 数据库备份（ZIP / app_database） | RikkaHub 8..35 | 聊天记录导入；备份不含供应商配置 |
| 任意来源 | Chatbox / Kelivo | 导出 Chatbox V2 ZIP（含供应商设置）；Kelivo 用「从 Chatbox 导入」 |
| 任意来源 | Operit | 导出 Operit 数据库备份 ZIP（v2 库 + Room 迁移到当前版本） |
| 任意来源 | Cherry Studio 2.x | 导出 `Data/cherrystudio.sqlite` 备份 ZIP（格式版本 7，含供应商） |
| 任意来源 | DeepSeek | 导出 Markdown 对话记录 `.md`；DeepSeek 没有导入入口，直接上传/粘贴到对话 |
| < 8（0.x） | — | 不支持：6→7 之前的数据结构不同 |
| fork 备份 | — | 默认拒绝；`--allow-fork` 按结构推断后转换 |

导出到 Chatbox/Kelivo 时，如果来源里没有可用的供应商配置（没有 API Key 也没有模型），
备份里不会写 `settings.json`，目标应用的本地设置和凭据保持原样。实测在 Chatbox
1.24.2 导入这种包：`Imported 1 conversations and 3 messages. Imported 0 resources
and 0 settings records.`，导入后本地已配置的 OpenAI/Claude 供应商仍在。

agent 版本对照：2.4.5-agent.2 / 2.4.10-agent.0 / 2.4.16-agent.0 → DB30；
2.5.1-agent.0 / 2.5.1-agent.1 → DB31。

App 版本与数据库版本对照由 `_scripts/fill_app_versions.py` 自动生成：
GitHub API 列 tag + jsDelivr 抓每个 tag 的 `AppDatabase.kt`。188 个稳定 tag 里
有 138 个落在支持的 DB8–35 内，覆盖 18 个数据库版本（`data/app_versions.json`）。
例如 0.9.4–1.2.0 都是 DB8，2.4.0–2.5.0 都是 DB24，2.5.1–2.5.6 都是 DB25。
早期 0.0.x–0.9.3 对应 DB1–7，不在支持范围。

少数数据库版本没有对应的稳定版 tag（13–15、21–22、26–29、33）：上游根本没有
1.9、2.6–2.9 这些正式发布版，33 是 32 到 34 之间的开发中间 schema，所以没有
App 版本名可以标。默认下拉会把这些**没有正式版号的版本隐藏**，只列出有名字的
版本；需要时勾选「显示中间版本」，它们会以「未发布正式版」标注出现，仍然可以
作为目标使用。

## 安卓版（APK）

`android/` 是安卓工程：Chaquopy 内嵌 Python 3.14 + WebView 套同一套本地网页，
在手机上直接选备份转换，不经过电脑。产物已签名，包名 `com.memorydepot.converter`。

- 要求：Android 7.0+（minSdk 24），**仅 64 位**（arm64-v8a / x86_64；Python 3.14
  不再提供 32 位运行时）。
- 用法与网页版一致：选备份 ZIP → 选目标应用/版本 → 转换 → 下载。转换结果默认保存在
  `下载/MemoryDepot/`（Android 10+），低于 10 保存在应用外部目录。
- 目标版本默认不选：先选备份，再手动选「目标版本」；没选就点转换会提示
  「请先选择目标版本」并自动定位到下拉框。转换过程中状态会显示
  「正在转换到 v32…」这类带目标版本的文案。
- 保存位置可改：「保存位置」默认是 `下载/MemoryDepot`（应用自己的目录），点「更改」
  打开系统文件夹选择器（直接从当前目录开始），选完会持久化；点「恢复默认」切回。
- 转换完成后页面会自动滚到最底部；底部操作栏「完成」上方出现可点击的
  「打开保存位置」小字，点它直接进入保存目录，不用再找按钮或下滑。
- 「打开」/「打开所在位置」：用 DocumentsUI 的 FilesActivity 直接进入
  `下载/MemoryDepot` 文件夹（自定义目录则进所选文件夹），不会再被解压软件接走；
  极端情况下退回到文档选择器定位该目录。
- 转换结果不含搜索索引（搜索索引是派生数据，带上会让 App 导入时的完整性校验
  扫十几分钟）。导入到 App 后聊天记录完整，需要搜索历史消息时，在 App 搜索页
  点右上角刷新按钮「Rebuild Index」重建即可。
- 第三方（agent）备份同样勾选「备份来自 agent 等第三方」。
- DeepSeek 源包读取官方 `export_format_version: 3` 历史备份；目标是 Markdown
  `.md`（不是 ZIP），生成后上传或粘贴到 DeepSeek 对话。默认只写正文，省略
  思考内容和工具调用以控制长度，省略数量会写进报告。
- 大文件：文件由安卓原生层直接读 `content://` 并流式传给本地服务，不经过 WebView
  上传（WebView 读网盘/文件提供方的 URI 可能得到 0 字节）。上传上限 64 GiB，
  实际以剩余空间为准，空间不够会提前提示具体需要多少。临时目录放在应用外部存储
  （`Android/data/.../files/rikka-tmp`），并在启动时清掉上次残留。
  超过 300MB 的文件会跳过“预检”（避免多传一遍），可直接转换。
- 上传中断处理：服务端在拒绝请求（空间不足/超限）前会先把请求体读完再回响应，
  避免客户端收到 `unexpected end of stream`；写盘失败会返回明确的空间错误；
  读到的字节数少于声明长度时返回「上传中断，文件不完整」。
  客户端会核对实际读取的字节数；如果中途断了，会先把文件落到本地缓存再自动重试一次
  （针对网盘/文件提供方的流不稳定）。
- 转换支持后台继续：转换期间会启动前台服务并在通知栏显示进度，切到其他应用、
  锁屏都不会中断（实测 143MB 备份在后台跑完，产物和原备份副本都正常保存）。
  页面上的「允许后台运行」会引导申请电池优化白名单；部分国产系统还需要在系统
  设置里允许「自启动/后台运行」。
- 转换有实时进度条：上传阶段显示上传百分比（占整体前 25%），之后按
  「解包 → 迁移数据 → 转换消息 → 对齐结构 → 压缩数据库 → 打包」显示阶段文字和
  百分比，通知栏同步更新；完成后切回 App 会自动补显示结果页。
- 首次启动要解包 Python 运行时，约 2–5 秒；转换大备份时页面显示上传百分比，
  上传完成后显示“转换中…”，完成后直接保存到下载目录。

构建环境（本机已验证）：

```bash
# 依赖：JDK17、Android SDK（platform 35/36、build-tools 35/36）、Gradle 9.6
cd android
JAVA_HOME=<JDK17 路径> ANDROID_HOME=<Android SDK 路径> \
  <Gradle 路径>/bin/gradle --no-daemon assembleRelease
```

- AGP 9.5.0 + Chaquopy 17.2.0 + Gradle 9.6；Chaquopy 运行时从 Maven Central 拉取，
  国内用 `https://maven.aliyun.com/repository/central`（注意不是 `public`）。
- 签名密钥库不入库：本地放在 `android/keystore/memorydepot-release.jks`，口令文件默认放在
  用户目录 `~/.memorydepot/keystore.properties`（`storeFile` / `storePassword` / `keyAlias` /
  `keyPassword`），也可以用 `MD_KEYSTORE_PROPS` 指定路径，或用环境变量
  `MD_STORE_PASSWORD` / `MD_KEY_ALIAS` / `MD_KEY_PASSWORD` 提供。密钥库请自行备份，
  丢了就没法覆盖升级。没有密钥库时 release 构建不可签名，请自行生成。
- 如果改动是 Python 侧代码，重新构建前要把 `memorydepot/` 和 `data/` 复制到
  `android/app/src/main/python/`（安卓工程里是副本）。

已在 Android 11 x86_64 模拟器验证：应用启动、页面渲染、选文件、真实备份
（v32/97 会话）转 v24、结果保存到下载目录、下载包回读 v24/97 会话。Android 13
（API 33）和 Android 15（API 35）也各跑了一遍启动 + v24→v32 转换，均通过。
v1.2 起文件改由原生层直读 `content://` 并流式上传（解决部分文件提供方被 WebView
读成 0 字节的问题）：实测 37MB 的 DB8 备份转 v32（97 会话，产物 identity 正确）、
45.7MB 的 agent 备份勾选第三方和重置设置后转 agent v30（72 会话，产物 identity
与 agent v30 一致、fork 表保留）。Android 7（API 24）的系统镜像在本机 WHPX 下
卡在首次启动，未完成实测；且该镜像自带 2016 年的老 WebView，不能代表真实设备。
arm64 真机未实测（APK 内已带 arm64 运行时）。

v0.0.2（versionName 0.0.2，versionCode 5，2026-12-19）：
- 功能更新独立升版本号，不再覆盖旧 Release（v0.0.1 保持原样）。
- RikkaHub 3.4.0 / DB35（`ConversationEntity.preview` 回填）、Chatbox 1.25.0、Cherry Studio 2.2.8、Kelivo 1.3.10（2026-12-18 内容并入本版）。
- 目标应用版本列表只增不删：Chatbox 保留 1.24.2 / 1.23.4 / 1.23.3，Cherry 保留 2.2.5 / 2.2.3 / 2.2.0 / 2.1.10 / 2.1.9，Kelivo 保留 1.3.7–1.3.3 等已验证旧版本。
- 页面页脚新增低调的 GitHub 仓库 + Star 链接；Android 上点开后用系统浏览器打开，不打断转换页面。
- 两轮严格审计修复：notice part、server_tool/answered/reasoning 版本门槛、settings 枚举白名单、fork 推断（v28 结构不再被高估为 v31）、preview 回填、跨应用 Cherry/Kelivo/Chatbox/Operit 修正、英文界面完整本地化、Android 生命周期与下载清理等。
- 138 项测试 + 108 子测试通过，全量矩阵 784 + 175 组通过。

v0.0.1（versionName 0.0.1，versionCode 4，2026-11-21）：
- **枫桥 / MemoryDepot** 改名后的首个公开版本，包名 `com.memorydepot.converter`。
- 六应用互转（DeepSeek / RikkaHub / Chatbox / Cherry Studio / Kelivo / Operit），
  RikkaHub 支持 DB8–35 双向与 agent 目标。
- 界面中英双语并跟随系统语言：页面、转换报告、错误提示、通知与 Toast；
  页面右上角可手动切换，非中文系统统一用英文。
- 应用名随系统语言切换：中文显示「枫桥 AI聊天迁移」/ 桌面「枫桥」，
  英文显示「MemoryDepot · AI Chat Migration」/ 桌面「MemoryDepot」。
- 页面按语言缓存、并发队列加大；模板库里的本机路径已清除；启用新的签名密钥。
- 107 项测试通过。

（注：早先的 0.0.2 / 0.0.3 是本机内部迭代，未单独发布，功能已并入 0.0.1；2026-12-19 起 0.0.2 重新用作公开版本号。）

v3.20（versionCode 45）做开源前的多平台收尾和代码审计：
- 界面改成多平台品牌：网页页头使用 MemoryDepot 产品图标，标题「枫桥 · MemoryDepot」，
  RikkaHub 只作为支持格式出现；DeepSeek 等来源不再被写成 RikkaHub 专用流程。
- 去掉未使用的 `profiles` 旧模块；一次性补丁/图标试验脚本移出 `_scripts`，
  保留运行、构建、图标与版本目录维护脚本。
- 跨应用输出文件名统一为 `memorydepot_to_<目标>_*`，manifest 的 tool 名改为
  `memorydepot`；内部临时目录前缀统一为 `memorydepot-*`。
- 补齐 `.gitignore` 对 `_analysis`、`_archive`、`build`、`dist` 等开发产物的忽略。
- 82 项测试、页面 JS 检查、APK/exe 构建通过。

v3.19（versionCode 44）改名为 **枫桥 / MemoryDepot**：
- Android `applicationId` / namespace 改为 `com.memorydepot.converter`，Java 包移到
  `com/memorydepot/converter`，应用名「枫桥」，通知标题同步。
- Python 包 `rikka_backup` 改为 `memorydepot`，命令行入口 `python -m memorydepot`，
  PyInstaller 产物 `MemoryDepot.exe`，Gradle rootProject.name 改为 MemoryDepot。
- 桌面和安卓默认保存目录改为 `下载/MemoryDepot`；网页标题「枫桥 · MemoryDepot」，
  页头「枫桥」；CLI 自我介绍「枫桥 MemoryDepot——AI 聊天备份互转」。
- APK / exe 文件名改为 `MemoryDepot-vX.Y.apk`、`MemoryDepot.exe`。
- 被转换的 App 名和格式名保持不变；签名密钥已更换为 `memorydepot-release.jks`
  （旧密钥曾进入过公开仓库，已作废）。
- **换包名后旧版不能覆盖升级，旧 App 的 SharedPreferences / 自定义保存位置在新包沙箱里
  读不到，无法自动迁移**；需要卸载重装并重新选保存位置。80 项测试通过。

v3.18（versionCode 43）把 DeepSeek 目标从“官方历史 ZIP”改成 Markdown `.md`：
DeepSeek 只能导出、没有历史导入入口，ZIP 没有地方导入，所以现在生成可直接上传/
粘贴到对话的 Markdown。每个会话是一个 H1 标题 + 一行日期/消息数，每条消息是
H2 角色标题（用户/助手/系统）+ 正文；默认只保留正文，省略思考内容和工具调用，
省略数量写进报告，避免文件过长。实测真实 8 条消息的备份生成 1557 字节 Markdown，
思考内容未混入；页面默认目标 DeepSeek Markdown，保存为 `memorydepot_to_deepseek_*.md`，
报告明确提示“DeepSeek 没有历史导入入口”。80 项测试通过。

v3.17（versionCode 42）新增 DeepSeek，并把它放在目标应用第一张卡片：
读取官方 `export_format_version: 3` 历史备份（manifest / chat_sessions / 会话索引），
按 `current_message_id` 只取当前分支；导出时生成同样的 STORE ZIP，把消息树整理成
根为 USER、父子角色交替的线性分支，时间写成 UTC RFC 3339，索引与会话一一对应。
DeepSeek 备份不含供应商/API Key，导入会覆盖本地历史，这两点在页面和报告里明确提示。
实测：用官方 chat-demo 的数据管理 → 导入历史对话导入转换器生成的包，提示
“已导入 1 个对话”，会话标题、正文、思考内容完整显示；DeepSeek 源包也能转成
RikkaHub v32、Chatbox、Cherry、Kelivo、Operit。六应用源×目标矩阵全部通过，
测试 80 项。

v3.16（versionCode 41）按“结果已经生成了，为什么还要再下载一次”改掉桌面端的多余步骤：
桌面网页/exe 的转换结果直接保存到本机 `下载/MemoryDepot/`，和安卓端一致；结果区不再出现
“下载转换后的备份”按钮，只保留「打开所在位置」和「复制路径」。底部固定栏从打开页面起就显示
「打开保存位置 · 下载/MemoryDepot」和「去目标应用导入」，不转换也能打开目录。转换完成后的
「完成」收起转换按钮上方整行提示（打开保存位置 + 去目标应用导入），不关闭软件。保存目录创建失败、同名文件重名都有
明确处理。71 项测试通过，并实测桌面页面完整走通选文件 → 转换 → 落盘 → 打开位置提示。

v3.15（versionCode 40）改了三处交付后的引导：
- 底部常驻一行「打开保存位置 · <路径>」和「去 <目标应用> 导入」，不转换也能看到并打开
  保存目录；
- 转换完成后，底部绿色的「完成」变成可点击按钮，点击关闭 App；报告里仍保留完整导入
  路径（Chatbox / Operit / RikkaHub / Cherry Studio / Kelivo / agent）；
- 保存位置卡片里也显示「转换完成后去 <目标应用> 导入」。71 项测试通过。

v3.14（versionCode 39）去掉“保留原备份副本”选项：转换只生成一个结果文件，原文件保持
不动，加起来一共两个文件。选完备份后的状态和结果页都会明确写“原文件只读不改”，不再
额外复制原文件。另外把损坏/非 ZIP 文件从兜底异常改成友好提示：非备份文件会提示支持的
格式，损坏 ZIP 会提示可能下载不完整，不再显示 `BadZipFile: File is not a zip file`。
71 项测试通过。

v3.13（versionCode 38）补了两处引导：选中备份后，所有应用的目标版本区都会高亮（不再
只有 RikkaHub 未选版本时高亮），点开版本菜单或选过版本后自动取消，切换应用时重新
提示；取消勾选「保留原备份副本」会弹出二次确认，默认按钮是「继续保留」，只有点「仍然
关闭」才真正取消。69 项测试通过。

v3.12（versionCode 37）统一了六个目标的官方图标：Chatbox、Operit、RikkaHub、Cherry
Studio、Kelivo、RikkaHub agent 的图标都从各自官方安装包里提取，不再用字母或 emoji
占位。目标应用卡片里的“官方 RikkaHub”改成“RikkaHub”，并去掉单独的 agent 卡片；
agent 的 2.5.1-agent.1 / 2.5.1-agent.0 / 2.4.16-agent.0 直接并入 RikkaHub 的版本
列表（排在新版官方版本之后），选到带 `-agent.` 的版本时自动走 agent 转换。手机端
上传区恢复成 100px 高的完整卡片（图标 44px、支持说明两行），填充前后高度不变，版本区
仍在首屏。69 项测试通过。

v3.11（versionCode 36）统一了版本命名和图标：RikkaHub 目标版本不再显示 `v32` 这种数据库
编号，改为应用版本号（最新库列出 3.2.0 / 3.1.2 / 3.1.1，更早的库各列最新一个，例如
3.1.0、3.0.0），RikkaHub agent 显示 2.5.1-agent.1 / 2.5.1-agent.0 / 2.4.16-agent.0；
选择后会映射回正确的数据库版本再转换。目标应用卡片和版本选择框改用从官方 APK 提取的
官方图标（RikkaHub 深底白兔、agent 白底黑线兔），不再用字母占位；顶部徽章改成
“App 0.9.4–3.2.0 / agent 2.4.5–2.5.1”。支持说明按约定顺序改为 Chatbox / Operit /
RikkaHub / Cherry Studio / Kelivo / RikkaHub agent。69 项测试通过。

v3.10（versionCode 35）把版式固定下来：选中备份前后页面尺寸完全一致，不再有 picked
状态重排。上传区始终是同一高度（桌面 96px、手机 80px），空态显示图标+说明，选中后
在同一块里换成文件条；手机端顶部参数徽章和宣传说明始终隐藏，底部状态行始终占位
（空时不可见），所以填充前后内容位置和底栏高度都不变。目标版本不滚动、靠布局直接
进入首屏，未选版本仍有高亮和“请先选择目标版本”提示。360×640 与 1000×800 实测
填充前后 target top / drop 高度完全一致，69 项测试通过。

v3.9（versionCode 34）把版本选择改成“不滚动”方案：选完文件后上传区收缩成一行，
顶部参数徽章、说明文字和上传区提示自动收起，目标应用卡片改成更紧凑的两列，让“目标
版本”直接进入首屏（360×640 小屏实测版本区 bottom 476、底部栏 top 539）。不再自动
滚动页面；未选版本时版本选择框保持高亮描边、副标题变蓝，底部按钮显示“请先选择目标
版本”。应用名称保持完整显示（不会截成“官方 …”）。69 项测试、手机视口与页面 JS 检查
均通过。

v3.8（versionCode 33）按普通用户反馈修了版本选择的引导：选完备份后页面会自动滚到
“目标应用/目标版本”区域并闪光提示；切换目标应用时也会滚到版本选择处。没有选目标
版本时，底部按钮直接显示“请先选择目标版本”，而不是让用户自己猜要往下滑。点击这个
按钮会打开版本列表（修复了此前列表刚打开就被“点外面关闭”监听立刻收起的问题）。
手机端实测：选文件后版本区滚动到可视范围（底部常驻栏之上），未选版本按钮文案正确，
菜单保持打开，选中后恢复“开始转换”。

v3.7（versionCode 32）做了一轮逐行审计并修掉确认的问题：

- 网页/安卓选择的目标应用版本之前没有传给导出器（服务端漏了 `app_version`），
  选 1.24.2 也会按最新版写报告/Cherry 元数据；现在真实生效。
- `/download` 不再把整个结果 ZIP 读进内存，改为分块流式发送（大备份不再占用
  等量内存）。
- 安卓端预检失败时（返回 `{"error": ...}`）现在显示错误，而不是渲染一个空的
  “已识别”卡片。
- fork（agent）目标补上「输出不能覆盖原备份」的校验；命令行 `--profile ... --dry-run`
  不再悄悄写出文件。
- 消息保真：视频/音频降级为 Document 时保留 metadata；Tool 的 input 是对象时写
  JSON 而不是 Python repr；ServerTool 的字符串 input 不再被二次 JSON 编码；
  节点 selectIndex 越界时按第一条分支导出并警告（不再把多个分支拼成连续消息）。
- 跨应用转换的输出 manifest 现在记录真实的源文件名/SHA-256/来源应用，导入说明
  也写进包内报告；桌面端退出和自检结束会清理临时输出目录。
- 表名 SQL 标识符统一转义；Chatbox/Cherry 遇到多个同类供应商时明确警告只保留
  最后一个槽位。
- 测试 69 项。

v3.6（versionCode 31）做了可靠性加固：所有转换器输出（RikkaHub 重打包、Chatbox/Kelivo、
Cherry、Operit）改为先写同目录临时文件，成功后再原子替换，失败或中途被杀不会在目标
位置留下半截 ZIP，也不会破坏同名旧文件；安卓端保存到自定义目录、下载目录和旧系统
路径也改为完成后再落最终文件。另外补上了跨应用导出/转换时「输出不能覆盖原备份」的
校验（此前只有 RikkaHub→RikkaHub 路径有）。包内 manifest 的 `tool_version` 改为
真实版本号（3.6），不再显示 0.1.0。测试 62 项。

v3.5（versionCode 30）把每个跨应用目标扩到最近三个正式版，并逐个真机验证：
Chatbox 1.23.3 / 1.23.4 / 1.24.2 / 1.24.3、Cherry Studio 2.1.9 / 2.1.10 / 2.2.0、
Kelivo 1.3.3 / 1.3.4 / 1.3.5、RikkaHub 3.1.1 / 3.1.2 / 3.2.0 都能接收转换器生成的备份
并正常显示会话（细节见 `_analysis/跨应用导入.md`）。Chatbox 1.23.5 官方只发了桌面版，
没有 Android 包，因此第三版用 1.23.4。另加非 UUID id 检测：遇到 `conv-1` 这类合成 id
时检查页和转换报告会提示 RikkaHub 3.2.0 会忽略这些记录。测试 58 项。

v3.4（versionCode 29）做了整体视觉复查：目标版本从原生下拉改成带图标、版本号和
App 版本副标题的卡片式选择器（弹出列表滚动选择）；所有勾选项改成统一的自定义
渐变勾选框；保存位置、进度条和结果卡片统一成同一套卡片/渐变风格。模拟器实测
v3.4：选 RikkaHub → 版本卡片弹出列表选 v31 → 选 fts-mini → 转换完成并保存
`rikkahub_backup_v31_20261110_150218_256.zip`。

v3.3（versionCode 28）在 Android 11 x86_64 模拟器上实测：新应用卡片顺序为
Chatbox / Operit / 官方 RikkaHub / Cherry Studio / Kelivo / rik agent；App 内
RikkaHub→Cherry 导出 1 会话 1 消息，桌面 Cherry Studio 2.1.10 用官方恢复接口
导入后界面正常显示；App 内 Cherry→RikkaHub v32 转换后回读 version 32、3 条消息、
integrity ok。

v3.2（versionCode 27）release 包在 Android 11 x86_64 模拟器上按新用户流程实测：
清空数据首次启动 → 未选备份/未选版本都有提示 → 选 `fts-mini.zip` → 目标 Chatbox
→ 转换完成，产物 `memorydepot_to_chatbox_20261109_102004.zip` 回读为合法 V2
（manifest 三项、1 会话、settings.json 2 个供应商），原文件 sha256 与副本一致
（`e0be8059…`）未被修改。

目标版本下拉里，已核对过 App 版本对照的显示 `v24 · App 2.4.1 / 2.5.0`；
没有核对过的显示 `v29 · App 版本未核对`，不是缺数据。

## 原备份保护

- 输入备份全程只读：解包、转换都在临时目录里进行，结果写到新的 ZIP；如果指定的
  输出路径和输入相同，直接报错拒绝（`convert` 和 `--profile agent` 两条路径都有
  校验，并有单元测试）。
- 安卓版默认勾选「保留原备份副本（推荐）」：转换成功后再把所选原文件复制一份到
  `下载/MemoryDepot/原备份-<原名>.zip`，转换失败不会产生副本；会多占一份原文件的
  空间，可以取消勾选。
- 结果页会写明「原备份未改动」，并提示出问题时用原备份重新恢复。
- 实测（Android 11 模拟器）：转换前后原文件 sha256 完全一致
  （`b4cb3b22…`），`原备份-agent-test.zip` 的 sha256 也与原文件一致。

## 界面

桌面网页、桌面 exe 和安卓 APK 共用同一套界面：渐变光晕背景、衬线标题、
步骤条、文件卡片、统计块、深色模式自动跟随系统，手机端单列布局。

手机端（≤640px）的转换按钮固定在屏幕底部，和状态、进度一起常驻：不用下滑就能
看到；没选文件时按钮显示「请先选择备份」，选好后变成「开始转换」。页面底部预留了
安全区，内容不会被操作栏挡住。

WebView 兼容性注意（安卓 Chrome 83 内核）：

- **不支持 flex 的 `gap`**：卡片内的图标/文字间距一律用 margin，grid 的 gap 不受影响。
- **不要用 `backdrop-filter`**：在部分 WebView / 截图合成下会让控件底色发白。
- `select` 需要同时写 `-webkit-appearance: none`，否则安卓上会出现两个下拉箭头。
- 页面 HTML/CSS/JS 直接放在 `memorydepot/web.py` 的 `PAGE` 字符串里；修改后跑
  `node --check` 和单元测试即可，没有单独的页面源文件需要同步。

## 转换原理

- `data/catalog.json`：1..35 每个版本的建表 SQL、列信息和 identity hash。
- `memorydepot/transforms/`：双向迁移图，处理改过数据形状的步骤：
  - `11↔12`：`ConversationEntity.nodes` 大字段 ↔ `message_node` 表。
  - `15↔16`：TOOL 角色节点合并/拆回，ToolCall/ToolResult ↔ Tool。
  - `27↔28`：`MemoryEntity` ↔ `memory_file` 的 `/profile.md`。
  - `28↔29`、`29↔30`、`30↔31`：新增表的创建/删除与回填。
- `memorydepot/message.py`：消息 part 跨版本兼容：
  - DB ≤13 的 type 是完整类名（`me.rerere.ai.ui.UIMessagePart.Text`），DB ≥14 是短名（`text`）。
  - Video/Audio 在 DB ≤11 转成 Document，保留链接。
  - Tool 在 DB ≤15 拆成 ToolCall + ToolResult/TOOL 节点。
  - ServerTool 在 DB <25 转成 Tool（DB <16 时转成 ToolCall）。
  - `answered` 审批状态在 DB <18 转成 approved。
  - notice part 在 DB <32 时降级为文本；`request` 等新字段只对支持的版本保留。
- `memorydepot/schema.py`：把表结构对齐到目标版本（整体重建有差异的表）。
- `memorydepot/fork.py`：fork 目标（agent）。先按等价的 upstream 版本转换，再对齐到
  agent 的 schema（补 `chat_model_id` 等 fork 列、建 `scheduled_jobs`/`workflows` 等
  fork 表），最后写入 agent 的 user_version + identity hash。
- 纯加列/加表（例如 24→27、31→32）由 schema 对齐处理，不需要专门代码。
- **settings 多态枚举按目标版本过滤**：provider（3.1.0 / DB31 新增 chatgpt/grok）、搜索引擎
  （tinyfish、custom_js、serper、doubao、deepseek、kimi 等逐版本新增）、TTS/ASR、媒体生成。
  旧版遇到不认识的 sealed 子类型会直接反序列化失败，必须按版本白名单裁掉；`reasoningLevel max`
  在 DB<25 降为 xhigh（DB<18 再降为 auto），`answered` 审批状态在 DB<18 降为 approved。
- **转换后自检**：逐会话校验消息角色、part 类型是否符合目标版本，检查消息引用的
  附件是否都在备份包里；异常写进报告而不是静默通过。
- **搜索索引（FTS）**：转换输出一律移除搜索索引。RikkaHub 导入前会对数据库做
  `PRAGMA integrity_check`，保留几百 MB 的 FTS 会让这一步扫十几分钟（实测 560MB
  库导入卡 18 分钟以上）；索引本身是派生数据，App 每次打开数据库都会建好空的
  FTS 表，需要搜索历史消息时在 App 搜索页点右上角刷新按钮重建。移除后同一份备份
  从 143MB 降到 40MB，导入时完整性检查 15 秒左右通过。
- **健壮性**：兼容无后缀数据库名、反斜杠路径、重复 ZIP 条目、WAV/WAL、BOM、
  非标准消息结构（异常节点转占位文本并记报告）；大库可 `--no-vacuum` 加速。
- **损坏数据库抢救**：`message_node` / FTS 页损坏（`database disk image is malformed`）
  时，逐 rowid 读出可读节点，在全新数据库里按源版本 schema 重建表和数据后继续转换；
  报告会写明抢救了多少条、约多少条无法读取。真损坏不会再被 FTS 校验放行掩盖；
  无法重建时返回明确错误。实测 173.6MB 损坏备份救回 49833 条节点并成功转出。

## 重新生成 catalog

上游每次加 schema 版本后：

```bash
python tools/gen_catalog.py --max-version 35
python -m unittest discover -s tests -v
```

脚本会缓存原始 schema JSON 到 `data/schemas/`（已在 `.gitignore` 中）。生成物只有版本元数据，不包含上游 Kotlin 代码。
生成后记得把 `data/catalog.json` 同步复制到 `android/app/src/main/python/data/catalog.json`。
`gen_catalog.py` 默认最高版本 35，并且不会静默写出比现有 catalog 更少/更旧的版本（个别版本下载失败会直接报错退出；确有需要可加 `--force-shrink` / `--allow-missing`）。

## 用真实备份验证

备份的 `settings.json` 里有 API key，**不要贴到聊天里，也不要用在线转换站**。把文件放在本机，例如 `_samples/`（已在 `.gitignore` 中），然后：

```bash
python -m memorydepot inspect _samples/你的备份.zip
python -m memorydepot convert _samples/你的备份.zip --to 8 -o _samples/out-v8.zip
```

工具只在本机读写；报告里不会打印 settings 的内容或密钥。

导入验证已在各 App 的官方版本上逐个实测（同一份 2 会话 / 8 消息的测试备份，转为各 App 的导入格式）：

- RikkaHub 3.2.0：App 内「从文件恢复」成功，会话列表和正文（含思考内容）正常显示。
- Chatbox 1.24.3：导入提示 `Imported 1 conversations and 8 messages`，`Skipped 0`。
- Cherry Studio 2.2.0：官方 `backup.restore` 恢复成功，界面上能看到会话与助手。
- Kelivo 1.3.5：恢复后统计为 Providers 0 / Assistants 1 / Conversations 1 / Messages 8。
- Operit 1.12.2：数据库 `user_version` 迁移到 21，会话列表出现导入的会话，聊天页把提示词和回复都正常渲染（Markdown 列表也保留）。
- DeepSeek：没有导入入口，导出为 Markdown；把生成的 `.md` 贴进网页版对话后模型能正常读取。

## 已知限制

- 降级/跨版本必然丢旧版本没有的数据：用量流水、非 profile 的记忆文件、旧版本没有的表/列。报告会逐项列出。
- `settings.json` 按原样保留（目标 1.x 会按白名单裁剪）。1.x 的服务商/助手字段可能
  与新版不同；如果旧版报设置解析错误，用 `--reset-settings` 只迁移聊天记录，目标
  App 会使用默认设置。已在 RikkaHub 3.1.1 上实测完整备份导入后设置正常恢复。
- 消息 part 的兼容转换是近似的：ServerTool、审批状态、Video/Audio 在旧版本会降级成可用但不完全等价的类型。
- fork 备份默认拒绝，需要 `--allow-fork` 或网页勾选；fork 目标只承诺 rikkahub-agent
  DB30/31。
- RikkaHub 3.2.0 起只认 UUID 形式的会话/消息 id。合成或第三方工具生成的备份如果带
  `conv-1` 这类字符串 id，转换本身能完成，但导入 3.2.0 后会看不到对应会话；检查页面
  和转换报告会明确警告，请优先使用官方 App 导出的备份。
- 0.x（DB <8）不支持；6→7 的 messages→nodes 改造没有实现。
- 跨应用互转只保证聊天文本、角色、时间和能映射的助手/供应商；以下内容会丢失或不完整：
  Chatbox 的分支按当前选中路径展开、投票/工具调用细节可能简化；Kelivo/Operit 的本地附件
  路径在原设备之外无效，图片/文件附件不会搬运；Operit 的供应商配置不在它的数据库备份里，
  而且导出到 Operit 时只有正文（思考/工具内容不写入，因为 Operit 每条消息只有一个正文字段）；
  Chatbox/Kelivo 导出为 Chatbox V2 格式，不包含 Copilot 列表。
- DeepSeek 源只取当前分支；搜索/打开网页/工具调用、图片和文件原件、非当前分支、
  供应商配置不会进入导出。目标 Markdown 默认只保留正文，思考内容和工具调用会被
  省略并在报告里计数；如果需要完整思考内容，目前建议保留原始 DeepSeek ZIP。
  导出格式为 H1 会话标题 + 一行日期/消息数 + H2 角色轮次，便于模型识别边界。
- 真实备份已在模拟器里通过 App 自己的「从文件导入」完整实测（3.1.1 的 97 会话包，
  含 settings）；arm64 真机尚未实测。

## 许可证

Apache License 2.0，全文见 [LICENSE](LICENSE)，署名与上游致谢见 [NOTICE](NOTICE)。

允许闭源商用、允许 fork；分叉请换一个名字（"枫桥" / "MemoryDepot" 只指本项目）。代码为独立实现；版本目录只保存上游生成的 schema 元数据。

## 如何署名

如果你基于本项目发布分叉或改动版：

- 保留根目录的 `LICENSE` 和 `NOTICE`，不要删改；
- 在自己项目的 README 里写一行来源，例如：`基于 枫桥 · MemoryDepot（https://github.com/qshz10586-glitch/memorydepot）开发`；
- 改动过的源文件，在文件头注明 `Modified from 枫桥 · MemoryDepot`（Apache-2.0 第 4(b) 条要求，只要求标注，不要求公开改了什么）；
- 不要继续使用 "枫桥" 或 "MemoryDepot" 作为产品名。
