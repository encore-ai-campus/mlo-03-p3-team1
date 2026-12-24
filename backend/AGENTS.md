# 백엔드 개발 규칙

- 코드는 `services/<서비스>/`에 두고 서비스끼리 import하지 않는다. 두 서비스 이상이 쓰는 코드만 `common/`에 둔다.
- `common/`은 `services/`와 `app/`을 import하지 않고, `__init__.py`에는 import를 넣지 않는다.
- MariaDB는 PyMySQL과 SQLAlchemy `create_engine()`으로 연결한다.
- 서비스에서 `engine.begin()`으로 트랜잭션을 관리하고 같은 연결을 Repository에 전달한다.
- Repository는 ORM 없이 `text()`와 바인드 매개변수로 SQL을 실행한다.
- 비밀값은 `.env`에만 두고 변수명은 `.env.example`에 기록한다.
