"""Opt in to a live browser check using the fictional Cedar drafts and a temporary DB."""

import argparse
import json
import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright
from smoke import server

NOTE = "Delete the entire renewal clause and give us 30 calendar days to pay after receipt."


def exercise(page, url, output):
    problems = []
    page.on("pageerror", lambda error: problems.append(str(error)))
    page.set_default_timeout(65000)

    def click(label):
        page.get_by_role("button", name=label, exact=True).first.click()

    def snap(name):
        if not output:
            return
        page.evaluate("document.fonts.ready")
        page.mouse.move(0, 0)
        for width in (1366, 390):
            page.set_viewport_size({"width": width, "height": 935})
            page.evaluate("scrollTo(0,0)")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), name
            path = output / (name + ("-mobile" if width == 390 else "") + ".png")
            # One viewport avoids repeated tiles after a desktop-to-phone resize.
            height = page.evaluate("document.documentElement.scrollHeight")
            page.set_viewport_size({"width": width, "height": height})
            page.evaluate(
                "new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))"
            )
            page.screenshot(path=path, animations="disabled")
        page.set_viewport_size({"width": 1366, "height": 935})

    page.goto(url, wait_until="networkidle")
    click("More examples")
    click("Cedar")
    expect(page.locator(".filled")).to_have_count(2)
    click("Draft with Gemini")
    page.locator("#note").fill(NOTE)
    click("Send note to Gemini")
    page.locator("#draft, .builder [role=alert]").first.wait_for()
    if not page.locator("#draft").count():
        raise RuntimeError(page.locator(".builder [role=alert]").inner_text())
    assert len(page.locator("#draft").input_value().splitlines()) == 2
    snap("builder")
    click("Use these edits")
    print("Gemini proposed two edits.")
    click("Gemini")
    expect(page.get_by_role("button", name="Compare drafts")).to_be_disabled()
    page.locator(".consent input").check()
    click("Swap drafts")
    expect(page.locator(".consent input")).not_to_be_checked()
    click("Swap drafts")
    page.locator(".consent input").check()
    snap("cedar-form")
    click("Compare drafts")
    page.locator(".headline").wait_for()
    snap("cedar")
    with page.expect_download() as dl:
        click("Export JSON")
    data = json.loads(dl.value.path().read_text())
    if output:
        (output / "cedar.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
    print(
        {
            k: data[k]
            for k in (
                "mode_used",
                "model",
                "tokens",
                "semantic",
                "ai_passages",
                "warnings",
                "summary",
            )
        }
    )
    assert data["mode_used"] == "gemini" and data["insights"] and data["ai_passages"] == 8
    assert {r["topic"]: r["outcome"] for r in data["requests"]} == {
        "renewal": "needs_review",
        "payment": "implemented",
    }
    assert data["unexpected_topics"] == ["liability"]
    assert all(b["source_ids"] for b in data["insights"])
    click("Ask these drafts")
    click("Is there a renewal provision?")
    click("Ask Gemini")
    page.locator(".reply").wait_for()
    snap("ask")
    reply = page.locator(".reply")
    print(reply.inner_text())
    expect(reply).to_contain_text(re.compile("review", re.I))
    expect(reply.locator(".references")).to_contain_text("Duration")
    expect(reply.locator(".references")).to_contain_text("Renewal")
    expect(reply).to_contain_text(data["model"])
    click("Close questions")
    page.locator(".insights button").first.click()
    expect(page.locator(".tabs button").last).to_have_attribute("aria-pressed", "true")
    click("Defer")
    page.get_by_label("Reviewer note").fill("Check the revised wording before approval.")
    click("Save review")
    expect(page.locator(".event")).to_contain_text("before approval")
    page.reload(wait_until="networkidle")
    expect(page.locator(".headline")).to_be_visible()
    assert not problems, problems
    print("Live Gemini browser flow passed.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--send-fictional-excerpts",
        action="store_true",
        required=True,
        help="Send the sample note, excerpts, facts and question to Google. Uses quota.",
    )
    parser.add_argument("--saved-key", action="store_true")
    parser.add_argument(
        "--output", type=Path, help="New folder for screenshots and the sample export."
    )
    args = parser.parse_args()
    if args.output:
        args.output.mkdir(parents=True, exist_ok=False)
    with (
        TemporaryDirectory() as temp,
        server(Path(temp) / "demo.db", live=True, saved=args.saved_key) as client,
    ):
        if not client.get("/api/health").json()["gemini"]:
            raise SystemExit("Configure Gemini on the server first.")
        with sync_playwright() as p:
            browser = p.chromium.launch(channel=os.getenv("BROWSER_CHANNEL"))
            page = browser.new_page(viewport={"width": 1366, "height": 935})
            exercise(page, str(client.base_url), args.output)
            browser.close()


if __name__ == "__main__":
    main()
