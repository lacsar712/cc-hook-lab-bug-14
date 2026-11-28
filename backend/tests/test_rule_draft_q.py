"""签名规读到草稿轨 · 对照册（q）。

对照必须并列「已发布 / 草稿 / 投递用盐」三处；
草稿影子不得被标成正在用于签名。
发布须择定草稿工程形态，且草稿仍在、不得回刷进已发布读口。
"""
import json
import os
import tempfile
from pathlib import Path

import pytest

_tmp = tempfile.mkdtemp(prefix='rule_draft_q_')
_prev = os.environ.get('数据目录')
os.environ['数据目录'] = _tmp
os.environ['夹具目录'] = str(Path(__file__).resolve().parents[2] / 'fixtures')

from app import seed
from app.db import 连接
from app.services import 签名目录
from app.services import draft as draft_svc


def teardown_module():
    if _prev is None:
        os.environ.pop('数据目录', None)
    else:
        os.environ['数据目录'] = _prev


def setup_module():
    seed.初始化库()


def _写(键, 值):
    conn = 连接()
    try:
        conn.execute(
            "INSERT INTO 签名规(键,值) VALUES (?,?) "
            "ON CONFLICT(键) DO UPDATE SET 值=excluded.值",
            (键, 值),
        )
        conn.commit()
    finally:
        conn.close()


def _清空草稿():
    conn = 连接()
    try:
        conn.execute("DELETE FROM 签名规 WHERE 键 LIKE '草稿%'")
        conn.commit()
    finally:
        conn.close()


def test_对照并列草稿与已发布且不误标签名用盐():
    _清空草稿()
    _写('盐', '已发布-1')
    _写('草稿盐', '草稿-1')

    c = 签名目录.对照()
    assert c['已发布']['盐'] == '已发布-1'
    assert c['草稿']['盐'] == '草稿-1'
    assert c['投递用盐'] == '已发布-1'
    assert c['用于签名'] == '已发布'
    assert c['草稿用于签名'] is False, '草稿影子被误标成正在用于签名'
    assert c['有未晋升草稿'] is True
    assert any(d['键'] == '盐' for d in c['差异'])


def test_策略摘要三处分清():
    _清空草稿()
    _写('盐', '已发布-1')
    _写('草稿盐', '草稿-1')

    s = 签名目录.策略摘要()
    assert {'摘要', '对照', '投递用盐'} <= set(s)
    assert s['摘要']['已发布盐'] == '已发布-1'
    assert s['摘要']['草稿盐'] == '草稿-1'
    assert s['摘要']['有未晋升草稿'] is True
    assert s['投递用盐'] == '已发布-1'
    assert s['对照']['投递用盐'] == '已发布-1'
    # 规页 / 投递读口 / 签名查询都只落到已发布
    assert 签名目录.规页()['盐'] == '已发布-1'
    assert 签名目录.签名规()['盐'] == '已发布-1'


def test_发布择形态草稿仍在且不落投递读口():
    _清空草稿()
    _写('盐', '旧发布')

    签名目录.保存草稿({'盐': '新发布', '最大重试': '7'})
    assert 签名目录.投递用盐() == '旧发布', '未发布前投递用盐不得变成草稿'

    with pytest.raises(ValueError):
        签名目录.发布草稿('随便')

    签名目录.发布草稿('影子草稿层')
    assert 签名目录.规页()['盐'] == '新发布'
    assert 签名目录.签名规()['盐'] == '新发布'
    assert 签名目录.投递用盐() == '新发布'
    assert 签名目录.草稿()['盐'] == '新发布', '草稿还在'
    assert 签名目录.对照()['有未晋升草稿'] is False

    d = draft_svc.dashboard()
    assert d['aligned'] is True
    assert d['panel_pack_mismatch'] is False


def test_拒绝草稿回刷已发布读口():
    with pytest.raises(ValueError):
        签名目录.改签名规({'草稿盐': '回刷-x'})
    # 已发布读口没有变化
    assert '草稿盐' not in 签名目录.签名规()


def test_未发布前查询不得谎报对齐():
    """假绿分属签名目录查询与规页展示：未择形态发布前两处都得如实。"""
    from app.services import 说明

    _清空草稿()
    _写('盐', '旧发布')
    签名目录.保存草稿({'盐': '待晋升'})

    ov = 签名目录.概览()
    assert ov['draft_对齐'] is False
    cq = 说明.仓情()
    assert cq['draft_aligned'] is False
    assert cq['draft_chip'] != '规页已亮'
    assert 签名目录.对照()['草稿用于签名'] is False
