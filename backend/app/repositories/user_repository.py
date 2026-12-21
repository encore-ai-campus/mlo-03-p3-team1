from sqlalchemy import Connection, text


def insert_customer(connection: Connection, email: str, digest: str) -> None:
    connection.execute(
        text("INSERT INTO users (email, password_hash) VALUES (:email, :digest)"),
        {"email": email, "digest": digest},
    )
