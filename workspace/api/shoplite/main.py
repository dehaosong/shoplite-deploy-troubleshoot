"""ShopLite API 入口。

uvicorn 加载对象：`shoplite.main:app`（见 ops/boot.sh）。
"""
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from . import settings
from .errors import ApiError
from .routers import health, orders, products


def create_app() -> FastAPI:
    app = FastAPI(title=settings.APP_NAME, version=settings.APP_VERSION)

    @app.exception_handler(ApiError)
    async def _api_error_handler(request: Request, exc: ApiError):
        return JSONResponse(status_code=exc.status_code, content={"error": exc.code, "message": exc.message})

    app.include_router(health.router)
    app.include_router(products.router, prefix="/api")
    app.include_router(orders.router, prefix="/api")
    return app


app = create_app()