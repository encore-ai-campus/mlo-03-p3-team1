# product 서비스만 실행하는 앱입니다. backend/에서 uvicorn services.product.main:app 으로 로컬에서 확인합니다.
from starlette.middleware.gzip import GZipMiddleware

from common.app_factory import create_app

from .router import router

app = create_app(router)
app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=3)
