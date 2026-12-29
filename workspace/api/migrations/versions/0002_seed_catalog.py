"""seed catalog: 6 categories + 18 products（固定数据，可重复校验）

Revision ID: 0002_seed_catalog
Revises: 0001_init
Create Date: 2026-12-18 09:45:00
"""
from alembic import op
import sqlalchemy as sa

revision = "0002_seed_catalog"
down_revision = "0001_init"
branch_labels = None
depends_on = None

SEED_TIME = "2026-12-01 08:00:00+00:00"

categories_table = sa.table(
    "categories",
    sa.column("id", sa.Integer),
    sa.column("slug", sa.String),
    sa.column("name", sa.String),
)

products_table = sa.table(
    "products",
    sa.column("id", sa.Integer),
    sa.column("sku", sa.String),
    sa.column("name", sa.String),
    sa.column("description", sa.Text),
    sa.column("category_id", sa.Integer),
    sa.column("price_cents", sa.Integer),
    sa.column("stock", sa.Integer),
    sa.column("is_active", sa.Boolean),
    sa.column("created_at", sa.DateTime(timezone=True)),
)

CATEGORIES = [
    {"id": 1, "slug": "audio", "name": "音频数码"},
    {"id": 2, "slug": "phone", "name": "手机配件"},
    {"id": 3, "slug": "home", "name": "家居生活"},
    {"id": 4, "slug": "kitchen", "name": "厨房电器"},
    {"id": 5, "slug": "outdoor", "name": "户外运动"},
    {"id": 6, "slug": "office", "name": "办公文具"},
]

PRODUCTS = [
    (1, "SL-A01", "蓝牙降噪耳机 Pro", "主动降噪，40 小时续航，支持双设备连接。", 1, 39900, 24, True),
    (2, "SL-A02", "便携蓝牙音箱 Mini", "IPX5 防泼水，12 小时续航，挂绳设计。", 1, 12900, 40, True),
    (3, "SL-A03", "有线入耳式耳机", "3.5mm 接口，带线控麦克风。", 1, 4900, 60, True),
    (4, "SL-P01", "65W 氮化镓快充头", "双 Type-C 输出，折叠插脚。", 2, 8900, 35, True),
    (5, "SL-P02", "磁吸无线充电宝 10000mAh", "磁吸对位，支持 20W 有线快充。", 2, 15900, 18, True),
    (6, "SL-P03", "Type-C 编织数据线 1.5m", "60W 快充，尼龙编织线身。", 2, 2900, 120, True),
    (7, "SL-H01", "香薰加湿器 300ml", "超声波雾化，暖光夜灯，缺水断电。", 3, 11900, 15, True),
    (8, "SL-H02", "记忆棉护颈枕", "慢回弹记忆棉，可拆洗枕套。", 3, 9900, 22, True),
    (9, "SL-H03", "折叠收纳箱 60L", "可折叠，双侧扣手，承重 20kg。", 3, 5900, 4, True),
    (10, "SL-K01", "多功能空气炸锅 5L", "触控面板，预置 8 种菜单。", 4, 29900, 12, True),
    (11, "SL-K02", "手冲咖啡壶套装", "耐热玻璃分享壶 + 滤杯 + 滤纸。", 4, 18900, 5, True),
    (12, "SL-K03", "电动磨豆机", "40 档研磨粗细可调，不锈钢锥刀。", 4, 22900, 9, True),
    (13, "SL-O01", "轻量徒步登山杖（一对）", "三节伸缩，铝合金杖身，减震手柄。", 5, 13900, 30, True),
    (14, "SL-O02", "20L 防泼水日背包", "轻量防泼水面料，独立电脑仓。", 5, 19900, 14, True),
    (15, "SL-O03", "便携折叠露营椅", "铝合金支架，收纳后 1.2kg。", 5, 16900, 26, True),
    (16, "SL-F01", "A5 硬壳笔记本", "192 页 100g 道林纸，可平摊。", 6, 2500, 200, True),
    (17, "SL-F02", "中性笔 0.5mm 12 支装", "速干墨水，磨砂笔杆。", 6, 1500, 4, True),
    (18, "SL-F03", "桌面升降支架", "新款上市前停售（已下架）。", 6, 9900, 0, False),
]


def upgrade() -> None:
    op.bulk_insert(categories_table, CATEGORIES)
    op.bulk_insert(
        products_table,
        [
            {
                "id": pid,
                "sku": sku,
                "name": name,
                "description": desc,
                "category_id": category_id,
                "price_cents": price,
                "stock": stock,
                "is_active": is_active,
                "created_at": SEED_TIME,
            }
            for (pid, sku, name, desc, category_id, price, stock, is_active) in PRODUCTS
        ],
    )
    # 种子数据写了显式 id：把 PostgreSQL 的自增序列拨到当前最大值，后续 INSERT 才不会撞主键
    if op.get_bind().dialect.name == "postgresql":
        op.execute("SELECT setval(pg_get_serial_sequence('categories', 'id'), (SELECT MAX(id) FROM categories))")
        op.execute("SELECT setval(pg_get_serial_sequence('products', 'id'), (SELECT MAX(id) FROM products))")


def downgrade() -> None:
    op.execute(sa.text("DELETE FROM products WHERE sku LIKE 'SL-%'"))
    op.execute(sa.text("DELETE FROM categories WHERE slug IN ('audio','phone','home','kitchen','outdoor','office')"))