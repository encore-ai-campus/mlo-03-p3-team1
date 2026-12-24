from common.app_factory import create_app

from .api.router import router

app = create_app(router)
