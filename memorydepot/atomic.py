"""输出文件写入辅助：先写同目录临时文件，成功后再原子替换。"""

from __future__ import annotations

import os
import tempfile
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def atomic_output(path: str | Path):
    """产出临时路径；with 块正常结束后原子替换到目标路径。

    失败或进程中断时删除临时文件，不会在目标位置留下半截 ZIP，也不会破坏
    同名的旧文件（旧文件只在成功提交时被替换）。
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, tmp_name = tempfile.mkstemp(
        prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    os.close(handle)
    tmp = Path(tmp_name)
    try:
        yield tmp
        os.replace(tmp, path)
    except BaseException:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise
