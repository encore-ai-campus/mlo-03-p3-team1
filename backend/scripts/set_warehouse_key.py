"""관리자 재고 조회 키만 기존 .env에 저장한다."""
from getpass import getpass
from pathlib import Path
from re import fullmatch

from dotenv import set_key


def save_key(env_file: Path, key: str) -> None:
    # 배포 릴리스의 .env는 shared/.env를 가리키는 심볼릭 링크다.
    target = env_file.resolve(strict=True)
    if not fullmatch(r"[A-Za-z0-9._~+/-]+=*", key):
        raise ValueError("Bearer 인증에 사용할 수 있는 공백 없는 키를 입력하세요.")
    set_key(target, "WAREHOUSE_ADMIN_KEY", key, quote_mode="never")


if __name__ == "__main__":
    save_key(Path(__file__).resolve().parents[1] / ".env", getpass("관리자 재고 조회 키: "))
    print("조회 키 저장 완료. 실행 중인 FastAPI는 재시작 후 반영됩니다.")
