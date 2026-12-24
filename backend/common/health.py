from fastapi import APIRouter, Response

router = APIRouter()


@router.get("/health")
async def health(response: Response):
    response.headers["X-Deployment-Test"] = "v1"
    return {"status": "ok"}
