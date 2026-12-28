#!/usr/bin/env python3
"""Turn a per-layer 'say' spec into one narration file (1 Gemini request instead of 6, free tier = 10/day),
then snap layer durations to pauses. Usage: python3 single_voice.py <id>  -> writes <id>.json (voice_file) and <id>-voice.txt/.wav"""
import json, os, re, subprocess, sys
H = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(H)); OFF = 0.6
rid = sys.argv[1]; p = f'{H}/{rid}.json'; S = json.load(open(p, encoding='utf-8'))
lines = [L.pop('say') if 'say' in L else L['_say'] for L in S['layers']]
for L, l in zip(S['layers'], lines): L['_say'] = l
txt = f'{H}/{rid}-voice.txt'; wav = f'{H}/{rid}-voice.wav'
open(txt, 'w', encoding='utf-8').write('\n'.join(lines) + '\n')
if not os.path.exists(wav) or '--regen' in sys.argv:
    subprocess.run(['python3', '-I', f'{ROOT}/tools/tts.py', txt, wav, '--topic', S['voice_topic']], check=True, env=dict(os.environ, GEMINI_API_KEY=os.environ.get('GEMINI_API_KEY', 'dummy')))
o = subprocess.run(['ffmpeg', '-i', wav, '-af', 'silencedetect=noise=-35dB:d=0.3', '-f', 'null', '-'], capture_output=True, text=True).stderr
ps = [(float(a) + float(b)) / 2 for a, b in zip(re.findall(r'silence_start: ([\d.]+)', o), re.findall(r'silence_end: ([\d.]+)', o))]
h, m, s = re.search(r'Duration: (\d+):(\d+):([\d.]+)', o).groups(); dur = int(h) * 3600 + int(m) * 60 + float(s)
tot = sum(len(l) for l in lines); cum = 0; cuts = []
for l in lines[:-1]:
    cum += len(l); est = cum / tot * dur; prev = cuts[-1] if cuts else 0
    cand = [q for q in ps if q > prev + 2.0] or [prev + 2.0]
    cuts.append(min(cand, key=lambda q: abs(q - est)))
edges = [0] + cuts + [dur]
for i, L in enumerate(S['layers']):
    L['dur'] = round(edges[i + 1] - edges[i] + (OFF if i == 0 else 0), 2)
S['layers'][-1]['dur'] = round(S['layers'][-1]['dur'] + 3.4, 2)
S['voice_file'] = f'reels/w50c/{rid}-voice.wav'; S['voice_offset'] = OFF; S.pop('voice_topic_disabled', None)
S['voice_topic_saved'] = S.pop('voice_topic')
json.dump(S, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(rid, [L['dur'] for L in S['layers']], 'total', round(sum(L['dur'] for L in S['layers']), 2), 'voice', round(dur, 2))
