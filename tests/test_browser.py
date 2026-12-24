"""Drive the live page and, once recorded, the static replay."""

import functools
import http.server
import re
import threading
from pathlib import Path

import pytest

from denials.server import Desk, recordings, start
from denials.store import Store

from .test_reading import LETTER

playwright = pytest.importorskip("playwright.sync_api")
REPLAY = Path(__file__).resolve().parent.parent / "docs" / "demo"
READY = "body[data-state=ready]"
SLOW = 60_000
EXPECTED = [  # text that must be on the page at each step
    ("#count", "1 of 8"), ("li.open", "earlier values were right"), ("li.open", "0.97 is needed"),
    ("li.open .refused", "not in the letter"), ("li.open", "Corrected"), ("#history tr.person", "Sam (demo)"),
    ("li.open", "Duplicate claim"), ("#trust-text", "0 of 203"),
]


@pytest.fixture(scope="module")
def browser():
    with playwright.sync_playwright() as p:
        for options in ({}, {"channel": "chrome"}):
            try:
                browser = p.chromium.launch(**options)
                break
            except playwright.Error:
                continue
        else:
            pytest.skip("no browser installed")
        yield browser
        browser.close()


def serve(server, path=""):
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/{path}"
    server.shutdown()
    server.server_close()


@pytest.fixture(scope="module")
def link():
    yield from serve(start(Desk(Store(), recordings())))


@pytest.fixture(scope="module")
def replay_link():
    if not (REPLAY / "replay.json").exists():
        pytest.skip("not recorded yet: make record")

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

    handler = functools.partial(Quiet, directory=REPLAY.parent)
    yield from serve(http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler), "demo/")


@pytest.fixture(params=[(1366, 850), (390, 844)], ids=["desktop", "phone"])
def page(browser, request):
    width, height = request.param
    page = browser.new_page(viewport={"width": width, "height": height}, reduced_motion="reduce")
    page.set_default_timeout(SLOW)
    page.problems = []
    page.on("pageerror", lambda error: page.problems.append(str(error)))
    yield page
    page.close()
    assert not page.problems


def open_ready(page, link):
    page.goto(link)
    page.wait_for_selector(READY)


def fits(page):
    return page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def walk(page, live):
    page.get_by_role("button", name="Guided demo").click()
    for number, (place, text) in enumerate(EXPECTED, start=1):
        page.get_by_text(f"Step {number} of {len(EXPECTED)}").wait_for()
        page.wait_for_selector(READY)
        assert text in page.locator(place).first.inner_text(), f"step {number}"
        assert fits(page), f"step {number}"
        assert live or ("Recorded replay" in page.locator("#guide-count").inner_text()
                        and page.locator("#replay-notice").bounding_box()["y"] == pytest.approx(0, abs=1))
        page.locator("#guide-next:enabled").click()
    page.locator("#guide").wait_for(state="hidden")


def test_opens_at_the_top_and_fits(page, link):
    open_ready(page, link)
    assert page.evaluate("scrollY") == 0 and fits(page)
    assert page.locator("#replay-notice").is_hidden()


def test_guided_demo_live(page, link):
    open_ready(page, link)
    walk(page, live=True)


def test_guided_demo_replay(page, replay_link):
    page.goto(replay_link)
    assert page.locator("#replay-notice").is_visible()
    page.wait_for_selector(READY)
    assert page.evaluate("scrollY") == 0 and page.locator("#file").is_disabled()
    walk(page, live=False)
    page.locator("#sample").select_option("unseen")
    page.wait_for_selector(READY)
    page.locator("#fields button.row", has_text="Denied amount").click()
    assert page.locator("li.open form button:enabled").count() == 0
    walk(page, live=False)


def test_guided_demo_with_slow_answers(browser, link):
    page = browser.new_page()
    page.set_default_timeout(SLOW)

    def delay(route):
        page.wait_for_timeout(700)
        route.continue_()

    page.route("**/api/**", delay)
    open_ready(page, link)
    walk(page, live=True)
    page.close()


def test_every_mark_shows_the_text_of_its_value(page, link):
    open_ready(page, link)
    marked = page.locator('#letter mark[data-field="claim_number"]').all_inner_texts()
    assert marked == [page.locator("#fields strong").first.inner_text()]
    page.locator('#letter mark[data-field="claim_number"]').click()
    assert "Claim number" in page.locator("li.open").inner_text()


def test_reviewer_corrects_a_value_by_hand(page, link):
    open_ready(page, link)
    page.locator("#file").set_input_files({"name": "mine.txt", "mimeType": "text/plain", "buffer": (
        LETTER + "Denied amount: $77.00\n").encode()})
    page.get_by_text("Read by rules only").wait_for()
    page.wait_for_selector(READY)
    page.locator("#fields button.row", has_text="Denied amount").click()
    page.get_by_role("button", name="Use “$77.00”").click()
    page.get_by_text("Enter your name first").wait_for()
    page.get_by_label("Your name").fill("Ana")
    page.get_by_label("Text from the letter").fill("$78.00")
    page.get_by_role("button", name="Save this text").click()
    page.get_by_text("This text is not in the letter").wait_for()
    page.get_by_label("Text from the letter").fill("$77.00")
    page.keyboard.press("Enter")
    page.locator("#history tr.person").wait_for()
    assert "Ana" in page.locator("#history tr.person").inner_text()
    assert "$77.00" in page.locator("li.open strong").inner_text()


def test_refused_file_and_dead_server_are_explained(browser, link):
    page = browser.new_page()
    page.set_default_timeout(SLOW)
    open_ready(page, link)
    page.locator("#file").set_input_files({"name": "x.txt", "mimeType": "text/plain", "buffer": b"%PDF-1.4"})
    page.get_by_text("Only plain text is read").wait_for()
    page.wait_for_selector(READY)
    page.route(re.compile("api/samples"), lambda route: route.abort())
    page.locator("#sample").select_option("unseen")
    page.get_by_text("The server did not answer").wait_for()
    page.unroute(re.compile("api/samples"))
    page.locator("#sample").select_option("planted")
    page.get_by_text("6 of 8 values need a person").wait_for()
    assert page.locator("#problem").is_hidden()
    page.close()
