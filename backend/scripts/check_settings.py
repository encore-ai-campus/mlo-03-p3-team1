"""서비스를 재시작하기 전에 .env의 숫자 설정을 확인한다. 잘못된 설정 이름과 이유를 알리고 실패한다.

    python -m scripts.check_settings
"""
import sys
from pathlib import Path

from dotenv import load_dotenv

from common.core.config import admin_session_seconds, get_settings


def main():
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    try:
        get_settings()
        admin_session_seconds()
    except ValueError as error:
        sys.exit(f"설정 오류: {error}")
    print("설정 확인 완료")


if __name__ == "__main__":
    main()
