#!/usr/bin/env python3
"""서버의 실제 버전과 main 을 비교해 아직 배포되지 않은 PR을 계산한다. 조회만 하고 서버를 바꾸지 않는다.

사용법: python3 plan.py --commit <main 커밋> --out <결과 폴더>
    GITHUB_API_TOKEN  있으면 로그인한 요청으로 GitHub를 조회한다.
    PREVIOUS_RECORD   직전 계산이 남긴 서버 버전. 그 뒤로 바뀐 버전을 표시할 때만 쓴다.

버전이나 PR을 확인하지 못하면 결과를 추측하지 않고 실패한다.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

REPO = "encore-ai-campus/mlo-03-p3-team1"
BRANCH = "main"
COLORS = ("blue", "green")
BACKEND_HOSTS = {"blue": "192.168.0.127", "green": "192.168.0.128"}
FRONTEND_HOSTS = {"blue": "192.168.0.125", "green": "192.168.0.126"}

# 배포 순서대로 적는다. port 가 있으면 백엔드, marker 가 있으면 HTML 에 남긴 버전 표시를 읽는 프론트엔드다.
APPS = {
    "inventory": {"name": "재고", "label": "inventory", "port": 8005},
    "order": {"name": "주문", "label": "order", "port": 8004},
    "product": {"name": "상품", "label": "product", "port": 8003},
    "user": {"name": "사용자", "label": "user", "port": 8002},
    "search": {"name": "검색", "label": "search", "port": 8001},
    "backend": {"name": "통합 앱", "label": "backend", "port": 8000},
    "shop": {"name": "쇼핑몰", "marker": "omni", "host": "www.omni.o-r.kr", "path": "/"},
    "admin": {"name": "관리자", "marker": "omni-admin", "host": "admin.omni.o-r.kr", "path": "/"},
    "warehouse": {"name": "가상 물류센터", "marker": "omni-warehouse", "host": "admin.omni.o-r.kr", "path": "/warehouse/"},
}


class PlanError(Exception):
    """확인하지 못한 값이 있어 계산을 멈춘다."""


def retry(call, what, attempts=3, delay=3):
    for attempt in range(1, attempts + 1):
        try:
            return call()
        except (OSError, ValueError, AttributeError) as err:
            if attempt == attempts:
                raise PlanError("%s 확인 실패(%d번 시도): %s" % (what, attempts, err))
            time.sleep(delay)


# --- 라벨 -------------------------------------------------------------------

def wanted(app, labels):
    """PR 라벨로 (배포할 색상, 색상 라벨만 빠졌는지)를 정한다. 기존 Jenkins 작업의 규칙과 같다."""
    words = set(re.findall(r"\w+", " ".join(labels).lower()))
    colors = words & set(COLORS)
    if "port" in APPS[app]:
        chosen = APPS[app]["label"] in words
        return (colors if chosen else set()), chosen and not colors
    if "frontend" not in words:
        return set(), False
    # 앱 라벨이 없으면 색상 라벨만으로 쇼핑몰과 관리자를 함께 배포한다.
    legacy = bool(colors) and not words & {"shop", "admin", "warehouse"}
    chosen = app in words or (legacy and app in ("shop", "admin"))
    if app == "shop":
        return (colors if chosen else set()), chosen and not colors
    return (set(COLORS) if chosen else set()), False


# --- 서버 버전 ----------------------------------------------------------------

def http_get(url, headers=None):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(urllib.request.Request(url, headers=headers or {}), timeout=8) as response:
        return response.read().decode("utf-8", "replace")


def read_version(app, color, fetch):
    info = APPS[app]
    if "port" in info:
        body = fetch("http://%s:%d/health" % (BACKEND_HOSTS[color], info["port"]))
        found = {str(json.loads(body).get("revision", ""))}
    else:
        body = fetch("http://%s%s" % (FRONTEND_HOSTS[color], info["path"]), {"Host": info["host"]})
        found = set(re.findall(r"<!-- %s ([0-9a-f]{40})-[0-9]+ -->" % info["marker"], body))
    if len(found) != 1 or not re.match(r"^[0-9a-f]{40}$", min(found)):
        raise ValueError("버전 표시가 없거나 하나가 아닙니다: %s" % sorted(found))
    return found.pop()


def read_versions(fetch=http_get):
    delay = 3 if fetch is http_get else 0
    return {app: {color: retry(lambda: read_version(app, color, fetch), "%s %s 버전" % (APPS[app]["name"], color), delay=delay)
                  for color in COLORS} for app in APPS}


# --- main 기록과 PR -------------------------------------------------------------

def git(folder, *args):
    result = subprocess.run(["git", "-C", str(folder)] + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return result.returncode, result.stdout.decode("utf-8", "replace"), result.stderr.decode("utf-8", "replace").strip()


def commits_between(rev, target, folder="."):
    """rev 다음부터 target 까지 main 에 들어온 {커밋: 제목}. 서버가 target 보다 새 버전이면 빈 값."""
    if git(folder, "merge-base", "--is-ancestor", rev, target)[0] != 0:
        if git(folder, "merge-base", "--is-ancestor", target, rev)[0] == 0:
            return {}
        raise PlanError("서버 버전 %s 이(가) %s 의 기록에 없습니다." % (rev[:7], BRANCH))
    code, out, err = git(folder, "log", "--first-parent", "--format=%H%x09%s", rev + ".." + target)
    if code:
        raise PlanError("커밋 기록을 읽지 못했습니다: " + err)
    return dict(line.split("\t", 1) for line in out.splitlines())


def github_get(path):
    request = urllib.request.Request("https://api.github.com/repos/" + REPO + path, headers={
        "Accept": "application/vnd.github+json", "User-Agent": "jenkins-deploy-plan"})
    token = os.environ.get("GITHUB_API_TOKEN", "").strip()
    if token:
        # 응답이 다른 주소로 넘겨도 토큰은 따라가지 않는다.
        request.add_unredirected_header("Authorization", "Bearer " + token)

    def call():
        with urllib.request.urlopen(request, timeout=15) as response:
            return json.loads(response.read().decode("utf-8"))
    return retry(call, "GitHub " + path)


def load_prs(commits, fetch=github_get):
    """{커밋: 제목}을 머지한 PR을 찾아 {커밋: {number, labels}}로 돌려준다."""
    found = {}

    def add(items, only=None):
        for item in items:
            commit = only or item["merge_commit_sha"]
            if item["merged_at"] and item["base"]["ref"] == BRANCH and commit in commits:
                found[commit] = {"number": item["number"], "labels": [label["name"] for label in item["labels"]]}

    page = 1
    while set(commits) - set(found):
        items = fetch("/pulls?state=closed&base=%s&sort=created&direction=desc&per_page=100&page=%d" % (BRANCH, page))
        add(items)
        if len(items) < 100:
            break
        page += 1
    # 방금 머지한 PR은 목록에 늦게 나타날 수 있어 커밋으로 다시 찾는다.
    for commit in sorted(set(commits) - set(found)):
        add(fetch("/commits/%s/pulls" % commit), only=commit)
        if commit not in found and commits[commit].startswith("Merge pull request #"):
            raise PlanError("머지 커밋의 PR을 찾지 못했습니다: %s %s" % (commit[:7], commits[commit]))
    return found


# --- 계산과 표시 ---------------------------------------------------------------

def pending(app, versions, between, prs):
    """색상별 서버 버전 이후에 머지된 PR 가운데 이 앱에 배포할 것을 찾는다."""
    colors, numbers, no_color, without_pr = set(), set(), set(), set()
    for color in COLORS:
        for commit in between(versions[color]):
            if commit not in prs:
                without_pr.add(commit)
                continue
            targets, missing = wanted(app, prs[commit]["labels"])
            if color in targets:
                colors.add(color)
                numbers.add(prs[commit]["number"])
            elif missing:
                no_color.add(prs[commit]["number"])
    if colors and "port" not in APPS[app] and app != "shop":
        colors = set(COLORS)  # 관리자와 가상 물류센터는 두 서버에 함께 배포한다.
    return {"colors": sorted(colors), "prs": sorted(numbers), "no_color": sorted(no_color), "without_pr": len(without_pr)}


def to_record(versions):
    return " ".join("%s.%s=%s" % (app, color, versions[app][color]) for app in versions for color in COLORS)


def from_record(text):
    versions = {}
    for app, color, commit in re.findall(r"(\w+)\.(blue|green)=([0-9a-f]{40})", text or ""):
        versions.setdefault(app, {})[color] = commit
    return versions


def changes(before, after):
    return ["%s %s %s -> %s" % (APPS[app]["name"], color, before[app][color][:7], after[app][color][:7])
            for app in after for color in COLORS
            if app in before and color in before[app] and before[app][color] != after[app][color]]


def pr_text(numbers):
    return " ".join("#%d" % number for number in numbers)


def describe(commit, result):
    deploy = ["%s %s(%s)" % (APPS[app]["name"], pr_text(r["prs"]), ",".join(r["colors"])) for app, r in result.items() if r["colors"]]
    waiting = ["%s %s(색상 없음)" % (APPS[app]["name"], pr_text(r["no_color"])) for app, r in result.items() if r["no_color"]]
    parts = [commit[:7], "배포 대상: " + ", ".join(deploy) if deploy else "배포 대상 없음"]
    if waiting:
        parts.append("미배포: " + ", ".join(waiting))
    return " · ".join(parts)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--commit", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    if not re.match(r"^[0-9a-f]{40}$", args.commit):
        raise PlanError("커밋이 올바르지 않습니다: " + args.commit)

    versions = read_versions()
    ranges = {rev: commits_between(rev, args.commit) for rev in {v for pair in versions.values() for v in pair.values()}}
    commits = {commit: title for found in ranges.values() for commit, title in found.items()}
    prs = load_prs(commits)
    result = {app: pending(app, versions[app], ranges.get, prs) for app in APPS}

    print("고정한 커밋: %s" % args.commit)
    for app, r in result.items():
        gap = max(len(ranges[versions[app][color]]) for color in COLORS)
        print("- %s: 서버 blue %s / green %s, 이후 커밋 %d개(PR 없음 %d) -> %s%s" % (
            APPS[app]["name"], versions[app]["blue"][:7], versions[app]["green"][:7], gap, r["without_pr"],
            "배포 대상 %s [%s]" % (pr_text(r["prs"]), ",".join(r["colors"])) if r["colors"] else "배포 대상 없음",
            ", 색상 라벨 없음 " + pr_text(r["no_color"]) if r["no_color"] else ""))
    before = from_record(os.environ.get("PREVIOUS_RECORD", ""))
    if before:
        print("직전 계산 이후 바뀐 서버 버전: " + (", ".join(changes(before, versions)) or "없음"))

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "description.txt").write_text(describe(args.commit, result), encoding="utf-8")
    (out / "record.txt").write_text(to_record(versions), encoding="utf-8")


if __name__ == "__main__":
    try:
        main()
    except PlanError as err:
        sys.exit("계산 중단: %s" % err)
