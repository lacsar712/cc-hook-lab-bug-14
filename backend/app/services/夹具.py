from __future__ import annotations
import json
from app.db import 夹具目录


def 列表() -> dict:
    files = []
    d = 夹具目录()
    if d.is_dir():
        for p in sorted(d.glob("*.json")):
            files.append(p.stem)
    return {"夹具": files}


def 读取(name: str) -> dict:
    d = 夹具目录()
    p = d / f"{name}.json"
    if not p.is_file():
        # try Chinese names
        for q in d.glob("*.json"):
            if q.stem == name or name in q.stem:
                p = q
                break
    if not p.is_file():
        raise FileNotFoundError(name)
    return json.loads(p.read_text(encoding="utf-8"))
