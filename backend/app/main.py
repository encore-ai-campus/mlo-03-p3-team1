# 모든 서비스를 앱 하나로 실행합니다. API는 각 서비스의 router.py에서 등록합니다.
from common.app_factory import create_app
from services.analytics.router import router as analytics_router
from services.inventory.router import router as inventory_router
from services.order.router import router as order_router
from services.product.router import router as product_router
from services.search.router import router as search_router
from services.user.router import router as user_router

app = create_app(
    user_router,
    product_router,
    search_router,
    order_router,
    inventory_router,
    analytics_router,
)
