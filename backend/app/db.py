import os
import sqlite3
from pathlib import Path

_数据目录默认 = Path(__file__).resolve().parent.parent / "data"
_夹具目录默认 = Path(__file__).resolve().parent.parent.parent / "fixtures"


def _路径(名: str, 默认: Path) -> Path:
    """每次连接都重读环境变量：测试可在同进程内切换库路径而不串库。"""
    return Path(os.environ.get(名, 默认))


def 数据目录() -> Path:
    return _路径("数据目录", _数据目录默认)


def 夹具目录() -> Path:
    return _路径("夹具目录", _夹具目录默认)


def 库路径() -> Path:
    return 数据目录() / "投递台.db"


def 连接() -> sqlite3.Connection:
    d = 数据目录()
    d.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(库路径())
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys = ON")
    return c
