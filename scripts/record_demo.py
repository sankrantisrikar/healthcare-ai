"""Record the guided demo from a real local run.

  python -m scripts.record_demo

Produces, all from the same run:
  docs/media/desk.png, phone.png   screenshots of the reviewed letter
  docs/media/demo.mp4, demo.gif    the walkthrough
  docs/demo/                       static replay of the server's answers (no server needed)

Refuses to run with uncommitted code, so the commit written into the replay is the code that ran.
"""

import json
import shutil
import subprocess
import tempfile
import threading
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlparse

import imageio_ffmpeg
from playwright.sync_api import Error, sync_playwright

from denials.server import STATIC, Desk, recordings, start
from denials.store import Store

ROOT = Path(__file__).resolve().parent.parent
MEDIA, REPLAY = ROOT / "docs" / "media", ROOT / "docs" / "demo"
SIZE = {"width": 1366, "height": 850}
READ_SECONDS = [8, 8, 9, 7, 7, 8, 10, 10]  # time to read each step before the next click
READY = "body[data-state=ready]"


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True, text=True).stdout.strip()


def open_browser(p):
    try:
        return p.chromium.launch()
    except Error:
        return p.chromium.launch(channel="chrome")


def save_answers(page, responses):
    """Keep every API answer under the key that api.js looks up in the replay."""
    def keep(response):
        request = response.request
        path = urlparse(request.url).path
        if path.startswith("/api/"):
            body = f" {request.post_data}" if request.post_data else ""
            responses[f"{request.method} {path}{body}"] = {"status": response.status, "content": response.json()}
    page.on("response", keep)


def walk(page):
    page.get_by_role("button", name="Guided demo").click()
    for step, seconds in enumerate(READ_SECONDS, start=1):
        page.get_by_text(f"Step {step} of {len(READ_SECONDS)}").wait_for()
        page.wait_for_selector(READY)
        page.wait_for_timeout(1000)
        if step == 3:
            page.screenshot(path=MEDIA / "desk.png")
        page.wait_for_timeout(seconds * 1000)
        page.locator("#guide-next").hover()
        page.wait_for_timeout(300)
        page.locator("#guide-next").click()


def build_replay(responses, commit):
    if REPLAY.exists():
        shutil.rmtree(REPLAY)
    shutil.copytree(STATIC, REPLAY)
    page = REPLAY / "index.html"
    html = page.read_text()
    for live, replay in [('name="app-mode" content="live"', 'name="app-mode" content="replay"'),
                         ('id="replay-notice" hidden></div>', 'id="replay-notice">Recorded replay: saved answers.</div>')]:
        assert html.count(live) == 1
        html = html.replace(live, replay)
    page.write_text(html)
    data = {"recorded_at": datetime.now(UTC).isoformat(timespec="seconds"), "commit": commit, "responses": responses}
    (REPLAY / "replay.json").write_text(json.dumps(data, separators=(",", ":")) + "\n")


def encode(video):
    command = [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-i", str(video)]
    subprocess.run([*command, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "24", "-movflags", "+faststart",
                    str(MEDIA / "demo.mp4")], check=True)
    subprocess.run([*command, "-vf",
                    "fps=1.5,scale=800:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=128:stats_mode=diff[p];"
                    "[b][p]paletteuse=dither=none:diff_mode=rectangle", str(MEDIA / "demo.gif")], check=True)


def main():
    if git("status", "--porcelain", "--", "denials", "scripts", "results", "data"):
        raise SystemExit("Commit your code first, so the recording can name the commit it shows.")
    commit = git("rev-parse", "--short", "HEAD")
    MEDIA.mkdir(parents=True, exist_ok=True)
    server = start(Desk(Store(), recordings()))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    link, responses = f"http://127.0.0.1:{server.server_port}/", {}
    with tempfile.TemporaryDirectory() as folder, sync_playwright() as p:
        browser = open_browser(p)
        context = browser.new_context(viewport=SIZE, record_video_dir=folder, record_video_size=SIZE)
        page = context.new_page()
        save_answers(page, responses)
        page.goto(link)
        page.wait_for_selector(READY)
        page.wait_for_timeout(1500)
        walk(page)
        for value in page.locator("#sample option").evaluate_all("all => all.map(o => o.value)"):
            if f"POST /api/samples/{value}" not in responses:
                page.locator("#sample").select_option(value)
                page.wait_for_selector(READY)
        page.wait_for_timeout(500)
        context.close()
        phone = browser.new_page(viewport={"width": 390, "height": 844})
        phone.goto(link)
        phone.wait_for_selector(READY)
        phone.locator("#letter-part").scroll_into_view_if_needed()
        phone.evaluate("document.getElementById('letter-part').scrollIntoView()")
        phone.screenshot(path=MEDIA / "phone.png")
        browser.close()
        encode(next(Path(folder).glob("*.webm")))
    server.shutdown()
    build_replay(responses, commit)
    print(f"Recorded at commit {commit}. Wrote {MEDIA} and {REPLAY}")


if __name__ == "__main__":
    main()
