"""관리자 계정을 만들고 관리한다. backend/에서 실행한다.

    python -m scripts.manage_admin add admin@example.com --name 홍길동
    python -m scripts.manage_admin password admin@example.com   # 비밀번호 변경, 모든 로그인 해제
    python -m scripts.manage_admin disable admin@example.com    # 사용 중지, 모든 로그인 해제
    python -m scripts.manage_admin enable admin@example.com
    python -m scripts.manage_admin unlock admin@example.com     # 15분 잠금 해제
    python -m scripts.manage_admin list

비밀번호는 화면에 보이지 않게 두 번 입력한다. 명령 기록에 남지 않도록 인자로는 받지 않는다.
"""
import argparse
import re
import string
import sys
from getpass import getpass

from argon2 import PasswordHasher
from dotenv import load_dotenv
from email_validator import EmailNotValidError, validate_email
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

END_SESSIONS = "DELETE FROM admin_sessions WHERE admin_id=(SELECT admin_id FROM admin_users WHERE email=:email)"


def check_password(value):
    if not 12 <= len(value) <= 128:
        raise ValueError("비밀번호는 12자 이상 128자 이하로 입력하세요.")
    if not (re.search(r"[A-Za-z]", value) and any(char in string.punctuation for char in value)):
        raise ValueError("비밀번호에 영문과 특수문자를 모두 포함하세요.")
    return value


def add(engine, email, name, password):
    try:
        email = validate_email(email, check_deliverability=False).normalized.lower()
    except EmailNotValidError:
        raise ValueError("이메일 형식을 확인하세요.") from None
    name = name.strip()
    if not 1 <= len(name) <= 50:
        raise ValueError("이름은 1자 이상 50자 이하로 입력하세요.")
    digest = PasswordHasher().hash(check_password(password))
    try:
        with engine.begin() as connection:
            connection.execute(text("INSERT INTO admin_users(email,name,password_hash) VALUES(:email,:name,:digest)"),
                               {"email": email, "name": name, "digest": digest})
    except IntegrityError:
        raise ValueError("이미 있는 관리자 이메일입니다.") from None


def _update(engine, email, change, end_sessions=False, **values):
    email = email.strip().lower()
    with engine.begin() as connection:
        if not connection.scalar(text("SELECT 1 FROM admin_users WHERE email=:email"), {"email": email}):
            raise ValueError("없는 관리자 이메일입니다.")
        connection.execute(text(f"UPDATE admin_users SET {change} WHERE email=:email"), {"email": email, **values})
        if end_sessions:
            connection.execute(text(END_SESSIONS), {"email": email})


def set_password(engine, email, password):
    _update(engine, email, "password_hash=:digest, failed_count=0, locked_until=0", end_sessions=True,
            digest=PasswordHasher().hash(check_password(password)))


def disable(engine, email):
    _update(engine, email, "is_active=0", end_sessions=True)


def enable(engine, email):
    _update(engine, email, "is_active=1, failed_count=0, locked_until=0")


def unlock(engine, email):
    _update(engine, email, "failed_count=0, locked_until=0")


def accounts(engine):
    with engine.connect() as connection:
        return connection.execute(text("""
            SELECT email, name, is_active, locked_until>UNIX_TIMESTAMP() AS locked FROM admin_users ORDER BY admin_id
        """)).all()


def ask_password():
    value = getpass("비밀번호: ")
    if value != getpass("비밀번호 확인: "):
        raise ValueError("두 비밀번호가 다릅니다.")
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("add", "password", "disable", "enable", "unlock"):
        command = commands.add_parser(name)
        command.add_argument("email")
        if name == "add":
            command.add_argument("--name", required=True, help="화면에 표시할 관리자 이름")
    commands.add_parser("list")
    args = parser.parse_args()

    from common.database.connection import get_engine
    load_dotenv()
    engine = get_engine()
    try:
        if args.command == "list":
            for row in accounts(engine):
                print(row.email, row.name, "사용 중지" if not row.is_active else "잠김" if row.locked else "사용 중")
            return
        if args.command == "add":
            add(engine, args.email, args.name, ask_password())
        elif args.command == "password":
            set_password(engine, args.email, ask_password())
        else:
            {"disable": disable, "enable": enable, "unlock": unlock}[args.command](engine, args.email)
    except ValueError as error:
        sys.exit(str(error))
    print("완료했습니다.")


if __name__ == "__main__":
    main()
