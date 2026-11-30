# record_app.py: records the real local app (its own `python -m rangyuu.serve` on 8099 unless
# RANGYUU_URL is set) in English through Chrome's CDP screencast (real
# frames with their timestamps), for the demo's app shots. Desktop view by default (1280x720 at
# 1.5x = 1920x1080); RANGYUU_VIEW=phone for 430x932 at 2x. Modes: tour (shot 4: Now, a tapped
# cell, On board with the camera off, System), withdraw (shot 5A: starts `python -m rangyuu.serve`
# itself, stops that process mid-recording, then restarts it for the closing GO), watch <seconds>,
# go. Writes media/captures/app_<mode>.mp4 and a JSON log of timestamps, including every clip the
# page actually played (src, time, readyState, played from memory). RANGYUU_STREET=none leaves
# the street card empty; by default it shows the public demo location (never GPS).
import base64
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "media" / "captures"
URL = os.environ.get("RANGYUU_URL", "http://localhost:8080")
PHONE = ({"width": 430, "height": 932}, 2)
# The screencast ignores device_scale_factor and sends CSS pixels, so desktop renders a 1920x1080
# page at zoom 1.5: the layout is the one of a 1280x720 window, the frames are full HD.
DESKTOP = ({"width": 1920, "height": 1080}, 1)
ZOOM = "document.addEventListener('DOMContentLoaded', () => { document.documentElement.style.zoom = '1.5'; });"
# Logs every clip the page plays, as it plays it: the edit places that same file at that moment.
PLAYS = """const play = HTMLMediaElement.prototype.play;
HTMLMediaElement.prototype.play = function () {
  (window.__played = window.__played || []).push([this.cueUrl || this.src, Date.now() / 1000, this.readyState, this.src.startsWith("blob:")]);
  return play.call(this);
};"""


def state(page):
    return page.inner_text("#verdict-state")


def tour(page, log):
    page.wait_for_function("document.getElementById('verdict-state').textContent === 'GO'", timeout=15000)
    log.append(("now", time.time())); page.wait_for_timeout(4000)
    page.locator("#map-now").scroll_into_view_if_needed(); page.wait_for_timeout(1500)
    # The map redraws on every refresh, so click where the cell is rather than a node that may go.
    box = page.locator("#map-now rect.cell[data-cell='1,0']").bounding_box()
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    # The panel opens under the map, at the very end of the page: blank room below it lets it scroll to
    # the middle of the frame instead of staying half outside it. Only empty space is added.
    page.evaluate("document.body.style.paddingBottom = '45vh'")
    page.evaluate("document.getElementById('cell-detail').scrollIntoView({block: 'center', behavior: 'smooth'})")
    log.append(("cell", time.time())); page.wait_for_timeout(4500)
    page.mouse.wheel(0, -2000); page.wait_for_timeout(600)
    page.click(".tabs button[data-goto='caminata']")
    log.append(("onboard", time.time())); page.wait_for_timeout(4000)
    page.click(".tabs button[data-goto='sistema']")
    log.append(("system", time.time())); page.wait_for_timeout(3000)
    page.mouse.wheel(0, 500); page.wait_for_timeout(3000)


def watch(page, log, seconds):
    page.wait_for_function("document.getElementById('verdict-state').textContent === 'GO'", timeout=15000)
    page.click(".tabs button[data-goto='ahora']")          # the gesture that lets alerts sound
    log.append(("go", time.time()))
    end = time.time() + seconds
    seen = "GO"
    while time.time() < end:
        now = state(page)
        if now != seen:
            log.append((now, time.time())); seen = now
        page.wait_for_timeout(200)


def server(port):
    """The site's own process, so stopping it is a real stop, not a simulated one."""
    proc = subprocess.Popen([sys.executable, "-m", "rangyuu.serve", str(port)], cwd=ROOT,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(100):
        try:
            import urllib.request
            urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=0.5)
            return proc
        except Exception:
            time.sleep(0.1)
    proc.kill()
    sys.exit("the site did not start")


def withdraw(page, log, proc, port):
    page.wait_for_function("document.getElementById('verdict-state').textContent === 'GO'", timeout=15000)
    page.click(".tabs button[data-goto='ahora']")          # the gesture that lets alerts sound
    log.append(("go", time.time())); page.wait_for_timeout(5000)
    proc.terminate(); proc.wait(timeout=10)
    log.append(("server_stopped", time.time()))
    page.wait_for_function("document.getElementById('verdict-state').textContent === 'UNCERTAIN'", timeout=15000)
    log.append(("UNCERTAIN", time.time())); page.wait_for_timeout(7000)
    proc = server(port)
    log.append(("server_restarted", time.time()))
    page.wait_for_function("document.getElementById('verdict-state').textContent === 'GO'", timeout=15000)
    log.append(("GO_again", time.time())); page.wait_for_timeout(5000)
    return proc


class Screencast:
    """Collects the page's real frames from CDP and encodes them with their own timing."""

    def __init__(self, context, page, folder):
        self.folder, self.frames = folder, []
        folder.mkdir(parents=True, exist_ok=True)
        self.cdp = context.new_cdp_session(page)
        self.cdp.on("Page.screencastFrame", self._frame)
        # Without a max size CDP sends CSS pixels (1280x720); with it, the device pixels (1920x1080).
        self.cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 92, "everyNthFrame": 1,
                                               "maxWidth": 2560, "maxHeight": 2560})

    def _frame(self, event):
        path = self.folder / f"{len(self.frames):05d}.jpg"
        path.write_bytes(base64.b64decode(event["data"]))
        self.frames.append((path, event["metadata"]["timestamp"]))
        self.cdp.send("Page.screencastFrameAck", {"sessionId": event["sessionId"]})

    def stop(self, target):
        self.cdp.send("Page.stopScreencast")
        listing = self.folder / "frames.txt"
        rows = []
        for (path, at), (_, nxt) in zip(self.frames, self.frames[1:] + [(None, None)]):
            rows.append(f"file '{path.name}'\nduration {((nxt - at) if nxt else 0.5):.3f}")
        rows.append(f"file '{self.frames[-1][0].name}'")
        listing.write_text("\n".join(rows), encoding="utf-8")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(listing),
                        "-vf", "fps=30,scale=trunc(iw/2)*2:trunc(ih/2)*2", "-c:v", "libx264",
                        "-pix_fmt", "yuv420p", "-crf", "16", str(target)], check=True)
        return self.frames[0][1]


def main():
    mode = sys.argv[1]
    OUT.mkdir(parents=True, exist_ok=True)
    tmp = OUT / f"_{mode}"
    shutil.rmtree(tmp, ignore_errors=True)
    log = [("start", time.time())]
    target = OUT / f"app_{mode}.mp4"
    port, proc, url = 8099, None, URL
    if "RANGYUU_URL" not in os.environ:       # by default the recorder runs the site itself
        proc, url = server(port), f"http://127.0.0.1:{port}"
    view, scale = PHONE if os.environ.get("RANGYUU_VIEW") == "phone" else DESKTOP
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--autoplay-policy=no-user-gesture-required"])
        context = browser.new_context(viewport=view, device_scale_factor=scale, locale="en-US")
        page = context.new_page()
        page.add_init_script(PLAYS)
        if view == DESKTOP[0]:
            page.add_init_script(ZOOM)
        clips = []
        page.on("request", lambda r: clips.append((r.url.split("/voices/")[-1], time.time())) if "/voices/" in r.url else None)
        page.goto(url, wait_until="networkidle")
        if os.environ.get("RANGYUU_STREET", "demo") == "demo":
            # The street card shows the public demo location, chosen with a real click before the
            # recording starts; never GPS. It is labeled "not the site" on screen.
            page.click("#geo-demo")
            page.wait_for_function("(() => { const t = [...document.querySelectorAll('#geo-mini-map img')];"
                                   " return t.length > 0 && t.every(i => i.complete && i.naturalWidth); })()",
                                   timeout=20000)
            page.wait_for_timeout(500)
        cast = Screencast(context, page, tmp)
        log.append(("recording", time.time()))
        if mode == "tour":
            tour(page, log)
        elif mode == "withdraw":
            proc = withdraw(page, log, proc, port)
        elif mode == "watch":
            watch(page, log, float(sys.argv[2]))
        elif mode == "go":
            page.wait_for_function("document.getElementById('verdict-state').textContent === 'GO'", timeout=15000)
            page.wait_for_timeout(6000)
        played = page.evaluate("window.__played || []")
        first = cast.stop(target)
        context.close(); browser.close()
    if proc:
        proc.terminate(); proc.wait(timeout=10)
    shutil.rmtree(tmp, ignore_errors=True)
    (OUT / f"app_{mode}.json").write_text(json.dumps({"first_frame_epoch": first, "log": log, "clips": clips, "played": played}, indent=1), encoding="utf-8")
    print(target, log)


if __name__ == "__main__":
    main()
