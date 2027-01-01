"""Films the dashboard while a command runs: record.py FOLDER COMMAND...

Takes a picture every two seconds and names it after the time, so that it can be matched with the results later. Ends
with the exit code of the command. Needs Chrome, and Playwright from `uv run --with playwright`.
"""

import subprocess
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from playwright.sync_api import Error, Page, sync_playwright

PORT = 3000
EVERY = 2  # seconds
AFTER = 20  # seconds to keep filming when the command is done


@contextmanager
def dashboard() -> Iterator[Page]:
    tunnel = subprocess.Popen(["kubectl", "-n", "triage", "port-forward", "service/grafana", f"{PORT}:3000"])
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="chrome")
            page = browser.new_page(viewport={"width": 1600, "height": 900}, color_scheme="dark")
            time.sleep(3)  # until the tunnel is open
            page.goto(f"http://localhost:{PORT}/d/canary?kiosk&theme=dark")
            page.get_by_text("Share of the complaints that each release answers").wait_for(timeout=60_000)
            page.wait_for_timeout(5000)
            # Without a refresh, all pictures would be the same. Better to stop here than to find out afterwards.
            with page.expect_request("**/api/ds/query*", timeout=10_000):
                pass
            yield page
    finally:
        tunnel.terminate()


def main(folder: Path, command: list[str]) -> int:
    folder.mkdir(parents=True, exist_ok=True)
    with dashboard() as page:
        running, until = subprocess.Popen(command), None
        while until is None or time.time() < until:
            try:
                page.screenshot(path=folder / f"{time.time():.1f}.png")
            except Error as error:  # A missing picture is no reason to stop the command.
                print(f"No picture: {error}", file=sys.stderr)
            page.wait_for_timeout(EVERY * 1000)
            if until is None and running.poll() is not None:
                until = time.time() + AFTER
    return running.returncode


if __name__ == "__main__":
    raise SystemExit(main(Path(sys.argv[1]), sys.argv[2:]))
