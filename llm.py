"""Optional LLM enrichment (LLM-ready, off by default).

Set SHIPREADY_LLM_API_KEY (+ optional SHIPREADY_LLM_URL, SHIPREADY_LLM_MODEL)
to get a narrative rewrite. Any OpenAI-compatible chat endpoint works
(Fireworks, OpenAI, local). No key = deterministic report, never fails.
Keys are read from env only, never logged or committed.
"""
import json, os, urllib.request

def enrich(report_text, context):
    key=os.environ.get("SHIPREADY_LLM_API_KEY")
    if not key: return None
    url=os.environ.get("SHIPREADY_LLM_URL","https://api.fireworks.ai/inference/v1/chat/completions")
    model=os.environ.get("SHIPREADY_LLM_MODEL","accounts/fireworks/models/llama-v3p3-70b-instruct")
    body=json.dumps({"model":model,"temperature":0.2,"messages":[
      {"role":"system","content":"You are ShipReady. Rewrite this ship-readiness report as a crisp exec brief: verdict, top 3 risks with evidence, owners/dates, next actions. Do not invent facts."},
      {"role":"user","content":f"Context:\n{context[:4000]}\n\nReport:\n{report_text}"}]}).encode()
    req=urllib.request.Request(url,data=body,headers={"Content-Type":"application/json","Authorization":f"Bearer {key}"})
    try:
        with urllib.request.urlopen(req,timeout=20) as r:
            return json.loads(r.read())["choices"][0]["message"]["content"].strip()
    except Exception:
        return None  # deterministic report stands
