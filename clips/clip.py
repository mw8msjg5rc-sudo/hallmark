#!/usr/bin/env python3
"""Turn a long, viral, free-to-reuse video into upright TikToks and YouTube Shorts.

  clip.py find                        most viewed videos of the trusted channels, best first
  clip.py fetch "TITLE" DIR           download the film's Wikimedia Commons copy to DIR/source.*
  clip.py look VIDEO                  cuts, loud moments and contact sheets to plan the edit from
  clip.py words VIDEO                 what is said and when, for captions in the original language
  clip.py render EDIT.json OUT.mp4    render the edit plan and check the result
"""
import difflib, json, os, re, subprocess, sys, time, urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

W, H, FPS, SR = 1080, 1920, 30, 48000
HERE = Path(__file__).resolve().parent
# Channel ids, not names, of people who published their own work for reuse (CC BY).
# YouTube's Creative Commons filter alone is no proof: many uploads there are stolen.
CHANNELS = {
    "UCSMOQeBJ2RAnuFungnQOxLg": "Blender",
    "UCz75RVbH8q2jdBJ4SnwuZZQ": "Blender Studio",
}
SEARCHES = ["big buck bunny", "blender open movie", "blender studio funny short film", "caminandes llama",
            "sprite fright", "agent 327 barbershop", "wing it blender", "blender foundation short film"]


def run(*cmd):
    r = subprocess.run([str(c) for c in cmd], capture_output=True)
    if r.returncode:
        sys.exit(f"{cmd[0]} failed:\n{r.stderr.decode(errors='replace')[-1500:]}")
    return r


def get(url, dest=None):
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "clips/1.0"}), timeout=60) as r:
                if dest is None:
                    return r.read()
                part = dest.with_suffix(".part")
                with open(part, "wb") as f:
                    while chunk := r.read(1 << 20):
                        f.write(chunk)
                part.rename(dest)
                return
        except urllib.error.HTTPError as e:
            if e.code != 429 or attempt == 2:
                raise
            wait = int(e.headers.get("Retry-After") or 60)
            print(f"The server asks for a break of {wait}s.", flush=True)
            time.sleep(wait + 5)


# ---------------------------------------------------------------- find and fetch

def find():
    import yt_dlp

    def search(words):
        with yt_dlp.YoutubeDL({"quiet": True, "extract_flat": True}) as y:
            return y.extract_info(f"ytsearch30:{words}", download=False)["entries"]

    with ThreadPoolExecutor(4) as ex:
        hits = {e["id"]: e for es in ex.map(search, SEARCHES) for e in es}
    good = [e for e in hits.values() if e.get("channel_id") in CHANNELS and (e.get("duration") or 0) >= 90]
    for e in sorted(good, key=lambda e: -(e.get("view_count") or 0))[:25]:
        print(f"{e.get('view_count') or 0:>12,}  {int(e['duration']) // 60:>3} min  {CHANNELS[e['channel_id']]:<15} {e['title']}")


def fetch(title, folder):
    folder.mkdir(parents=True, exist_ok=True)
    query = urllib.parse.urlencode({
        "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6, "gsrlimit": 20, "gsrsearch": f"filetype:video {title}",
        "prop": "videoinfo", "viprop": "url|size|extmetadata", "viextmetadatafilter": "LicenseShortName"})
    pages = json.loads(get(f"https://commons.wikimedia.org/w/api.php?{query}")).get("query", {}).get("pages", {}).values()
    same = lambda p: difflib.SequenceMatcher(None, title.lower(), p["title"][5:].rsplit(".", 1)[0].lower()).ratio()
    found = sorted((p for p in pages if p["videoinfo"][0].get("duration", 0) >= 60), key=lambda p: (-same(p), -p["videoinfo"][0]["height"]))
    for p in found[:6]:
        i = p["videoinfo"][0]
        licence = i["extmetadata"].get("LicenseShortName", {}).get("value", "licence?")
        print(f"  {same(p):.2f}  {i['duration']:.0f}s {i['width']}x{i['height']}  {licence}  {p['title']}")
    if not found or same(found[0]) < 0.5:
        sys.exit("No matching film on Wikimedia Commons. Take the next one, or fetch by a title above.")
    url = found[0]["videoinfo"][0]["url"]
    dest = folder / ("source" + Path(urllib.parse.urlparse(url).path).suffix)
    get(url, dest)
    print(dest)


# ---------------------------------------------------------------- look and words

def audio(path, start=0.0, length=None):
    cut = ["-t", f"{length:.3f}"] if length else []
    raw = run("ffmpeg", "-v", "error", "-ss", f"{start:.3f}", *cut, "-i", path, "-vn", "-f", "f32le", "-ac", 2, "-ar", SR, "-").stdout
    return np.frombuffer(raw, np.float32).reshape(-1, 2)


def look(video):
    from PIL import Image, ImageDraw
    out = video.parent
    length = float(run("ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", video).stdout)
    step = max(1, length / 320)
    # One pass over the film: small frames for the sheets, and the times of its cuts.
    log = run("ffmpeg", "-y", "-i", video, "-an", "-filter_complex",
              f"scale=320:180:force_original_aspect_ratio=decrease,pad=320:180:-1:-1,split[a][b];[a]fps=1/{step}[s];[b]select='gt(scene,0.3)',showinfo[c]",
              "-map", "[s]", out / "frame%04d.jpg", "-map", "[c]", "-f", "null", "-").stderr.decode()
    cuts = [float(t) for t in re.findall(r"pts_time:([\d.]+)", log)]
    a = audio(video)
    level = 20 * np.log10(np.sqrt(np.mean(a[:len(a) // 24000 * 24000].reshape(-1, 48000) ** 2, axis=1)) + 1e-6)
    jump = level - np.convolve(np.pad(level, 4, mode="edge"), np.ones(9) / 9, "valid")
    loud = []
    for i in np.argsort(-jump):
        if len(loud) < 30 and all(abs(i / 2 - t) > 3 for t in loud):
            loud.append(i / 2)
    (out / "look.txt").write_text(f"length {length:.0f}s\nsudden loud moments: {' '.join(f'{t:.1f}' for t in sorted(loud))}\ncuts: {' '.join(f'{c:.2f}' for c in cuts)}\n")
    pictures = sorted(out.glob("frame*.jpg"))
    for n in range(0, len(pictures), 40):
        sheet = Image.new("RGB", (1600, 1440))
        for k, f in enumerate(pictures[n:n + 40]):
            sheet.paste(Image.open(f), (k % 5 * 320, k // 5 * 180))
            # ffmpeg's fps filter keeps the frame from the middle of each step.
            ImageDraw.Draw(sheet).text((k % 5 * 320 + 6, k // 5 * 180 + 4), f"{(n + k + 0.5) * step:.1f}", fill="yellow", font_size=26, stroke_width=3, stroke_fill="black")
        sheet.save(out / f"sheet{n // 40 + 1:02}.jpg", quality=80)
    for f in pictures:
        f.unlink()
    print(out / "look.txt", *sorted(out.glob("sheet*.jpg")), sep="\n")


def words(video):
    # The plain download needs one reachable host, Hugging Face's newer one several.
    os.environ["HF_HUB_DISABLE_XET"] = "1"
    from faster_whisper import WhisperModel
    segments, info = WhisperModel("small", compute_type="int8").transcribe(str(video), vad_filter=True, word_timestamps=True)
    said = [[w.word.strip(), round(w.start, 2), round(w.end, 2)] for s in segments for w in s.words]
    (video.parent / "words.json").write_text(json.dumps(said, ensure_ascii=False))
    print(f"{len(said)} words, language {info.language}")


# ---------------------------------------------------------------- render

def pair(v):
    return v if isinstance(v, list) else [v, v]


def plan_times(clips):
    t = 0.0
    for c in clips:
        c.setdefault("speed", 1)
        c["start"], c["length"] = t, (c["to"] - c["from"]) / c["speed"] if c["speed"] else c["hold"]
        t += c["length"]
    return t


def spoken(clips, said):
    """Caption lines of up to three words, moved from film time to the time in the edit."""
    lines = []
    for c in clips:
        line = []
        for w, a, z in said if c["speed"] else []:
            if not c["from"] <= a < c["to"]:
                continue
            at = lambda s: c["start"] + (min(s, c["to"]) - c["from"]) / c["speed"]
            if line and (len(line) == 3 or line[-1][0][-1] in ".!?," or sum(len(x[0]) + 1 for x in line) + len(w) > 16 or at(a) - line[-1][2] > 0.6):
                lines.append(line)
                line = []
            line.append((w, at(a), at(z)))
        if line:
            lines.append(line)
    return lines


def ass_time(t):
    cs = round(t * 100)
    return f"{cs // 360000}:{cs // 6000 % 60:02}:{cs // 100 % 60:02}.{cs % 100:02}"


def captions(plan, said, total):
    safe = lambda s: s.replace("\\", "").replace("{", "(").replace("}", ")")
    style = "Style: {},Inter,{},&H00FFFFFF,&H0,&H00000000,&H90000000,-1,0,0,0,100,100,0,0,1,{},{},5,70,70,0,1"
    rows = ["[Script Info]", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 0", "ScaledBorderAndShadow: yes", "[V4+ Styles]",
            "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,"
            "ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding",
            style.format("Big", 104, 10, 4), style.format("Badge", 52, 6, 2), style.format("Credit", 28, 2, 0),
            "[Events]", "Format: Layer,Start,End,Style,Text"]
    add = lambda a, b, name, y, text: rows.append(f"Dialogue: 0,{ass_time(a)},{ass_time(b)},{name},{{\\pos({W // 2},{y})}}{text}")
    pop = r"{\fscx60\fscy60\t(0,70,\fscx112\fscy112)\t(70,130,\fscx100\fscy100)}"
    yellow = r"{\c&H00E5FF&}"
    # TikTok and Shorts cover the top 10%, the bottom 20% and the right edge with their own buttons.
    add(0, total, "Badge", 235, yellow + safe(plan["part"]))
    add(0, total, "Credit", 1500, r"{\alpha&H60&}" + safe(plan["credit"]))
    add(0, 2.8, "Big", 400, pop + safe(plan["hook"]))
    clips = plan["clips"]
    for i, c in enumerate(clips):
        if c.get("text") and (i == 0 or clips[i - 1].get("text") != c["text"]):
            end = i
            while end + 1 < len(clips) and clips[end + 1].get("text") == c["text"]:
                end += 1
            add(c["start"], clips[end]["start"] + clips[end]["length"], "Big", int(H * c.get("text_y", 0.68)), pop + safe(c["text"]))
    for line in spoken(clips, said):
        for i, (_, a, z) in enumerate(line):
            until = line[i + 1][1] if i + 1 < len(line) else z
            text = " ".join((yellow + "%s" + r"{\c&HFFFFFF&}" if k == i else "%s") % safe(w[0]) for k, w in enumerate(line))
            add(a, until, "Big", int(H * 0.68), (pop if i == 0 else "") + text)
    return "\n".join(rows) + "\n"


def frames(clips, video):
    """Yield every output frame, 9:16, following the subject with sub-pixel zoom and pan."""
    import cv2
    cap = cv2.VideoCapture(str(video))
    fps, w, h = (cap.get(p) for p in (cv2.CAP_PROP_FPS, cv2.CAP_PROP_FRAME_WIDTH, cv2.CAP_PROP_FRAME_HEIGHT))
    n = 0
    for c in clips:
        first = n
        count = max(1, round((c["start"] + c["length"]) * FPS) - n)
        cap.set(cv2.CAP_PROP_POS_MSEC, c["from"] * 1000)
        ok, img = cap.read()
        if not ok:
            sys.exit(f"The film has no picture at {c['from']}s.")
        read, bg = 0, None
        zoom, xs, ys = pair(c.get("zoom", [1, 1.05])), pair(c.get("x", 0.5)), pair(c.get("y", 0.5))
        for i in range(count):
            while read < int(i / FPS * c["speed"] * fps + 1e-6):
                ok, nxt = cap.read()
                if not ok:
                    break
                img, bg, read = nxt, None, read + 1
            p = i / max(1, count - 1)
            p = p * p * (3 - 2 * p)
            z, x, y = (a + (b - a) * p for a, b in (zoom, xs, ys))
            s = H / h * z
            cx = np.clip(x * w * s, W / 2, w * s - W / 2) if w * s > W else w * s / 2
            cy = np.clip(y * h * s, H / 2, h * s - H / 2) if h * s > H else h * s / 2
            since = n - first
            jolt = 18 * np.exp(-since / 5) if c.get("hit") and since < 20 else 0
            # The jolt may only move inside the picture, or a black edge would show.
            s *= 1 + jolt / 400
            m = np.float32([[s, 0, W / 2 - cx * (1 + jolt / 400) + jolt * np.sin(since * 2.4)], [0, s, H / 2 - cy * (1 + jolt / 400) + jolt * np.cos(since * 3.1)]])
            if w * s < W or h * s < H:
                if bg is None:
                    half = h * 9 / 32
                    small = cv2.GaussianBlur(cv2.resize(img[:, int(w / 2 - half):int(w / 2 + half)], (108, 192), interpolation=cv2.INTER_AREA), (0, 0), 6)
                    bg = cv2.resize(small, (W, H), interpolation=cv2.INTER_CUBIC) // 2
                f = cv2.warpAffine(img, m, (W, H), dst=bg.copy(), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_TRANSPARENT)
            else:
                f = cv2.warpAffine(img, m, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            if c.get("grey"):
                f = cv2.cvtColor(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
            if c.get("hit") and since < 3:
                f = cv2.addWeighted(f, 1, np.full_like(f, 255), 0.45 * (1 - since / 3), 0)
            yield f
            n += 1


def mix(plan, video, total):
    out = np.zeros((round(total * SR), 2), np.float32)

    def place(a, t, gain=1.0):
        i = max(0, round(t * SR))
        a = a[:max(0, len(out) - i)]
        out[i:i + len(a)] += a * gain

    ramp = np.linspace(0, 1, SR // 100, dtype=np.float32)[:, None]
    for c in plan["clips"]:
        if c["speed"]:
            a = audio(video, c["from"], c["to"] - c["from"])
            n = round(c["length"] * SR)
            a = np.stack([np.interp(np.linspace(0, len(a) - 1, n), np.arange(len(a)), a[:, k]) for k in (0, 1)], 1).astype(np.float32)
            a[:len(ramp)] *= ramp
            a[-len(ramp):] *= ramp[::-1]
            place(a, c["start"], c.get("volume", 1.0))
        for name in c.get("sfx", []):
            s = audio(HERE / "sounds" / f"{name}.flac")
            # A build-up ends where its clip starts, everything else begins there.
            place(s, c["start"] - (len(s) / SR if name in ("riser", "drumroll") else 0.12 if name == "whoosh" else 0), 0.55)
    if plan.get("music"):
        m = audio(HERE / "sounds" / f"{plan['music']}.mp3")
        place(np.tile(m, (len(out) // len(m) + 1, 1)), 0, 0.2)
    return out


def check_plan(plan):
    bad = [f"'{k}' is missing" for k in ("source", "part", "hook", "credit", "clips") if not plan.get(k)]
    for n, c in enumerate(plan.get("clips", []), 1):
        if c.get("speed", 1) == 0:
            if not c.get("hold"):
                bad.append(f"clip {n} is frozen and needs a 'hold' time")
        elif c.get("to", 0) <= c.get("from", 0):
            bad.append(f"clip {n} ends before it starts")
        bad += [f"clip {n}: no sound called '{s}'" for s in c.get("sfx", []) if not (HERE / "sounds" / f"{s}.flac").exists()]
    if plan.get("music") and not (HERE / "sounds" / f"{plan['music']}.mp3").exists():
        bad.append(f"no music called '{plan['music']}'")
    if bad:
        sys.exit("The edit plan has mistakes:\n  " + "\n  ".join(bad))


def render(plan_file, out, shortest=61):
    plan = json.loads(plan_file.read_text())
    check_plan(plan)
    video = plan_file.parent / plan["source"]
    total = plan_times(plan["clips"])
    if not shortest <= total <= 175:
        sys.exit(f"The edit is {total:.1f}s long. It must be between {shortest} and 175 seconds.")
    heard = video.parent / "words.json"
    said = json.loads(heard.read_text()) if heard.exists() else []
    tmp = out.with_suffix(".tmp")
    tmp.mkdir(parents=True, exist_ok=True)
    (tmp / "c.ass").write_text(captions(plan, said, total))
    mix(plan, video, total).tofile(tmp / "a.f32")
    ff = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                           "-f", "f32le", "-ac", "2", "-ar", str(SR), "-i", "a.f32", "-vf", "eq=saturation=1.15:contrast=1.04,ass=c.ass,format=yuv420p",
                           "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-ar", str(SR), "-c:v", "libx264", "-preset", "fast", "-crf", "20",
                           # 32 MB is the most the app page can hold per video.
                           "-maxrate", f"{int(min(6000, 225000 / total))}k", "-bufsize", "6000k", "-c:a", "aac", "-b:a", "160k",
                           "-movflags", "+faststart", str(out.resolve())], stdin=subprocess.PIPE, cwd=tmp)
    try:
        for f in frames(plan["clips"], video):
            ff.stdin.write(f.tobytes())
        ff.stdin.close()
    except BrokenPipeError:
        pass
    if ff.wait():
        sys.exit("ffmpeg could not write the video.")
    for f in tmp.iterdir():
        f.unlink()
    tmp.rmdir()
    info = json.loads(run("ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height:format=duration,size", "-of", "json", out).stdout)
    loud = run("ffmpeg", "-i", out, "-vn", "-af", "ebur128", "-f", "null", "-").stderr.decode()
    lufs = float(re.findall(r"I:\s+(-?[\d.]+|-inf) LUFS", loud)[-1])
    secs, mb = float(info["format"]["duration"]), int(info["format"]["size"]) / 1e6
    size = next((s["width"], s["height"]) for s in info["streams"] if s["codec_type"] == "video")
    faults = [m for m, wrong in ((f"length {secs:.1f}s, planned {total:.1f}s", abs(secs - total) > 0.3), (f"loudness {lufs} LUFS, wanted -14", abs(lufs + 14) > 2),
                                 (f"{mb:.0f} MB is over 32", mb > 32), (f"picture is {size}", size != (W, H))) if wrong]
    print(f"{out}: {secs:.1f}s, {mb:.1f} MB, {lufs} LUFS")
    if faults:
        sys.exit("Check failed: " + "; ".join(faults))


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["find"]: find()
        case ["fetch", title, folder]: fetch(title, Path(folder))
        case ["look", video]: look(Path(video))
        case ["words", video]: words(Path(video))
        case ["render", plan, out]: render(Path(plan), Path(out))
        case _: sys.exit(__doc__)
