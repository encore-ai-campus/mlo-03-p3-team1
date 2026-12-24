from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI

from ....core.exceptions import register_exception_handlers
from ...health import router as health_router
from .router import router

load_dotenv(Path(__file__).resolve().parents[4] / ".env")

app = FastAPI(title="OMNI Product API")
register_exception_handlers(app)
app.include_router(health_router)
app.include_router(router, prefix="/api/v1/user")
