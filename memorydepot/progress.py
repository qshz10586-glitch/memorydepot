"""转换进度：进程内共享状态，一次只跑一个转换。"""

from __future__ import annotations

import threading
import time

_LOCK = threading.Lock()
_STATE = {
    "running": False,
    "percent": 0.0,
    "label": "",
    "started_at": 0.0,
    "finished_at": 0.0,
}


def start() -> None:
    with _LOCK:
        _STATE.update(
            running=True, percent=0.0, label="准备转换",
            started_at=time.time(), finished_at=0.0,
        )


def update(percent: float, label: str) -> None:
    with _LOCK:
        if not _STATE["running"]:
            return
        _STATE["percent"] = round(float(percent), 1)
        _STATE["label"] = str(label)


def finish(error: str | None = None) -> None:
    with _LOCK:
        _STATE["running"] = False
        _STATE["label"] = error or "完成"
        if error is None:
            _STATE["percent"] = 100.0
        _STATE["finished_at"] = time.time()


def snapshot() -> dict:
    with _LOCK:
        return dict(_STATE)
