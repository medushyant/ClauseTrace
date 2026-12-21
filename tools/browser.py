"""Real browser acceptance. Only use with the temporary server below."""

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def exercise(browser, url, width, shots):
    context = browser.new_context(viewport=dict(width=width, height=900), accept_downloads=True)
    page = context.new_page()
    page.set_default_timeout(5500)
    problems = []

    def route(req):
        if req.request.url.startswith(url):
            req.continue_()
        else:
            problems.append("external request")
            req.abort()

    page.route("**/*", route)
    page.on("pageerror", lambda e: problems.append(str(e)))
    page.goto(url, wait_until="networkidle")

    def click(name):
        page.get_by_role("button", name=name, exact=True).first.click()

    def snap(name):
        page.evaluate("document.fonts.ready")
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"), (width, name)
        assert not problems, problems
        if shots:
            page.mouse.move(0, 0)
            page.evaluate("scrollTo(0,0)")
            page.screenshot(
                path=shots / f"{name}{'-mobile' if width < 700 else ''}.png",
                full_page=True,
                animations="disabled",
            )

    page.goto(url + "/docs", wait_until="networkidle")
    expect(page.locator(".swagger-ui .info")).to_contain_text("ClauseTrace")
    page.goto(url, wait_until="networkidle")
    expect(page.locator(".brand")).to_have_text("ClauseTrace")
    click("More examples")
    examples = page.locator("#examples")
    expect(examples.locator("button")).to_have_count(6)
    expect(examples).to_contain_text("A renewal in different words")
    bounds = examples.bounding_box()
    assert bounds and 0 <= bounds["x"] <= width - bounds["width"] + 1
    page.keyboard.press("Escape")
    expect(examples).not_to_be_visible()
    snap("start")
    page.get_by_text("Try Willow example").focus()
    page.keyboard.press("Enter")
    expect(page.locator(".filled")).to_have_count(2)
    click("Swap drafts")
    expect(page.locator(".filename").first).to_have_text("Willow-v2.pdf")
    click("Swap drafts")
    click("Compare drafts")
    expect(page.locator(".headline")).to_contain_text("1 of 3")
    expect(page.locator("mark").last).to_have_text("25")
    snap("willow")
    page.locator(".tabs button").nth(1).click()
    expect(page.locator(".queue>button")).to_have_count(2)
    page.locator(".queue>button").last.click()
    expect(page.locator("blockquote").last).to_contain_text("2,000,000")
    click("Edit requests")
    text = page.locator("#requests")
    text.fill(
        text.input_value().replace(
            "30 calendar days after receipt", "25 calendar days after receipt"
        )
    )
    click("Compare drafts")
    expect(page.locator(".headline")).to_contain_text("2 of 3")
    click("New comparison")
    click("More examples")
    click("Orchid")
    expect(page.locator(".filled")).to_have_count(2)
    click("Compare drafts")
    expect(page.locator(".v2 blockquote")).to_have_count(2)
    expect(page.locator(".v2 mark")).to_have_text(["30 calendar days", "45 calendar days"])
    snap("orchid")
    click("Defer")
    page.get_by_label("Reviewer note").fill("Resolve sections 1 and 4 before proceeding.")
    click("Save review")
    expect(page.locator(".event")).to_contain_text("Resolve")
    page.reload()
    expect(page.locator(".event")).to_contain_text("Resolve")
    with page.expect_download() as dl:
        click("Export JSON")
    data = json.loads(dl.value.path().read_text())
    assert (
        data["reviews"][0]["decision"] == "deferred"
        and data["requests"][0]["outcome"] == "needs_review"
    )
    click("History")
    expect(page.locator(".history-row")).to_have_count(3)
    snap("history")
    page.locator(".history-row>button").first.click()
    expect(page.locator(".event")).to_contain_text("Resolve")
    click("Delete report")
    click("Cancel")
    click("Delete report")
    click("Delete permanently")
    expect(page.locator(".history-row")).to_have_count(2)
    click("New comparison")
    page.locator("input[type=file]").first.set_input_files(ROOT / "examples/D/v1.pdf")
    page.locator("input[type=file]").last.set_input_files(
        {
            "name": "Contract-Revision-" + "a" * 140 + ".pdf",
            "mimeType": "application/pdf",
            "buffer": b"%PDF-junk",
        }
    )
    click("Compare drafts")
    expect(page.locator("[role=alert]")).to_contain_text("revised")
    snap("invalid")
    page.locator("input[type=file]").last.set_input_files(ROOT / "examples/D/v2.pdf")
    click("Compare drafts")
    expect(page.locator(".headline")).to_contain_text("Comparison only")
    click("New comparison")
    click("More examples")
    click("Cedar")
    expect(page.locator(".filled")).to_have_count(2)
    click("Compare drafts")
    expect(page.locator(".reason")).to_contain_text("Possible reworded renewal")
    expect(page.locator(".v2 blockquote")).to_contain_text("further twelve months")
    click("Ask these drafts")
    click("Is there a renewal provision?")
    click("Search locally")
    expect(page.locator(".references article").first).to_be_visible()
    expect(page.locator(".references")).to_contain_text("Duration")
    snap("cedar-local")
    click("What changed without my asking?")
    expect(page.locator(".reply")).not_to_be_visible()
    click("Search locally")
    expect(page.locator(".references")).to_contain_text("800,000")
    expect(page.locator(".references")).not_to_contain_text("Duration")
    page.get_by_label("Question about these drafts").fill("What is the weather?")
    click("Search locally")
    expect(page.locator(".reply")).to_contain_text("No matching passages")
    expect(page.locator(".references article")).to_have_count(0)
    assert not problems, problems
    context.close()
    print(f"{width}px browser flow passed")


def run():
    shots = ROOT / "docs/images" if "--capture" in sys.argv else None
    with sync_playwright() as p, tempfile.TemporaryDirectory() as folder:
        browser = p.chromium.launch(channel=os.getenv("BROWSER_CHANNEL"))
        for width in (1366, 390):
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            url = f"http://127.0.0.1:{port}"
            env = dict(
                os.environ,
                CLAUSE_DB=f"{folder}/{width}.db",
                OPENAI_API_KEY="",
                GEMINI_API_KEY="",
                CLAUSE_MINILM_DIR="",
            )
            server = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "app.main:app",
                    "--port",
                    str(port),
                    "--log-level",
                    "error",
                ],
                cwd=ROOT,
                env=env,
            )
            try:
                for _ in range(60):
                    try:
                        if httpx.get(url + "/api/health", trust_env=False).is_success:
                            break
                    except httpx.HTTPError:
                        time.sleep(0.1)
                exercise(browser, url, width, shots)
            finally:
                server.terminate()
                server.wait()
        browser.close()


if __name__ == "__main__":
    run()
