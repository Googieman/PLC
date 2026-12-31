"""Exercise the local PLC lab without launching a new HAL process."""

from playwright.sync_api import expect, sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path="/usr/bin/chromium")
    page = browser.new_page(viewport={"width": 1360, "height": 960})
    page.set_default_timeout(4000)
    page.goto("http://127.0.0.1:8765/")

    def click(label):
        page.get_by_text(label, exact=True).first.click()

    click("PLC lab")
    click("Run")
    page.wait_for_timeout(450)
    click("Pause")
    click("+ Logic change")
    expect(page.get_by_text("Hash mismatch")).to_be_visible()
    click("+ Coil mismatch")
    expect(page.locator(".lablog")).to_contain_text("Logic change and output divergence")
    click("Research")
    click("PLC lab")
    expect(page.locator(".lablog")).to_contain_text("Logic change and output divergence")
    page.screenshot(path="/tmp/lab-final.png", full_page=True)
    click("Reset lab")
    expect(page.locator(".lablog")).to_contain_text("Integrity events · 0")
    click("+ Route switch")
    expect(page.locator(".lablog")).to_contain_text("Route changed before parcel cleared")
    click("Reset lab")
    expect(page.locator(".lablog")).to_contain_text("Integrity events · 0")
    click("+ Frozen counter")
    expect(page.locator(".lablog")).to_contain_text("Heartbeat discontinuity")
    click("+ Scan overrun")
    expect(page.locator(".lablog")).to_contain_text("watchdog expired")
    click("+ Bin disagreement")
    expect(page.locator(".lablog")).to_contain_text("Virtual bin")
    with page.expect_download() as download:
        click("Export session")
    assert download.value.suggested_filename == "sorter-session.json"
    for width in (1024, 390):
        page.set_viewport_size({"width": width, "height": 840})
        assert page.evaluate("document.body.scrollWidth<=innerWidth"), width
    browser.close()
