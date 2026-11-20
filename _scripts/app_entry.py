"""打包入口：双击启动本地网页界面（PyInstaller 用）。

- 普通启动：弹一个小窗口，自动打开浏览器页面，关窗口即退出。
- `--selftest <输出文件>`：无界面自检，启动服务、请求 /versions 和首页，
  把结果写到文件，供打包后验证用。
"""

from __future__ import annotations

import json
import socket
import sys
import threading
import webbrowser
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))


def _bundle_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parents[1]


def _configure_catalog() -> None:
    """onefile 解包后 data 在临时目录根部，把 catalog 的路径指过去。"""
    if not getattr(sys, "frozen", False):
        return
    from memorydepot import catalog as catalog_mod

    catalog_mod.DATA_DIR = _bundle_root() / "data"
    catalog_mod.APP_VERSIONS = catalog_mod.DATA_DIR / "app_versions.json"


def _pick_port(start: int = 8765) -> int:
    for port in range(start, start + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind(("127.0.0.1", port))
            except OSError:
                continue
            return port
    raise RuntimeError("本机 8765–8784 端口都被占用了")


def _selftest(out_path: str, sample: str | None = None, target: int = 16) -> int:
    import io
    import sqlite3
    import tempfile
    import urllib.request
    import zipfile

    from memorydepot.web import make_server

    result: dict = {"ok": False}
    port = _pick_port(8790)
    server = make_server(port)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/versions", timeout=10) as resp:
            versions = json.loads(resp.read())
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=10) as resp:
            html = resp.read()
        result.update(
            {
                "ok": bool(versions.get("targets"))
                and b'id="fork"' in html
                and b"RikkaHub" in html,
                "port": port,
                "targets": [min(versions["targets"]), max(versions["targets"])],
                "agent_targets": versions.get("agent_targets"),
                "fork_checkbox": b'id="fork"' in html,
            }
        )
        if sample:
            request = urllib.request.Request(
                f"http://127.0.0.1:{port}/convert?to={int(target)}",
                data=Path(sample).read_bytes(),
                headers={"Content-Type": "application/zip"},
                method="POST",
            )
            with urllib.request.urlopen(request, timeout=600) as resp:
                payload = json.loads(resp.read())
            with urllib.request.urlopen(
                f"http://127.0.0.1:{port}{payload['download']}", timeout=120
            ) as resp:
                blob = resp.read()
            with tempfile.TemporaryDirectory(prefix="exe-check-") as tmp:
                with zipfile.ZipFile(io.BytesIO(blob)) as zf:
                    zf.extractall(tmp)
                conn = sqlite3.connect(str(Path(tmp) / "rikka_hub.db"))
                try:
                    version = conn.execute("PRAGMA user_version").fetchone()[0]
                finally:
                    conn.close()
            result["convert"] = {"ok": version == int(target), "version": version,
                                 "bytes": len(blob)}
            result["ok"] = bool(result["ok"] and result["convert"]["ok"])
    except Exception as exc:  # noqa: BLE001
        result["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        server.shutdown()
        from memorydepot.web import cleanup_outputs
        cleanup_outputs(server)
        server.server_close()
    Path(out_path).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if result.get("ok") else 1


def _gui(port: int, headless: bool = False, out_path: str | None = None) -> None:
    from tkinter import Button, Frame, Label, Tk

    from memorydepot.web import make_server

    server = make_server(port)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{port}/"
    closed = False

    root = Tk()
    root.title("枫桥 · MemoryDepot")
    root.geometry("440x220")
    root.resizable(False, False)
    Label(root, text="枫桥 · MemoryDepot", font=("Microsoft YaHei UI", 14, "bold")).pack(
        pady=(16, 2)
    )
    Label(root, text="AI 聊天备份转换").pack()
    Label(root, text="文件只在本机处理，不会上传。").pack(pady=(2, 0))
    Label(root, text=url, fg="#2468d8").pack(pady=8)

    def open_page() -> None:
        webbrowser.open(url)

    def quit_app() -> None:
        nonlocal closed
        if closed:
            return
        closed = True
        server.shutdown()
        from memorydepot.web import cleanup_outputs
        cleanup_outputs(server)
        root.destroy()

    row = Frame(root)
    row.pack(pady=14)
    Button(row, text="打开转换页面", width=14, command=open_page).pack(side="left", padx=6)
    Button(row, text="退出", width=8, command=quit_app).pack(side="left", padx=6)
    Label(root, text="关闭窗口即退出程序", fg="#888888", font=("", 9)).pack()
    root.protocol("WM_DELETE_WINDOW", quit_app)
    if headless:
        root.withdraw()

        def finish() -> None:
            if out_path:
                Path(out_path).write_text(
                    json.dumps({"gui_ok": True, "port": port}, ensure_ascii=False),
                    encoding="utf-8",
                )
            quit_app()

        root.after(800, finish)
    else:
        threading.Timer(0.6, open_page).start()
    root.mainloop()


def main(argv: list[str]) -> int:
    _configure_catalog()
    if len(argv) >= 3 and argv[1] == "--selftest":
        sample = argv[3] if len(argv) >= 4 else None
        target = int(argv[4]) if len(argv) >= 5 else 16
        return _selftest(argv[2], sample, target)
    if len(argv) >= 3 and argv[1] == "--guitest":
        try:
            _gui(_pick_port(8795), headless=True, out_path=argv[2])
        except Exception as exc:  # noqa: BLE001
            Path(argv[2]).write_text(
                json.dumps({"gui_ok": False, "error": f"{type(exc).__name__}: {exc}"}),
                encoding="utf-8",
            )
            return 1
        return 0
    port = 8765
    if len(argv) >= 3 and argv[1] == "--port":
        port = int(argv[2])
    try:
        _gui(_pick_port(port))
    except Exception as exc:  # noqa: BLE001
        try:
            import ctypes

            ctypes.windll.user32.MessageBoxW(
                0, f"启动失败：{exc}", "枫桥 · MemoryDepot", 0x10
            )
        except Exception:
            pass
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
