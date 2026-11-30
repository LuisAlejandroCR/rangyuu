# build_cut.py: assembles the demo video with FFmpeg and Pillow from the real captures in
# media/captures, the cards in media/cards and the ElevenLabs narration in media/audio, in the layout
# of the reference cuts (knowni, blinkagenty): REAL capture as a card, section label and two-line
# headline beside it, caption box, step bar. Every scene is data below (time, source, trim, copy).
# Writes media/cut/rangyuu_cut1.mp4, .en.srt and .plan.json; never touches the originals.
import json
import os
import shutil
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
MEDIA = ROOT / "media"
CAP, CARDS, AUDIO = MEDIA / "captures", MEDIA / "cards", MEDIA / "audio"
# Illustrative reenactments generated with ElevenLabs (docs/submission.md §7), checked frame by frame
# 2026-10-22. They never prove anything: each one carries a real app screen as an inset and a label.
REEN = MEDIA / "reenactments"
REENACT = "Illustrative reenactment, generated with ElevenLabs: one possible application. The inset app screen is real."
OUT = MEDIA / "cut"
WORK = OUT / "_work"
W, H, FPS = 1920, 1080, 30
FONTS = Path("C:/Windows/Fonts")
FONT_DT = "C\\:/Windows/Fonts/segoeui.ttf"

# Palette chosen 2026-10-22 (docs/submission.md §6): cacao, cream, peach.
BG, SURFACE, TEXT, MUTED, ACCENT, BORDER = "#241713", "#33211B", "#FFF2E8", "#E9C3A5", "#E89B7D", "#624637"

# Narration takes in script order. Block 7 is split at its pause after "...with the app still open."
# so the app's real "link lost" alert sounds alone, not under the voice.
TAKES = ["New tts node.mp3"] + [f"New tts node ({i}).mp3" for i in range(1, 11)]
GAP = 0.5
SPLIT_7 = 3.55              # inside the silence 3.10-4.00 s of take 7
ALERT_ROOM = 3.2            # linkLost.mp3 lasts 2.90 s
END_CARD = 3.0
ALERT = ROOT / "mobile" / "assets" / "voices" / "lumina" / "en" / "linkLost.mp3"   # the file /voices/ serves

DEMO = "Demo site: simulated floor feed, not a live Ring stream."
STEPS = ["Idea", "Ring", "Floor map", "Contract", "Measured", "On board", "Link lost", "Supervised", "Verified"]

# Tilo (docs/brand/tilo): decorative, animated, in one corner on every other panel scene, head and torso
# only, on a diagonal with the head toward the middle of the frame. It never covers the capture card
# (y 146-852), the section label or the caption, never sits on a reenactment, and a scene whose text
# names a decision word only gets a bottom corner, far from the headline.
TILO_PEEK, TILO_SIT = CARDS / "tilo_peek_up.mov", CARDS / "tilo_sit.mov"
# Upper body crops (alpha boxes measured 2026-10-22 on the 480x400 clips): head, ivory band and fins.
POSES = {"peek_up": (TILO_PEEK, 300, 122, 90, 278),
         "sit": (TILO_SIT, 300, 150, 90, 160)}
DECISION_WORDS = ("GO", "STOP", "CAUTION", "UNCERTAIN", "PROCEED", "HOLD", "UNKNOWN")
CORNERS = ["bottom-left", "top-right", "bottom-right", "top-left"]
TILT = 0.6
# Free band per corner: the bottom one ends at the step bar and the card (y 870), the top one at the
# section label and the card (y 140). The pose is scaled so its visible part fills that band.
BAND = {"bottom": 210, "top": 138}
SHOWN = 0.74                     # share of the rotated pose inside the frame; the cut end stays outside


def tilo(pose, corner):
    """(clip, filter, x, y): upper body tilted toward the middle of the frame, cut end past the corner."""
    clip, cw, ch, cx, cy = POSES[pose]
    angle = {"bottom-left": TILT, "bottom-right": -TILT, "top-left": 3.14159 - TILT,
             "top-right": 3.14159 + TILT}[corner]
    rot = f"rotate=a={angle}:ow=rotw({angle}):oh=roth({angle}):c=none"
    base = f"format=rgba,crop={cw}:{ch}:{cx}:{cy},{rot}"
    _, by0, _, by1 = _alpha_box(clip, base)
    scale = BAND[corner.split("-")[0]] / (SHOWN * (by1 - by0))
    filt = f"format=rgba,crop={cw}:{ch}:{cx}:{cy},scale={round(cw * scale / 2) * 2}:{round(ch * scale / 2) * 2},{rot}"
    x0, y0, x1, y1 = _alpha_box(clip, filt)
    bw, bh = x1 - x0, y1 - y0
    out_x, out_y = (1 - SHOWN) * bw, (1 - SHOWN) * bh
    x = -x0 - out_x if corner.endswith("left") else W + out_x - x1
    y = H + out_y - y1 if corner.startswith("bottom") else -y0 - out_y
    return clip, filt, int(x), int(y)


_BOXES = {}


def _alpha_box(clip, filt):
    key = (clip, filt)
    if key not in _BOXES:
        probe = WORK / f"tilo_probe_{len(_BOXES)}.png"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", "1", "-i", str(clip), "-vf", filt,
                        "-frames:v", "1", str(probe)], check=True)
        _BOXES[key] = Image.open(probe).getchannel("A").getbbox()
    return _BOXES[key]


def tilo_plan(scenes):
    """Scene index -> (pose, corner) for every other panel scene, cycling the four corners."""
    plan, k, shown = {}, 0, 0
    for i, (_, _, kind, _, _, panel) in enumerate(scenes):
        if panel is None or kind == "reenact":
            continue
        k += 1
        if k % 2 == 0:
            continue
        corner = CORNERS[shown % 4]
        words = f"{panel['head']} {panel['sub']}".replace("\n", " ")
        if corner.startswith("top") and any(w in words for w in DECISION_WORDS):
            corner = corner.replace("top", "bottom")
        plan[i] = (["peek_up", "sit"][shown % 2], corner)
        shown += 1
    return plan


# Sections whose description sits on the right (capture on the left), alternating with the others.
MIRRORED = ("02", "04", "06", "08")
# Push-ins, by headline: (focus x, focus y as 0-1 of the capture, zoom, start s, ramp s). Each one
# holds HOLD seconds and zooms back out.
HOLD = 2.0
PUSH = {"A floor map,\nnot a picture.": (0.7, 0.45, 1.6, 2.6, 1.4),
        "Only PROCEED\nauthorizes.": (0.22, 0.32, 1.6, 1.0, 1.5),
        "No evidence,\nno permission.": (0.72, 0.5, 1.5, 0.5, 1.5),
        "Stop the server.\nPermission goes.": (0.22, 0.32, 1.6, 4.2, 1.2),
        "Evidence back,\nGO again.": (0.22, 0.32, 1.5, 0.6, 1.5)}


def layout(panel):
    """(card x, column x) for the panel: capture right by default, left on mirrored sections."""
    if panel["label"][:2] in MIRRORED:
        return 70, W - 110 - COL_W
    return CARD[0], COL_X

# Card geometry: the capture sits on the right, the headline column on the left.
CARD = (610, 150, 1240, 698)            # x, y, w, h (16:9)
COL_X, COL_W = 110, 450

# How much of a capture a scene may use before it holds its last frame: (file, in) -> seconds.
LIMITS = {("app_tour.mp4", 3.6): 7.0,      # the tapped cell, before On board
          ("app_tour.mp4", 10.75): 3.9,    # On board, before System
          ("app_withdraw.mp4", 9.0): 6.6}  # UNCERTAIN, before the server restarts
# 16:9 regions of the captures shown in the card.
REGIONS = {"zoom816": "crop=1200:675:0:150", "zoom09": "crop=1200:675:720:200", "zoom22": "crop=1200:675:0:300"}


# Terminal captures: the card takes the size of the text block, centered in the card area with even
# margins, instead of a 16:9 frame that is mostly black. Width caps keep the type readable (a longer
# wrapped line is cut at the cap).
TERMINALS = {"shot2_ring_code.mp4": 1600, "shot3_whep.mp4": 1500, "term_measured.mp4": 1920,
             "term_pytest.mp4": 1500}
_TEXT = {}


def text_box(src):
    """Crop (x, y, w, h) around the text of the capture's last frame, with a 40 px margin."""
    if src.name not in _TEXT:
        probe = WORK / f"text_{src.stem}.png"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-sseof", "-0.1", "-i", str(src), "-frames:v", "1",
                        str(probe)], check=True)
        img = Image.open(probe).convert("L")
        img = img.crop((0, 0, img.width, img.height - 60))            # skip the replay note at the foot
        x0, y0, x1, y1 = img.point(lambda v: 255 if v > 90 else 0).getbbox()
        x0, y0 = max(x0 - 40, 0), max(y0 - 40, 0)
        x1, y1 = min(x1 + 40, img.width), min(y1 + 40, img.height)
        w = min(x1 - x0, TERMINALS[src.name])
        _TEXT[src.name] = (x0, y0, w - w % 2, (y1 - y0) - (y1 - y0) % 2)
    return _TEXT[src.name]


def card_rect(panel, kind, src):
    """The card for a scene: 16:9 by default; a terminal gets its text block's shape, centered."""
    x = layout(panel)[0]
    _, y, w, h = CARD
    if kind == "clip" and src is not None and src.name in TERMINALS:
        _, _, cw, ch = text_box(src)
        th = min(h, round(w * ch / cw))
        tw = round(th * cw / ch) if th == h else w
        return x + (w - tw) // 2, y + (h - th) // 2, tw - tw % 2, th - th % 2
    return x, y, w, h


def duration(path):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                          "-of", "csv=p=0", str(path)], text=True))


def timeline():
    starts, at = [], 0.0
    for i, take in enumerate(TAKES):
        starts.append(at)
        at += duration(AUDIO / take) + GAP + (ALERT_ROOM if i == 7 else 0)
    return starts, at - GAP


def withdraw_log():
    data = json.loads((CAP / "app_withdraw.json").read_text(encoding="utf-8"))
    first = data["first_frame_epoch"]
    log = {k: v - first for k, v in data["log"]}
    played = [(src.rsplit("/", 1)[-1], at - first, memory) for src, at, _, memory in data["played"]]
    return log, played


def P(label, head, sub="", step=None, caption="", pip=None):
    return {"label": label, "head": head, "sub": sub, "step": step, "caption": caption, "pip": pip}


def plan():
    s, voice_end = timeline()
    log, played = withdraw_log()
    lost = next(at for name, at, _ in played if name == "linkLost.mp3")
    alert_at = s[7] + SPLIT_7 + 0.15
    w0 = lost - (alert_at - s[7])
    end = voice_end + GAP
    wd, tour, term = CAP / "app_withdraw.mp4", CAP / "app_tour.mp4", CAP / "term_measured.mp4"
    scenes = [
        # (start, end, kind, source, in, panel)
        (0.0, 4.0, "card", CARDS / "supervised.mp4", 0.0, None),
        # Data beat (~5 %), on screen only. Read 2026-10-22 at
        # https://www.who.int/news-room/fact-sheets/detail/assistive-technology (dated 2 Jan 2024).
        (4.0, 11.4, "data", None, 0.0, None),
        (11.4, s[2], "clip", wd, 0.2, P("01 · The idea", "One route.\nRight now.",
         "Can this path be traversed? The building's cameras help answer.", 0, DEMO)),
        (s[2], s[2] + 7.45, "clip", CAP / "shot2_ring_code.mp4", 3.4, P("02 · Ring", "Ring is the\ninfrastructure.",
         "Device discovery from Python over the Ring API.", 1, "Device IDs masked.")),
        (s[2] + 7.45, s[3], "still", ROOT / "fixtures" / "ring" / "playground_frame_120.png", 0.0,
         P("02 · Ring", "Developer\nPlayground.", "A canned clip: it exercises the integration, it measures no floor.", 1,
           "Ring Developer Playground: simulated demo feed. Frame decoded over WHEP, 2026-09-15. Device ID covered.")),
        (s[3], s[4], "clip", tour, 3.6, P("03 · Floor map", "A floor map,\nnot a picture.",
         "Each cell carries a state, a confidence and an age. Evidence expires.", 2, DEMO)),
        (s[4], s[4] + 6.5, "clip", wd, 0.2, P("04 · The contract", "Only PROCEED\nauthorizes.",
         "GO = PROCEED · STOP = HOLD · UNCERTAIN = UNKNOWN", 3, DEMO)),
        (s[4] + 6.5, s[5], "clip", wd, 9.0, P("04 · The contract", "No evidence,\nno permission.",
         "Missing, stale or contradictory evidence: HOLD or UNKNOWN.", 3, DEMO)),
        (s[5], s[5] + 6.5, "clip", CAP / "shot3_whep.mp4", 3.4, P("05 · Measured", "Live WHEP\nsession.",
         "Ring Developer Playground, decoded outside the browser.", 4, "Session and device IDs masked.")),
        (s[5] + 6.5, s[5] + 9.0, "clip", term, 0.0, P("05 · Measured", "Every number\nhas a date.",
         "The README table, with a repeatable command for each.", 4, "")),
        (s[5] + 9.0, s[5] + 13.4, "zoom816", term, 0.0, P("05 · Measured", "8.16 ms\nper frame.",
         "Decode, inference and decision over 400 frames, 2026-09-15.", 4, "")),
        (s[5] + 13.4, s[5] + 18.6, "zoom09", term, 0.0, P("05 · Measured", "0.9 cm\nover 61 cm.",
         "Tape-measured floor, filmed with a phone; points left out of the fit.", 4, "")),
        (s[5] + 18.6, s[6], "clip", tour, 14.8, P("05 · Measured", "The app shows\nthe same error.",
         "System screen: measured, not fitted.", 4, DEMO)),
        # Scene 2: from 3.6 s the chair is still and she looks ahead (1.5-3.0 s she looks at the floor).
        (s[6], s[6] + 2.4, "reenact", REEN / "scene2_onboard_corridor.mp4", 3.6, P("06 · On board", "A different\nlane.",
         "The phone camera on the vehicle only warns.", 5, REENACT, (tour, 10.75, "left"))),
        (s[6] + 2.4, s[6] + 8.4, "clip", tour, 10.75, P("06 · On board", "A different\nlane.",
         "The phone camera on the vehicle only warns.", 5, DEMO)),
        (s[6] + 8.4, s[7], "zoom22", term, 0.0, P("06 · On board", "22 %\nprecision.",
         "So it warns. Stopping has to be earned.", 5, "Measured 2026-09-16.")),
        (s[7], s[8], "clip", wd, w0, P("07 · Link lost", "Stop the server.\nPermission goes.",
         "GO becomes UNCERTAIN on the next poll. The alert plays from memory.", 6, DEMO)),
        (s[8], s[8] + 4.0, "card", CARDS / "supervised.mp4", 0.0, None),
        # Scene 3: 2.5-5.5 s, she looks at the tablet with the chair stopped (wheel still within 3 px).
        (s[8] + 4.0, s[8] + 7.0, "reenact", REEN / "scene3_tablet_stand.mp4", 2.5, P("08 · Supervised",
         "The operator\nstays responsible.", "Rangyuu adds evidence. It never steers or brakes.", 7, REENACT,
         (tour, 14.8, "right"))),
        (s[8] + 7.0, s[8] + 11.0, "clip", tour, 14.8, P("08 · Supervised", "The operator\nstays responsible.",
         "Rangyuu adds evidence. It never steers or brakes.", 7, DEMO)),
        (s[8] + 11.0, s[9], "planned", None, 0.0, None),
        (s[9], s[10], "clip", CAP / "term_pytest.mp4", 0.4, P("09 · Verified", "238 tests\npass.",
         "Narration and alert clips: ElevenLabs. Nothing calls it at runtime.", 8,
         "Real output of python -m pytest -q, replayed at 20x.")),
        (s[10], end, "clip", wd, log["GO_again"] - 0.4, P("09 · Verified", "Evidence back,\nGO again.",
         "After restarting the site's server.", 8, DEMO)),
        (end, end + END_CARD, "card", CARDS / "end.mp4", 0.0, None),
    ]
    events = {"alert_at": alert_at, "server_stop_at": s[7] + (log["server_stopped"] - w0),
              "uncertain_at": s[7] + (log["UNCERTAIN"] - w0), "w0": w0,
              "stop_5a": log["server_restarted"] - 0.2, "starts": s, "end": end + END_CARD, "played": played}
    return scenes, events


# --- drawing ------------------------------------------------------------------------------------

def font(bold, size):
    return ImageFont.truetype(str(FONTS / ("segoeuib.ttf" if bold else "segoeui.ttf")), size)


def wrap(draw, text, face, width):
    lines = []
    for paragraph in text.split("\n"):
        line = ""
        for word in paragraph.split(" "):
            test = f"{line} {word}".strip()
            if draw.textlength(test, font=face) <= width or not line:
                line = test
            else:
                lines.append(line)
                line = word
        lines.append(line)
    return lines


def text_block(draw, xy, text, face, fill, width, gap=1.18):
    x, y = xy
    for line in wrap(draw, text, face, width):
        draw.text((x, y), line, font=face, fill=fill)
        y += int(face.size * gap)
    return y


def step_bar(draw, active):
    left, right, y = 400, W - 400, 990
    draw.line((left, y, right, y), fill=BORDER, width=2)
    face = font(False, 22)
    for k, name in enumerate(STEPS):
        x = left + (right - left) * k / (len(STEPS) - 1)
        on = k == active
        r = 8 if on else 5
        draw.ellipse((x - r, y - r, x + r, y + r), fill=ACCENT if on else BORDER)
        tw = draw.textlength(name, font=face)
        tx = x - tw / 2
        draw.text((tx, y + 16), name, font=face, fill=ACCENT if on else MUTED)


def panel_png(i, panel, rect=None, corner=None):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    card_x, col = layout(panel)
    d.text((col, 150), panel["label"].upper(), font=font(True, 24), fill=ACCENT)
    y = text_block(d, (col, 192), panel["head"], font(True, 56), TEXT, COL_W, 1.12)
    if panel["sub"]:
        text_block(d, (col, y + 22), panel["sub"], font(False, 28), MUTED, COL_W, 1.3)
    if panel["caption"]:
        face = font(False, 22)
        lines = wrap(d, panel["caption"], face, COL_W - 36)
        top = CARD[1] + CARD[3] - (len(lines) * 30 + 28)
        d.rounded_rectangle((col, top, col + COL_W, CARD[1] + CARD[3]), 14, fill=SURFACE)
        for k, line in enumerate(lines):
            d.text((col + 18, top + 14 + 30 * k), line, font=face, fill=MUTED)
    x, y, w, h = rect or (card_x, *CARD[1:])
    d.rounded_rectangle((x - 4, y - 4, x + w + 4, y + h + 4), 18, outline=BORDER, width=3)
    brand_x = card_x + CARD[2] - 330
    if not (corner == "top-right" and brand_x > W / 2):     # Tilo takes that corner
        d.text((brand_x, 92), "RANGYUU · RING TRACK", font=font(False, 20), fill=MUTED)
    if panel["step"] is not None:
        step_bar(d, panel["step"])
    path = WORK / f"panel{i:02d}.png"
    img.save(path)
    return path


def card_png(i, kind):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    if kind == "data":
        d.text((COL_X, 170), "THE CONTEXT", font=font(True, 26), fill=ACCENT)
        text_block(d, (COL_X, 215), "Anything that moves through a building: wheelchairs, scooters, carts, small robots.",
                   font(False, 34), MUTED, 820)
        d.text((COL_X, 330), "80 million", font=font(True, 150), fill=TEXT)
        y = text_block(d, (COL_X, 530), "people need a wheelchair, one of those vehicles. Only 5–35 % have access "
                       "to one, depending on the country.", font(False, 40), TEXT, 820, 1.3)
        text_block(d, (COL_X, y + 30), "World Health Organization · Assistive technology fact sheet · 2 January 2024",
                   font(False, 24), MUTED, 820)
        # A real Rangyuu screen: the first second of the 5A capture, GO with the street map.
        shot = WORK / "rangyuu_screen.png"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", "1.0", "-i", str(CAP / "app_withdraw.mp4"),
                        "-frames:v", "1", str(shot)], check=True)
        x, y, w, h = 1010, 300, 800, 450
        d.rounded_rectangle((x - 4, y - 4, x + w + 4, y + h + 4), 18, outline=BORDER, width=3)
        img.paste(Image.open(shot).convert("RGB").resize((w, h), Image.LANCZOS), (x, y))
        d.text((x, y + h + 18), "Rangyuu, the real app: simulated demo floor.", font=font(False, 22), fill=MUTED)
    else:
        d.text((COL_X, 330), "NEXT", font=font(True, 26), fill=ACCENT)
        text_block(d, (COL_X, 380), "A small unit on the vehicle,\nconnected to the Ring devices\na building already has.",
                   font(True, 64), TEXT, 1600, 1.15)
        d.text((COL_X, 650), "PLANNED — not built.", font=font(True, 44), fill=ACCENT)
    path = WORK / f"card{i:02d}.png"
    img.save(path)
    return path


# --- rendering ----------------------------------------------------------------------------------

def encode(args, target, frames):
    subprocess.run(["ffmpeg", "-y", "-v", "error", *args, "-frames:v", str(frames), "-c:v", "libx264",
                    "-pix_fmt", "yuv420p", "-crf", "18", "-r", str(FPS), str(target)], check=True)


def render(i, scene, events, tilos):
    start, end, kind, src, src_in, panel = scene
    # Boundaries on the frame grid: rounding each scene on its own drifted ~0.25 s over the cut.
    frames = round(end * FPS) - round(start * FPS)
    dur = round(frames / FPS + 0.5, 3)          # sources run a little long; -frames:v cuts exactly
    target = WORK / f"seg{i:02d}.mp4"
    if kind == "data":
        clip, corner, tx, ty = tilo("sit", "bottom-left")
        encode(["-loop", "1", "-t", str(dur), "-i", str(card_png(i, kind)), "-stream_loop", "-1", "-i", str(clip),
                "-filter_complex", f"[1:v]{corner}[t];[0:v][t]overlay={tx}:{ty}:shortest=1,fps={FPS}"], target, frames)
        return target
    if kind == "planned":
        encode(["-loop", "1", "-t", str(dur), "-i", str(card_png(i, kind)), "-stream_loop", "-1", "-i", str(TILO_SIT),
                "-filter_complex", f"[1:v]format=rgba,scale=720:600[t];[0:v][t]overlay=1120:260:shortest=1,fps={FPS}"],
               target, frames)
        return target
    if kind == "card":
        encode(["-i", str(src), "-an", "-vf", f"scale={W}:{H},fps={FPS},trim=duration={dur}"], target, frames)
        return target
    x, y, w, h = card_rect(panel, kind, src)
    if kind == "reenact":
        app, app_in, side = panel["pip"]
        pw, ph = 512, 288
        px = x + 24 if side == "left" else x + w - pw - 32
        app_limit = ["-t", str(LIMITS[(app.name, app_in)])] if (app.name, app_in) in LIMITS else []
        chain = (f"[1:v]scale={w}:{h},setsar=1,fps={FPS}[r];"
                 f"[2:v]scale={pw}:{ph},setsar=1,fps={FPS},tpad=stop_mode=clone:stop_duration={dur},"
                 f"pad={pw + 8}:{ph + 8}:4:4:color=0xFFF2E8[p];"
                 f"[0:v][r]overlay={x}:{y}:shortest=1[b];[b][p]overlay={px}:{y + h - ph - 32}")
        encode(["-loop", "1", "-t", str(dur), "-i", str(panel_png(i, panel, (x, y, w, h))),
                "-ss", str(src_in), "-t", str(dur), "-i", str(src),
                "-ss", str(app_in), *app_limit, "-i", str(app),
                "-filter_complex", chain, "-an"], target, frames)
        return target
    limit = []
    if src.name == "app_withdraw.mp4" and panel["step"] == 6:
        limit = ["-t", str(round(events["stop_5a"] - src_in, 3))]
    elif (src.name, src_in) in LIMITS:
        limit = ["-t", str(LIMITS[(src.name, src_in)])]
    if kind == "still":
        cap = ["-loop", "1", "-t", str(dur), "-i", str(src)]
        # Cover the Playground's device ID overlay (top right of the 1280x720 frame).
        region = "drawbox=x=860:y=8:w=415:h=60:color=0x111111@1:t=fill,"
    else:
        # A zoom on the README uses the capture's last frame: the screencast stops sending frames
        # once the text stops changing, so the table is complete only at the end of the file.
        seek = ["-sseof", "-0.1"] if kind.startswith("zoom") else ["-ss", str(src_in)]
        cap = [*seek, *limit, "-i", str(src)]
        key = kind if kind.startswith("zoom") else src.name
        region = REGIONS[key] + "," if key in REGIONS else ""
        if kind == "clip" and src.name in TERMINALS:
            cx, cy, cw, ch = text_box(src)
            region = f"crop={cw}:{ch}:{cx}:{cy},"
    fit = f"scale={w}:{h},setsar=1"
    if panel["head"] in PUSH:
        fx, fy, zoom, at, ramp = PUSH[panel["head"]]
        s0, r = int(at * FPS), int(ramp * FPS)
        hold = int(HOLD * FPS)
        z = (f"if(lt(on,{s0}),1,if(lt(on,{s0 + r}),1+{zoom - 1}*(on-{s0})/{r},"
             f"if(lt(on,{s0 + r + hold}),{zoom},if(lt(on,{s0 + 2 * r + hold}),"
             f"{zoom}-{zoom - 1}*(on-{s0 + r + hold})/{r},1))))")
        fit = (f"scale=1920:1080,zoompan=z='{z}':"
               f"x='(iw-iw/zoom)*{fx}':y='(ih-ih/zoom)*{fy}':d=1:s={w}x{h}:fps={FPS},setsar=1")
    chain = (f"[1:v]{region}fps={FPS},tpad=stop_mode=clone:stop_duration={dur},trim=duration={dur},"
             f"setpts=PTS-STARTPTS,{fit}[c];[0:v][c]overlay={x}:{y}:shortest=1")
    if panel["step"] == 6:
        at = round(events["server_stop_at"] - start, 2)
        note = WORK / "stop_note.txt"
        note.write_text("Server process stopped here: a real stop, not a simulation", encoding="utf-8")
        chain += (f",drawtext=fontfile='{FONT_DT}':textfile='{note.as_posix().replace(':', chr(92) + ':')}':"
                  f"fontsize=32:fontcolor=0xFFF2E8:box=1:boxcolor=0x241713@0.9:boxborderw=14:"
                  f"x={x + 24}:y={y + h - 74}:enable='between(t,{at},{at + 3.5})'")
    where = tilos.get(i)
    extra = []
    if where:
        clip, filt, tx, ty = tilo(*where)
        chain += f"[v];[2:v]{filt}[t];[v][t]overlay={tx}:{ty}:shortest=1"
        extra = ["-stream_loop", "-1", "-i", str(clip)]
    encode(["-loop", "1", "-t", str(dur), "-i", str(panel_png(i, panel, (x, y, w, h), where and where[1])), *cap,
            *extra, "-filter_complex", chain, "-an"], target, frames)
    return target


def audio(events):
    s = events["starts"]
    inputs, chains = [], []
    for i, take in enumerate(TAKES):
        inputs += ["-i", str(AUDIO / take)]
        if i == 7:
            chains.append(f"[{i}:a]atrim=0:{SPLIT_7},asetpts=PTS-STARTPTS,adelay={int(s[7]*1000)}:all=1[a7a]")
            chains.append(f"[{i}:a]atrim={SPLIT_7},asetpts=PTS-STARTPTS,"
                          f"adelay={int((s[7] + SPLIT_7 + ALERT_ROOM) * 1000)}:all=1[a7b]")
        else:
            chains.append(f"[{i}:a]adelay={int(s[i]*1000)}:all=1[a{i}]")
    inputs += ["-i", str(ALERT)]
    chains.append(f"[{len(TAKES)}:a]adelay={int(events['alert_at']*1000)}:all=1[alert]")
    names = "".join(f"[a{i}]" for i in range(len(TAKES)) if i != 7) + "[a7a][a7b][alert]"
    chains.append(f"{names}amix=inputs={len(TAKES) + 2}:normalize=0:duration=longest,"
                  f"apad=whole_dur={events['end']},atrim=0:{events['end']}[mix]")
    target = WORK / "audio.m4a"
    subprocess.run(["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", ";".join(chains),
                    "-map", "[mix]", "-ar", "48000", "-c:a", "aac", "-b:a", "192k", str(target)], check=True)
    return target


def subtitles():
    """docs/video-subtitles.en.srt shifted by the alert room from cue 24 on; cues 32 and 33 merged."""
    src = (ROOT / "docs" / "video-subtitles.en.srt").read_text(encoding="utf-8").strip().split("\n\n")
    cues = []
    for block in src:
        lines = block.splitlines()
        a, b = [_secs(x) for x in lines[1].split(" --> ")]
        cues.append([int(lines[0]), a, b, " ".join(lines[2:])])
    for cue in cues:
        if cue[0] >= 24:
            cue[1] += ALERT_ROOM
            cue[2] += ALERT_ROOM
    c32, c33 = next(c for c in cues if c[0] == 32), next(c for c in cues if c[0] == 33)
    merged = [c for c in cues if c[0] not in (32, 33)] + [[32, c32[1], c33[2], f"{c32[3]} {c33[3]}"]]
    out = [f"{n}\n{_stamp(a)} --> {_stamp(b)}\n{text}" for n, (_, a, b, text) in enumerate(merged, 1)]
    target = OUT / "rangyuu_cut1.en.srt"
    target.write_text("\n\n".join(out) + "\n", encoding="utf-8")
    return target


def _secs(stamp):
    h, m, rest = stamp.strip().split(":")
    sec, ms = rest.split(",")
    return int(h) * 3600 + int(m) * 60 + int(sec) + int(ms) / 1000


def _stamp(t):
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def share(scenes):
    """Seconds on screen of product (the app and its cards), data, and technical (code, Ring, terminal)."""
    technical = {"shot2_ring_code.mp4", "shot3_whep.mp4", "term_measured.mp4", "term_pytest.mp4",
                 "playground_frame_120.png"}
    totals = {"product": 0.0, "data": 0.0, "technical": 0.0}
    for start, end, kind, src, _, _ in scenes:
        key = "data" if kind == "data" else ("technical" if src is not None and src.name in technical else "product")
        totals[key] += end - start
    whole = sum(totals.values())
    return {k: f"{v:.1f} s ({100 * v / whole:.0f} %)" for k, v in totals.items()}


def main():
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(parents=True, exist_ok=True)
    scenes, events = plan()
    tilos = tilo_plan(scenes)
    parts = [render(i, scene, events, tilos) for i, scene in enumerate(scenes)]
    (WORK / "list.txt").write_text("".join(f"file '{p.name}'\n" for p in parts), encoding="utf-8")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(WORK / "list.txt"),
                    "-c", "copy", str(WORK / "video.mp4")], check=True)
    sound = audio(events)
    srt = subtitles()
    final = OUT / "rangyuu_cut1.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(WORK / "video.mp4"), "-i", str(sound),
                    "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "copy", "-shortest", str(final)], check=True)
    rows = [{"start": round(a, 2), "end": round(b, 2), "kind": k, "source": src.name if src else "card",
             "in": round(si, 2), "panel": p} for a, b, k, src, si, p in scenes]
    (OUT / "rangyuu_cut1.plan.json").write_text(json.dumps(
        {"events": {k: v for k, v in events.items() if k != "played"}, "played": events["played"],
         "split": share(scenes), "scenes": rows}, indent=1, default=str), encoding="utf-8")
    if not os.environ.get("KEEP_WORK"):
        shutil.rmtree(WORK, ignore_errors=True)
    print(final, round(duration(final), 2), srt)
    print("split:", share(scenes))


if __name__ == "__main__":
    main()
