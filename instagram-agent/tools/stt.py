import base64,json,os,sys,urllib.request
wav=open(sys.argv[1],'rb').read(); model=sys.argv[2]
body={"contents":[{"parts":[{"inlineData":{"mimeType":"audio/wav","data":base64.b64encode(wav).decode()}},{"text":"Transcribe this Arabic audio verbatim, with approximate timestamps every sentence. Note any repetitions or long pauses."}]}]}
req=urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",data=json.dumps(body).encode(),headers={"Content-Type":"application/json","x-goog-api-key":os.environ.get("GEMINI_API_KEY","dummy")})
try:
  d=json.load(urllib.request.urlopen(req,timeout=180)); print(d["candidates"][0]["content"]["parts"][0].get("text") or json.dumps(d)[:800])
except urllib.error.HTTPError as e: print(e.code,e.read()[:300])
