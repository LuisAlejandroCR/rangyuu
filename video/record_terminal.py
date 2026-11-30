# record_terminal.py: records a terminal shot for the demo from a real command. It runs the command
# in the repo, keeps every output line with the time it arrived, and replays exactly those lines in a
# terminal-styled page captured by Chrome's screencast at 1920x1080. Long runs can be replayed faster
# (--speed); the frame then says so. Writes media/captures/term_<name>.mp4 plus the raw transcript.
# Usage: python video/record_terminal.py <name> [--speed N] -- <command...>
import html
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
from record_app import OUT, ROOT, Screencast  # noqa: E402

PAGE = """<!doctype html><meta charset="utf-8"><style>
body { margin: 0; background: #0c0c0c; color: #cccccc; font: 26px/1.35 "Cascadia Mono", Consolas, monospace; }
#t { padding: 28px 36px; white-space: pre-wrap; word-break: break-all; }
.p { color: #f9f1a5; }
.note { position: fixed; right: 28px; bottom: 22px; color: #8a8a8a; font: 20px "Segoe UI", sans-serif; }
</style><div id="t"></div><div class="note" id="note"></div>"""


def run(command):
    """The command's real output, line by line, with the seconds at which each line arrived."""
    started = time.time()
    proc = subprocess.Popen(command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8", errors="replace", bufsize=1)
    lines = [(round(time.time() - started, 3), line) for line in proc.stdout]
    proc.wait()
    return lines, proc.returncode


def main():
    name = sys.argv[1]
    split = sys.argv.index("--")
    opts, command = sys.argv[2:split], sys.argv[split + 1:]
    speed = float(opts[opts.index("--speed") + 1]) if "--speed" in opts else 1.0
    lines, code = run(command)
    # The line on screen is what was typed in that shell: for PowerShell, the command it ran.
    if command[0].lower().startswith("powershell"):
        shown = "> " + command[-1]
    elif command[0] in (sys.executable, "python"):
        shown = "> python " + " ".join(command[1:])
    else:
        shown = "> " + " ".join(command)
    (OUT / f"term_{name}.json").write_text(json.dumps(
        {"command": command, "exit": code, "speed": speed, "lines": lines}, indent=1), encoding="utf-8")

    tmp = OUT / f"_term_{name}"
    shutil.rmtree(tmp, ignore_errors=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(viewport={"width": 1920, "height": 1080}, device_scale_factor=1)
        page = context.new_page()
        page.set_content(PAGE)
        note = f"real output, replayed at {speed:g}x" if speed != 1 else ""
        page.evaluate("n => document.getElementById('note').textContent = n", note)
        cast = Screencast(context, page, tmp)
        page.wait_for_timeout(600)
        page.evaluate("""([cmd]) => { const t = document.getElementById('t');
            t.innerHTML = '<span class="p">' + cmd + '</span>\\n'; }""", [html.escape(shown)])
        page.wait_for_timeout(700)
        events = [[at / speed, text] for at, text in lines]
        page.evaluate("""(events) => { const t = document.getElementById('t');
            for (const [at, text] of events) setTimeout(() => { t.append(text); }, at * 1000); }""", events)
        page.wait_for_timeout(int((events[-1][0] if events else 0) * 1000) + 2500)
        cast.stop(OUT / f"term_{name}.mp4")
        context.close(); browser.close()
    shutil.rmtree(tmp, ignore_errors=True)
    print(OUT / f"term_{name}.mp4", "exit", code, "lines", len(lines))


if __name__ == "__main__":
    main()
