# 고객 회원가입

POST /api/v1/user/auth/signup 은 인증 없이 이메일(email)과 비밀번호(password, 15~128자)를 JSON으로 받습니다.
이메일은 소문자로 정규화하고 비밀번호는 Argon2id 해시로 저장합니다.
성공 시 201, 길이 오류 400, 중복 409, 형식 오류 422를 반환합니다. 로그인, 이메일 인증 및 세션 발급은 포함하지 않습니다.

DB 담당자 검토 후 신규 테이블이 필요할 때만 sql/modules/customer_accounts.sql을 적용합니다.
기존 회원 테이블이나 별도 설계가 있으면 먼저 매핑을 조정합니다. 자동 실행하지 않습니다.
검증은 SHOW CREATE TABLE customer_accounts 및 SHOW INDEX FROM customer_accounts 로 이메일 고유 제약을 확인합니다.
문제 발생 시 이전 애플리케이션으로 복귀하고 계정 데이터는 보존합니다.
운영 전 HTTPS, 가입 요청 빈도 제한, 개인정보 처리 안내 및 이메일 인증 정책을 확인합니다.
로컬 검증은 python -m pytest tests/user/test_auth.py 로 인메모리 DB에서 실행합니다.
