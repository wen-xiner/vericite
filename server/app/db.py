"""数据库连接。SQLite 单机部署，每请求一个连接，用完即关。

数据库路径可用环境变量 VERICITE_DB 覆盖——自动化测试指向临时库，不碰正式数据。
注意：连接是同步的。核验任务本身是长耗时异步任务，但那部分走后台线程，
接口层保持同步反而更简单，也避免 sqlite3 在线程间共享连接的坑。
"""

from __future__ import annotations

import os
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Iterator

DEFAULT_DB = Path(__file__).resolve().parent.parent / "vericite.db"


def db_path() -> Path:
    return Path(os.environ.get("VERICITE_DB", DEFAULT_DB))


def now() -> str:
    """全库统一的时间格式，由服务端生成，前端不造时间戳。"""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def connect() -> sqlite3.Connection:
    path = db_path()
    if not path.exists():
        raise RuntimeError(f"数据库不存在：{path}，先跑 python server/build_db.py --seed")
    # check_same_thread=False：FastAPI 把同步依赖丢线程池执行，而 async 路由跑在
    # 事件循环线程，连接可能跨线程使用。Python 的 sqlite3 内部有锁，且我们每请求
    # 一个连接、不共享，所以关掉这个检查是安全的；不关会直接抛 ProgrammingError。
    con = sqlite3.connect(path, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def get_db() -> Iterator[sqlite3.Connection]:
    con = connect()
    try:
        yield con
    finally:
        con.close()
