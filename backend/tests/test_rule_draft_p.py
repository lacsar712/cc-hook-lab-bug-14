"""签名规读到草稿轨 · 复现册（p）。

用夹具造出一份未晋升草稿盐，再打开规页：
规页的展示盐必须与投递用盐同源，取已发布盐；草稿盐只许留在草稿层。

环境隔离：必须先跑 setup_module 落好本次模块的库路径，再导入 app.db；
否则会与先导入的其他测试模块共用同一 SQLite 文件，互相污染。
"""
import json
import os
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix='rule_draft_p_')
_prev = os.environ.get('数据目录')
os.environ['数据目录'] = _tmp
os.environ['夹具目录'] = str(Path(__file__).resolve().parents[2] / 'fixtures')

from app import seed   # noqa: E402
from app.db import 连接   # noqa: E402
from app.services import 签名目录   # noqa: E402

_夹具 = Path(__file__).resolve().parents[2] / 'fixtures' / '未晋升草稿盐样例.json'


def teardown_module():
    if _prev is None:
        os.environ.pop('数据目录', None)
    else:
        os.environ['数据目录'] = _prev


def setup_module():
    seed.初始化库()


def _灌未晋升草稿盐():
    body = json.loads(_夹具.read_text(encoding='utf-8'))
    conn = 连接()
    try:
        for k, v in body['已发布'].items():
            conn.execute(
                "INSERT INTO 签名规(键,值) VALUES (?,?) "
                "ON CONFLICT(键) DO UPDATE SET 值=excluded.值",
                (k, v),
            )
        for k, v in body['草稿'].items():
            conn.execute(
                "INSERT INTO 签名规(键,值) VALUES (?,?) "
                "ON CONFLICT(键) DO UPDATE SET 值=excluded.值",
                ('草稿' + k, v),
            )
        conn.commit()
    finally:
        conn.close()


def test_复现_规页读已发布盐而不是草稿盐():
    _灌未晋升草稿盐()
    page = 签名目录.规页()
    assert page['盐'] == 'PUBLISHED-SALT-2026', f"规页读到了草稿盐：{page['盐']!r}"
    assert page['投递用盐'] == 'PUBLISHED-SALT-2026'
    assert 签名目录.投递用盐() == 'PUBLISHED-SALT-2026'
    assert page['草稿']['盐'] == 'DRAFT-SALT-2026', "未晋升草稿不得从草稿层消失"
    assert page['有未晋升草稿'] is True


def test_跨表_影子草稿不得混进正式用盐():
    conn = 连接()
    try:
        rows = {r['键']: r['值'] for r in conn.execute("SELECT 键,值 FROM 签名规").fetchall()}
    finally:
        conn.close()
    assert rows['盐'] == 'PUBLISHED-SALT-2026'
    assert rows['草稿盐'] == 'DRAFT-SALT-2026'
    assert 签名目录.签名规()['盐'] == 'PUBLISHED-SALT-2026'
    assert 签名目录.签名规()['最大重试'] == '3'
