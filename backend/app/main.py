from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI

from .api.router import router

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

app = FastAPI()
app.include_router(router)
