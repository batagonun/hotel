#!/usr/bin/env python3
"""ريل جاهز من قالب ثابت: جولة غرفة، طبق اليوم، فعالية النادي. مجاني بالكامل (ffmpeg + ffmpeg-skill).

بيبني ريل 1080x1920 من صور أو مقاطع، بهوية بصرية ثابتة (brand/video-brand.json) وترجمة عربية
من اليمين لليسار بخط Cairo، ويقدر يركّب التعليق الصوتي (tools/voiceover.py) قبل الترجمة.

الخطوات بالترتيب:
  1. كل مشهد يتحوّل لمقطع 9:16: الصورة بحركة كاميرا هادئة فوق خلفية مموّهة،
     والمقطع عبر ffmpeg-skill (fit.py --fit blur ثم cut.py).
  2. ضم المشاهد بانتقال القالب (ffmpeg-skill join.py).
  3. الصوت: لو فيه --voice يمر على tools/voiceover.py (موسيقى منخفضة تحت الصوت)،
     وإلا موسيقى القالب فقط (ffmpeg-skill audio.py).
  4. النصوص: بطاقة افتتاح + ترجمة لكل مشهد + شرائح التفاصيل + بطاقة ختام ووسم الحساب،
     ملف ASS واحد يُحرق بـ ffmpeg-skill caption.py --ass (تشكيل عربي كامل عبر libass/HarfBuzz).
  5. فحص منصة Reels (ffmpeg-skill check.py) وصورة غلاف <out>-cover.jpg.

الاستخدام:
  python3 tools/hotel_reel.py templates/video/examples/room-tour.json out/<اسم>.mp4
  python3 tools/hotel_reel.py spec.json out/x.mp4 --voice media/x-voice.wav       # بعد tools/tts.py
  python3 tools/hotel_reel.py spec.json out/x.mp4 --music assets/music/tabuk.mp3 --fast

ملف الطلب (JSON):
  template  room-tour | dish-of-the-day | club-event
  title     العنوان الكبير في الافتتاح          subtitle  سطر تحته (اختياري)
  chips     تفاصيل قصيرة: سعر، تاريخ، مساحة     cta, cta_note  نص الختام (وإلا نص القالب)
  scenes    [{"media": صورة أو فيديو, "caption": نص المشهد, "seconds": المدة, "start": بداية المقطع}]
  music     مسار موسيقى بدل موسيقى القالب، أو "none"
المسارات نسبية لمجلد instagram-agent.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = os.path.join(ROOT, "vendor", "ffmpeg-skill", "scripts")
VIDEO_EXT = {".mp4", ".mov", ".m4v", ".mkv", ".webm"}


def rel(p):
    return p if os.path.isabs(p) else os.path.join(ROOT, p)


def run(cmd, what):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"✗ {what}:\n{(r.stdout or '')[-2500:]}\n{(r.stderr or '')[-2500:]}")
    return r.stdout


def skill(tool, *args, what=None, check=True):
    if not check:
        r = subprocess.run([sys.executable, os.path.join(SKILL, f"{tool}.py"), *args, "--json"],
                           capture_output=True, text=True)
        try:
            return json.loads(r.stdout)
        except ValueError:
            return {"ok": False, "error": (r.stderr or "")[-500:]}
    out = run([sys.executable, os.path.join(SKILL, f"{tool}.py"), *args, "--json-brief", "--overwrite"],
              what or tool)
    try:
        return json.loads(out)
    except ValueError:
        return {}


def probe(path):
    out = run(["ffprobe", "-v", "error", "-show_entries",
               "format=duration:stream=codec_type,width,height", "-of", "json", path], f"probe {path}")
    d = json.loads(out)
    v = next((s for s in d.get("streams", []) if s.get("codec_type") == "video"), {})
    return float(d["format"].get("duration") or 0), v.get("width"), v.get("height")


# ----------------------------------------------------------------- 1. scenes
def photo_clip(src, out, secs, W, H, fps, idx):
    """Photo -> 9:16 clip: blurred cover background + the photo in a band with a slow pan/zoom."""
    _, w, h = probe(src)
    band_h = int(min(H, max(1150, W * h / w)) // 2 * 2)       # portrait fills, landscape gets a tall band
    sw, sh = 2 * W, 2 * band_h                                # work at 2x to keep the motion smooth
    scale = max(sw / w, sh / h) * 1.10                        # 10 % slack for the move
    iw, ih = int(w * scale) // 2 * 2, int(h * scale) // 2 * 2
    dx, dy = iw - sw, ih - sh
    d = max(secs, 0.1)
    # alternate direction per scene so consecutive photos don't drift the same way
    x = f"{dx}*(t/{d:.3f})" if idx % 2 == 0 else f"{dx}*(1-t/{d:.3f})"
    y = f"{dy}/2"
    n = int(round(secs * fps))
    graph = (
        f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=40:2,"
        f"eq=brightness=-0.18:saturation=0.85,fps={fps},format=yuv420p[bg];"
        f"[0:v]scale={iw}:{ih},fps={fps},crop={sw}:{sh}:'{x}':'{y}',scale={W}:{band_h},format=yuv420p[fg];"
        f"[bg][fg]overlay=0:(H-h)/2,setsar=1[v]")
    run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-framerate", str(fps), "-t", f"{secs:.3f}",
         "-i", src, "-f", "lavfi", "-t", f"{secs:.3f}", "-i", "anullsrc=r=44100:cl=stereo",
         "-filter_complex", graph, "-map", "[v]", "-map", "1:a", "-frames:v", str(n),
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "128k", "-shortest", out], f"صورة المشهد {idx + 1}")


def video_clip(src, out, secs, start, W, H, work, idx):
    fitted = os.path.join(work, f"fit_{idx:02d}.mp4")
    skill("fit", src, "--aspect", "9:16", "--width", str(W), "--fit", "blur", "-o", fitted,
          what=f"تحجيم مقطع المشهد {idx + 1} (fit.py)")
    skill("cut", fitted, "--start", f"{start:.3f}", "--end", f"{start + secs:.3f}", "-o", out,
          what=f"قص مقطع المشهد {idx + 1} (cut.py)")


# ----------------------------------------------------------------- 4. text (ASS)
def ass_color(hex6, alpha="00"):
    h = hex6.lstrip("#")
    return f"&H{alpha}{h[4:6]}{h[2:4]}{h[0:2]}".upper()


def ts(t):
    t = max(0.0, t)
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


def esc(text):
    return str(text).replace("\\", "\\\\").replace("{", "(").replace("}", ")").replace("\n", "\\N")


def build_ass(spec, tpl, brand, timeline, total):
    tr = float(tpl["transition_seconds"])
    W, H = brand["frame"]["width"], brand["frame"]["height"]
    c, s, safe = brand["colors"], brand["sizes"], brand["safe"]
    font = brand["font"]
    gold, cream, ink, panel = (ass_color(c[k]) for k in ("gold", "cream", "ink", "panel"))
    box = ass_color(c["ink"], brand.get("caption_box_alpha", "50"))
    side = safe["side"]
    fmt = ("Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
           "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, "
           "Shadow, Alignment, MarginL, MarginR, MarginV, Encoding")

    def style(name, size, prim, outline_col, border, outline, align, mv, bold=-1, back=None, shadow=0):
        return (f"Style: {name},{font},{size},{prim},{prim},{outline_col},{back or outline_col},{bold},0,0,0,"
                f"100,100,0,0,{border},{outline},{shadow},{align},{side},{side},{mv},-1")

    styles = [
        style("Label", s["label"], ink, gold, 3, 14, 5, 0),
        style("Title", s["title"], cream, ass_color(c["ink"], "60"), 1, 0, 5, 0, shadow=4),
        style("Sub", s["subtitle"], gold, ass_color(c["ink"], "60"), 1, 0, 5, 0, bold=0, shadow=3),
        style("Caption", s["caption"], cream, box, 3, 18, 2, safe["bottom"]),
        style("Chip", s["chip"], cream, panel, 3, 12, 5, 0),
        style("Cta", s["cta"], ink, gold, 3, 22, 5, 0),
        style("Note", s["subtitle"], cream, ass_color(c["ink"], "60"), 1, 0, 5, 0, bold=0, shadow=3),
        style("Handle", s["handle"], cream, ass_color(c["ink"], "70"), 1, 0, 8, safe["top"] - 90, bold=0, shadow=2),
    ]
    ev = []

    def add(start, end, st, text, tags="", layer=1):
        ev.append(f"Dialogue: {layer},{ts(start)},{ts(end)},{st},,0,0,0,,{tags}{text}")

    def shade(start, end, alpha="70"):   # full-frame dark veil behind title/end cards
        add(start, end, "Note", f"{{\\p1\\c{ink}&\\alpha&H{alpha}&}}m 0 0 l {W} 0 {W} {H} 0 {H}{{\\p0}}",
            "{\\an7\\pos(0,0)\\fad(250,250)}", layer=0)

    def chips(start, end, y):
        items = [esc(x) for x in spec.get("chips") or []][:4]
        if items:
            add(start, end, "Chip", "   •   ".join(items), f"{{\\pos({W // 2},{y})\\fad(300,200)}}")

    hook, endd = tpl["hook_seconds"], tpl["end_seconds"]
    cy = H // 2
    # opening card
    shade(0, hook)
    add(0, hook, "Label", esc(tpl["label"]), f"{{\\pos({W // 2},{cy - 210})\\fad(200,250)}}")
    add(0, hook, "Title", esc(spec["title"]),
        f"{{\\move({W // 2},{cy + 30},{W // 2},{cy - 40},0,450)\\fad(300,250)}}")
    if spec.get("subtitle"):
        add(0.25, hook, "Sub", esc(spec["subtitle"]), f"{{\\pos({W // 2},{cy + 75})\\fad(350,250)}}")
    if tpl["chips_on"] in ("hook", "both"):
        chips(0.45, hook, cy + 200)
    # one caption per scene, shown while that scene is clean on screen (not during the title or end card)
    end_start = max(hook + 0.5, total - endd)
    for i, (a, b) in enumerate(timeline):
        cap = (spec["scenes"][i].get("caption") or "").strip()
        a2 = max(a + (tr if i else 0) + 0.1, hook + 0.1)   # after the incoming transition
        b2 = min(b - (tr if i < len(timeline) - 1 else 0) - 0.05, end_start)  # before the outgoing one
        if cap and b2 - a2 >= 0.6:
            add(a2, b2, "Caption", esc(cap), "{\\fad(180,180)}")
    # closing card
    shade(end_start, total, "50")
    add(end_start, total, "Cta", esc(spec.get("cta") or tpl["cta_default"]),
        f"{{\\pos({W // 2},{cy - 60})\\fad(250,0)\\t(0,300,\\fscx104\\fscy104)\\t(300,500,\\fscx100\\fscy100)}}")
    note = spec.get("cta_note") or tpl["cta_note_default"]
    if note:
        add(end_start + 0.2, total, "Note", esc(note), f"{{\\pos({W // 2},{cy + 70})\\fad(300,0)}}")
    if tpl["chips_on"] in ("end", "both"):
        chips(end_start + 0.35, total, cy + 190)
    # account bug, whole reel
    add(0, total, "Handle", esc(brand["handle"]), "{\\fad(400,400)}")

    head = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 0",
            "ScaledBorderAndShadow: yes", "YCbCr Matrix: TV.709", "", "[V4+ Styles]", fmt, *styles, "",
            "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    return "\n".join(head + ev) + "\n"


# ----------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec")
    ap.add_argument("out")
    ap.add_argument("--voice", help="تعليق صوتي جاهز (من tools/tts.py) يُركَّب عبر tools/voiceover.py")
    ap.add_argument("--music", help="موسيقى بدل موسيقى القالب، أو none")
    ap.add_argument("--fast", action="store_true", help="جودة معاينة أسرع")
    ap.add_argument("--keep-work", action="store_true", help="الاحتفاظ بالملفات الوسيطة")
    a = ap.parse_args()

    if not shutil.which("ffmpeg"):
        sys.exit("ffmpeg غير مثبت")
    with open(rel(a.spec), encoding="utf-8") as fh:
        spec = json.load(fh)
    with open(os.path.join(ROOT, "brand", "video-brand.json"), encoding="utf-8") as fh:
        brand = json.load(fh)
    tname = spec.get("template")
    tpath = os.path.join(ROOT, "templates", "video", f"{tname}.json")
    if not os.path.exists(tpath):
        names = sorted(f[:-5] for f in os.listdir(os.path.dirname(tpath)) if f.endswith(".json"))
        sys.exit(f"قالب غير معروف: {tname}. المتاح: {', '.join(names)}")
    with open(tpath, encoding="utf-8") as fh:
        tpl = json.load(fh)
    missing = [k for k in tpl.get("required", []) if not spec.get(k)]
    if missing:
        sys.exit(f"حقول ناقصة لقالب {tname}: {', '.join(missing)}\nتلميح: {tpl.get('hint', '')}")

    W, H, fps = brand["frame"]["width"], brand["frame"]["height"], brand["frame"]["fps"]
    out = os.path.abspath(a.out)
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    work = tempfile.mkdtemp(prefix="hotel_reel_")
    fast = ["--fast"] if a.fast else []
    try:
        # 1. scenes
        clips, durs = [], []
        n = len(spec["scenes"])
        for i, sc in enumerate(spec["scenes"]):
            src = rel(sc["media"])
            if not os.path.exists(src):
                sys.exit(f"ملف المشهد {i + 1} غير موجود: {sc['media']}")
            secs = float(sc.get("seconds") or tpl["scene_seconds"])
            if i == 0:
                secs = max(secs, tpl["hook_seconds"] + 2.0)    # the first scene carries the title card, then its caption
            if i == n - 1:
                secs = max(secs, tpl["end_seconds"] + 1.8)     # the last one carries the end card
            clip = os.path.join(work, f"scene_{i:02d}.mp4")
            if os.path.splitext(src)[1].lower() in VIDEO_EXT:
                video_clip(src, clip, secs, float(sc.get("start") or 0), W, H, work, i)
            else:
                photo_clip(src, clip, secs, W, H, fps, i)
            clips.append(clip)
            durs.append(probe(clip)[0])
            print(f"  ✓ مشهد {i + 1}/{n} ({durs[-1]:.1f}ث)", file=sys.stderr)

        # 2. join with the template transition
        tr = float(tpl["transition_seconds"])
        joined = os.path.join(work, "joined.mp4")
        if len(clips) == 1:
            shutil.copy(clips[0], joined)
        else:
            skill("join", *clips, "--transition", tpl["transition"], "--duration", f"{tr}",
                  "--width", str(W), "--height", str(H), "--fps", str(fps), "--on-silent", "warn", "-o", joined, *fast, what="ضم المشاهد (join.py)")
        timeline, t = [], 0.0
        for i, d in enumerate(durs):
            start = t if i == 0 else t - tr
            timeline.append((start, start + d))
            t = start + d

        # 3. sound
        music = spec.get("music") or tpl.get("music_default")
        if a.music:
            music = a.music
        music = None if (not music or music == "none") else rel(music)
        sound = os.path.join(work, "sound.mp4")
        if a.voice:
            cmd = [sys.executable, os.path.join(ROOT, "tools", "voiceover.py"), joined, rel(a.voice), sound,
                   "--music-vol", str(brand.get("music_volume", 0.22))]
            cmd += ["--music", music] if music else ["--no-music"]
            run(cmd, "تركيب التعليق الصوتي (voiceover.py)")
        elif music:
            skill("audio", joined, "--music", music, "--music-volume", "-12", "--music-loop", "--fade-out", "2", "-o", sound,
                  what="موسيقى القالب (audio.py)")
        else:
            shutil.copy(joined, sound)
        if a.voice or music:   # Reels target: -14 LUFS, true peak -1 dBTP (two-pass, video copied)
            level = os.path.join(work, "level.mp4")
            skill("loudness", sound, "-I", "-14", "--tp", "-1.5", "-o", level, what="ضبط مستوى الصوت (loudness.py)")
            sound = level
        total = probe(sound)[0]

        # 4. Arabic text, burned through libass (complex shaping, RTL)
        ass = os.path.join(work, "text.ass")
        with open(ass, "w", encoding="utf-8") as fh:
            fh.write(build_ass(spec, tpl, brand, timeline, total))
        skill("caption", sound, "--ass", ass, "--fonts-dir", os.path.join(ROOT, brand["fonts_dir"]),
              "-o", out, *fast, what="حرق النصوص العربية (caption.py --ass)")
        if a.keep_work:
            shutil.copy(ass, os.path.splitext(out)[0] + ".ass")

        # 5. platform check + cover
        chk = skill("check", out, "--platform", "reels", check=False)
        cover = os.path.splitext(out)[0] + "-cover.jpg"
        run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{min(1.4, tpl['hook_seconds'] - 0.3):.2f}", "-i", out,
             "-frames:v", "1", "-q:v", "2", cover], "صورة الغلاف")
        dur, w, h = probe(out)
        rows = chk.get("checks") or []
        bad = [f"{r.get('check')}: {r.get('value')} (المطلوب {r.get('expected')})" for r in rows
               if r.get("status") == "FAIL"]
        warns = [str(r.get("check")) for r in rows if r.get("status") == "WARN"]
        summary = (f"{len(rows) - len(bad) - len(warns)}/{len(rows)} سليم" + (f"، تنبيه: {', '.join(warns)}" if warns else "")
                   + (f"\n  ✗ {'; '.join(bad)}" if bad else "")) if rows else ""
        print(f"✓ {out}  ({dur:.1f}ث، {w}x{h}، {len(clips)} مشاهد، قالب {tname})", file=sys.stderr)
        print(f"  الغلاف: {cover}", file=sys.stderr)
        if summary:
            print(f"  فحص Reels: {summary if isinstance(summary, str) else json.dumps(summary, ensure_ascii=False)}",
                  file=sys.stderr)
    finally:
        if a.keep_work:
            print(f"  الملفات الوسيطة: {work}", file=sys.stderr)
        else:
            shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
