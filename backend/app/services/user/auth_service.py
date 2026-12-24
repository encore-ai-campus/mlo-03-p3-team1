from argon2 import PasswordHasher
from sqlalchemy import Engine
from sqlalchemy.exc import IntegrityError

from common.core.exceptions import ConflictException
from ...repositories.user_repository import insert_customer
from ...schemas.user.auth import SignupRequest

hasher = PasswordHasher()


def signup(engine: Engine, body: SignupRequest) -> None:
    email = str(body.email).lower()
    digest = hasher.hash(body.password.get_secret_value())
    try:
        with engine.begin() as connection:
            insert_customer(connection, email, digest)
    except IntegrityError as exc:
        if exc.orig.args[0] == 1062 or getattr(exc.orig, "sqlite_errorname", "") == "SQLITE_CONSTRAINT_UNIQUE":
            raise ConflictException("이미 가입된 이메일입니다.", "EMAIL_EXISTS") from None
        raise
