"""MariaDB connection for reconciling LOT inventory."""

import os

import pymysql


def maria():
    return pymysql.connect(host=os.environ["DB_HOST"], port=int(os.getenv("DB_PORT", "3306")),
                           user=os.environ["DB_USER"], password=os.environ["DB_PASSWORD"],
                           database=os.environ["DB_NAME"], charset="utf8mb4", connect_timeout=8,
                           read_timeout=180, write_timeout=30, init_command="SET time_zone='+00:00'")
