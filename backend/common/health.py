from pathlib import Path

from fastapi import APIRouter, Response

router = APIRouter()


def read_revision() -> str | None:
    """배포 스크립트가 릴리스 폴더에 남긴 커밋 번호. 로컬 실행처럼 파일이 없으면 None."""
    try:
        return (Path(__file__).resolve().parents[1] / "REVISION").read_text(encoding="utf-8").strip() or None
    except OSError:
        return None


# 파일이 아니라 실행 중인 버전을 알려 주도록 시작할 때 한 번만 읽는다.
REVISION = read_revision()


@router.get("/health")
async def health(response: Response):
    response.headers["X-Deployment-Test"] = "v1"
    return {"status": "ok", "revision": REVISION}
