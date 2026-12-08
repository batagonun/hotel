#!/usr/bin/env python3
"""Writes w50a reel specs: scene timing snapped to pauses in the approved narration."""
import json, re, subprocess, os
H = os.path.dirname(os.path.abspath(__file__))
OFF = 0.6  # voice starts 0.6s in

def pauses(f):
    o = subprocess.run(['ffmpeg', '-i', f, '-af', 'silencedetect=noise=-35dB:d=0.35', '-f', 'null', '-'], capture_output=True, text=True).stderr
    s = [float(x) for x in re.findall(r'silence_start: ([\d.]+)', o)]; e = [float(x) for x in re.findall(r'silence_end: ([\d.]+)', o)]
    d = float(re.search(r'Duration: (\d+):(\d+):([\d.]+)', o).groups()[2]) + 60 * int(re.search(r'Duration: (\d+):(\d+)', o).group(2))
    return [(a + b) / 2 for a, b in zip(s, e)], d

def bounds(name, groups):
    lines = open(f'{H}/{name}-voice.txt', encoding='utf-8').read().split('\n')
    lines = [l for l in lines if l.strip()]
    ps, dur = pauses(f'{H}/{name}-voice.m4a')
    tot = sum(len(l) for l in lines); cum = 0; cuts = []
    for g in groups[:-1]:
        cum += sum(len(lines[i]) for i in g)
        est = cum / tot * dur
        prev = cuts[-1] if cuts else 0
        cand = [p for p in ps if p > prev + 2.0] or [prev + 2.0]
        cuts.append(min(cand, key=lambda p: abs(p - est)))
    edges = [0] + cuts + [dur]
    return [round(edges[i + 1] - edges[i] + (OFF if i == 0 else 0), 2) for i in range(len(groups))], dur

SPECS = {
 'hunain': dict(series='مثل وحكاية', music='sneaky-snitch.mp3', accent='#e9b44c', filter='brightness(1) contrast(1.05)',
   groups=[[0], [1], [2], [3], [4, 5], [6, 7]],
   src='📚 الميداني، «مجمع الأمثال»، المثل 1568 (المكتبة الشاملة)<br>🤖 الصور والصوت مولّدين بالذكاء الاصطناعي',
   cards=[['<b>«رجع بخُفَّي حُنين»</b><br>طب مين حُنين؟ 👞', 380], ['أعرابي فضل يفاصل معاه<br>لحد ما <b>زهّقه</b>', 1250], ['رمى فردة في الطريق…<br>و<b>التانية بعيد</b>', 1250],
          ['الأعرابي ساب <b>ناقته</b><br>ورجع يجيب الفردة الأولى', 1250], ['و<b>حُنين خد الناقة</b><br>باللي عليها 🐪', 1250], ['«جئتكم <b>بخُفَّي حُنين</b>»', 1250]]),
 'baraqish': dict(series='مثل وحكاية', music='darkest-child.mp3', accent='#ff9a3c', filter='brightness(1.05) contrast(1.05)',
   groups=[[0], [1], [2], [3], [4], [5]],
   src='📚 الميداني، «مجمع الأمثال» · العسكري، «جمهرة الأمثال»<br>🤖 الصور والصوت مولّدين بالذكاء الاصطناعي',
   cards=[['<b>«على أهلها جنت براقش»</b><br>براقش ما كانتش ست… 🐕', 380], ['غارة <b>بالليل</b>', 1300], ['القبيلة <b>استخبّت</b> في الضلمة', 1300],
          ['المغيرين كانوا <b>خلاص ماشيين</b>', 1300], ['وفجأة… <b>براقش نبحت</b>', 1300], ['«على أهلها <b>جنت براقش</b>»', 1300]]),
 'thawr': dict(series='مثل وحكاية', music='ancient-rite.mp3', accent='#ff6b4a', filter='brightness(1) contrast(1.05)',
   groups=[[0], [1], [2, 3], [4], [5], [6]],
   src='📚 الميداني، «مجمع الأمثال»، المثل 81 (المكتبة الشاملة)<br>🤖 الصور والصوت مولّدين بالذكاء الاصطناعي',
   cards=[['<b>«أُكِلتُ يوم أُكِل الثور الأبيض»</b> 🐂', 380], ['الأسد <b>مش قادر عليهم</b><br>طول ما هما مع بعض', 1250], ['«سيبوني آكل <b>الأبيض</b>»', 1250],
          ['وبعده <b>الأسود</b>…<br>والأحمر ساكت', 1250], ['ولما جه <b>دور الأحمر</b>', 1250], ['«أُكِلتُ يوم أُكِل <b>الثور الأبيض</b>»', 1250]]),
}
for name, S in SPECS.items():
    durs, vd = bounds(name, S.pop('groups'))
    durs[-1] = round(durs[-1] + 3.4, 2)  # tail for source card
    cards = S.pop('cards')
    layers = [dict(type='cards', dur=d, bg=f'../../assets/w50a/{name}-{i + 1}.png', kb=('out' if i % 2 else 'in'),
                   cards=[dict(t=c[0], top=c[1], at=0.3)]) for i, (d, c) in enumerate(zip(durs, cards))]
    spec = dict(id=name, **S, voice_file=f'reels/w50a/{name}-voice.m4a', voice_offset=OFF, layers=layers)
    json.dump(spec, open(f'{H}/{name}.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(name, durs, 'total', round(sum(durs), 2), 'voice', vd)
