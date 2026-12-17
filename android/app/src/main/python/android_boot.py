"""Android 启动入口：配置 tmp 目录、起本地 HTTP 服务并返回端口。

由 MainActivity 通过 Chaquopy 调用 `start()`。
"""

from __future__ import annotations

import os
import shutil
import socket
import threading
from pathlib import Path

_server = None


def _fix_paths() -> None:
    """Chaquopy 把源码/data 一起解包到同一目录，按这个位置修正路径。"""
    from memorydepot import catalog as catalog_mod

    base = Path(__file__).resolve().parent
    data_dir = base / "data"
    if data_dir.is_dir():
        catalog_mod.DATA_DIR = data_dir
        catalog_mod.APP_VERSIONS = data_dir / "app_versions.json"


def _fix_tempdir(external: str = "") -> None:
    """优先用外部存储（空间大），Android 没有 /tmp。"""
    candidates = []
    if external:
        candidates.append(Path(external) / "memorydepot-tmp")
    home = os.environ.get("HOME") or os.path.expanduser("~")
    candidates.append(Path(home) / "tmp")
    tmp = None
    for candidate in candidates:
        try:
            candidate.mkdir(parents=True, exist_ok=True)
            probe = candidate / ".write-test"
            probe.write_bytes(b"x")
            probe.unlink()
            tmp = candidate
            break
        except OSError:
            continue
    if tmp is None:
        raise RuntimeError("没有可写的临时目录")
    # 清掉上次残留，避免大备份占满空间。
    for child in tmp.iterdir():
        try:
            if child.is_dir():
                shutil.rmtree(child, ignore_errors=True)
            else:
                child.unlink()
        except OSError:
            pass
    os.environ["TMPDIR"] = str(tmp)
    os.environ["TEMP"] = str(tmp)
    os.environ["TMP"] = str(tmp)
    import tempfile

    tempfile.tempdir = str(tmp)
    print(f"临时目录：{tmp}（剩余 {shutil.disk_usage(tmp).free / 1024 ** 3:.1f} GB）")


def _free_port() -> int:
    for port in range(8765, 8785):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind(("127.0.0.1", port))
            except OSError:
                continue
        return port
    raise RuntimeError("本机没有可用端口")


def start(tmp_dir: str = "") -> int:
    global _server
    # Activity 重建（旋转/从后台回来）会再次调用 start：服务已存在时直接返回端口，
    # 不能清临时目录，否则会把正在进行的转换的上传文件/输出删掉。
    if _server is not None:
        return int(_server.server_address[1])
    _fix_tempdir(tmp_dir)
    _fix_paths()
    from memorydepot.web import make_server

    port = _free_port()
    _server = make_server(port)
    # Android 端的结果由 MainActivity 下载后另存到公共“下载/MemoryDepot”，
    # 应用私有目录里的这份只当中转：下载完即删，冷启动时清掉上次残留。
    _server.cleanup_after_download = True
    try:
        save_dir = Path(_server.save_dir)
        if save_dir.is_dir():
            for child in save_dir.iterdir():
                if child.is_file():
                    child.unlink(missing_ok=True)
    except OSError:
        pass
    thread = threading.Thread(target=_server.serve_forever, daemon=True)
    thread.start()
    print(f"MemoryDepot 转换服务已启动：http://127.0.0.1:{port}/")
    return port
