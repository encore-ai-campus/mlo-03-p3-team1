# 배포 계산 작업(1단계) 구현 계획

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 서버의 실제 버전으로 미배포 PR을 계산해 보여 주는 `mlo-01/deploy` 작업을 추가한다. 배포는 하지 않는다.

**Architecture:** 계산은 `plan.py`가 하고 Jenkinsfile은 커밋 고정, 실행, 표시만 맡는다. 기존 배포 작업은 바꾸지 않는다.

**Tech Stack:** Python 표준 라이브러리, Jenkins Declarative Pipeline (Groovy 2.4)

**Spec:** `docs/superpowers/specs/2026-12-31-deploy-flow-design.md` 7장 1단계

## Global Constraints
- 배포, SSH, HAProxy 변경, 다른 작업 호출을 하지 않는다.
- 서버 버전, PR, 라벨을 읽지 못하면 실패한다. 추측한 결과를 표시하지 않는다.
- 라벨 판단은 기존 작업과 같아야 한다.
- 멈춤·재개(`RESUME`, `DRY_RUN`)와 Discord 알림은 2단계에서 추가한다.

## Review Focus
- 방금 머지한 PR이 GitHub 목록에 아직 없음 → 커밋으로 다시 조회하고, 그래도 없으면 실패
- 계산 중 서버가 고정한 커밋보다 새 버전이 됨 → 미배포 아님
- 관리자의 두 서버 버전이 다름 → 뒤처진 서버 기준으로 대상
- HTML에 버전 표시가 없거나 서로 다른 값이 여러 개임 → 실패
- 직전 빌드 기록을 읽을 수 없음 → 이유를 표시하고 계산은 계속

### Task 1: 미배포 계산 (`infra/jenkins/deploy/plan.py`, `tests/test_plan.py`)
- [x] 실패하는 테스트 작성: `wanted(app, labels)`, `pending(app, versions, history, prs)`, `read_versions(fetch)`, `load_prs(commits, fetch)`, `commits_between(rev, target)`
- [x] 기존 프론트엔드 `select()`와 백엔드 라벨 식을 불러 모든 라벨 조합을 비교
- [x] 구현 후 `python3 -m unittest discover -s infra/jenkins/deploy/tests -v` 통과

### Task 2: Jenkins 작업 (`infra/jenkins/deploy/Jenkinsfile`, `tests/test_pipeline.groovy`)
- [x] 실패하는 테스트 작성: 고정한 커밋 전달, 직전 기록 전달, 기록을 읽지 못해도 계속, 계산 실패 시 빌드 실패, 배포 단계 없음
- [x] 구현 후 Groovy 2.4.21로 통과

### Task 3: CI와 문서
- [x] `deploy_script_tests.yml`에 두 테스트 추가
- [x] `infra/jenkins/deploy/README.md`에 작업 만드는 방법과 비교 방법 작성, `infra/jenkins/README.md`에서 연결
- [x] 실제 서버와 GitHub를 읽어 결과 확인
