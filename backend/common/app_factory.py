# FastAPI 앱을 만드는 공통 함수입니다. 통합 앱(app.main)과 서비스별 앱(services.<이름>.main)이 함께 씁니다.
from pathlib import Path

from dotenv import load_dotenv
from fastapi import APIRouter, FastAPI

from .core.exceptions import register_exception_handlers
from .health import router as health_router


def create_app(*routers: APIRouter) -> FastAPI:
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    app = FastAPI()
    register_exception_handlers(app)
    for router in (health_router, *routers):
        app.include_router(router)
    return app
