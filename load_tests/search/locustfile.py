"""쇼핑몰 상품 검색 부하테스트. 화면이 실제로 보내는 파라미터 조합을 그대로 쓴다."""
import csv
import random
from collections import defaultdict
from pathlib import Path

from locust import HttpUser, between, events, task

PATH = "/api/v1/user/search/products"
STOREFRONT_PATH = "/api/v1/user/search/storefront/products"
PAGE_SIZE = 40
# 커넥션 풀 대기(30초) 뒤에 나는 500 오류를 클라이언트 시간 초과와 구분하려고 더 길게 기다린다.
TIMEOUT_SECONDS = 40

KEYWORDS = defaultdict(list)
with Path(__file__).with_name("keywords.csv").open(encoding="utf-8-sig", newline="") as file:
    for row in csv.DictReader(file):
        KEYWORDS[row["type"]].append(row["keyword"])


@events.init_command_line_parser.add_listener
def search_options(parser):
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--storefront-es", action="store_true", help="ES 판매 페이지 메인 검색만 실행")
    mode.add_argument("--storefront-only", action="store_true", help="MariaDB에서 판매 페이지 메인 검색 조건만 실행")


@events.init.add_listener
def select_search_tasks(environment, **_):
    options = environment.parsed_options
    if options.storefront_es or options.storefront_only:
        SearchUser.tasks = [task for task in SearchUser.tasks if task.__name__ not in ("stock_lookup", "name_only")]


def response_error(response, no_result):
    """응답이 정상이면 None, 아니면 실패 사유를 돌려준다."""
    if response.status_code != 200:
        return f"HTTP {response.status_code}"
    try:
        body = response.json()
        items, total = body["data"]["items"], body["data"]["total"]
    except (ValueError, KeyError, TypeError):
        return "응답 형식 오류"
    if body.get("success") is not True or not isinstance(items, list) or len(items) > PAGE_SIZE:
        return "응답 형식 오류"
    if no_result and (items or total != 0):
        return "결과가 없어야 하는 검색어에 결과가 있음"
    if not no_result and not items:
        return "결과가 있어야 하는 검색어에 결과가 없음"
    return None


class SearchUser(HttpUser):
    wait_time = between(1, 3)

    def search(self, name, keywords, no_result=False, **params):
        params = {"q": random.choice(KEYWORDS[keywords]), **params}
        path = STOREFRONT_PATH if self.environment.parsed_options.storefront_es else PATH
        with self.client.get(path, params=params, name=name, timeout=TIMEOUT_SECONDS, catch_response=True) as response:
            if response.error:  # 연결 실패·시간 초과는 Locust가 실패로 기록한다.
                return
            error = response_error(response, no_result)
            if error:
                response.failure(error)
            else:
                response.success()

    @task(45)
    def basic(self):
        self.search("search_basic", "basic", sort="rank")

    @task(20)
    def category_flag(self):
        self.search("search_category_flag", "category_flag", sort="rank")

    @task(15)
    def page_sort(self):
        self.search("search_page_sort", "many_results", sort="low", page=2)

    @task(10)
    def stock_lookup(self):
        self.search("search_stock_lookup", "basic", sort="id")

    @task(5)
    def name_only(self):
        self.search("search_name_only", "basic", sort="id", include_categories="false")

    @task(5)
    def no_result(self):
        self.search("search_no_result", "no_result", no_result=True, sort="rank")
