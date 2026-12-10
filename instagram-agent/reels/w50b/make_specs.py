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
 'zabba': dict(series='مثل وحكاية', music='hidden-agenda.mp3', accent='#f0c060', filter='brightness(1) contrast(1.05)',
   groups=[[0], [1], [2], [3], [4], [5, 6]],
   src='📚 الميداني، «مجمع الأمثال»، المثل 1250 (المكتبة الشاملة)<br>🤖 الصور والصوت مولّدين بالذكاء الاصطناعي',
   imgs=[1, 2, 3, 4, 5, 6],
   cards=[['<b>«بيدي لا بيد عمرو»</b><br>قالتها ملكة… قبل ما تموت بلحظة 👑', 380], ['دعته يتجوزها… و<b>هي ناوية تنتقم</b>', 1250], ['قصير حذّره… و<b>ماسمعش الكلام</b>', 1250],
          ['قصير <b>جدع أنفه بإيده</b><br>عشان تصدّقه', 1250], ['والقافلة… <b>كلها رجالة مسلحين</b>', 1250], ['«بيدي… <b>لا بيد عمرو</b>»', 1250]]),
 'sinnimar': dict(series='مثل وحكاية', music='lightless-dawn.mp3', accent='#e3a857', filter='brightness(.82) contrast(1.06)',
   groups=[[0], [1], [2], [3], [4], [5]],
   src='📚 الميداني، «مجمع الأمثال»، المثل 828 (المكتبة الشاملة)<br>🤖 الصور والصوت مولّدين بالذكاء الاصطناعي',
   imgs=[1, 3, 5, 4, 5, 3],
   cards=[['<b>«جزاء سنمّار»</b><br>أغلى تمن اتدفع في مهندس 🏛️', 380], ['بنى قصر <b>الخورنق</b> للنعمان', 1250], ['قصر <b>ماحدش شاف زيه</b>', 1250],
          ['ولما خلّص… <b>رماه من فوقه</b>', 1250], ['عشان <b>مايبنيش زيه لحد تاني</b>', 1250], ['«<b>جزاء سنمّار</b>»', 1250]]),
 'dabba': dict(series='مثل وحكاية', music='black-vortex.mp3', accent='#ff5a45', filter='brightness(.82) contrast(1.08)',
   groups=[[0], [1], [2], [3], [4], [5, 6]],
   src='📚 الميداني، «مجمع الأمثال»، «الحديث ذو شجون» و«سبق السيف العذل» (المكتبة الشاملة)<br>🤖 الصور والصوت مولّدين بالذكاء الاصطناعي',
   imgs=[1, 2, 3, 4, 5, 6],
   cards=[['حكاية واحدة… طلع منها <b>3 أمثال</b> ⚔️', 380], ['رجع <b>سعد</b>… وما رجعش <b>سعيد</b>', 1250], ['«<b>أسعدٌ أم سعيد؟</b>»', 1250],
          ['بعد سنين… <b>بُردة ابنه</b> على راجل غريب', 1250], ['«<b>الحديث ذو شجون</b>»', 1250], ['«<b>سبق السيف العذل</b>»', 1250]]),
}
for name, S in SPECS.items():
    durs, vd = bounds(name, S.pop('groups'))
    durs[-1] = round(durs[-1] + 3.4, 2)  # tail for source card
    cards = S.pop('cards'); imgs = S.pop('imgs')
    layers = [dict(type='cards', dur=d, bg=f'../../assets/w50b/{name}-{imgs[i]}.png', kb=('out' if i % 2 else 'in'),
                   cards=[dict(t=c[0], top=c[1], at=0.3)]) for i, (d, c) in enumerate(zip(durs, cards))]
    spec = dict(id=name, **S, voice_file=f'reels/w50b/{name}-voice.m4a', voice_offset=OFF, layers=layers)
    json.dump(spec, open(f'{H}/{name}.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(name, durs, 'total', round(sum(durs), 2), 'voice', vd)
