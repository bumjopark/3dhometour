#!/usr/bin/env python3
"""Check comparison navigation, missing measurements and responsive layout."""
import argparse
import json
from pathlib import Path
import re
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def check_comparison(page, origin, output, expected, check, errors):
    """Run the same checks in a caller-owned browser/page."""
    homes=expected["homes"]
    page.goto(origin + "/comparison.html", wait_until="domcontentloaded")
    page.wait_for_function("!document.querySelector('#comparison-content').hidden || !document.querySelector('#load-error').hidden")
    check("comparison data loaded", page.locator("#comparison-content").is_visible())
    page.wait_for_function("Array.from(document.querySelectorAll('.home-card img')).every(img=>img.complete)", timeout=30000)
    check("configured versions and source plans", page.locator(".home-card").count() == len(homes) and
          page.locator(".home-card img").evaluate_all("(xs)=>xs.every(x=>x.complete&&x.naturalWidth>0)"))
    scores = page.evaluate("(xs)=>xs.map(x=>new Intl.NumberFormat('ko-KR',{maximumFractionDigits:2}).format(x))",
                           [h["metrics"]["semantic_px"]["value"] for h in homes
                            if h["metrics"]["semantic_px"]["value"] is not None])
    check("selected semantic scores visible", all(score + " px" in page.locator("#quality-table").inner_text()
                                                  for score in scores))
    touch_row = page.locator("#cost-table tr").filter(has_text="사람 개입 (기록된 횟수)")
    check("human touchpoint counts shown as events",
          touch_row.count() == 1 and all(
              f"{h['human_touchpoints']['count']}회" in touch_row.inner_text()
              for h in homes if h.get("human_touchpoints", {}).get("count") is not None))
    unknown_cost = sum(h["labor"]["human_seconds"] is None for h in homes)
    unknown_cost += sum(h["labor"]["agent_seconds"] is None for h in homes)
    unknown_cost += sum(h.get('human_touchpoints', {}).get('count') is None for h in homes)
    unknown_cost += sum(h['metrics']['manual_points']['value'] is None for h in homes)
    unknown_cost += sum(h["production_price"] is None for h in homes)
    unknown_cost += sum(h["gpu"]["seconds"] is None for h in homes)
    if any("sfm_process_seconds" in h["metrics"] for h in homes):
        unknown_cost += sum(h["metrics"].get("sfm_process_seconds", {}).get("value") is None for h in homes)
    check("unmeasured people and price remain empty", page.locator("#cost-table td[data-unknown]").count() == unknown_cost)
    unknown_area = sum(h["metrics"][key]["value"] is None for h in homes
                       for key in ('semantic_px','browser_checks','observed_fraction','psnr_db',
                                   "video_area_fraction", "plan_only_area_fraction"))
    check("unmeasured whole-house area remains empty", page.locator("#quality-table td[data-unknown]").count() == unknown_area)
    check("configured default links preserved", all(
        page.locator(f'.home-card-links a[href="./?home={h["default_home_id"]}"]').count() >= 1
        for h in homes if h["default_home_id"] != h["home_id"]))
    check("version links valid", all("?home=" in v for v in page.locator(".home-card-links a:first-child").evaluate_all(
        "(xs)=>xs.map(x=>x.getAttribute('href'))")))
    page.locator('.section-nav a[href="#cost"]').click()
    check("cost section navigation", urlparse(page.url).fragment == "cost")
    details = page.locator("#labor-details details").first
    details.locator("summary").click()
    check("stage details expand", details.get_attribute("open") is not None)
    check("unmeasured human stages stay empty",
          sum(x == "" for x in details.locator("tbody td:last-child").all_text_contents()) ==
          sum(stage["human_seconds"] is None for stage in homes[0]["labor"]["stages"]))
    page.locator(".source-details summary").click()
    check("evidence labels accessible", page.locator("#source-list li").count() == len(expected["sources"]))
    check("download points to public JSON", page.locator("a[download]").get_attribute("href") == "./comparison/data.json")
    page.evaluate("window.scrollTo(0,0)")
    page.screenshot(path=str(output / "desktop.png"), full_page=True)
    page.set_viewport_size({"width": 390, "height": 844})
    page.evaluate("window.scrollTo(0,0)")
    check("mobile document has no horizontal overflow",
          page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
    table = page.locator(".table-scroll").first
    table.scroll_into_view_if_needed()
    check("mobile comparison table scrolls horizontally", table.evaluate("(x)=>x.scrollWidth>x.clientWidth"))
    table.evaluate("(x)=>x.scrollLeft=400")
    check("mobile last columns reachable", table.evaluate("(x)=>x.scrollLeft>0"))
    table.evaluate("(x)=>x.scrollLeft=0")
    page.evaluate("window.scrollTo(0,0)")
    page.screenshot(path=str(output / "mobile.png"), full_page=True)
    check("no JavaScript errors", not errors)
    # A failed fetch must show a useful error instead of blank results.
    page.route("**/comparison/data.json", lambda route: route.fulfill(status=503, body="unavailable"))
    page.reload(wait_until="domcontentloaded")
    page.locator("#load-error").wait_for(state="visible")
    check("fetch failure shown accessibly", not page.locator("#comparison-content").is_visible())
    page.unroute("**/comparison/data.json")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--url", default="http://127.0.0.1:4173")
    parser.add_argument("--preview", action="store_true")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    checks, errors = [], []
    expected = json.loads((ROOT / "viewer/public/comparison/data.json").read_text())
    homes = expected["homes"]

    def check(name, passed):
        checks.append({"check": name, "passed": bool(passed)})
        (args.output / "report.json").write_text(json.dumps(
            {"status": "running" if passed else "failed", "checks": checks,
             "errors": errors, "preview": args.preview}, ensure_ascii=False, indent=2) + "\n")
        if not passed:
            raise AssertionError(name)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            headless=True, args=["--no-sandbox"])
        context = browser.new_context(viewport={"width": 1440, "height": 1000}, device_scale_factor=1)

        def local_asset(route):
            relative = urlparse(route.request.url).path.lstrip("/")
            path = (ROOT / "viewer/public" / relative).resolve()
            if path.is_relative_to(ROOT / "viewer/public") and path.is_file():
                route.fulfill(path=str(path))
            else:
                route.abort()

        if args.preview:
            context.route(re.compile(r"/comparison(?:[./])"), local_asset)
        page = context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        check_comparison(page,args.url,args.output,expected,check,errors)
        browser.close()
    (args.output / "report.json").write_text(json.dumps(
        {"status": "passed", "checks": checks, "errors": errors, "preview": args.preview},
        ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"passed": len(checks), "output": str(args.output)}))


if __name__ == "__main__":
    main()
