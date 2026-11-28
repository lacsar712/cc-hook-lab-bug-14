"""签名规读到草稿轨 · 争用册（r）。

两名同时保存草稿：无互斥就会互相覆盖、静默成功。
这里起并发脚本，要求恰好一笔成功、另一笔显式冲突，且草稿修订只前进一格。
"""
import os
import tempfile
import threading
from pathlib import Path

import pytest

_tmp = tempfile.mkdtemp(prefix='rule_draft_r_')
_prev = os.environ.get('数据目录')
os.environ['数据目录'] = _tmp
os.environ['夹具目录'] = str(Path(__file__).resolve().parents[2] / 'fixtures')

from app import seed
from app.db import 连接
from app.services import 签名目录


def teardown_module():
    if _prev is None:
        os.environ.pop('数据目录', None)
    else:
        os.environ['数据目录'] = _prev


def setup_module():
    seed.初始化库()


def test_争用两笔保存草稿不静默互相覆盖():
    rev0 = 签名目录.草稿()['修订']
    barrier = threading.Barrier(2)
    out = []

    def 保存(i):
        barrier.wait()
        try:
            r = 签名目录.保存草稿({'盐': f'争用-{i}'}, 期望修订=rev0)
            out.append(('ok', r['修订']))
        except 签名目录.草稿冲突 as e:
            out.append(('冲突', str(e)))
        except Exception as e:  # 其它异常也要显式，不得静默
            out.append(('异常', repr(e)))

    ts = [threading.Thread(target=保存, args=(i,)) for i in (0, 1)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()

    assert sum(1 for k, _ in out if k == 'ok') == 1, out
    assert sum(1 for k, _ in out if k == '冲突') == 1, out

    d = 签名目录.草稿()
    assert d['盐'] in ('争用-0', '争用-1'), '两笔草稿互相覆盖成了混合体'
    assert d['修订'] == rev0 + 1
    # 草稿没有流进投递用盐
    assert 签名目录.投递用盐() != d['盐'] or 签名目录.对照()['草稿用于签名'] is False


def test_争用不同键并入不互相覆盖():
    rev0 = 签名目录.草稿()['修订']
    barrier = threading.Barrier(2)
    out = []

    def 保存(值):
        barrier.wait()
        try:
            签名目录.保存草稿(值, 期望修订=rev0)
            out.append('ok')
        except 签名目录.草稿冲突:
            out.append('冲突')

    a = threading.Thread(target=保存, args=({'最大重试': '9'},))
    b = threading.Thread(target=保存, args=({'超时秒': '8'},))
    a.start(); b.start(); a.join(); b.join()

    # 文档级修订互斥：只允许一笔落地，另一笔必须显式冲突而不是静默覆盖
    assert sorted(out) == ['ok', '冲突'], out
    d = 签名目录.草稿()
    lands = [d.get('最大重试') == '9', d.get('超时秒') == '8']
    assert sum(lands) == 1, d
    assert d['修订'] == rev0 + 1
