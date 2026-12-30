#!/usr/bin/env python3
"""
beats.py - turn a Reel script into a timed beat sheet before you record it.

Estimates how long each line takes to say, stacks them into timecodes, and
flags the four things that kill a Reel in the edit: a hook that runs past the
three-second mark, a beat long enough for the viewer to leave, a run of lines
with nothing concrete in them, and a total length that does not match what you
said you were making.

The timings are an estimate from word count at a words-per-minute rate. They
are close enough to plan an edit and not a substitute for recording it. Set
your own rate with --wpm once you have timed yourself reading a script out
loud: most people land between 150 and 200, and the default here is 165.
Arabic has its own rates, measured on this account's narrations (--style).

Usage
  python3 beats.py script.txt
  python3 beats.py script.txt --target 30
  python3 beats.py script.txt --wpm 185 --target 45
  pbpaste | python3 beats.py -
  python3 beats.py script.txt --json
"""

import argparse
import json
import re
import sys

WORD_RE = re.compile(r"[A-Za-z0-9$%'’\-\u0621-\u063A\u0640-\u0652\u0660-\u0669\u0670]+")
SENT_RE = re.compile(r"[^.!?؟]+[.!?؟]*")
CONCRETE_RE = re.compile(r"\$\s?\d|(?<![\d٠-٩])[\d٠-٩][\d٠-٩,.٫]*(?![\d٠-٩])|(?<!^)\b[A-Z][a-z]{2,}\b", re.MULTILINE)
# Arabic: spelled-out numbers and money words count as concrete, and the loop
# check ignores Arabic function words. Normalised: no harakat, ا for alef forms,
# ه for taa marbuta, ي for alef maqsura.
AR_LETTER = re.compile(r"[\u0621-\u064A]")
_HARAKAT = re.compile(r"[\u0640\u064B-\u0652\u0670]")
CONCRETE_AR = {
    "اتنين", "اثنين", "تلاته", "ثلاثه", "اربعه", "خمسه", "سته", "سبعه", "تمانيه",
    "ثمانيه", "تسعه", "عشره", "عشر", "خمس", "سبع", "تسع", "اربع", "عشرين", "تلاتين", "ثلاثين", "خمسين", "ميه", "مائه",
    "الف", "الاف", "مليون", "مليار", "نصف", "ربع", "ضعف", "اضعاف",
    "جنيه", "دولار", "ريال", "يورو", "فلوس", "سعر", "ليله",
}
STOPWORDS_AR = {
    "في", "من", "علي", "الي", "عن", "مع", "و", "او", "ان", "انه", "ده", "دي", "دا",
    "اللي", "الذي", "التي", "هو", "هي", "انا", "انت", "احنا", "هم", "كان", "يكون",
    "مش", "لا", "ما", "بس", "كده", "عشان", "لما", "لو", "كل", "اي", "يا", "قد",
}


# Words per minute, whole take including pauses. Median of 28 real narrations of
# this account (Gemini TTS, reels/w50c, Dec 2026): recited poetry 89-120, fusha
# storytelling 101-121, colloquial 116-149. The old single rate of 150 made
# fusha scripts look 25-30% shorter than they came out.
ARABIC_WPM = {"poetry": 100, "fusha": 110, "masri": 140}


def arabic_style(text):
    """Vocalised text is written for fusha narration here; bare text is colloquial."""
    letters = len(AR_LETTER.findall(text))
    marks = len(re.findall(r"[\u064B-\u0652\u0670]", text))
    return "fusha" if letters and marks / letters > 0.25 else "masri"


def norm_ar(token):
    t = _HARAKAT.sub("", token)
    t = re.sub("[أإآٱ]", "ا", t)
    t = t.replace("ة", "ه").replace("ى", "ي")
    for pre in ("وال", "بال", "فال", "لل", "ال", "و", "ب"):
        if t.startswith(pre) and len(t) - len(pre) >= 2:
            return t[len(pre):]
    return t


def is_arabic(text):
    return len(AR_LETTER.findall(text)) > len(re.findall(r"[A-Za-z]", text))


def concrete(text):
    return len(CONCRETE_RE.findall(text)) + sum(
        1 for w in words(text) if AR_LETTER.search(w) and norm_ar(w) in CONCRETE_AR)
STOPWORDS = {
    "the", "a", "an", "and", "or", "but", "if", "of", "to", "in", "on", "for",
    "with", "that", "this", "it", "is", "are", "was", "were", "be", "been",
    "you", "your", "i", "my", "me", "we", "our", "they", "them", "he", "she",
    "so", "just", "not", "no", "do", "did", "does", "have", "has", "had",
    "will", "can", "at", "as", "by", "from", "out", "up", "off", "one", "all",
}

HOOK_WINDOW = 3.0        # seconds. Past this, the thumb has already decided.
MAX_BEAT = 4.0           # seconds on one idea with no change on screen.
ABSTRACT_RUN = 3         # beats in a row with nothing checkable in them.


def words(text):
    # "$18,000" is one word when it is spoken, so it is one word here too.
    return WORD_RE.findall(re.sub(r"(?<=\d),(?=\d)", "", text))


def pretty(token):
    """Put the thousands separator back for display."""
    return re.sub(r"(\d)(?=(\d{3})+$)", r"\1,", token)


def tc(seconds):
    m, s = divmod(seconds, 60)
    return f"{int(m)}:{s:04.1f}"


def split_beats(raw, wps):
    """One line is one beat, unless a line is too long to be one."""
    beats = []
    for line in [l.strip() for l in raw.splitlines()]:
        if not line:
            continue
        if len(words(line)) / wps <= MAX_BEAT * 1.5:
            beats.append(line)
            continue
        # Long paragraph: break it at sentence ends so the timings mean
        # something, and let the report say it was split.
        parts = [p.strip() for p in SENT_RE.findall(line) if p.strip()]
        buf = ""
        for part in parts:
            candidate = (buf + " " + part).strip()
            if buf and len(words(candidate)) / wps > MAX_BEAT:
                beats.append(buf)
                buf = part
            else:
                buf = candidate
        if buf:
            beats.append(buf)
    return beats


def analyse(raw, wpm=165, target=None):
    wps = wpm / 60.0
    beats = split_beats(raw, wps)
    if not beats:
        return None

    rows, clock = [], 0.0
    for i, text in enumerate(beats):
        n = len(words(text))
        dur = n / wps
        rows.append({
            "n": i + 1,
            "start": round(clock, 2),
            "dur": round(dur, 2),
            "words": n,
            "text": text,
            "concrete": concrete(text),
            "label": "",
            "flags": [],
        })
        clock += dur
    total = clock

    # Label the structural positions a Reel is actually built around.
    for r in rows:
        if r["n"] == 1 or r["start"] + r["dur"] <= HOOK_WINDOW:
            r["label"] = "HOOK"
    rows[-1]["label"] = "CTA" if rows[-1]["label"] != "HOOK" else "HOOK/CTA"
    half = total / 2
    for r in rows:
        if not r["label"] and r["start"] <= half < r["start"] + r["dur"]:
            r["label"] = "MID"

    notes = []
    if rows[0]["dur"] > HOOK_WINDOW:
        rows[0]["flags"].append(f"hook runs {rows[0]['dur']:.1f}s, past the {HOOK_WINDOW:.0f}s mark")
        notes.append(f"Beat 1 takes {rows[0]['dur']:.1f}s to say. Cut it to "
                     f"{int(HOOK_WINDOW * wps)} words or fewer, or the hook lands after "
                     "the decision has been made.")
    if rows[0]["concrete"] == 0:
        notes.append("Beat 1 has no number and no name in it. Hooks without something "
                     "checkable are the ones that get scrolled.")

    for r in rows:
        if r["dur"] > MAX_BEAT:
            r["flags"].append(f"{r['dur']:.1f}s on one beat")
    long_beats = [r["n"] for r in rows if r["dur"] > MAX_BEAT]
    if long_beats:
        notes.append(f"Beat(s) {', '.join(map(str, long_beats))} run past {MAX_BEAT:.0f}s. "
                     "Either split the line or change what is on screen inside it. "
                     "A static frame is where people leave.")

    run, start = 0, None
    for r in rows:
        if r["concrete"] == 0:
            run += 1
            start = start if start is not None else r["n"]
            if run == ABSTRACT_RUN:
                notes.append(f"Beats {start}-{r['n']} have nothing concrete in them. "
                             "Put a number, a name or a price in one of them.")
        else:
            run, start = 0, None

    # Does the last line hand you back to the first one?
    def keyset(text):
        out = set()
        for w in words(text):
            k = norm_ar(w) if AR_LETTER.search(w) else w.lower()
            if k not in STOPWORDS and k not in STOPWORDS_AR:
                out.add(k)
        return out
    first = keyset(rows[0]["text"])
    last = keyset(rows[-1]["text"])
    loop = sorted(pretty(w) for w in first & last)
    if loop:
        notes.append(f"Loops: the last beat repeats \"{', '.join(loop[:3])}\" from the hook. "
                     "Second watches are free reach.")
    else:
        notes.append("No loop. The last beat shares no word with the hook, so the video "
                     "ends flat. Echoing one word from beat 1 is the cheapest replay you get.")

    if target:
        delta = total - target
        if abs(delta) <= target * 0.1:
            notes.append(f"Length is on target ({total:.1f}s against {target}s).")
        elif delta > 0:
            notes.append(f"{delta:.1f}s over target. Cut about {int(delta * wps)} words.")
        else:
            notes.append(f"{-delta:.1f}s under target. Either add {int(-delta * wps)} words "
                         "or shoot it short. Short is usually right.")

    return {
        "wpm": wpm, "target": target,
        "total_seconds": round(total, 2),
        "total_words": sum(r["words"] for r in rows),
        "beats": rows,
        "notes": notes,
    }


def render(a, out=sys.stdout):
    head = (f"BEAT SHEET  ·  {a['total_words']} words  ·  ~{a['total_seconds']:.1f}s "
            f"at {a['wpm']} wpm" + (f"  ·  target {a['target']}s" if a["target"] else ""))
    print("\n" + head, file=out)
    print("=" * max(len(head), 72), file=out)
    for r in a["beats"]:
        label = f"{r['label']:<8}" if r["label"] else " " * 8
        print(f"  {tc(r['start'])}  {r['dur']:4.1f}s  {label}{r['text']}", file=out)
        for f in r["flags"]:
            print(f"  {'':>6}  {'':>5}  {'':<8}^ {f}", file=out)
    print("-" * max(len(head), 72), file=out)
    for n in a["notes"]:
        print(f"  - {n}", file=out)
    print("", file=out)


def use_utf8():
    """Windows consoles and pipes default to a legacy code page that cannot print Arabic."""
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")


def main():
    use_utf8()
    ap = argparse.ArgumentParser(description="Time a Reel script into a beat sheet.")
    ap.add_argument("input", nargs="?", default="-", help="script file, or - for stdin")
    ap.add_argument("--wpm", type=float, default=None,
                    help="speaking rate; overrides --style (default 165 for English)")
    ap.add_argument("--style", choices=sorted(ARABIC_WPM),
                    help="Arabic narration style: poetry 100, fusha 110, masri 140 wpm. "
                         "Default: fusha when the text is vocalised, masri when it is not")
    ap.add_argument("--target", type=float, help="target length in seconds")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    raw = sys.stdin.read() if args.input == "-" else open(args.input, encoding="utf-8").read()
    wpm = args.wpm or (ARABIC_WPM[args.style or arabic_style(raw)] if is_arabic(raw) else 165)
    a = analyse(raw, wpm=wpm, target=args.target)
    if not a:
        print("empty script", file=sys.stderr)
        sys.exit(2)
    if args.json:
        print(json.dumps(a, indent=2, ensure_ascii=False))
    else:
        render(a)
    sys.exit(0)


if __name__ == "__main__":
    main()
