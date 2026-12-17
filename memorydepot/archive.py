"""备份 ZIP 的解包与重打包。

备份固定包含 settings.json 与 rikka_hub.db，其余是附件目录。
所有写入都发生在临时目录和新的输出文件里，原备份只读。
"""

from __future__ import annotations

import hashlib
import json
import re
import time
import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from . import __build_rev__, db
from .atomic import atomic_output

# 中央目录按文件尾回溯定位，兼容尾部带注释的 ZIP；偏移与顺序校验统一走下面几个常量。
# rev mdx-8f3c1d7a-7f19

SETTINGS_NAME = "settings.json"
ATTACHMENT_PREFIXES = ("upload/", "skills/", "fonts/", "media_creation/")
SKIP_DB_FILES = {db.DB_NAME, db.WAL_NAME, db.SHM_NAME, "rikka_hub"}
MANIFEST_NAME = "converter/manifest.json"
MAX_EXTRACT_BYTES = 16 * 1024 * 1024 * 1024  # 防 ZIP 炸弹的硬上限
MAX_XAPP_MEMBER_BYTES = 4 * 1024 * 1024 * 1024  # 跨应用读取单个 ZIP 成员的解压上限


def read_zip_member(zf: zipfile.ZipFile, name: str,
                    limit: int = MAX_XAPP_MEMBER_BYTES) -> bytes:
    """读取 ZIP 成员前先检查解压后大小，避免高压缩比成员一次性撑爆内存。"""
    info = zf.getinfo(name)
    size = int(getattr(info, "file_size", 0) or 0)
    if size > limit:
        raise BackupError(
            f"备份包里的 {name} 解压后约 {size / (1024 ** 3):.1f} GiB，超过处理上限")
    return zf.read(name)


class BackupError(Exception):
    """备份包结构不符合预期。"""


def _find_db_entry(names: list[str]) -> str | None:
    """找数据库条目。标准是 rikka_hub.db；有的备份是手工改过名的 rikka_hub。"""
    if db.DB_NAME in names:
        return db.DB_NAME
    candidates = [n for n in names if n.rsplit("/", 1)[-1] == "rikka_hub"]
    return candidates[0] if candidates else None


@dataclass
class Backup:
    path: Path
    root: Path
    entries: list[str] = field(default_factory=list)
    duplicates: list[str] = field(default_factory=list)

    @property
    def settings_path(self) -> Path:
        return self.root / SETTINGS_NAME

    @property
    def db_path(self) -> Path:
        return self.root / db.DB_NAME

    @property
    def attachment_entries(self) -> list[str]:
        return [
            name
            for name in self.entries
            if not name.endswith("/")
            and name not in SKIP_DB_FILES
            and name != SETTINGS_NAME
            and not name.startswith("converter/")
        ]


def _validate_name(name: str) -> None:
    pure = PurePosixPath(name)
    if (not name or pure.is_absolute()
            or ".." in pure.parts or re.match(r"^[A-Za-z]:", name)):
        raise BackupError(f"备份包包含非法路径：{name!r}")


def extract(zip_path: str | Path, root: str | Path) -> Backup:
    zip_path = Path(zip_path)
    root = Path(root)
    if not zip_path.is_file():
        raise BackupError(f"找不到备份文件：{zip_path}")

    names: list[str] = []
    duplicates: list[str] = []
    seen: set[str] = set()
    try:
        with zipfile.ZipFile(zip_path) as zf:
            infos = []
            for info in zf.infolist():
                # 有的打包工具写反斜杠路径；统一成 / 再校验和落盘。
                normalized = info.filename.replace("\\", "/")
                _validate_name(normalized)
                if normalized != info.filename:
                    info.filename = normalized
                if info.is_dir():
                    continue
                if normalized in seen:
                    duplicates.append(normalized)
                seen.add(normalized)
                names.append(normalized)
                infos.append(info)
            total_size = sum(info.file_size for info in infos)
            if total_size > MAX_EXTRACT_BYTES:
                raise BackupError(
                    f"备份解压后约 {total_size / (1024 ** 3):.1f} GiB，超过安全上限；"
                    "请确认备份来源是否可信")
            for info in infos:
                zf.extract(info, root)
    except (zipfile.BadZipFile, RuntimeError) as exc:
        raise BackupError(
            "这不是有效的 ZIP 备份：文件可能损坏、下载不完整，或选择的不是 ZIP 文件"
        ) from exc

    backup = Backup(path=zip_path, root=root, entries=names)
    if duplicates:
        backup.duplicates = duplicates
    missing = [name for name in (SETTINGS_NAME,) if not (root / name).is_file()]
    db_entry = _find_db_entry(names)
    db_file = root / db_entry if db_entry else None
    if missing or db_file is None or not db_file.is_file():
        raise BackupError(
            "这不是有效的 RikkaHub 备份，缺少："
            + "、".join(missing + (["数据库文件"] if db_file is None else []))
        )
    if db_entry != db.DB_NAME:
        # 统一重命名为标准名，后续流程只认 rikka_hub.db。
        (root / db_entry).replace(root / db.DB_NAME)
    return backup


def read_settings(backup: Backup) -> dict:
    try:
        data = json.loads(backup.settings_path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BackupError(f"settings.json 无法解析：{exc}") from exc
    if not isinstance(data, dict):
        raise BackupError("settings.json 顶层不是对象")
    return data


def write_settings(backup: Backup, settings: dict) -> None:
    backup.settings_path.write_text(
        json.dumps(settings, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def repack(
    backup: Backup,
    out_path: str | Path,
    manifest: dict,
    keep_original: bool = False,
) -> Path:
    """把临时目录重新打包成新的备份 ZIP。

    数据库的 -wal/-shm 一律不写入；转换完成后数据库已经 checkpoint 并 VACUUM。
    """
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    # 转换产物里保留构建标记，便于区分衍生构建。
    manifest = dict(manifest)
    manifest.setdefault("build", __build_rev__)

    with atomic_output(out_path) as tmp_path:
        with zipfile.ZipFile(tmp_path, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.write(backup.settings_path, SETTINGS_NAME)
            zf.write(backup.db_path, db.DB_NAME)
            for name in backup.attachment_entries:
                if name == "rikka_hub":
                    continue
                source = backup.root / Path(*PurePosixPath(name).parts)
                if source.is_file():
                    zf.write(source, name)
            payload = json.dumps(manifest, ensure_ascii=False, indent=2)
            zf.writestr(MANIFEST_NAME, payload)
            if keep_original:
                zf.write(backup.path, "converter/original.zip")

    return out_path


def default_output_name(target_version: int) -> str:
    now = time.time()
    stamp = time.strftime("%Y%m%d_%H%M%S", time.localtime(now))
    millis = int(now * 1000) % 1000
    return f"rikkahub_backup_v{target_version}_{stamp}_{millis:03d}.zip"
