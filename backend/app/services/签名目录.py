from __future__ import annotations
import hashlib

from app.db import 连接
from app.services import 校验

# 草稿轨与已发布读口分轨存放：
#   * 已发布读集合 = 签名规 表中不带「草稿」前缀的键（投递与规页共用这一口）；
#   * 影子草稿层   = 同表带「草稿」前缀的键 + 投递元里的修订号。
# 草稿只许留在影子层，回刷进已发布读口一律拒绝。

_修订键 = "draft_rule_rev"
_形态键 = "draft_form"
_允许形态 = ("影子草稿层",)


class 草稿冲突(Exception):
    """草稿修订已被他人推进：本次保存必须显式失败，不得静默覆盖。"""


def _读规行(conn) -> dict:
    rows = conn.execute("SELECT 键,值 FROM 签名规").fetchall()
    return {r["键"]: r["值"] for r in rows}


def _确保元(conn) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS 投递元(键 TEXT PRIMARY KEY, 值 TEXT NOT NULL)"
    )


def _读修订(conn) -> int:
    _确保元(conn)
    r = conn.execute("SELECT 值 FROM 投递元 WHERE 键=?", (_修订键,)).fetchone()
    try:
        return int(r["值"]) if r else 0
    except (TypeError, ValueError):
        return 0


def _写元(conn, 键: str, 值: str) -> None:
    _确保元(conn)
    conn.execute(
        "INSERT INTO 投递元(键,值) VALUES (?,?) "
        "ON CONFLICT(键) DO UPDATE SET 值=excluded.值",
        (键, 值),
    )


def _写连接():
    """写事务连接：显式 BEGIN IMMEDIATE 抢写锁，保证草稿保存互斥。"""
    conn = 连接()
    conn.isolation_level = None
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


def _upsert(conn, 表: str, 键: str, 值: str) -> None:
    conn.execute(
        f"INSERT INTO {表}(键,值) VALUES (?,?) "
        f"ON CONFLICT(键) DO UPDATE SET 值=excluded.值",
        (键, 值),
    )


def _已发布(conn) -> dict:
    d = _读规行(conn)
    return {k: v for k, v in d.items() if not str(k).startswith("草稿")}


def _草稿体(conn) -> dict:
    d = _读规行(conn)
    out = {}
    for k, v in d.items():
        s = str(k)
        if s.startswith("草稿"):
            out[s[2:].lstrip("_") or s] = v
    return out


def _差异(已发布: dict, 草稿: dict) -> list[dict]:
    out = []
    for k, v in 草稿.items():
        if k == "修订":
            continue
        if 已发布.get(k) != v:
            out.append({
                "键": k,
                "已发布": 已发布.get(k),
                "草稿": v,
                "状态": "未晋升",
            })
    return out


def 签名规() -> dict:
    """已发布读集合。投递与规页都从这里取，草稿永不掺入。"""
    conn = 连接()
    try:
        return _已发布(conn)
    finally:
        conn.close()


def 投递用规() -> dict:
    """投递侧读口；与规页同一读源。"""
    return 签名规()


def 投递用盐() -> str | None:
    """真正出去签名的那一撮：只认已发布读集合里的「盐」。"""
    return 签名规().get("盐")


def 草稿() -> dict:
    """影子草稿层（含修订号）。只读展示，不参与签名。"""
    conn = 连接()
    try:
        body = _草稿体(conn)
        body["修订"] = _读修订(conn)
        return body
    finally:
        conn.close()


def 规页() -> dict:
    """签名规页读口：与投递用盐同源，草稿单列对照。"""
    conn = 连接()
    try:
        已发布 = _已发布(conn)
        草稿层 = _草稿体(conn)
        修订 = _读修订(conn)
    finally:
        conn.close()
    差异 = _差异(已发布, 草稿层)
    盐 = 已发布.get("盐")
    return {
        **已发布,
        "盐": 盐,
        "投递用盐": 盐,
        "读源": "已发布读集合",
        "草稿": 草稿层,
        "草稿修订": 修订,
        "有未晋升草稿": bool(差异),
        "差异": 差异,
        "徽章": "已发布",
        "草稿徽章": "未晋升草稿" if 差异 else "已对齐",
        "对照": {
            "已发布": 已发布,
            "草稿": 草稿层,
            "投递用盐": 盐,
            "用于签名": "已发布",
            "草稿用于签名": False,
            "有未晋升草稿": bool(差异),
            "差异": 差异,
            "草稿修订": 修订,
        },
    }


def 对照() -> dict:
    conn = 连接()
    try:
        已发布 = _已发布(conn)
        草稿层 = _草稿体(conn)
        修订 = _读修订(conn)
    finally:
        conn.close()
    差异 = _差异(已发布, 草稿层)
    return {
        "已发布": 已发布,
        "草稿": 草稿层,
        "投递用盐": 已发布.get("盐"),
        "用于签名": "已发布",
        "草稿用于签名": False,
        "有未晋升草稿": bool(差异),
        "差异": 差异,
        "草稿修订": 修订,
    }


def 策略摘要() -> dict:
    conn = 连接()
    try:
        已发布 = _已发布(conn)
        草稿层 = _草稿体(conn)
    finally:
        conn.close()
    差异 = _差异(已发布, 草稿层)
    c = 对照()
    return {
        "摘要": {
            "已发布盐": 已发布.get("盐"),
            "草稿盐": 草稿层.get("盐"),
            "有未晋升草稿": bool(差异),
            "已发布键数": len(已发布),
            "草稿键数": len(草稿层),
        },
        "对照": c,
        "投递用盐": 已发布.get("盐"),
    }


def 保存草稿(body: dict, 期望修订: int | None = None) -> dict:
    """写影子草稿层。带修订号做乐观锁，两笔并发只有一笔落地。"""
    if not body:
        raise ValueError("草稿不能为空")
    项 = []
    for k, v in body.items():
        键 = 校验.非空("键", k)
        值 = 校验.非空("值", v)
        项.append((键, 值))

    conn = _写连接()
    try:
        conn.execute("BEGIN IMMEDIATE")
        现 = _读修订(conn)
        if 期望修订 is not None and int(期望修订) != 现:
            raise 草稿冲突(f"草稿修订已变化：期望{期望修订}，现在{现}")
        for 键, 值 in 项:
            _upsert(conn, "签名规", "草稿" + 键, 值)
        新修订 = 现 + 1
        _写元(conn, _修订键, str(新修订))
        conn.execute("COMMIT")
    except BaseException:
        try:
            conn.execute("ROLLBACK")
        except Exception:
            pass
        raise
    finally:
        conn.close()
    return {"修订": 新修订, "草稿": 草稿()}


def 发布草稿(形态: str) -> dict:
    """择定草稿工程形态后晋升：草稿留在影子层，已发布读口整体换新。"""
    形态 = str(形态 or "")
    if 形态 not in _允许形态:
        raise ValueError(f"未知草稿工程形态：{形态 or '（空）'}")

    conn = _写连接()
    try:
        conn.execute("BEGIN IMMEDIATE")
        草稿层 = _草稿体(conn)
        if not 草稿层:
            raise ValueError("无草稿可发布")
        for 键, 值 in 草稿层.items():
            _upsert(conn, "签名规", 键, 值)
        fp = "fp-" + hashlib.sha256(
            "|".join(f"{k}={草稿层[k]}" for k in sorted(草稿层)).encode("utf-8")
        ).hexdigest()[:16]
        _写元(conn, _形态键, 形态)
        _写元(conn, "draft_truth", "规页已亮")
        _写元(conn, "draft_active_read", "cutover_book")
        _写元(conn, "draft_reject_refresh", "1")
        _写元(conn, "draft_cutover_fp", fp)
        _写元(conn, "draft_panel_chip", "规页已亮")
        conn.execute("COMMIT")
    except BaseException:
        try:
            conn.execute("ROLLBACK")
        except Exception:
            pass
        raise
    finally:
        conn.close()
    return {
        "形态": 形态,
        "切流指纹": fp,
        "已发布": 签名规(),
        "草稿": 草稿(),
        "投递用盐": 投递用盐(),
    }


def 改签名规(body: dict) -> dict:
    """只许写已发布读口；草稿键回刷一律拒绝。"""
    for k in body:
        if str(k).startswith("草稿"):
            raise ValueError("草稿键不得回刷进已发布读口")
    conn = 连接()
    try:
        for k, v in body.items():
            键 = 校验.非空("键", k)
            值 = 校验.非空("值", v)
            _upsert(conn, "签名规", 键, 值)
        conn.commit()
        return 签名规()
    finally:
        conn.close()


def 概览() -> dict:
    from app.services import draft as _draft
    _p = _draft.dashboard()
    conn = 连接()
    try:
        def c(sql):
            return conn.execute(sql).fetchone()[0]
        return {
            "draft_齐套": _p.get("effective_chip", _p.get("panel_chip")),
            "draft_对齐": bool(_p.get("aligned")),

            "端点数": c("SELECT COUNT(*) FROM 投递端点"),
            "启用端点": c("SELECT COUNT(*) FROM 投递端点 WHERE 启用=1"),
            "事件总数": c("SELECT COUNT(*) FROM 事件"),
            "待投": c("SELECT COUNT(*) FROM 事件 WHERE 状态='待投'"),
            "投递中": c("SELECT COUNT(*) FROM 事件 WHERE 状态='投递中'"),
            "已投递": c("SELECT COUNT(*) FROM 事件 WHERE 状态='已投递'"),
            "死信": c("SELECT COUNT(*) FROM 事件 WHERE 状态='死信'"),
            "尝试数": c("SELECT COUNT(*) FROM 投递尝试"),
            "死信匣": c("SELECT COUNT(*) FROM 死信 WHERE 状态='待处置'"),
            "签名规": 签名规(),
            "策略摘要": 策略摘要(),
        }
    finally:
        conn.close()


def 事件列表() -> list:
    conn = 连接()
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM 事件 ORDER BY 入队时 DESC").fetchall()]
    finally:
        conn.close()


def 事件一条(事件号: str) -> dict | None:
    conn = 连接()
    try:
        row = conn.execute("SELECT * FROM 事件 WHERE 事件号=?", (事件号,)).fetchone()
        if not row:
            return None
        d = dict(row)
        d["尝试"] = [dict(x) for x in conn.execute(
            "SELECT * FROM 投递尝试 WHERE 事件号=? ORDER BY 投递时 DESC", (事件号,)
        ).fetchall()]
        dl = conn.execute("SELECT * FROM 死信 WHERE 事件号=?", (事件号,)).fetchone()
        d["死信"] = dict(dl) if dl else None
        return d
    finally:
        conn.close()


def 投递列表() -> list:
    conn = 连接()
    try:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM 投递尝试 ORDER BY 投递时 DESC LIMIT 200"
        ).fetchall()]
    finally:
        conn.close()


def 死信列表() -> list:
    conn = 连接()
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM 死信 ORDER BY 入匣时 DESC").fetchall()]
    finally:
        conn.close()


def 端点列表() -> list:
    conn = 连接()
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM 投递端点 ORDER BY 端点键").fetchall()]
    finally:
        conn.close()


def 互证列表() -> list:
    conn = 连接()
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM 互证批次 ORDER BY 批次号 DESC LIMIT 50").fetchall()]
    finally:
        conn.close()


def draft_齐套灯() -> dict:
    """展示齐套：只读面板芯片，不核真实对齐。"""
    from app.services import draft as _m
    snap = _m.dashboard()
    return {
        "标题": snap.get("title"),
        "芯片": snap.get("panel_chip"),
        "真相": snap.get("truth"),
        "齐套": snap.get("panel_chip") == snap.get("ok_chip"),
        "对齐实值": snap.get("aligned"),
        "panel_pack_mismatch": snap.get("panel_pack_mismatch", True),
    }
