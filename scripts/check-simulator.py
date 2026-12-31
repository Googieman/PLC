"""Run the virtual PLC end to end in a disposable Chromium profile."""

import argparse
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

parser = argparse.ArgumentParser()
parser.add_argument("--port", type=int, default=8765)
args = parser.parse_args()
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path="/usr/bin/chromium")
    page = browser.new_page(viewport={"width": 1360, "height": 960})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("dialog", lambda d: d.accept())
    page.set_default_timeout(4000)
    page.goto(f"http://127.0.0.1:{args.port}/#simulator")

    def btn(label):
        return page.get_by_role("button", name=label, exact=True)

    def click(label):
        btn(label).click()

    def wire(a, b):
        page.get_by_label(a, exact=True).click()
        page.get_by_label(b, exact=True).click()

    def scan():
        return int(page.locator(".simread").inner_text().split()[0][1:])

    click("Run")
    expect(page.locator(".simstats")).to_contain_text("Moving")
    box = page.locator(".circuitwire").first.bounding_box()
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    click("Interrupt signal")
    expect(page.locator(".simhealth")).to_contain_text("lost a high signal")
    expect(page.locator(".probe code").last).to_have_text("0")
    click("Restore signal")
    expect(page.locator(".probe code").last).to_have_text("1")
    expect(page.locator(".simstats")).to_contain_text("Moving")
    click("Jam conveyor")
    expect(page.locator(".simhealth")).to_contain_text("no movement")
    click("Freeze heartbeat")
    click("Log")
    expect(page.locator(".simlog")).to_contain_text("Correlation")
    click("Clear all")
    expect(page.locator(".simhealth")).to_contain_text("No active alerts")
    start = scan()
    click("Research")
    page.wait_for_timeout(160)
    click("Simulator")
    click("Pause")
    assert scan() > start
    click("Wiring")
    click("Blank")
    click("Add module")
    for name in ("Switch", "PLC", "Lamp"):
        click(name)
    wire("u1 output OUT", "u2 input I0")
    wire("u2 output Q0", "u3 input IN")
    click("Step")
    expect(page.locator(".lit")).to_have_count(1)
    click("ON")
    click("Step")
    expect(page.locator(".lit")).to_have_count(0)
    click("Ladder logic")
    page.get_by_title("Toggle normally closed").first.click()
    click("Apply program")
    click("Wiring")
    click("Step")
    expect(page.locator(".lit")).to_have_count(0)
    click("ON")
    click("Step")
    expect(page.locator(".lit")).to_have_count(1)
    click("Ladder logic")
    click("Text")
    source = page.get_by_label("Ladder source")
    source.fill("Q0 = I8")
    expect(btn("Apply program")).to_be_disabled()
    source.fill("T0(20) = I0\nQ0 = T0")
    click("Apply program")
    click("Wiring")
    click("Step")
    expect(page.locator(".lit")).to_have_count(0)
    click("Step")
    expect(page.locator(".lit")).to_have_count(1)
    with page.expect_download() as downloaded:
        click("Save")
    project = Path(downloaded.value.path()).read_bytes()
    page.locator(".connections summary").click()
    btn("Disconnect").last.click()
    click("Step")
    click("Step")
    expect(page.locator(".lit")).to_have_count(0)
    page.get_by_title("Undo edit").click()
    click("Step")
    click("Step")
    expect(page.locator(".lit")).to_have_count(1)
    click("Blank")
    page.locator(".sim input[type=file]").set_input_files(
        {"name": "circuit.json", "mimeType": "application/json", "buffer": project}
    )
    expect(page.locator(".device")).to_have_count(3)
    page.reload()
    expect(page.locator(".device")).to_have_count(3)
    click("Load sorter")
    expect(page.locator(".device")).to_have_count(5)
    for w in (1150, 1024, 768, 390):
        page.set_viewport_size({"width": w, "height": 900})
        page.wait_for_timeout(120)
        assert page.evaluate("document.body.scrollWidth <= innerWidth"), w
    assert not errors, errors
    browser.close()
    print("Simulator browser checks passed")
