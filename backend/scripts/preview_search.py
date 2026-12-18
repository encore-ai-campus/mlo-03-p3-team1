"""Serve the built storefront and read-only search on localhost only."""
import argparse
from pathlib import Path
import sqlite3

import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from sqlalchemy import create_engine

from app.api.user.products import router
from app.core.exceptions import register_exception_handlers
from app.database.dependencies import get_db_engine


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("database", type=Path)
    args = parser.parse_args()
    uri = args.database.resolve(strict=True).as_uri() + "?mode=ro"
    engine = create_engine("sqlite://", creator=lambda: sqlite3.connect(
        uri, uri=True, check_same_thread=False
    ))
    app = FastAPI()
    register_exception_handlers(app)
    app.dependency_overrides[get_db_engine] = lambda: engine
    app.include_router(router, prefix="/api/v1/user/products")
    dist = Path(__file__).resolve().parents[2] / "frontend" / "dist_user"
    app.mount("/", StaticFiles(directory=dist, html=True))
    uvicorn.run(app, host="127.0.0.1", port=49321)


if __name__ == "__main__":
    main()
