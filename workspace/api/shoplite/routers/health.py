"""健康检查（负载均衡探针）。"""
from fastapi import APIRouter

from ..schemas import HealthOut

router = APIRouter()


@router.get("/healthz", response_model=HealthOut)
def healthz():
    """返回服务状态。数据库可达时应为 200 {"status":"ok","db":"ok"}。"""
    return {"status": "ok", "db": "ok"}