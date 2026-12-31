"""Visual & functional Playwright smoke check for the Multi-PLC dashboard tab."""

import json
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parents[1] / "results_p2"


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    url = f"http://127.0.0.1:{port}/#multiplc"
    OUT.mkdir(parents=True, exist_ok=True)
    errors = []

    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path="/usr/bin/chromium", headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url, wait_until="networkidle")
        page.wait_for_selector(".mp-banner", timeout=10000)
        page.wait_for_timeout(800)

        # Capture full static/gate view first (D4 Baseline: FAIL 0/5)
        page.screenshot(path=str(OUT / "multiplc-d4-fail.png"), full_page=True)

        # Toggle to Phase 2B: D5 Unified Fix (PASS 5/5 incl. holdout)
        page.get_by_role("button", name="Phase 2B: D5 Unified Fix").click()
        page.wait_for_timeout(400)
        page.screenshot(path=str(OUT / "multiplc-d5-pass.png"), full_page=True)

        # Switch back to D4, start synchronized race and inject Position Drift live
        page.get_by_role("button", name="Phase 2A: D4 Baseline").click()
        page.wait_for_timeout(200)
        page.get_by_role("button", name="Run All PLCs").click()
        page.wait_for_timeout(1200)
        page.get_by_role("button", name="Position Drift").click()
        page.wait_for_timeout(2000)
        page.screenshot(path=str(OUT / "multiplc-live-race.png"), full_page=True)

        # Switch heatmap to F1 score and capture
        page.get_by_role("button", name="F1 Score").click()
        page.wait_for_timeout(400)
        page.get_by_role("button", name="Pause").click()
        page.screenshot(path=str(OUT / "multiplc-f1-matrix.png"), full_page=True)

        banner_text = page.locator(".mp-banner-title").inner_text()
        cards_count = page.locator(".mp-plc-card").count()
        lanes_count = page.locator(".mp-lane").count()
        browser.close()

    report = {
        "url": url,
        "banner": banner_text,
        "cards": cards_count,
        "lanes": lanes_count,
        "console_errors": errors,
    }
    print(json.dumps(report, indent=2))
    if errors or cards_count < 5 or lanes_count < 5:
        sys.exit(1)


if __name__ == "__main__":
    main()
