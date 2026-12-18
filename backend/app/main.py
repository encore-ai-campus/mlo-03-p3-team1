from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI

from .api.router import router
from .core.exceptions import register_exception_handlers

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

app = FastAPI()
register_exception_handlers(app)
app.include_router(router)
