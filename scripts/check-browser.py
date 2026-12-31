"""Smoke test against an already running demo instance. Adds one short run."""

import argparse

from playwright.sync_api import expect, sync_playwright

p = argparse.ArgumentParser()
p.add_argument("--port", type=int, default=8765)
p.add_argument("--live", action="store_true")
args = p.parse_args()
with sync_playwright() as api:
    browser = api.chromium.launch(executable_path="/usr/bin/chromium")
    page = browser.new_page(viewport={"width": 1400, "height": 1040})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_default_timeout(10000)
    page.goto(f"http://127.0.0.1:{args.port}")
    page.locator(".scene").wait_for()
    page.locator(".event").filter(has_text="#004 · Bin confirmation overdue").click()
    expect(page.locator(".evidence")).to_contain_text("Unverified")
    expect(page.locator(".event").filter(has_text="#004 · Reported B")).to_have_count(0)
    page.get_by_text("Next event").click()
    expect(page.locator(".evidence")).to_contain_text("Conflict")
    expect(page.locator(".detail")).to_contain_text("Reported B, observed A")
    expect(page.locator(".event").filter(has_text="#004")).to_have_count(2)
    page.get_by_title("Restart").click()
    expect(page.locator(".counter").last).to_have_text("0")
    page.get_by_title("Play").click()
    page.wait_for_timeout(260)
    page.get_by_title("Pause").click()
    page.get_by_text("Next event").click()
    expect(page.locator(".detail")).to_be_visible()
    page.get_by_label("Close details").click()
    page.get_by_label("Detector", exact=True).select_option("D2")
    page.get_by_label("Filter events").select_option("red")
    page.get_by_text("Research", exact=True).click()
    page.locator(".chart").wait_for()
    page.get_by_label("Scenario", exact=True).select_option("conflict")
    with page.expect_download() as doc:
        page.get_by_text("Export all results").click()
    assert doc.value.suggested_filename == "chronoplc-results.csv"
    page.get_by_text("New experiment").click()
    if args.live:
        page.get_by_text("Live capture", exact=True).click()
    page.get_by_label("Duration").select_option("10")
    with page.expect_response("**/api/batches") as response:
        page.get_by_text("Start capture" if args.live else "Start experiment", exact=True).click()
    key = response.value.json()["ids"][0]
    print("Submitted", key, flush=True)
    if args.live:
        page.get_by_text("Recording", exact=True).wait_for()
        page.locator(".event").first.wait_for()
        page.close()
        page = browser.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"http://127.0.0.1:{args.port}")
        page.get_by_text("Recording", exact=True).wait_for(timeout=7000)
        page.locator(".event").first.wait_for()
    page.get_by_role("button", name="Experiments", exact=False).first.click()
    row = page.locator("tr").filter(has_text=key[:6].upper()).first
    expect(row).to_contain_text("complete", timeout=25000)
    row.get_by_text("Open").click()
    expect(page.locator(".scene")).to_be_visible()
    page.set_viewport_size({"width": 390, "height": 840})
    assert page.evaluate("document.body.scrollWidth<=innerWidth")
    assert not errors, errors
    browser.close()
print("Browser checks passed")
