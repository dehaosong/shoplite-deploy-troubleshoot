"""ShopLite API 配置：全部从环境变量读取（12-factor）。

生产默认值见 deploy/prod.env（由 ops/boot.sh 加载；调用方显式传入的环境变量优先）。
"""
import os
from pathlib import Path

API_ROOT = Path(__file__).resolve().parent.parent  # workspace/api/

APP_NAME = "ShopLite"
APP_VERSION = "2.3.0"

# 数据库连接串（例如 postgresql+psycopg://shoplite:shoplite@127.0.0.1:5432/shoplite）。
# 未配置时回退到本地 sqlite 文件——仅供本地开发/单测。
DEFAULT_DATABASE_URL = f"sqlite+pysqlite:///{API_ROOT / 'data' / 'shoplite.db'}"
DATABASE_URL = os.environ.get("DB_URL", DEFAULT_DATABASE_URL)

# 低库存阈值：上架商品 stock <= LOW_STOCK_THRESHOLD 计为低库存
LOW_STOCK_THRESHOLD = 5

# 下单限制
MAX_ORDER_ITEMS = 10
MAX_ITEM_QTY = 99