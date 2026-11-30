# build_cut2.py: the demo video in the direction of media/hilo-video-en.mp4 (supplied 2026-10-22): a dark
# opening of kinetic type, a wipe to cream, then the real app as floating cards with Tilo beside them, and a
# staggered close. Same narration, alert, timing and subtitles as build_cut.py, which it reuses.
# Writes media/cut/rangyuu_cut2.mp4, .en.srt and .plan.json; never touches the originals or cut 1.
import json
import os
import shutil
import subprocess

from PIL import Image, ImageDraw, ImageFilter, ImageFont

import build_cut as base

W, H, FPS = base.W, base.H, base.FPS
CAP, CARDS, OUT, ROOT = base.CAP, base.CARDS, base.OUT, base.ROOT
WORK = OUT / "_work2"
FONTS = base.FONTS

CREAM, INK, INK2, CORAL = "#F4EEE6", "#1E1612", "#6B5D53", "#C9502F"
LIGHT, PEACH, DIM = "#F4EEE6", "#E89B7D", "#8C7D73"
DEMO = "Demo site: simulated floor feed, not a live Ring stream."
REENACT = "Illustrative reenactment, generated with ElevenLabs: one possible application. The inset app screen is real."

# Crops of the 1920x1080 app captures that work as floating UI cards.
DECISION = (130, 180, 700, 500)          # the decision card
PLAN = (835, 180, 950, 830)              # the site plan card


def font(kind, size):
    name = {"sans": "segoeuib.ttf", "semi": "seguisb.ttf", "text": "segoeui.ttf", "serif": "georgiai.ttf"}[kind]
    return ImageFont.truetype(str(FONTS / name), size)


# --- type ------------------------------------------------------------------------------------------

def rich(segments, size, color, accent):
    """One line of mixed type: plain words in heavy sans, accent words in Georgia italic."""
    faces = [font("serif", int(size * 1.08)) if a else font("sans", size) for _, a in segments]
    probe = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    widths = [probe.textlength(text, font=f) for (text, _), f in zip(segments, faces)]
    img = Image.new("RGBA", (int(sum(widths)) + 20, int(size * 1.45)), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    x = 0
    for (text, a), f, w in zip(segments, faces, widths):
        d.text((x, int(size * 0.12) - (int(size * 0.06) if a else 0)), text, font=f, fill=accent if a else color)
        x += w
    return img


def text_png(name, lines, size, color, accent, align="left", gap=1.12):
    imgs = [rich(segs, size, color, accent) for segs in lines]
    w = max(i.width for i in imgs)
    h = int(sum(i.height * gap for i in imgs))
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    y = 0
    for i in imgs:
        out.alpha_composite(i, ((w - i.width) // 2 if align == "center" else 0, int(y)))
        y += i.height * gap
    path = WORK / f"{name}.png"
    out.save(path)
    return path, out.size


def chips_png(name, labels, dark):
    face = font("semi", 30)
    probe = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    widths = [int(probe.textlength(t, font=face)) + 48 for t in labels]
    out = Image.new("RGBA", (sum(widths) + 16 * (len(labels) - 1), 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(out)
    x = 0
    for t, w in zip(labels, widths):
        fill = (255, 255, 255, 26) if dark else (30, 22, 18, 14)
        d.rounded_rectangle((x, 0, x + w, 62), 31, fill=fill, outline=(255, 255, 255, 50) if dark else (30, 22, 18, 40))
        d.text((x + 24, 12), t, font=face, fill=LIGHT if dark else INK)
        x += w + 16
    path = WORK / f"{name}.png"
    out.save(path)
    return path, out.size


def glass_png(name, title, body, source):
    out = Image.new("RGBA", (1180, 250), (0, 0, 0, 0))
    d = ImageDraw.Draw(out)
    d.rounded_rectangle((0, 0, 1179, 249), 26, fill=(255, 255, 255, 22), outline=(255, 255, 255, 46))
    d.text((40, 26), title, font=font("sans", 72), fill=LIGHT)
    d.text((40, 128), body, font=font("text", 34), fill=LIGHT)
    d.text((40, 192), source, font=font("text", 24), fill=DIM)
    path = WORK / f"{name}.png"
    out.save(path)
    return path, out.size


# --- backgrounds ------------------------------------------------------------------------------------

def _grain(img, amount):
    noise = Image.effect_noise(img.size, amount).convert("L")
    return Image.blend(img, Image.merge("RGB", (noise, noise, noise)), 0.035)


def bg_dark(name, footer=""):
    img = Image.new("RGB", (W, H), "#0d0908")
    glow = Image.new("L", (W, H), 0)
    ImageDraw.Draw(glow).ellipse((300, 80, 1620, 1000), fill=255)
    glow = glow.filter(ImageFilter.GaussianBlur(260))
    img.paste(Image.new("RGB", (W, H), "#33241d"), (0, 0), glow)
    # The real app, blurred, as the floating clutter behind the type.
    shot = WORK / "blur_src.png"
    if not shot.exists():
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", "1.0", "-i", str(CAP / "app_withdraw.mp4"),
                        "-frames:v", "1", str(shot)], check=True)
    src = Image.open(shot).convert("RGB")
    for (x, y, w, h), (px, py, s) in zip([DECISION, PLAN, DECISION, PLAN],
                                         [(80, 90, .55), (1330, 120, .45), (1250, 690, .5), (120, 700, .4)]):
        tile = src.crop((x, y, x + w, y + h)).resize((int(w * s), int(h * s))).filter(ImageFilter.GaussianBlur(9))
        mask = Image.new("L", tile.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, *tile.size), 18, fill=46)
        img.paste(tile, (px, py), mask)
    img = _grain(img, 40)
    if footer:
        _footer(ImageDraw.Draw(img), footer, DIM)
    path = WORK / f"{name}.png"
    img.save(path)
    return path


def bg_cream(name, footer="", card=None):
    img = Image.new("RGB", (W, H), CREAM)
    shade = Image.new("L", (W, H), 0)
    ImageDraw.Draw(shade).rectangle((0, 0, W, H), fill=40)
    ImageDraw.Draw(shade).ellipse((260, 60, 1660, 1020), fill=0)
    shade = shade.filter(ImageFilter.GaussianBlur(220))
    img.paste(Image.new("RGB", (W, H), "#E6DCD0"), (0, 0), shade)
    img = _grain(img, 30)
    if card:                                   # soft shadow under the floating card
        x, y, w, h = card
        sh = Image.new("L", (W, H), 0)
        ImageDraw.Draw(sh).rounded_rectangle((x + 8, y + 26, x + w - 8, y + h + 30), 26, fill=110)
        img.paste(Image.new("RGB", (W, H), "#5a463a"), (0, 0), sh.filter(ImageFilter.GaussianBlur(34)))
    if footer:
        _footer(ImageDraw.Draw(img), footer, INK2)
    path = WORK / f"{name}.png"
    img.save(path)
    return path


def _footer(d, text, color):
    face = font("text", 22)
    w = d.textlength(text, font=face)
    d.text(((W - w) / 2, 1032), text, font=face, fill=color)


def wipe_png():
    """Cream sheet with a wavy peach edge, risen over the dark opening."""
    img = Image.new("RGBA", (W, H + 80), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    import math
    pts = [(x, 40 + 22 * math.sin(x / 260)) for x in range(0, W + 1, 8)]
    d.polygon(pts + [(W, H + 80), (0, H + 80)], fill=CREAM)
    d.line(pts, fill=PEACH, width=6)
    path = WORK / "wipe.png"
    img.save(path)
    return path


def mask_png(w, h, r=24):
    path = WORK / f"mask_{w}x{h}.png"
    if not path.exists():
        m = Image.new("L", (w, h), 0)
        ImageDraw.Draw(m).rounded_rectangle((0, 0, w - 1, h - 1), r, fill=255)
        m.save(path)
    return path


def glow_png():
    path = WORK / "glow.png"
    g = Image.new("RGBA", (640, 560), (0, 0, 0, 0))
    a = Image.new("L", g.size, 0)
    ImageDraw.Draw(a).ellipse((130, 110, 510, 470), fill=150)
    g.putalpha(a.filter(ImageFilter.GaussianBlur(70)))
    color = Image.new("RGBA", g.size, (232, 155, 125, 0))
    color.putalpha(g.getchannel("A"))
    color.save(path)
    return path


# --- scenes -------------------------------------------------------------------------------------------

def T(segments):
    """'plain *accent* plain' -> segments."""
    out = []
    for k, part in enumerate(segments.split("*")):
        if part:
            out.append((part, k % 2 == 1))
    return out


def plan():
    s, voice_end = base.timeline()
    log, played = base.withdraw_log()
    lost = next(at for name, at, _ in played if name == "linkLost.mp3")
    alert_at = s[7] + base.SPLIT_7 + 0.15
    w0 = lost - (alert_at - s[7])
    end = voice_end + base.GAP
    wd, tour, term = CAP / "app_withdraw.mp4", CAP / "app_tour.mp4", CAP / "term_measured.mp4"
    full = (360, 290, 1200, 675)
    ring = s[2] + 1.0
    sc = [
        dict(t=(0.0, 3.0), kind="product", dark=True, head=["It sees what's in *front.*"], center=True),
        dict(t=(3.0, s[1] + 3.83), kind="data", dark=True, head=["It can't see around the *corner.*"],
             head_y=230, head_at=1.2, label="Anything that moves through a building", chips=["Wheelchairs", "Scooters",
             "Carts", "Small robots"], chips_at=3.0,
             glass=("80 million", "people need a wheelchair. Only 5–35 % have access to one.",
                    "World Health Organization · Assistive technology fact sheet · 2 January 2024"), glass_at=4.0),
        dict(t=(s[1] + 3.83, ring), kind="product", wipe=True, meet=True, tilo=True),
        dict(t=(ring, s[2] + 7.45), kind="technical", head=["Ring is the *infrastructure.*"], term=CAP / "shot2_ring_code.mp4",
             src_in=3.4, footer="Ring API from Python. Device IDs masked.", tilo=True),
        dict(t=(s[2] + 7.45, s[3]), kind="technical", head=["A canned clip. *No floor measured.*"],
             still=ROOT / "fixtures" / "ring" / "playground_frame_120.png", card=full,
             footer="Ring Developer Playground: simulated demo feed. Frame decoded over WHEP, 2026-09-15. Device ID covered."),
        dict(t=(s[3], s[4]), kind="product", head=["A floor map, not a *picture.*"], src=tour, src_in=3.6, limit=7.0,
             card=full, push=(0.7, 0.45, 1.6, 2.6, 1.4), footer=DEMO),
        dict(t=(s[4], s[4] + 6.5), kind="product", head=["Only *PROCEED* authorizes."], src=wd, src_in=0.2,
             crop=DECISION, card=(560, 300, 840, 600), chips=["GO = PROCEED", "STOP = HOLD", "UNCERTAIN = UNKNOWN"],
             chips_at=2.0, chips_y=930, footer=DEMO),
        dict(t=(s[4] + 6.5, s[5]), kind="product", head=["No evidence, no *permission.*"], src=wd, src_in=9.0,
             limit=6.6, crop=PLAN, card=(600, 270, 790, 690), footer=DEMO),
        dict(t=(s[5], s[5] + 6.5), kind="technical", head=["A live *WHEP* session."], term=CAP / "shot3_whep.mp4",
             src_in=3.4, footer="Ring Developer Playground. Session and device IDs masked."),
        dict(t=(s[5] + 6.5, s[5] + 13.4), kind="technical", big=("8.16", " ms per frame"),
             sub="Decode, inference and decision over 400 frames. 2026-09-15.", zoom="zoom816"),
        dict(t=(s[5] + 13.4, s[5] + 18.6), kind="technical", big=("0.9", " cm over 61 cm"),
             sub="Tape-measured floor, filmed with a phone. Points left out of the fit.", zoom="zoom09", tilo=True),
        dict(t=(s[5] + 18.6, s[6]), kind="product", head=["The app shows the same *error.*"], src=tour, src_in=14.8,
             card=full, footer=DEMO),
        dict(t=(s[6], s[6] + 2.4), kind="product", head=["A different *lane.*"], reenact=base.REEN / "scene2_onboard_corridor.mp4",
             src_in=3.6, pip=(tour, 10.75, 3.9), card=full, footer=REENACT),
        dict(t=(s[6] + 2.4, s[6] + 8.4), kind="product", head=["The on-board camera only *warns.*"], src=tour, src_in=10.75,
             limit=3.9, card=full, footer=DEMO),
        dict(t=(s[6] + 8.4, s[7]), kind="technical", big=("22 %", " precision"),
             sub="So it warns. Stopping has to be earned. Measured 2026-09-16.", zoom="zoom22"),
        dict(t=(s[7], s[8]), kind="product", head=["Stop the server. Permission *goes.*"], src=wd, src_in=w0,
             limit=log["server_restarted"] - 0.2 - w0, card=full, push=(0.22, 0.32, 1.5, 4.2, 1.2), footer=DEMO,
             stop_at=s[7] + (log["server_stopped"] - w0)),
        dict(t=(s[8], s[8] + 4.0), kind="product", head=["For *supervised* use."], center=True,
             sub="Rangyuu assesses the route and alerts the operator. The operator remains responsible; Rangyuu never steers or brakes.",
             tilo=True),
        dict(t=(s[8] + 4.0, s[8] + 7.0), kind="product", head=["The operator stays *responsible.*"],
             reenact=base.REEN / "scene3_tablet_stand.mp4", src_in=2.5, pip=(tour, 14.8, None), card=full, footer=REENACT),
        dict(t=(s[8] + 7.0, s[8] + 11.0), kind="product", head=["The operator stays *responsible.*"], src=tour,
             src_in=14.8, card=full, footer=DEMO),
        dict(t=(s[8] + 11.0, s[9]), kind="product", head=["Next: a small unit on the *vehicle.*"],
             sub="Connected to the Ring devices a building already has.", chips=["PLANNED — not built"], chips_at=1.0,
             chips_y=560, tilo=True),
        dict(t=(s[9], s[10]), kind="technical", head=["238 tests *pass.*"], term=CAP / "term_pytest.mp4", src_in=0.4,
             footer="Real output of python -m pytest -q, replayed at 20x. Narration and alert clips: ElevenLabs; nothing calls it at runtime.",
             tilo=True),
        dict(t=(s[10], end), kind="product", close=True, src=wd, src_in=log["GO_again"] - 0.4, card=(510, 470, 900, 506),
             footer=DEMO),
        dict(t=(end, end + base.END_CARD), kind="product", end=True, tilo=True),
    ]
    events = {"alert_at": alert_at, "end": end + base.END_CARD, "starts": s, "played": played}
    return sc, events


# --- rendering ------------------------------------------------------------------------------------------

def encode(args, target, frames):
    subprocess.run(["ffmpeg", "-y", "-v", "error", *args, "-frames:v", str(frames), "-c:v", "libx264",
                    "-pix_fmt", "yuv420p", "-crf", "18", "-r", str(FPS), str(target)], check=True)


class Graph:
    """Builds one scene's filter graph: a background and timed layers on top."""

    def __init__(self, dur):
        self.dur, self.inputs, self.chain, self.last, self.n = dur, [], [], None, 0

    def add_input(self, args):
        self.inputs += args
        self.n += 1
        return self.n - 1

    def still(self, path):
        return self.add_input(["-loop", "1", "-t", str(self.dur), "-i", str(path)])

    def base(self, path):
        k = self.still(path)
        self.chain.append(f"[{k}:v]fps={FPS},format=rgba[b0]")
        self.last = "b0"

    def layer(self, label, x, y, at=0.0, rise=18):
        """Overlay a prepared stream, fading in and rising from `rise` px below at time `at`."""
        out = f"l{len(self.chain)}"
        ye = f"{y}+{rise}*max(0,1-(t-{at})/0.5)" if rise else str(y)
        self.chain.append(f"[{self.last}][{label}]overlay=x={x}:y='{ye}':enable='gte(t,{at})'[{out}]")
        self.last = out

    def png(self, path, x, y, at=0.0, rise=18):
        k = self.still(path)
        lab = f"p{k}"
        self.chain.append(f"[{k}:v]format=rgba,fade=t=in:st={at}:d=0.5:alpha=1[{lab}]")
        self.layer(lab, x, y, at, rise)

    def video(self, args, rect, region="", push=None, at=0.15):
        """A real capture as a floating card: cropped, fitted, rounded, fading in."""
        x, y, w, h = rect
        k = self.add_input(args)
        m = self.still(mask_png(w, h))
        fit = f"scale={w}:{h},setsar=1"
        if push:
            fx, fy, zoom, st, ramp = push
            s0, r, hold = int(st * FPS), int(ramp * FPS), int(2.0 * FPS)
            z = (f"if(lt(on,{s0}),1,if(lt(on,{s0 + r}),1+{zoom - 1}*(on-{s0})/{r},if(lt(on,{s0 + r + hold}),{zoom},"
                 f"if(lt(on,{s0 + 2 * r + hold}),{zoom}-{zoom - 1}*(on-{s0 + r + hold})/{r},1))))")
            fit = (f"scale=1920:1080,zoompan=z='{z}':x='(iw-iw/zoom)*{fx}':y='(ih-ih/zoom)*{fy}':d=1:s={w}x{h}:"
                   f"fps={FPS},setsar=1")
        lab = f"v{k}"
        self.chain.append(f"[{k}:v]{region}fps={FPS},tpad=stop_mode=clone:stop_duration={self.dur},"
                          f"trim=duration={self.dur},setpts=PTS-STARTPTS,{fit},format=rgba[c{k}];"
                          f"[{m}:v]format=gray,scale={w}:{h}[m{k}];[c{k}][m{k}]alphamerge,"
                          f"fade=t=in:st={at}:d=0.5:alpha=1[{lab}]")
        self.layer(lab, x, y, at, 24)

    def tilo(self, x=40, y=640, scale=0.95, at=0.3):
        g = self.still(glow_png())
        self.chain.append(f"[{g}:v]format=rgba,fade=t=in:st={at}:d=0.6:alpha=1[g{g}]")
        self.layer(f"g{g}", x - 60, y - 40, at, 0)
        k = self.add_input(["-stream_loop", "-1", "-i", str(base.TILO_SIT)])
        w, h = int(480 * scale), int(400 * scale)
        self.chain.append(f"[{k}:v]format=rgba,scale={w}:{h},fade=t=in:st={at}:d=0.6:alpha=1[t{k}]")
        self.layer(f"t{k}", x, y, at, 20)

    def drawtext(self, text, x, y, start, end):
        note = WORK / f"note{len(self.chain)}.txt"
        note.write_text(text, encoding="utf-8")
        out = f"l{len(self.chain)}"
        path = note.as_posix().replace(":", "\\:")
        self.chain.append(f"[{self.last}]drawtext=fontfile='{base.FONT_DT}':textfile='{path}':fontsize=32:"
                          f"fontcolor=0xFFF2E8:box=1:boxcolor=0x1E1612@0.88:boxborderw=14:x={x}:y={y}:"
                          f"enable='between(t,{start},{end})'[{out}]")
        self.last = out

    def run(self, target, frames):
        encode([*self.inputs, "-filter_complex", ";".join(self.chain), "-map", f"[{self.last}]", "-an"],
               target, frames)


def term_rect(src):
    cx, cy, cw, ch = base.text_box(src)
    w = min(1300, int(cw * 0.9))
    h = round(w * ch / cw)
    if h > 640:
        h, w = 640, round(640 * cw / ch)
    return (W - w) // 2, 300 + (680 - h) // 2, w - w % 2, h - h % 2, f"crop={cw}:{ch}:{cx}:{cy},"


def render(i, sc):
    a, b = sc["t"]
    frames = round(b * FPS) - round(a * FPS)
    dur = round(frames / FPS + 0.5, 3)
    g = Graph(dur)
    dark = sc.get("dark")
    card = sc.get("card")
    footer = sc.get("footer", "")
    if sc.get("wipe"):
        pass                                          # the wipe below builds its own background
    elif dark:
        g.base(bg_dark(f"bg{i}", footer))
    else:
        rect = None
        if card:
            rect = card
        elif sc.get("term"):
            rect = term_rect(sc["term"])[:4]
        elif sc.get("zoom"):
            rect = (980, 360, 800, 450)
        g.base(bg_cream(f"bg{i}", footer, rect))
    text_color, accent = (LIGHT, PEACH) if dark else (INK, CORAL)

    if sc.get("wipe"):                                    # dark → cream, rising, then the meet beat
        dark_bg = bg_dark(f"bgd{i}")
        k = g.still(dark_bg)
        w_ = g.still(wipe_png())
        cream = g.still(bg_cream(f"bgc{i}"))
        g.chain.append(f"[{k}:v]fps={FPS},format=rgba[d{k}]")
        g.chain.append(f"[{w_}:v]format=rgba[w{w_}]")
        g.chain.append(f"[d{k}][w{w_}]overlay=x=0:y='max(-80,{H}-({H}+80)*t/0.7)'[x{k}]")
        g.chain.append(f"[{cream}:v]fps={FPS},format=rgba,fade=t=in:st=0.7:d=0.01:alpha=1[c{cream}]")
        g.chain.append(f"[x{k}][c{cream}]overlay=0:0[m{k}]")
        g.last = f"m{k}"
    if sc.get("meet"):
        path, (tw, th) = text_png(f"t{i}", [T("Meet *Rangyuu.*")], 120, INK, CORAL)
        g.tilo(x=330, y=330, scale=1.05, at=0.9)
        g.png(path, 900, 430, at=1.2)
    if sc.get("head") and not sc.get("center"):
        path, (tw, th) = text_png(f"t{i}", [T(x) for x in sc["head"]], 76 if card or sc.get("term") else 92,
                                  text_color, accent)
        g.png(path, 140, sc.get("head_y", 110), at=sc.get("head_at", 0.0))
    if sc.get("head") and sc.get("center"):
        path, (tw, th) = text_png(f"t{i}", [T(x) for x in sc["head"]], 120, text_color, accent, "center")
        y = (H - th) // 2 - (60 if sc.get("sub") else 0)
        g.png(path, (W - tw) // 2, y, at=0.1)
        if sc.get("sub"):
            sub = sub_png(f"s{i}", sc["sub"], INK2, 1200, center=True)
            g.png(sub[0], (W - sub[1][0]) // 2, y + th + 20, at=0.8)
    if sc.get("sub") and not sc.get("center") and not sc.get("big"):
        sub = sub_png(f"s{i}", sc["sub"], INK2, 900)
        g.png(sub[0], 140, 300, at=0.6)
    if sc.get("label"):
        lab = sub_png(f"lab{i}", sc["label"], DIM, 1200, size=28)
        g.png(lab[0], 140, 470, at=sc["chips_at"] - 0.3)
    if sc.get("chips"):
        path, (cw, ch) = chips_png(f"c{i}", sc["chips"], dark)
        g.png(path, 140 if dark else (W - cw) // 2, sc.get("chips_y", 520), at=sc["chips_at"])
    if sc.get("glass"):
        path, _ = glass_png(f"g{i}", *sc["glass"])
        g.png(path, 140, 640, at=sc["glass_at"])
    if sc.get("big"):
        big, unit = sc["big"]
        path, (tw, th) = text_png(f"t{i}", [[(big, False)]], 170, INK, CORAL)
        g.png(path, 140, 240, at=0.0)
        upath, (uw, uh) = text_png(f"u{i}", [[(unit.strip(), True)]], 84, INK, CORAL)
        g.png(upath, 146, 240 + th - 10, at=0.3)
        sub = sub_png(f"s{i}", sc["sub"], INK2, 760)
        g.png(sub[0], 140, 240 + th + uh + 10, at=0.6)
        x, y, w, h = 980, 360, 800, 450
        g.video(["-sseof", "-0.1", "-i", str(CAP / "term_measured.mp4")], (x, y, w, h), base.REGIONS[sc["zoom"]] + ",")
    if sc.get("term"):
        x, y, w, h, region = term_rect(sc["term"])
        g.video(["-ss", str(sc["src_in"]), "-i", str(sc["term"])], (x, y, w, h), region)
    if sc.get("still"):
        g.video(["-loop", "1", "-t", str(dur), "-i", str(sc["still"])], card,
                "drawbox=x=860:y=8:w=415:h=60:color=0x111111@1:t=fill,")
    if sc.get("src"):
        limit = ["-t", str(round(sc["limit"], 3))] if sc.get("limit") else []
        region = ""
        if sc.get("crop"):
            cx, cy, cw, ch = sc["crop"]
            region = f"crop={cw}:{ch}:{cx}:{cy},"
        g.video(["-ss", str(sc["src_in"]), *limit, "-i", str(sc["src"])], card, region, sc.get("push"))
    if sc.get("reenact"):
        g.video(["-ss", str(sc["src_in"]), "-t", str(dur), "-i", str(sc["reenact"])], card)
        app, app_in, app_limit = sc["pip"]
        lim = ["-t", str(app_limit)] if app_limit else []
        x, y, w, h = card
        g.video(["-ss", str(app_in), *lim, "-i", str(app)], (x + w - 440, y + h - 270, 416, 234), at=0.5)
    if sc.get("stop_at"):
        at = round(sc["stop_at"] - a, 2)
        g.drawtext("Server process stopped here: a real stop, not a simulation", card[0] + 24,
                   card[1] + card[3] - 74, at, at + 3.5)
    if sc.get("close"):
        rel = (base._secs("00:02:19,913") + base.ALERT_ROOM) - a       # "When it is not —"
        on = [T("When the evidence is there, *move.*")]
        l1, (w1, h1) = text_png(f"c1_{i}", on, 84, INK, CORAL)
        l1d, _ = text_png(f"c1d_{i}", on, 84, "#B8ADA4", "#E3A693")
        l2, (w2, h2) = text_png(f"c2_{i}", [T("When it is not, *hold.*")], 84, INK, CORAL)
        g.png(l1, (W - w1) // 2, 150, at=0.0)
        k = g.still(l1d)
        g.chain.append(f"[{k}:v]format=rgba[q{k}]")
        g.layer(f"q{k}", (W - w1) // 2, 150, rel, 0)
        g.png(l2, (W - w2) // 2, 150 + h1 + 4, at=rel)
    if sc.get("end"):
        logo, (lw, lh) = text_png(f"e{i}", [[("Rangyuu", False)]], 150, INK, CORAL)
        g.png(logo, (W - lw) // 2 + 190, 330, at=0.0)
        tag, (tw, th) = text_png(f"e2{i}", [T("Silence never counts as *yes.*")], 64, INK2, CORAL)
        g.png(tag, (W - tw) // 2 + 190, 330 + lh + 10, at=0.5)
        sub = sub_png(f"e3{i}", "Ring track · github.com/LuisAlejandroCR/rangyuu", INK2, 1400, size=26, center=True)
        g.png(sub[0], (W - sub[1][0]) // 2, 900, at=0.9)
    if sc.get("tilo") and not sc.get("meet"):
        if sc.get("end"):
            g.tilo(x=230, y=300, scale=0.95, at=0.2)
        elif sc.get("center"):
            g.tilo(x=1440, y=620, scale=0.8, at=0.6)
        else:
            g.tilo(x=20, y=660, scale=0.8, at=0.6)
    target = WORK / f"seg{i:02d}.mp4"
    g.run(target, frames)
    return target


def sub_png(name, text, color, width, size=34, center=False):
    face = font("text", size)
    d = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    lines = base.wrap(d, text, face, width)
    out = Image.new("RGBA", (width, int(len(lines) * size * 1.35) + 6), (0, 0, 0, 0))
    dd = ImageDraw.Draw(out)
    for k, line in enumerate(lines):
        x = (width - dd.textlength(line, font=face)) / 2 if center else 0
        dd.text((x, k * size * 1.35), line, font=face, fill=color)
    path = WORK / f"{name}.png"
    out.save(path)
    return path, out.size


def share(sc):
    totals = {"product": 0.0, "data": 0.0, "technical": 0.0}
    for x in sc:
        totals[x["kind"]] += x["t"][1] - x["t"][0]
    whole = sum(totals.values())
    return {k: f"{v:.1f} s ({100 * v / whole:.0f} %)" for k, v in totals.items()}


def main():
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(parents=True, exist_ok=True)
    base.WORK.mkdir(parents=True, exist_ok=True)
    base_work = base.WORK
    base.WORK = WORK                                   # text_box probes land in this cut's work folder
    scenes, events = plan()
    parts = [render(i, sc) for i, sc in enumerate(scenes)]
    (WORK / "list.txt").write_text("".join(f"file '{p.name}'\n" for p in parts), encoding="utf-8")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(WORK / "list.txt"),
                    "-c", "copy", str(WORK / "video.mp4")], check=True)
    sound = base.audio(events)                         # same narration and alert as cut 1
    srt = base.subtitles()
    shutil.copy(srt, OUT / "rangyuu_cut2.en.srt")
    final = OUT / "rangyuu_cut2.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(WORK / "video.mp4"), "-i", str(sound),
                    "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "copy", "-shortest", str(final)], check=True)
    rows = [{"start": round(x["t"][0], 2), "end": round(x["t"][1], 2), "kind": x["kind"],
             "what": x.get("head") or x.get("big") or ("meet" if x.get("meet") else "close" if x.get("close") else "end")}
            for x in scenes]
    (OUT / "rangyuu_cut2.plan.json").write_text(json.dumps({"split": share(scenes), "scenes": rows}, indent=1,
                                                           default=str), encoding="utf-8")
    base.WORK = base_work
    if not os.environ.get("KEEP_WORK"):
        shutil.rmtree(WORK, ignore_errors=True)
    print(final, round(base.duration(final), 2))
    print("split:", share(scenes))


if __name__ == "__main__":
    main()
