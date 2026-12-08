# -*- coding: utf-8 -*-
"""extract_clips.py -- screen recording -> real-pixel footage for a clock-driven film (v3).

    python extract_clips.py [recording.mp4] [clips.json] [--out DIR] [name ...]   (defaults: recording.mp4, clips.json, broll/)
    python extract_clips.py --selftest                                            frame-ranged blur entries, in memory (no recording needed)

A clip may name its own source with "file": "path.mp4" (films that cut between several recordings), and a seq may set
"fps" (e.g. 15 for a long speed-ramped wizard) and "width" (downscale the saved frames).

Writes broll/<name>/ (frames, page.jpg, chrome_k.jpg, meta.json) and broll/clips.js (window.CLIPS).
v5.3: meta.json and clips.js also carry "broll": true for a clip that clips.json marks as camera footage, and
"grade_key" for a graded clip (tools/grade.py: it changes when the graded pixels can change). A clip with neither
keeps the keys it had. A seq whose source does not decode to 1920x1080 stops with the command that makes a working
copy (tools/ingest.py normalise) instead of being cut into garbled frames; without tools/ingest.py nothing is probed.

Kinds (all coordinates SOURCE px of a 1920x1080 recording unless marked doc):
  still  {t | win:[t0,t1],n, crop:[x,y,w,h]}  one frame, or the per-pixel MEDIAN of n frames across a window
  seq    {t0, t1, crop}                         real motion, 30 fps
  page   {band:[x,y,w,h], layers:[{t|win,n, off, unzoom:[s,tx,ty]?, patch:[{t, box}]?}], trim, chrome?}
         a tall page stacked from the recording's own parked scroll positions (`off` = doc y of that
         position); later layers skip their top `trim` px so no half-clipped row survives a seam.
         chrome: {} (or {"fix":[...], "layers":[null, {"t":..}, ...]}) also saves the ORIGINAL full screen
         for each parked position (chrome_k.jpg), so the film can open on the whole product screen, keep
         the app's own state (TOC highlight, scrollbar) in sync with the scroll, then push in.

Why medians: the presenter's pointer wanders over every parked position. The text never moves but the
pointer does, so the per-pixel median of frames spread across the window keeps the text pixel-exact and
drops the pointer, a blinking caret and hover states.
Why unzoom: if the recording itself zooms (s, tx, ty), inverting that affine returns a 1.0x frame that
stitches against the untouched frames. Measure s/tx/ty on two landmarks.

`fix` edits run after assembly, in DOC px on pages and clip px on stills/seqs (chrome fixes: frame px):
  {"blur":[x,y,w,h,r]}           privacy only (tokens, emails, other customers) -- ask before masking code
  {"blur":[x,y,w,h,r],"frames":[a,b],"move":[[dx,dy],...]}
                                 (v5.3) the same blur on frames a..b only, a and b included. The numbers are the ones
                                 in the file names: f_001.jpg is frame 1 of a seq (a still is frame 1), chrome_0.jpg is
                                 frame 0 of a page's chrome. "move" is optional: one [dx, dy] per frame from a on, added
                                 to x and y, so the blur follows text that scrolls (the last offset holds when the list
                                 is shorter than the range). A box that leaves the picture is cut at its edge. On a
                                 stitched page.jpg, which has no frame number, a ranged entry is a plain blur.
                                 tools/name_scrub.py writes these entries; a "scrub" key inside one is its own note.
  {"fill":[x,y,w,h,"#hex"]}      erase a baked-in pointer on blank space
  {"word":{"box":[x0,y0,x1,y1],"s":"NEW","font":"narrow","bg":"mode"?,"px":15?}}
                                 repaint one demo-authored word: measures cap height (incl. antialiasing)
                                 and ink colour from the pixels, clears, redraws. Never rewrite real code.
  {"src":{"t":..,"off":..,"band":[x,y],"box":[x,y,w,h]}}   restore a box from another frame (stray caret)
  {"text":{"r":[x,y,w,h],"s":"..","px":..,"font":"arial","fg":"#hex","bg":"#hex"}}
"""
import json, os, subprocess, sys
from io import BytesIO
import numpy as np
from PIL import Image, ImageFilter, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))

if len(sys.argv) > 1 and sys.argv[1] == "--word-ends":
    # python extract_clips.py --word-ends recording.mp4 <t> <x0> <y0> <x1> <y1> [gap_px=5]
    # prints the right edge of every word on a typed line (word-gap projection), for a REVEAL `ends` list
    src, t = sys.argv[2], float(sys.argv[3]); x0, y0, x1, y1 = [int(v) for v in sys.argv[4:8]]
    gap = int(sys.argv[8]) if len(sys.argv) > 8 else 5
    r = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-ss", "%.3f" % t, "-i", src, "-frames:v", "1",
                        "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True, check=True)
    L = np.asarray(Image.open(BytesIO(r.stdout)).convert("L"))[y0:y1, x0:x1]
    cols = [x0 + i for i in range(L.shape[1]) if (L[:, i] < 150).any()]
    ends, prev = [], None
    for x in cols:
        if prev is not None and x - prev > gap: ends.append(prev + 1)
        prev = x
    if prev is not None: ends.append(prev + 1)
    print(json.dumps({"line": [cols[0] if cols else x0, y0, (prev or x1) + 2, y1], "ends": ends}))
    sys.exit(0)

ARGS = list(sys.argv[1:])
SELFTEST = "--selftest" in ARGS                      # checks apply_fixes in memory: no recording and no clips.json are read
if SELFTEST:
    ARGS.remove("--selftest")
OUT_OVERRIDE = None
if "--out" in ARGS:
    i = ARGS.index("--out"); OUT_OVERRIDE = ARGS[i + 1]; del ARGS[i:i + 2]
SRC = ARGS.pop(0) if ARGS and ARGS[0].lower().endswith((".mp4", ".mov", ".mkv")) else os.path.join(HERE, "recording.mp4")
CFG = ARGS.pop(0) if ARGS and ARGS[0].lower().endswith(".json") else os.path.join(HERE, "clips.json")
OUTDIR = OUT_OVERRIDE or os.path.join(HERE, "broll")
FPS = 30
CLIPS = [] if SELFTEST else json.load(open(CFG, encoding="utf-8"))
sys.path.insert(0, os.path.join(HERE, "tools"))
try:
    import grade as GR
except ImportError:
    GR = None
if GR is not None and hasattr(GR, "set_project"):       # v5.3: grade_groups.json and looks/ are read beside the clips.json in hand
    GR.set_project(os.path.dirname(os.path.abspath(CFG)))


def graded(im, c, swatches=True):
    """clips.json "grade": adjust-only (levels / cast) on product clips, swatch-guarded (dE76 <= 6); b-roll may add saturation / LUT.
    v5.3: a grade may name a look recipe ("look", "strength") or a grade group ({"group": "<id>"}); guard points stop the
    extraction when a guarded colour moves."""
    if not (GR and c.get("grade")):
        return im
    return GR.apply_adjust_image(im, c["grade"], broll=bool(c.get("broll")), swatches=c.get("swatches") if swatches else None)


def clip_meta(m, c):
    """What meta.json and broll/clips.js carry beyond what the clip's kind measured: the ground colour, what the clip
    shows and, since v5.3, the camera-footage flag ("broll": true) and the key of its grade (tools/grade.py grade_key:
    it changes exactly when the graded pixels can change, so a clip to extract again can be named). A clip with
    neither gets the keys it had on 5.2.6, in the same order."""
    if c.get("bg"): m["bg"] = c["bg"]
    m["shows"] = c.get("shows", "")
    if c.get("broll"): m["broll"] = True
    if GR is not None and c.get("grade") and hasattr(GR, "grade_key"):
        m["grade_key"] = GR.grade_key(c["grade"], bool(c.get("broll")))
    return m


def seq_source_stop(name, src, facts, size=(1920, 1080)):
    """The sentence that stops a seq extraction, or None. do_seq() cuts the decoded stream into frames of 1920x1080:
    a source that decodes to another size (4K, a phone clip stored sideways, 1440 wide with wide pixels) would be cut
    into garbled frames with no error. `facts` is what tools/ingest.py stream_facts() read from the container; the
    decoded size is the stored one, turned when the clip is stored sideways."""
    if not facts:
        return None
    w, h = int(facts["width"]), int(facts["height"])
    if facts.get("rotation") in (90, 270):
        w, h = h, w
    if (w, h) == tuple(size):
        return None
    return ("%s: a seq clip reads a %dx%d source and %s decodes to %dx%d: make a working copy first (python tools/ingest.py normalise %s)"
            % (name, size[0], size[1], src, w, h, src))
_W = os.path.exists("C:/Windows/Fonts")
FONTS = {"arial": "C:/Windows/Fonts/arial.ttf", "arialbd": "C:/Windows/Fonts/arialbd.ttf",
         "narrow": "C:/Windows/Fonts/ARIALN.TTF", "narrowbd": "C:/Windows/Fonts/ARIALNB.TTF",
         "mono": "C:/Windows/Fonts/consola.ttf"} if _W else {
         "arial": "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "arialbd": "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
         "narrow": "/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed.ttf", "narrowbd": "/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed-Bold.ttf",
         "mono": "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"}
_cache = {}


def grab(t, src=None):
    src = src or SRC; t = round(float(t), 3)
    if (src, t) not in _cache:
        r = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-ss", "%.3f" % t, "-i", src, "-frames:v", "1",
                            "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True, check=True)
        _cache[(src, t)] = Image.open(BytesIO(r.stdout)).convert("RGB")
    return _cache[(src, t)].copy()


def frame_for(L, src=None):
    """One layer's frame: a single time, or the per-pixel median across a window."""
    if "win" in L:
        t0, t1 = L["win"]; n = int(L.get("n", 5))
        ts = [t0 + 0.06 + (t1 - t0 - 0.12) * k / max(1, n - 1) for k in range(n)]
        arr = np.stack([np.asarray(grab(t, src), np.uint8) for t in ts])
        im = Image.fromarray(np.median(arr, axis=0).astype(np.uint8))
    else:
        im = grab(L["t"], src)
    for p in L.get("patch", []):                         # replace a box with the same box from another time
        x, y, w, h = p["box"]; im.paste(grab(p["t"], src).crop((x, y, x + w, y + h)), (x, y))
    if L.get("unzoom"):                                  # invert x' = s*x + tx, y' = s*y + ty
        s, tx, ty = L["unzoom"]
        im = im.transform(im.size, Image.AFFINE, (s, 0, tx, 0, s, ty), resample=Image.BICUBIC)
    return im


def blur_at(f, frame=None):
    """(x, y, w, h, r) of a blur entry on one frame, or None when the entry is frame-ranged and this frame is outside
    its range. A plain entry is the same on every frame. `frame` None is a picture with no frame number (page.jpg):
    every entry applies at its own place."""
    x, y, w, h = [int(v) for v in f["blur"][:4]]; r = f["blur"][4] if len(f["blur"]) > 4 else 5
    rng = f.get("frames")
    if frame is not None and isinstance(rng, (list, tuple)) and len(rng) == 2:
        a, b = int(rng[0]), int(rng[1])
        if not a <= frame <= b:
            return None
        mv = f.get("move")
        if isinstance(mv, (list, tuple)) and mv:
            dx, dy = mv[min(frame - a, len(mv) - 1)][:2]
            x, y = x + int(dx), y + int(dy)
    return x, y, w, h, r


def apply_fixes(im, fixes, src=None, frame=None):
    d = ImageDraw.Draw(im)
    for f in fixes:
        if "blur" in f:
            at = blur_at(f, frame)
            if at is None:                               # a frame-ranged blur, and this frame is outside its range
                continue
            x, y, w, h, r = at
            if "frames" in f:                            # a blur that follows text may reach past the picture: keep the part inside
                x1, y1 = min(im.size[0], x + w), min(im.size[1], y + h); x, y = max(0, x), max(0, y); w, h = x1 - x, y1 - y
                if w <= 0 or h <= 0:
                    continue
            im.paste(im.crop((x, y, x + w, y + h)).filter(ImageFilter.GaussianBlur(r)), (x, y))
        elif "src" in f:
            # restore a doc box from another frame/scroll position (e.g. before a stray click left a caret)
            S = f["src"]; x, y, w, h = S["box"]; bx, by = S["band"][:2]
            sy = y - S["off"] + by; sx = x + bx
            im.paste(grab(S["t"], src).crop((sx, sy, sx + w, sy + h)), (x, y))
        elif "fill" in f:
            x, y, w, h = [int(v) for v in f["fill"][:4]]; c = f["fill"][4]
            d.rectangle((x, y, x + w - 1, y + h - 1), fill=c)
        elif "word" in f:
            # repaint one word: measure its cap height and ink on the page, clear it, draw the replacement
            W = f["word"]; x0, y0, x1, y1 = W["box"]
            L = im.convert("L")
            ink = [(x, y) for y in range(y0, y1) for x in range(x0, x1) if L.getpixel((x, y)) < 150]
            edge = [(x, y) for y in range(y0, y1) for x in range(x0, x1) if L.getpixel((x, y)) < 215]   # include antialiasing
            top = min(p[1] for p in edge); base = max(p[1] for p in edge) + 1
            dark = sorted(ink, key=lambda p: L.getpixel(p))[:max(4, len(ink) // 6)]
            fg = tuple(int(sum(im.getpixel(p)[c] for p in dark) / len(dark)) for c in range(3))
            bg = im.getpixel((max(0, x0 - 4), (y0 + y1) // 2))
            if W.get("bg") == "mode":                    # the box's own most common colour (row highlights, tight words)
                from collections import Counter
                bg = Counter(im.getpixel((x, y)) for y in range(y0, y1) for x in range(x0, x1)).most_common(1)[0][0]
            d.rectangle((x0 - 1, y0 - 1, x1 + 1, y1 + 1), fill=bg)
            cap = base - top
            font = ImageFont.truetype(FONTS[W.get("font", "narrow")], int(W["px"]) if W.get("px") else max(6, int(round(cap / 0.716))))
            bb = font.getbbox(W["s"])
            d.text((x0 - bb[0] + W.get("dx", 0), top - bb[1]), W["s"], font=font, fill=fg)
        elif "text" in f:
            T = f["text"]; x, y, w, h = [int(v) for v in T["r"]]
            bg = T.get("bg") or im.getpixel((max(0, x - 3), y + h // 2))
            d.rectangle((x, y, x + w - 1, y + h - 1), fill=bg)
            font = ImageFont.truetype(FONTS[T.get("font", "arial")], int(T["px"]))
            d.text((x + T.get("dx", 0), y + T.get("dy", 0)), T["s"], font=font, fill=T.get("fg", "#1b1b1b"))
    return im


def out_dir(name):
    p = os.path.join(OUTDIR, name); os.makedirs(p, exist_ok=True)
    for f in os.listdir(p):
        if f.endswith(".jpg"): os.remove(os.path.join(p, f))
    return p


def do_still(c):
    p = out_dir(c["name"]); x, y, w, h = c["crop"]; src = c.get("file", SRC)
    im = apply_fixes(graded(frame_for(c, src).crop((x, y, x + w, y + h)), c), c.get("fix", []), src, 1)
    if c.get("width"): im = im.resize((int(c["width"]), round(h * c["width"] / w)), Image.LANCZOS)
    im.save(os.path.join(p, "f_001.jpg"), quality=94)
    return {"kind": "still", "frames": 1, "fps": FPS, "w": w, "h": h, "crop": c["crop"]}


def do_seq(c):
    p = out_dir(c["name"]); x, y, w, h = c["crop"]; src = c.get("file", SRC); fps = int(c.get("fps", FPS))
    t0, t1 = float(c["t0"]), float(c["t1"]); n = int(round((t1 - t0) * fps))
    try:                                                 # v5.3: the size the source decodes to, when tools/ingest.py is here to read it
        import ingest as _IG
        facts = _IG.stream_facts(src)
    except Exception:
        facts = None                                     # no ingest tool, or a source it cannot probe: extracted as on 5.2.6
    stop = seq_source_stop(c["name"], src, facts)
    if stop:
        raise SystemExit(stop)
    r = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-ss", "%.3f" % t0, "-i", src, "-t", "%.3f" % (t1 - t0),
                        "-vf", "fps=%d" % fps, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True)
    fs = 1920 * 1080 * 3; got = min(n, len(r.stdout) // fs)
    for k in range(got):
        im = Image.frombytes("RGB", (1920, 1080), r.stdout[k * fs:(k + 1) * fs]).crop((x, y, x + w, y + h))
        im = apply_fixes(graded(im, c), c.get("fix", []), src, k + 1)
        if c.get("width"): im = im.resize((int(c["width"]), round(h * c["width"] / w)), Image.LANCZOS)
        im.save(os.path.join(p, "f_%03d.jpg" % (k + 1)), quality=92)
    return {"kind": "seq", "frames": got, "fps": fps, "dur": round(got / fps, 3), "w": w, "h": h, "crop": c["crop"], "t0": t0}


def do_page(c):
    p = out_dir(c["name"]); bx, by, bw, bh = c["band"]; src = c.get("file", SRC)
    doc_h = bh + max(int(L["off"]) for L in c["layers"])
    page = Image.new("RGB", (bw, doc_h), tuple(c.get("paper", [255, 255, 255])))
    trim = int(c.get("trim", 30))
    for k, L in enumerate(c["layers"]):
        band = frame_for(L, src).crop((bx, by, bx + bw, by + bh))
        cut = trim if k else 0
        page.paste(band.crop((0, cut, bw, bh)), (0, int(L["off"]) + cut))
    page = apply_fixes(graded(page, c), c.get("fix", []), src)
    page.save(os.path.join(p, "page.jpg"), quality=94)
    meta = {"kind": "page", "frames": 1, "fps": FPS, "w": bw, "h": doc_h, "band": c["band"],
            "offsets": [int(L["off"]) for L in c["layers"]], "bg": c.get("bg", "#fff")}
    if "chrome" in c:
        # the original, full product screen around the scroll area (nav, header, table of contents),
        # one per parked scroll position so the app's own state (TOC highlight) follows the scroll
        C = c["chrome"] or {}; over = C.get("layers", [])
        for k, L in enumerate(c["layers"]):
            spec = over[k] if k < len(over) and over[k] else L
            apply_fixes(frame_for(spec, src), C.get("fix", []), src, k).save(os.path.join(p, "chrome_%d.jpg" % k), quality=93)
        meta["chrome"] = len(c["layers"])
    return meta


def selftest():
    """Frame-ranged blur entries on a drawn picture, in memory: a plain entry is unchanged from 5.2.6, a ranged entry
    is applied inside its range only and follows its offsets. Prints PASS / FAIL lines; returns 0 when all pass."""
    def ink(im, box):                                    # how much the picture varies inside a box (sharp stripes: high, blurred: low)
        x, y, w, h = box
        a = np.asarray(im.convert("L").crop((x, y, x + w, y + h)), np.float32)
        return float(np.abs(np.diff(a, axis=1)).mean())
    base = Image.new("RGB", (320, 180), (250, 250, 250)); dr = ImageDraw.Draw(base)
    for x in range(8, 312, 4):                           # stripes 2 px wide stand for text
        dr.rectangle((x, 20, x + 1, 160), fill=(20, 20, 20))
    same = lambda a, b: a.tobytes() == b.tobytes()
    plain, ranged = {"blur": [40, 30, 60, 20, 6]}, {"blur": [40, 100, 60, 20, 6], "frames": [3, 6], "move": [[0, 0], [0, -8], [12, -16]]}
    ref = base.copy(); ref.paste(ref.crop((40, 30, 100, 50)).filter(ImageFilter.GaussianBlur(6)), (40, 30))     # the 5.2.6 statement
    ok, sharp = True, ink(base, (40, 100, 60, 20))

    def t(cond, label):
        nonlocal ok
        ok = ok and bool(cond)
        print("  %s  %s" % ("PASS" if cond else "FAIL", label))
    t(all(same(apply_fixes(base.copy(), [plain], None, fr), ref) for fr in (None, 1, 7, 400)) and same(apply_fixes(base.copy(), [plain]), ref),
      "a plain blur is the 5.2.6 result on every frame, with or without a frame number")
    t(blur_at(plain, 9) == (40, 30, 60, 20, 6) and blur_at({"blur": [1, 2, 3, 4]}) == (1, 2, 3, 4, 5), "a plain entry reads the same on any frame; the radius defaults to 5")
    t(blur_at(ranged, 2) is None and blur_at(ranged, 7) is None and blur_at(ranged, 3) == (40, 100, 60, 20, 6) and blur_at(ranged, 4) == (40, 92, 60, 20, 6)
      and blur_at(ranged, 5) == (52, 84, 60, 20, 6) and blur_at(ranged, 6) == (52, 84, 60, 20, 6) and blur_at(ranged, None) == (40, 100, 60, 20, 6),
      "a ranged entry: outside its range nothing, inside its box moved by the frame's offset, the last offset held")
    t(same(apply_fixes(base.copy(), [ranged], None, 2), base) and same(apply_fixes(base.copy(), [ranged], None, 7), base), "outside the range the frame is untouched")
    f3, f5 = apply_fixes(base.copy(), [ranged], None, 3), apply_fixes(base.copy(), [ranged], None, 5)
    t(ink(f3, (40, 100, 60, 20)) < 0.25 * sharp and ink(f3, (40, 124, 60, 20)) > 0.9 * sharp and ink(f3, (104, 100, 60, 20)) > 0.9 * sharp,
      "inside the range the box is blurred and its neighbours stay sharp (%.1f -> %.1f)" % (sharp, ink(f3, (40, 100, 60, 20))))
    t(ink(f5, (52, 84, 60, 20)) < 0.25 * sharp and ink(f5, (40, 106, 60, 14)) > 0.9 * sharp, "on a later frame the blur has moved with its offset and left the old place sharp")
    both = apply_fixes(base.copy(), [plain, ranged, {"fill": [0, 0, 4, 4, "#ff0000"]}], None, 3)
    t(ink(both, (40, 30, 60, 20)) < 0.25 * sharp and ink(both, (40, 100, 60, 20)) < 0.25 * sharp and both.getpixel((1, 1)) == (255, 0, 0), "plain, ranged and other fixes work in one list")
    edge = apply_fixes(base.copy(), [{"blur": [290, 150, 60, 60, 6], "frames": [1, 1]}, {"blur": [-200, -200, 50, 50, 6], "frames": [1, 1]}], None, 1)
    t(edge.size == base.size and ink(edge, (292, 152, 26, 26)) < 0.25 * sharp and same(edge.crop((0, 0, 280, 140)), base.crop((0, 0, 280, 140))),
      "a ranged box that reaches past the picture is cut at the edge; one that is wholly outside does nothing")
    t(same(apply_fixes(base.copy(), [ranged]), apply_fixes(base.copy(), [{"blur": [40, 100, 60, 20, 6]}])), "on a picture with no frame number (page.jpg) a ranged entry is a plain blur")
    # ---- v5.3: what meta.json carries, and the size a seq source must decode to
    measured = {"kind": "seq", "frames": 30, "fps": 30, "dur": 1.0, "w": 1920, "h": 1080, "crop": [0, 0, 1920, 1080], "t0": 2.0}
    plain_meta = clip_meta(dict(measured), {"name": "nb", "kind": "seq", "shows": "the notebook"})
    t(plain_meta == dict(measured, shows="the notebook") and list(plain_meta)[-1] == "shows"
      and list(clip_meta({"kind": "page", "bg": "#fff"}, {"name": "p", "bg": "#f4f1ea"}).items()) == [("kind", "page"), ("bg", "#f4f1ea"), ("shows", "")],
      "a clip with no camera-footage flag and no grade gets the meta keys it had on 5.2.6, in the same order")
    t(clip_meta(dict(measured), {"name": "quay", "broll": True})["broll"] is True and "broll" not in clip_meta(dict(measured), {"name": "nb", "broll": False}),
      'a clip that clips.json marks "broll": true carries the flag into meta.json and clips.js; any other clip has no such key')
    if GR is not None and hasattr(GR, "grade_key"):
        g = {"contrast": 0.04}
        keyed = clip_meta(dict(measured), {"name": "quay", "broll": True, "grade": g})
        t(keyed.get("grade_key") == GR.grade_key(g, True) and keyed["grade_key"] != GR.grade_key({"contrast": 0.08}, True)
          and "grade_key" not in clip_meta(dict(measured), {"name": "nb"}),
          "a graded clip carries the key of its grade, which changes with the grade; an ungraded clip has no such key")
    else:
        print("  note  tools/grade.py (or its grade_key) is not here: the grade key of a clip was not checked")
    hd = {"width": 1920, "height": 1080, "rotation": 0}
    t(seq_source_stop("nb", "recording.mp4", hd) is None and seq_source_stop("nb", "recording.mp4", None) is None
      and seq_source_stop("nb", "recording.mp4", dict(hd, sar=1.3333, shown=[2560, 1080])) is None
      and seq_source_stop("tall", "phone.mov", {"width": 1080, "height": 1920, "rotation": 90}) is None,
      "a seq source that decodes to 1920x1080 is extracted (also one stored sideways); a source nothing could probe is extracted as on 5.2.6")
    stops = [seq_source_stop("quay", "footage/quay.mov", f) for f in ({"width": 3840, "height": 2160, "rotation": 0}, {"width": 1920, "height": 1080, "rotation": 90},
                                                                    {"width": 1440, "height": 1080, "rotation": 0})]
    t(all(s and s.startswith("quay: a seq clip reads a 1920x1080 source") and "python tools/ingest.py normalise footage/quay.mov" in s for s in stops)
      and "3840x2160" in stops[0] and "1080x1920" in stops[1] and "1440x1080" in stops[2],
      "a 4K source, one stored sideways and one 1440 wide stop the extraction with the working-copy command")
    print("extract_clips selftest %s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    if SELFTEST:
        sys.exit(selftest())
    want = set(ARGS); metas = {}
    for c in CLIPS:
        mp = os.path.join(OUTDIR, c["name"], "meta.json")
        if want and c["name"] not in want:
            if os.path.exists(mp): metas[c["name"]] = json.load(open(mp))
            continue
        m = clip_meta({"still": do_still, "seq": do_seq, "page": do_page}[c["kind"]](c), c)
        json.dump(m, open(mp, "w"), indent=1); metas[c["name"]] = m
        print("%-8s %-5s %4d fr  %4dx%-5d %s" % (c["name"], c["kind"], m["frames"], m["w"], m["h"], c.get("shows", "")[:60]))
    with open(os.path.join(OUTDIR, "clips.js"), "w", encoding="utf-8") as f:
        f.write("/* generated by extract_clips.py -- do not edit */\nwindow.CLIPS = " + json.dumps(metas, indent=1) + ";\n")
    print("broll/clips.js:", len(metas), "clips")
