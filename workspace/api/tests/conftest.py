"""既有单测夹具：sqlite 临时库 + FastAPI TestClient（不依赖 PostgreSQL / nginx）。"""
import os
import sys
from pathlib import Path

import pytest

API_ROOT = Path(__file__).resolve().parent.parent
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))


@pytest.fixture(scope="session")
def client(tmp_path_factory):
    db_file = tmp_path_factory.mktemp("unit") / "shoplite_unit.db"
    # 单测永远跑在临时 sqlite 库上，不能碰 api/data/ 下的开发库
    os.environ["DATABASE_URL"] = f"sqlite+pysqlite:///{db_file}"
    os.environ["DB_URL"] = os.environ["DATABASE_URL"]

    from fastapi.testclient import TestClient

    from shoplite.db import Base, SessionLocal, engine
    from shoplite.main import app
    from shoplite.models import Category, Product

    Base.metadata.create_all(engine)

    with SessionLocal() as session:
        audio = Category(id=1, slug="audio", name="音频数码")
        office = Category(id=2, slug="office", name="办公文具")
        session.add_all([audio, office])
        session.flush()
        session.add_all(
            [
                Product(id=1, sku="SL-T01", name="测试降噪耳机", description="单测用", category_id=1,
                        price_cents=1000, stock=10, is_active=True),
                Product(id=2, sku="SL-T02", name="测试桌面支架", description="单测用", category_id=2,
                        price_cents=500, stock=0, is_active=True),
                Product(id=3, sku="SL-T03", name="测试下架商品", description="单测用", category_id=2,
                        price_cents=900, stock=5, is_active=False),
            ]
        )
        session.commit()

    with TestClient(app) as test_client:
        yield test_client