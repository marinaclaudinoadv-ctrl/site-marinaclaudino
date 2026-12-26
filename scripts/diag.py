import json,os,re,urllib.request,urllib.error
k=os.environ["GEMINI_API_KEY"].strip()
b="https://generativelanguage.googleapis.com/v1beta/"
h={"Content-Type":"application/json","x-goog-api-key":k}
try:
    r=json.load(urllib.request.urlopen(urllib.request.Request(b+"models?pageSize=200",headers=h),timeout=60))
    print("DIAG modelos",[m["name"][7:] for m in r["models"] if "generateContent" in m.get("supportedGenerationMethods",[]) and "flash" in m["name"]])
except Exception as e: print("DIAG lista",e)
for m in ("gemini-3.5-flash","gemini-3.8-flash","gemini-3.7-flash","gemini-3.6-flash","gemini-3.5-flash-lite","gemini-3.1-flash-lite"):
    d=json.dumps({"contents":[{"role":"user","parts":[{"text":"Responda apenas: ok"}]}]}).encode()
    try:
        r=json.load(urllib.request.urlopen(urllib.request.Request(b+f"models/{m}:generateContent",data=d,headers=h),timeout=90)); print("DIAG",m,"OK",r.get("usageMetadata",{}).get("totalTokenCount"))
    except urllib.error.HTTPError as e:
        t=e.read().decode(); print("DIAG",m,e.code,re.findall(r'"(?:quotaId|quotaValue|retryDelay)": "([^"]+)"',t) or t[:200].replace("\n"," "))
    except Exception as e: print("DIAG",m,e)
