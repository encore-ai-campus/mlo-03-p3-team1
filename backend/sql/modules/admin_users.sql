-- 관리자 전용 계정과 로그인 세션. 고객 계정(users)과 분리한다. 공유 DB에는 승인 후 한 번만 적용한다.
CREATE TABLE admin_users (
    admin_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    email VARCHAR(254) COLLATE utf8mb4_bin NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    name VARCHAR(50) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    failed_count TINYINT UNSIGNED NOT NULL DEFAULT 0,
    locked_until BIGINT NOT NULL DEFAULT 0,  -- 초 단위 시각. 이 시각까지 로그인할 수 없다.
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE admin_sessions (
    token_hash CHAR(64) CHARACTER SET ascii PRIMARY KEY,
    admin_id BIGINT UNSIGNED NOT NULL,
    expires_at BIGINT NOT NULL, INDEX(expires_at),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(admin_id) REFERENCES admin_users(admin_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
