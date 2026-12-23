"""Measure the sales site from search submission to the first visible product card."""

import argparse
import json
import time
from itertools import cycle, islice
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

SEARCH_INPUT = 'form.search input[aria-label="상품 검색"]'
KEYWORDS = ("라운드랩 독도", "더모코스메틱 쿠폰", "클렌징")
ARM_SEARCH = """searchPath => {
    window.cleanupSearchTiming?.();
    window.searchTiming = null;
    const controller = new AbortController();
    let observer;
    window.cleanupSearchTiming = () => {
        controller.abort();
        observer?.disconnect();
    };
    document.querySelector('form.search').addEventListener('submit', () => {
        const start = performance.now();
        let pending = false;
        observer = new MutationObserver(() => {
            const loading = [...document.querySelectorAll('[role=status]')]
                .some(element => element.textContent.includes('상품을 검색하고 있어요'));
            pending ||= loading;
            if (!pending || loading) return;
            const card = document.querySelector('.grid article .card');
            if (!card || !card.getClientRects().length) return;
            observer.disconnect();
            requestAnimationFrame(() => requestAnimationFrame(() => {
                if (controller.signal.aborted) return;
                const request = performance.getEntriesByType('resource').find(entry =>
                    entry.startTime >= start && new URL(entry.name).pathname === searchPath);
                window.searchTiming = {
                    submitted_at_ms: performance.timeOrigin + start,
                    api_ms: request ? request.responseEnd - request.startTime : null,
                    submit_to_card_ms: performance.now() - start,
                };
            }));
        });
        observer.observe(document.body, {subtree: true, childList: true, characterData: true});
    }, {capture: true, once: true, signal: controller.signal});
}"""


def open_shop(page, url):
    page.goto(url, wait_until="domcontentloaded", timeout=60000)
    page.locator(SEARCH_INPUT).wait_for(timeout=60000)
    page.locator(".grid article .card").first.wait_for(timeout=60000)


def prepare_search(page, keyword, search_path):
    field = page.locator(SEARCH_INPUT)
    field.fill(keyword)
    page.evaluate(ARM_SEARCH, search_path)
    return field


def read_timing(page, keyword, timeout):
    timing = page.wait_for_function("window.searchTiming", timeout=timeout).json_value()
    if timing["api_ms"] is None:
        raise RuntimeError("No matching browser resource timing for the search request")
    return {"keyword": keyword, **{name: round(value, 1) for name, value in timing.items()}}


def measure(page, keyword, search_path):
    field = prepare_search(page, keyword, search_path)
    with page.expect_response(lambda response: urlsplit(response.url).path == search_path,
                              timeout=45000) as response:
        field.press("Enter")
    if not response.value.ok:
        raise RuntimeError(f"Search returned HTTP {response.value.status}")
    return read_timing(page, keyword, timeout=45000)


def measure_burst(browser, url, count, records, search_path):
    pages = []
    for keyword in islice(cycle(KEYWORDS), count):
        page = browser.new_page(viewport={"width": 1366, "height": 900})
        open_shop(page, url)
        prepare_search(page, keyword, search_path)
        pages.append((page, keyword))
    submit_at = time.time() * 1000 + max(3000, 100 * count)
    for page, _ in pages:
        page.evaluate("""submitAt => setTimeout(() => document.querySelector('form.search').requestSubmit(),
                          Math.max(0, submitAt - Date.now()))""", submit_at)
    for page, keyword in pages:
        timeout = max(250, int(submit_at + 45000 - time.time() * 1000))
        records.append(read_timing(page, keyword, timeout))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True)
    parser.add_argument("--search-path", default="/api/v1/user/search/products")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--samples", type=int, default=9, help="Sequential searches from one browser page")
    mode.add_argument("--concurrent", type=int, help="Submit from this many browser contexts at once")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.samples < 1 or (args.concurrent is not None and args.concurrent < 1):
        parser.error("sample and browser counts must be positive")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome")
        records = []
        try:
            if args.concurrent is not None:
                measure_burst(browser, args.url, args.concurrent, records, args.search_path)
            else:
                page = browser.new_page(viewport={"width": 1366, "height": 900})
                open_shop(page, args.url)
                for keyword in islice(cycle(KEYWORDS), args.samples):
                    records.append(measure(page, keyword, args.search_path))
        finally:
            output = {"chrome": browser.version, "samples": records}
            args.output.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
            browser.close()


if __name__ == "__main__":
    main()
