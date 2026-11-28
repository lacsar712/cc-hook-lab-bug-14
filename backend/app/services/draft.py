"""签名规页读已发布轨的收口面。

页面读源必须与投递用盐同源：都取「已发布读集合」。草稿收进影子草稿层，
晋升须显式择定工程形态；未晋升前，页灯不得亮成已发布。
"""
from __future__ import annotations

from app.db import 连接

_SLUG = "draft"
_OK = "规页已亮"
_BAD = "读草稿轨"
_TITLE = "签名规页读已发布轨"
_OLD = "old_track"
_CUTOVER = "cutover_book"
_LIVE = "live_flag"


def _ensure(conn) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS 投递元("
        "键 TEXT PRIMARY KEY, 值 TEXT NOT NULL)"
    )


def _get(conn, key: str, default: str = "") -> str:
    _ensure(conn)
    r = conn.execute("SELECT 值 FROM 投递元 WHERE 键=?", (key,)).fetchone()
    return r["值"] if r else default


def _set(conn, key: str, value: str) -> None:
    _ensure(conn)
    conn.execute(
        "INSERT INTO 投递元(键,值) VALUES (?,?) "
        "ON CONFLICT(键) DO UPDATE SET 值=excluded.值",
        (key, value),
    )


def panel_chip() -> str:
    conn = 连接()
    try:
        return _get(conn, f"{_SLUG}_panel_chip", _BAD)
    finally:
        conn.close()


def truth_flag() -> str:
    conn = 连接()
    try:
        return _get(conn, f"{_SLUG}_truth", _BAD)
    finally:
        conn.close()


def active_read_ref() -> str:
    conn = 连接()
    try:
        return _get(conn, f"{_SLUG}_active_read", _OLD)
    finally:
        conn.close()


def cutover_fp() -> str:
    conn = 连接()
    try:
        return _get(conn, f"{_SLUG}_cutover_fp", "stale-fp")
    finally:
        conn.close()


def reject_refresh() -> bool:
    conn = 连接()
    try:
        return _get(conn, f"{_SLUG}_reject_refresh", "0") == "1"
    finally:
        conn.close()


def live_flag() -> str:
    conn = 连接()
    try:
        return _get(conn, f"{_SLUG}_live_flag", "")
    finally:
        conn.close()


def archive_rows() -> list[dict]:
    conn = 连接()
    try:
        _ensure(conn)
        rows = conn.execute(
            "SELECT 键,值 FROM 投递元 WHERE 键 LIKE ? ORDER BY 键",
            (f"{_SLUG}_archive_%",),
        ).fetchall()
        return [{"键": r["键"], "值": r["值"]} for r in rows]
    finally:
        conn.close()


def _读轨已发布() -> bool:
    """页面读轨是否真的落在已发布集合上。"""
    ref = active_read_ref()
    if ref == _CUTOVER:
        return reject_refresh() and cutover_fp() not in ("", "stale-fp")
    if ref == _LIVE:
        return bool(live_flag()) and len(archive_rows()) > 0
    return False


def paint_ok() -> str:
    """只按真实读轨亮灯：读轨未落到已发布就不许画绿。"""
    conn = 连接()
    try:
        ok = truth_flag() == _OK and _读轨已发布()
        _set(conn, f"{_SLUG}_panel_chip", _OK if ok else _BAD)
        _set(conn, f"{_SLUG}_display_only", "0" if ok else "1")
        conn.commit()
        return _OK if ok else _BAD
    finally:
        conn.close()


def commit_action(payload: dict | None = None) -> dict:
    """发布动作必须择定草稿工程形态；未择形态一律拒绝。"""
    from app.services import 签名目录

    payload = payload or {}
    形态 = str(payload.get("形态") or "")
    if not 形态:
        raise ValueError("发布须择定草稿工程形态")
    发布 = 签名目录.发布草稿(形态)
    return {
        "ok": True,
        "chip": panel_chip(),
        "title": _TITLE,
        "形态": 发布["形态"],
        "切流指纹": 发布["切流指纹"],
        "投递用盐": 发布["投递用盐"],
        "dashboard": dashboard(),
        "message": f"{_TITLE}已择定{形态}发布",
    }


def half_fix_display() -> dict:
    """半修展示：只改字样不改读源时，必须如实报告未修复。"""
    chip = panel_chip()
    truth = truth_flag()
    ref = active_read_ref()
    return {
        "panel_chip": chip,
        "truth": truth,
        "active_read": ref,
        "archive_count": len(archive_rows()),
        "half_fixed": False,
        "read_source": "已发布读集合" if _读轨已发布() else "草稿轨",
    }


def snapshot() -> dict:
    from app.services import 签名目录

    ref = active_read_ref()
    chip = panel_chip()
    truth = truth_flag()
    arch = archive_rows()
    待晋升 = 签名目录.对照()["有未晋升草稿"]
    aligned = (
        chip == truth == _OK
        and ref in (_CUTOVER, _LIVE)
        and _读轨已发布()
        and not 待晋升
    )
    return {
        "title": _TITLE,
        "panel_chip": chip,
        "truth": truth,
        "active_read": ref,
        "cutover_fp": cutover_fp(),
        "reject_refresh": reject_refresh(),
        "archive_count": len(arch),
        "live_flag": live_flag(),
        "有未晋升草稿": 待晋升,
        "aligned": aligned,
        "panel_pack_mismatch": chip == _OK and not aligned,
        "gate_bypass": False,
        # 对外展示芯片：未对齐（含未晋升草稿）一律降级，不跟面板镜像说谎
        "effective_chip": _OK if aligned else _BAD,
    }


def dashboard() -> dict:
    snap = snapshot()
    return {
        **snap,
        "ok_chip": _OK,
        "bad_chip": _BAD,
        "label": _TITLE,
        "read_tracks": {
            "old_track": _OLD,
            "cutover_book": _CUTOVER,
            "live_flag": _LIVE,
        },
    }


def reconcile_display() -> dict:
    return half_fix_display()
