"""本地网页界面：零依赖，只监听 127.0.0.1，备份不上传任何地方。"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import traceback
import uuid
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import __build_rev__, __version__, archive, catalog as catalog_mod, i18n, progress, xapps
from .page import PAGE, render_page
from .convert import ConversionError, UpgradeNotNeeded, convert, inspect

MAX_UPLOAD = 64 * 1024 * 1024 * 1024  # 64 GiB；真正以剩余磁盘空间为准

# 一次只允许一个转换：两个页面同时点转换会互相覆盖进度和输出。
_CONVERT_LOCK = threading.Lock()


def default_save_dir() -> Path:
    """桌面版结果保存目录；与安卓端默认的“下载/MemoryDepot”保持一致。"""
    home = Path.home()
    base = home / "Downloads"
    if not base.is_dir():
        alt = home / "OneDrive" / "Downloads"
        if alt.is_dir():
            base = alt
    return base / "MemoryDepot"


def _unique_output(path: Path) -> Path:
    """同一秒内连续转换时避免覆盖已有结果。"""
    if not path.exists():
        return path
    stem, suffix = path.stem, path.suffix
    for index in range(1, 10000):
        candidate = path.with_name(f"{stem} ({index}){suffix}")
        if not candidate.exists():
            return candidate
    raise ConversionError("保存位置里同名文件太多，请先清理后再试")


def _open_location(path: Path, select: bool = True) -> None:
    """在系统文件管理器里打开目录（或选中文件）。只由用户点击触发。"""
    if os.name == "nt":
        arg = f"/select,{path}" if select and path.is_file() else str(path)
        subprocess.Popen(["explorer", arg], close_fds=True)
    elif sys.platform == "darwin":
        args = (["open", "-R", str(path)] if select and path.is_file()
                else ["open", str(path)])
        subprocess.Popen(args, close_fds=True)
    else:
        target = path.parent if path.is_file() else path
        subprocess.Popen(["xdg-open", str(target)], close_fds=True)

def _space_error(length: int, factor: float) -> str | None:
    """按剩余空间提前拦截，避免解包/转换写满磁盘才失败。"""
    try:
        free = shutil.disk_usage(tempfile.gettempdir()).free
    except OSError:
        return None
    needed = int(length * factor) + 256 * 1024 * 1024
    if needed > free:
        return (
            f"可用空间不足：这次操作预计需要约 {needed / 1024 ** 3:.1f} GB，"
            f"临时目录只剩 {free / 1024 ** 3:.1f} GB。清理空间后重试。"
        )
    return None



class Handler(BaseHTTPRequestHandler):
    server_version = "MemoryDepot/" + __version__ + " (" + __build_rev__ + ")"

    def log_message(self, fmt, *args):
        # 保持终端干净，只记录错误由默认实现负责。
        pass

    def _send(self, status: int, body: bytes, content_type: str, extra=None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def _lang(self) -> str:
        """本次请求的语言：?lang= → md_lang cookie → Accept-Language → zh。"""
        parsed = urlparse(self.path)
        params = parse_qs(parsed.query)
        cookie = self.headers.get("Cookie", "")
        match = re.search(r"(?:^|;\s*)md_lang=([^;]+)", cookie)
        return i18n.detect(
            params.get("lang", [None])[0],
            match.group(1) if match else None,
            self.headers.get("Accept-Language"),
        )

    def _json(self, status: int, data: dict) -> None:
        error = data.get("error")
        if isinstance(error, str):
            data = dict(data)
            data["error"] = i18n.tr(error, self._lang())
        self._send(status, json.dumps(data, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8")

    def _content_length(self) -> int | None:
        raw = self.headers.get("Content-Length")
        if raw is None:
            return 0
        try:
            value = int(raw)
        except (TypeError, ValueError):
            return None
        return value if value >= 0 else None

    def _drain_body(self, remaining: int) -> None:
        """拒绝请求前先读掉请求体，避免客户端还在上传时连接被直接关掉。"""
        try:
            while remaining > 0:
                chunk = self.rfile.read(min(remaining, 1024 * 1024))
                if not chunk:
                    break
                remaining -= len(chunk)
        except OSError:
            pass

    def _send_file(self, path: Path) -> bool:
        """流式发送结果文件，避免把几百 MB 的备份整份读进内存。

        返回是否完整送达（客户端中断/写失败返回 False）。
        """
        suffix = path.suffix.lower()
        content_type = ("application/json; charset=utf-8" if suffix == ".json"
                        else "text/markdown; charset=utf-8" if suffix in (".md", ".markdown")
                        else "text/plain; charset=utf-8" if suffix == ".txt"
                        else "application/zip")
        try:
            size = path.stat().st_size
            handle = open(path, "rb")
        except OSError:
            self._json(HTTPStatus.NOT_FOUND, {"error": "文件已过期或不存在"})
            return False
        sent_complete = False
        try:
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(size))
            self.send_header(
                "Content-Disposition",
                'attachment; filename="' + path.name.replace('"', "") + '"',
            )
            self.end_headers()
            shutil.copyfileobj(handle, self.wfile, 1024 * 1024)
            sent_complete = True
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            handle.close()
        return sent_complete

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/":
            return self._get_page(parsed)
        if parsed.path == "/versions":
            return self._get_versions()
        if parsed.path == "/progress":
            return self._get_progress()
        if parsed.path == "/reveal" or parsed.path.startswith("/reveal/"):
            return self._get_reveal(parsed)
        if parsed.path.startswith("/download/"):
            return self._get_download(parsed)
        self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})

    def _get_page(self, parsed):
        params = parse_qs(parsed.query)
        requested = params.get("lang", [None])[0]
        lang = self._lang()
        page = render_page(lang)
        extra = {}
        save_choice = params.get("save", ["0"])[0] == "1"
        if (save_choice and requested
                and requested.strip().lower() in ("zh", "en")):
            extra["Set-Cookie"] = (
                f"md_lang={requested.strip().lower()}; Path=/; Max-Age=31536000; "
                "SameSite=Lax")
        self._send(HTTPStatus.OK, page.encode("utf-8"),
                   "text/html; charset=utf-8", extra)

    def _get_versions(self):
        agent_catalog = getattr(self.server, "agent_catalog", None)
        payload = {
            "targets": sorted(self.server.catalog.supported_targets(), reverse=True),
            "agent_targets": sorted(
                __import__("memorydepot.fork", fromlist=["supported_targets"]).supported_targets(agent_catalog),
                reverse=True,
            ) if agent_catalog else [],
            "agent_app_versions": {
                str(key): value
                for key, value in (agent_catalog.app_versions.items()
                                   if agent_catalog else [])
            },
            "app_versions": {
                str(key): value
                for key, value in self.server.catalog.app_versions.items()
            },
            # 每个 DB 版本用它最新的应用版本号显示，不再用 "v32" 这种内部版本。
            "target_labels": {
                str(key): (value[-1] if value else "")
                for key, value in self.server.catalog.app_versions.items()
            },
            "agent_target_labels": {
                str(key): (value[-1] if value else "")
                for key, value in (agent_catalog.app_versions.items()
                                   if agent_catalog else [])
            },
            "xapp_versions": {
                key: value for key, value in xapps.APP_VERSIONS.items()
            },
        }
        self._json(HTTPStatus.OK, i18n.localize_tree(payload, self._lang()))

    def _get_progress(self):
        data = progress.snapshot()
        data["label"] = i18n.tr(data["label"], self._lang())
        self._json(HTTPStatus.OK, data)

    def _get_reveal(self, parsed):
        token = (parsed.path[len("/reveal/"):]
                 if parsed.path.startswith("/reveal/") else "")
        if token:
            path = self.server.outputs.get(token)
            if not path or not path.is_file():
                self._json(HTTPStatus.NOT_FOUND, {"error": "文件已过期或不存在"})
                return
        else:
            path = Path(getattr(self.server, "save_dir", None) or default_save_dir())
            path.mkdir(parents=True, exist_ok=True)
        try:
            _open_location(path, select=bool(token))
        except OSError as exc:
            self._json(HTTPStatus.INTERNAL_SERVER_ERROR,
                       {"error": f"打开文件管理器失败：{exc}"})
            return
        self._json(HTTPStatus.OK, {"ok": True, "path": str(path)})

    def _get_download(self, parsed):
        token = parsed.path.rsplit("/", 1)[-1]
        path = self.server.outputs.get(token)
        if not path or not path.is_file():
            self._json(HTTPStatus.NOT_FOUND, {"error": "文件已过期或不存在"})
            return
        if not getattr(self.server, "cleanup_after_download", False):
            self._send_file(path)
            return
        # Android 端下载后会另存到公共「下载/MemoryDepot」，应用私有目录里这份只是中转。
        # 只有完整送达才删除中转副本；下载中断/写失败时保留，用户重试下载还能拿到，
        # 宁可多留一份（冷启动会清掉）也不能把十几分钟的转换成果删掉。
        try:
            sent_complete = self._send_file(path)
        finally:
            if sent_complete and self.server.outputs.get(token) == path:
                self.server.outputs.pop(token, None)
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    pass
    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path == "/inspect":
            return self._post_inspect()
        return self._post_convert(parsed)

    def _post_inspect(self):
        length = self._content_length()
        if length is None:
            self._json(HTTPStatus.BAD_REQUEST, {"error": "请求长度无效"})
            return
        if length <= 0 or length > MAX_UPLOAD:
            self._json(HTTPStatus.BAD_REQUEST, {"error": "文件为空或过大"})
            return
        problem = _space_error(length, 2.2)
        if problem:
            self._drain_body(length)
            try:
                self._json(HTTPStatus.INSUFFICIENT_STORAGE, {"error": problem})
            except OSError:
                pass
            return
        upload_dir = Path(tempfile.mkdtemp(prefix="memorydepot-web-"))
        upload = upload_dir / "backup.zip"
        remaining = length
        try:
            with open(upload, "wb") as handle:
                while remaining > 0:
                    chunk = self.rfile.read(min(remaining, 1024 * 1024))
                    if not chunk:
                        break
                    handle.write(chunk)
                    remaining -= len(chunk)
        except OSError as exc:
            self._drain_body(remaining)
            upload_dir.joinpath("backup.zip").unlink(missing_ok=True)
            upload_dir.rmdir()
            try:
                self._json(HTTPStatus.INSUFFICIENT_STORAGE,
                           {"error": f"写入临时文件失败：{exc}（可能空间不足）"})
            except OSError:
                pass
            return
        if remaining > 0:
            upload_dir.joinpath("backup.zip").unlink(missing_ok=True)
            upload_dir.rmdir()
            try:
                self._json(HTTPStatus.BAD_REQUEST, {"error": "上传中断，文件不完整"})
            except OSError:
                pass
            return
        try:
            result = inspect(upload, self.server.catalog)
            self._json(HTTPStatus.OK,
                       i18n.localize_tree(result, self._lang()))
        except (ConversionError, archive.BackupError, ValueError, FileNotFoundError) as exc:
            self._json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        except Exception as exc:  # noqa: BLE001
            self._json(HTTPStatus.BAD_REQUEST, {
                "error": f"识别失败（未预期错误）：{type(exc).__name__}: {exc}"
            })
        finally:
            upload_dir.joinpath("backup.zip").unlink(missing_ok=True)
            upload_dir.rmdir()
        return

    def _post_convert(self, parsed):
        if parsed.path != "/convert":
            self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})
            return
        params = parse_qs(parsed.query)
        reset = params.get("reset", ["0"])[0] == "1"
        allow_fork = params.get("fork", ["0"])[0] == "1"
        profile_name = params.get("profile", ["upstream"])[0]
        app_version = params.get("app_version", [""])[0] or None
        export_target = profile_name in xapps.EXPORT_TARGETS
        if export_target:
            target = 0
        else:
            try:
                target = int(params.get("to", ["0"])[0])
            except ValueError:
                self._json(HTTPStatus.BAD_REQUEST, {"error": "目标版本无效"})
                return
        length = self._content_length()
        if length is None:
            self._json(HTTPStatus.BAD_REQUEST, {"error": "请求长度无效"})
            return
        if length <= 0 or length > MAX_UPLOAD:
            self._json(HTTPStatus.BAD_REQUEST, {"error": "文件为空或过大"})
            return
        problem = _space_error(length, 3.0)
        if problem:
            self._drain_body(length)
            try:
                self._json(HTTPStatus.INSUFFICIENT_STORAGE, {"error": problem})
            except OSError:
                pass
            return

        upload_dir = Path(tempfile.mkdtemp(prefix="memorydepot-web-"))
        upload = upload_dir / "backup.zip"
        remaining = length
        try:
            with open(upload, "wb") as handle:
                while remaining > 0:
                    chunk = self.rfile.read(min(remaining, 1024 * 1024))
                    if not chunk:
                        break
                    handle.write(chunk)
                    remaining -= len(chunk)
        except OSError as exc:
            self._drain_body(remaining)
            upload.unlink(missing_ok=True)
            upload_dir.rmdir()
            try:
                self._json(HTTPStatus.INSUFFICIENT_STORAGE,
                           {"error": f"写入临时文件失败：{exc}（可能空间不足）"})
            except OSError:
                pass
            return
        if remaining > 0:
            upload.unlink(missing_ok=True)
            upload_dir.rmdir()
            try:
                self._json(HTTPStatus.BAD_REQUEST, {"error": "上传中断，文件不完整"})
            except OSError:
                pass
            return

        out_dir = Path(getattr(self.server, "save_dir", None) or default_save_dir())
        try:
            out_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            for leftover in upload_dir.iterdir():
                leftover.unlink(missing_ok=True)
            upload_dir.rmdir()
            self._json(HTTPStatus.INTERNAL_SERVER_ERROR,
                       {"error": f"无法创建保存目录：{exc}"})
            return
        if export_target:
            from .xapps import chatbox_out, cherry_out, deepseek_out, operit_out
            if profile_name in ("chatbox", "kelivo"):
                out_name = chatbox_out.default_output_name(profile_name)
            elif profile_name == "cherry":
                out_name = cherry_out.default_output_name()
            elif profile_name == "deepseek":
                out_name = deepseek_out.default_output_name()
            else:
                out_name = operit_out.default_output_name()
            out_path = out_dir / out_name
        else:
            out_path = out_dir / archive.default_output_name(target)
        out_path = _unique_output(out_path)
        if not _CONVERT_LOCK.acquire(blocking=False):
            out_path.unlink(missing_ok=True)
            for leftover in upload_dir.iterdir():
                leftover.unlink(missing_ok=True)
            upload_dir.rmdir()
            self._json(HTTPStatus.CONFLICT, {"error": "已有转换在进行，请等它完成后再试"})
            return
        progress.start()
        report = None
        imported = None
        try:
            if export_target:
                out, imported = xapps.export_to(
                    upload, profile_name, out_path, progress=progress.update,
                    app_version=app_version)
            elif profile_name == "agent":
                from .fork import convert_to_fork
                out, report = convert_to_fork(
                    upload, target, out_path,
                    allow_fork=allow_fork,
                    reset_settings=reset,
                    vacuum=False,
                    upstream_catalog=self.server.catalog,
                    fork_catalog=self.server.agent_catalog,
                    progress=progress.update,
                )
            else:
                out, report = convert(
                    upload, target, out_path,
                    allow_fork=allow_fork,
                    catalog=self.server.catalog,
                    reset_settings=reset,
                    progress=progress.update,
                )
        except UpgradeNotNeeded as exc:
            progress.finish("无需转换")
            out_path.unlink(missing_ok=True)
            self._json(HTTPStatus.CONFLICT, {"error": str(exc)})
            return
        except (ConversionError, archive.BackupError, ValueError, FileNotFoundError) as exc:
            progress.finish(f"转换失败：{exc}")
            out_path.unlink(missing_ok=True)
            self._json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            return
        except Exception as exc:  # noqa: BLE001
            progress.finish(f"转换失败：{type(exc).__name__}")
            # 未预期异常也必须回 JSON，否则连接被关掉，客户端只会看到 EOF。
            traceback.print_exc()
            try:
                with open(Path(tempfile.gettempdir()) / "memorydepot-error.log", "a",
                          encoding="utf-8") as log:
                    log.write(traceback.format_exc())
                    log.write(chr(10))
            except OSError:
                pass
            out_path.unlink(missing_ok=True)
            try:
                self._json(HTTPStatus.INTERNAL_SERVER_ERROR,
                           {"error": f"转换失败（内部错误）：{type(exc).__name__}: {exc}"})
            except OSError:
                pass
            return
        finally:
            # 上传文件只用于本次转换，转换结束即删；输出在独立目录里。
            for leftover in upload_dir.iterdir():
                leftover.unlink(missing_ok=True)
            upload_dir.rmdir()
            _CONVERT_LOCK.release()

        progress.finish()
        token = uuid.uuid4().hex
        self.server.outputs[token] = out
        # 结果已经落在用户的保存目录里，不能再删；这里只限制内存里的映射数量。
        while len(self.server.outputs) > 20:
            old_token = next(iter(self.server.outputs))
            self.server.outputs.pop(old_token)
        lines = (report.to_text().splitlines() if report is not None
                 else list(imported.notes) + [f"提示：{w}" for w in imported.warnings])
        lines = i18n.localize_report(lines, self._lang())
        self._json(HTTPStatus.OK, {
            "report": lines,
            "download": f"/download/{token}",
            "saved": str(out),
            "reveal": f"/reveal/{token}",
        })


def cleanup_outputs(server) -> None:
    """清空结果索引；转换结果已保存在用户的保存目录，不能删除。"""
    outputs = getattr(server, "outputs", None)
    if outputs is not None:
        outputs.clear()


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128


def make_server(port: int = 8765, catalog_path: str | None = None) -> ThreadingHTTPServer:
    """创建（但不启动）本地网页服务，打包后的 exe 和 serve() 共用。"""
    catalog = catalog_mod.load(catalog_path)
    agent_catalog = None
    try:
        from . import fork
        agent_catalog = catalog_mod.load(fork.FORK_CATALOG)
    except Exception:
        agent_catalog = None
    server = _Server(("127.0.0.1", port), Handler)
    server.catalog = catalog
    server.agent_catalog = agent_catalog
    server.outputs = {}
    server.save_dir = default_save_dir()
    server.cleanup_after_download = False
    return server


def serve(port: int = 8765, open_browser: bool = False, catalog_path: str | None = None) -> None:
    server = make_server(port, catalog_path)
    url = f"http://127.0.0.1:{port}/"
    print(f"本地页面：{url}")
    if open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        cleanup_outputs(server)
        server.server_close()
