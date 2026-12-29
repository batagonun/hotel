import json,subprocess,sys
h=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()
U=f'https://raw.githubusercontent.com/batagonun/hotel/{h}/instagram-agent/'
for d,prev,i in [('2027-01-09','2027-01-08','sadd'),('2027-01-10','2027-01-09','adaouni')]:
    cap=open(f'reels/w50c/{i}-caption.txt',encoding='utf-8').read().strip()
    m=f'out/w50c/{i}.mp4'; c=f'out/covers/{d}-{i}.jpg'; s=f'out/w50c/stories/{prev}-{i}.jpg'
    json.dump({"batch":"2026-12-w53","post":f"{d}-{i}","date":f"{d}T10:00","status":"awaiting_approval","format":"REEL","caption":cap,"media":m,"publish_via":"composio","media_url":U+m,"cover_url":U+c},open(f'posts/{d}-{i}.json','w'),ensure_ascii=False,indent=1)
    json.dump({"batch":"2026-12-w53","post":f"{prev}-{i}-story","teases":f"{d}-{i}","date":f"{prev}T19:00","status":"awaiting_approval","format":"STORY","media":s,"publish_via":"composio","media_url":U+s},open(f'posts/stories/{prev}-{i}.json','w'),ensure_ascii=False,indent=1)
