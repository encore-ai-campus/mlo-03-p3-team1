# 리뷰 추가 적재 구현 계획

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 리뷰가 없는 상품 10,025개에 상품과 맞는 가상 리뷰를 20건씩 적재한다.

**Architecture:** 문장 재료, DB와 무관한 생성기, 적재·삭제 도구를 나눈다. 상품 번호를 난수 씨앗으로 써서 언제 실행해도 같은 리뷰가 나온다. 상품 묶음마다 주문·주문 상품·리뷰를 한 트랜잭션으로 넣는다.

**Tech Stack:** Python, SQLAlchemy, pytest (추가 라이브러리 없음)

**Spec:** `docs/superpowers/specs/2026-12-29-review-bulk-seed-design.md`

## Global Constraints
- 상품당 20건, 별점 5점 85%·4점 10%·3점 이하 5%, 본문 500자 이하, 상품 안에서 본문 중복 없음
- 회원 5,000명, 이메일 `@bulk-reviews.omni.invalid`, 주문 `stage=3`, 재고 변경 없음
- `--apply`가 없으면 DB를 바꾸지 않는다. 시험 적재와 전체 적재는 각각 사용자 승인 후 실행한다.

## Review Focus
- 상품명 키워드가 분류와 다른 상품(핸드케어의 손소독제): 상품에 맞는 문장을 쓴다.
- 한 리뷰 안의 모순(촉촉하다 + 건조하다): 같은 주제의 문장을 함께 쓰지 않는다.
- 적재 도중 중단: 다시 실행하면 남은 상품만 넣는다.
- 적재 중 실제 주문 발생: 자동 증가 번호를 받아 써서 번호가 겹치지 않는다.
- 삭제: 외래 키 연쇄 삭제는 binlog에 남지 않아 MongoDB 복제본이 지워지지 않는다. 리뷰를 먼저 직접 삭제한다.

### Task 1: 생성기
**Files:** `backend/scripts/review_seed_copy.py`, `backend/scripts/generate_reviews.py`, `backend/tests/test_generate_reviews.py`
**Produces:** `kind_of(category_id, name) -> str`, `reviews_for(product, count=20) -> list[dict]` (`member`, `stars`, `body`, `quantity`, `ordered_at`, `created_at`)
- [ ] 위 제약과 Review Focus 1·2를 확인하는 실패 테스트 작성, 구현, 통과, 커밋

### Task 2: 적재·삭제 도구
**Files:** `backend/scripts/load_reviews.py`, `backend/tests/test_load_reviews.py`
**Consumes:** `reviews_for`
**Produces:** `python -m scripts.load_reviews --preview N | --limit N | --all | --remove [--apply]`
- [ ] 대상 선택, 한 트랜잭션 적재, 삭제 순서를 확인하는 실패 테스트 작성, 구현, 통과, 커밋

### Task 3: 미리보기와 적재
- [ ] 미리보기 100건과 전체 200,500건 통계(별점, 중복, 길이) 확인
- [ ] **승인 후** 상품 100개 적재, 화면·MongoDB 확인
- [ ] **승인 후** 전체 적재, 상품별 20건과 기존 55,300건 유지, MongoDB 건수 대조
