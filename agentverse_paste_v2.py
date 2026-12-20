"""ShipReady single-file multi-agent version for Agentverse. Paste whole file.
Regenerated Dec 20, 2026: negation-aware checks, evidence, fix-first/path-to-GO.
"""
"""ShipReady multi-agent layer: Risk, Docs, Owner specialists + Coordinator.

Each specialist is independent, testable, and returns structured findings
with evidence quotes from the source text. Coordinator merges, dedupes,
prioritizes. Deterministic by default; llm.py can enrich if a key is set.
"""
import re

def _evidence(text, pattern):
    m=re.search(pattern, text, re.I)
    if not m: return None
    s=max(0,m.start()-40); e=min(len(text),m.end()+40)
    return "..."+text[s:e].replace("\n"," ").strip()+"..."

class RiskAgent:
    name="Risk"
    SIGNALS=[(r"\btbd\b|to be decided","high","Open TBD / undecided item"),
      (r"\bblocked\b|blocker","high","Explicitly blocked"),
      (r"prod(uction)? (is )?down|outage|incident","critical","Production incident pressure"),
      (r"\basap\b|urgent|hotfix","medium","Urgency: rushed ships skip checks"),
      (r"maybe|probably|somehow|friday-ish|soon","medium","Vague language, unmade decisions"),
      (r"waiting on","medium","External dependency wait"),
      (r"scope creep|also add|one more thing|while we are at it","high","Scope creep"),
      (r"no (owner|deadline|tests?|plan)","high","Context admits a missing piece"),
      (r"someone (fix|look|do)|anyone","high","Unassigned work (someone/anyone)"),
      (r"vendor|third.party","low","Third-party dependency")]
    def run(self,text):
        out=[]
        for pat,sev,msg in self.SIGNALS:
            ev=_evidence(text,pat)
            if ev: out.append({"agent":self.name,"severity":sev,"finding":msg,"evidence":ev})
        return out

_NEG_BEFORE=re.compile(r"\b(no|not|none|missing|without|never|lacks?)\b[^.;:]{0,24}$",re.I)
_NEG_AFTER=re.compile(r"^[^.;]{0,20}\b(none|tbd|missing|not yet|unknown|n/a)\b",re.I)
def _present(text,pattern):
    """True if pattern occurs at least once not negated ('no tests yet')."""
    for m in re.finditer(pattern,text,re.I):
        if _NEG_BEFORE.search(text[max(0,m.start()-32):m.start()]): continue
        if _NEG_AFTER.search(text[m.end():m.end()+28]): continue
        return _evidence(text,re.escape(m.group(0))) or m.group(0)
    return None

class DocsAgent:
    name="Docs"
    def run(self,text):
        out=[]; low=text.lower()
        links=re.findall(r"https?://[^\s)]+",text)
        if links: out.append({"agent":self.name,"severity":"info","finding":f"{len(links)} link(s) found","evidence":links[0]})
        else: out.append({"agent":self.name,"severity":"medium","finding":"No links: spec/runbook missing","evidence":None})
        for kw,label in [("acceptance criteria","Acceptance criteria"),("definition of done","Definition of done"),
                         ("runbook","Runbook"),("rollback|feature flag","Rollback"),("out of scope|non-goal","Scope boundary"),
                         ("metric|kpi","Success metric"),("test|qa|regression","Test plan")]:
            ev=_present(text,kw)
            out.append({"agent":self.name,"severity":"info" if ev else "medium",
                        "finding":label+(" present" if ev else " missing"),"evidence":ev})
        return out

class OwnerAgent:
    name="Owner"
    def run(self,text):
        owners=[]
        for pat in [r"(?i:owner|assignee|assigned to|lead|dri)\s*[:\-]?\s*@?([A-Z][a-z]+(?: [A-Z][a-z]+)?)",r"@([A-Za-z][\w.]{1,30})"]:
            for m in re.finditer(pat,text):
                n=m.group(1).strip(" .")
                if n.lower().split()[0] not in ("owner","the","a","team","everyone","someone","anyone","tbd","none","unassigned") and n not in owners: owners.append(n)
        concrete=re.findall(r"\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b",text)
        dates=concrete or re.findall(r"\b(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)(?:day)?\b",text)
        out=[{"agent":self.name,"severity":"info" if owners else "high",
              "finding":("Owners: "+", ".join(owners[:6])) if owners else "No named owner",
              "evidence":_evidence(text,r"owner|assignee|@")}]
        out.append({"agent":self.name,"severity":"info" if dates else "high",
              "finding":("Dates: "+", ".join(dict.fromkeys(dates))) if dates else "No concrete date",
              "evidence":_evidence(text,r"due|deadline|by ")})
        return {"owners":owners[:6],"dates":list(dict.fromkeys(dates)),"findings":out}

SEV={"critical":0,"high":1,"medium":2,"low":3,"info":4}
def coordinate(text):
    risk=RiskAgent().run(text); docs=DocsAgent().run(text); owner=OwnerAgent().run(text)
    findings=sorted(risk+docs+owner["findings"],key=lambda f:SEV.get(f["severity"],9))
    return {"agents":["Risk","Docs","Owner","Coordinator"],"findings":findings,
            "owners":owner["owners"],"dates":owner["dates"],
            "risk_count":len(risk),
            "critical":[f for f in findings if f["severity"] in ("critical","high")]}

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

"""ShipReady Context Agent core engine.

Paste messy team context (ticket, notes, chat thread) -> ship-readiness
score, missing criteria, risks, owners, next actions, status update.
Deterministic heuristics, no API key required. Shared by the Fetch.ai
agent (agent.py) and the web app (app.py / web/index.html JS port).
"""
import re

CHECKS = [
    # key, label, weight, patterns, missing message, next action
    ("acceptance", "Acceptance criteria", 18,
     [r"acceptance criteria", r"\bgiven\b.+\bwhen\b.+\bthen\b", r"definition of done", r"\bdone when\b"],
     "No acceptance criteria: nobody can prove this is done.",
     "Write 3-5 acceptance criteria (Given/When/Then)."),
    ("owner", "Named owner", 14,
     [r"owner\s*[:\-]", r"assigned to", r"assignee", r"@[A-Za-z][\w.]+"],
     "No named owner: work without an owner stalls.",
     "Name one owner who is accountable for shipping."),
    ("deadline", "Deadline", 12,
     [r"deadline", r"\bdue\b", r"\bby (mon|tue|wed|thu|fri|sat|sun|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|\d)",
      r"\b\d{4}-\d{2}-\d{2}\b", r"\b\d{1,2}/\d{1,2}(/\d{2,4})?\b"],
     "No deadline: 'soon' is not a date.",
     "Set a ship date and a check-in date before it."),
    ("tests", "Test / QA plan", 12,
     [r"\btest(s|ing|ed)?\b", r"\bqa\b", r"verified", r"regression"],
     "No test or QA plan mentioned.",
     "Add a test plan: what is tested, by whom, pass bar."),
    ("rollback", "Rollback plan", 10,
     [r"rollback", r"revert", r"feature flag", r"kill switch", r"backout"],
     "No rollback plan if this breaks in production.",
     "Write the rollback step (flag off / revert) before shipping."),
    ("scope", "Scope boundaries", 10,
     [r"out of scope", r"\bscope\b", r"non-goal", r"not included", r"\bmvp\b"],
     "Scope is unbounded: no out-of-scope line.",
     "List what is explicitly out of scope for this ship."),
    ("dependencies", "Dependencies named", 8,
     [r"depend", r"blocked by", r"waiting on", r"\bapi\b", r"third.party", r"upstream"],
     "Dependencies are not named, so surprises are likely.",
     "List every dependency and its current status."),
    ("docs", "Docs / links", 8,
     [r"https?://", r"\bdoc(s|ument)?\b", r"runbook", r"spec\b"],
     "No docs or links: context lives in someone's head.",
     "Link the spec/runbook so anyone can pick this up."),
    ("metrics", "Success metric", 8,
     [r"metric", r"\bkpi\b", r"success (is|means|criteria)", r"measure", r"conversion", r"latency"],
     "No success metric: shipping is not the same as working.",
     "Pick one metric and the number that means success."),
]

RISK_SIGNALS = [
    (r"\btbd\b|\bto be decided\b|\bunknown\b", "Open TBDs in the context."),
    (r"\bblocked\b|\bblocker\b", "Something is explicitly blocked."),
    (r"\basap\b|\burgent\b|\bhotfix\b", "Urgency language: rushed ships skip checks."),
    (r"\bmaybe\b|\bprobably\b|\bsomehow\b|\bjust\b", "Vague language hides unmade decisions."),
    (r"\bno (owner|deadline|tests?|plan)\b", "Context itself admits a missing piece."),
    (r"\bwaiting on\b", "Waiting on someone/something outside the team."),
    (r"\bprod(uction)? (is )?down\b|\boutage\b|\bincident\b", "Production incident pressure."),
    (r"\bscope creep\b|\balso add\b|\bone more thing\b", "Scope creep signal."),
]

_NEG_BEFORE = re.compile(r"\b(no|not|none|missing|without|never|lacks?)\b[^.;:]{0,24}$")
_NEG_AFTER = re.compile(r"^[^.;]{0,20}\b(none|tbd|missing|not yet|unknown|n/a)\b")

def _positive_match(low, pattern):
    """First non-negated match: 'no tests yet' / 'rollback: none' do not pass."""
    for m in re.finditer(pattern, low):
        if _NEG_BEFORE.search(low[max(0, m.start()-32):m.start()]): continue
        if _NEG_AFTER.search(low[m.end():m.end()+28]): continue
        return m
    return None

def _snippet(text, m):
    if not m: return None
    a, b = max(0, m.start()-35), min(len(text), m.end()+35)
    return "..." + text[a:b].replace("\n", " ").strip() + "..."

OWNER_RES = [
    re.compile(r"(?i:owner|assignee|assigned to|lead)\s*[:\-]?\s*@?([A-Z][a-z]+(?: [A-Z][a-z]+)?)"),
    re.compile(r"@([A-Za-z][\w.]{1,30})"),
]


def extract_owners(text):
    owners = []
    for rx in OWNER_RES:
        for m in rx.finditer(text):
            name = m.group(1).strip(" .")
            if name.lower().split()[0] not in ("owner","the","a","team","everyone","someone","anyone","tbd","none","unassigned") and name not in owners:
                owners.append(name)
    return owners[:6]


def analyze(text):
    text = (text or "").strip()
    if not text:
        return {"score": 0, "verdict": "No context", "go_no_go": "NO-GO",
                "confidence": "low (thin context)", "missing": ["Paste some team context first."],
                "risks": [], "owners": [], "next_actions": ["Paste a ticket, notes, or thread."],
                "status_update": "No context provided yet.", "checks": {},
                "passed": [], "dates": [], "findings": [], "agents": [],
                "checklist": [{"item": label, "done": False, "weight": w, "evidence": None}
                              for _, label, w, *_ in CHECKS],
                "fix_first": [], "path_to_go": {"needed": 80, "steps": [], "projected_score": 0}}
    low = text.lower()
    score, missing, actions, checks, evidence = 0, [], [], {}, {}
    for key, label, weight, patterns, miss, action in CHECKS:
        match = next((m for p in patterns if (m := _positive_match(low, p))), None)
        checks[key] = bool(match)
        evidence[key] = _snippet(text, match)
        if match:
            score += weight
        else:
            missing.append(miss)
            actions.append(action)
    risks = [msg for pat, msg in RISK_SIGNALS if re.search(pat, low)]
    if re.search(r"\b(ready to ship|ship it|go live|ready for launch)\b", low) and \
       re.search(r"\b(blocked|tbd|no (owner|tests?|deadline|plan))\b", low):
        risks.append("Contradiction: claimed ready while blockers/gaps are open.")
    score = max(0, min(100, score - 4 * len(risks)))
    owners = extract_owners(text)
    if risks:
        actions.append("Resolve or explicitly accept each listed risk before shipping.")
    verdict = ("Ship it" if score >= 80 else
               "Almost: fix the gaps" if score >= 55 else
               "Not ready" if score >= 30 else "Do not ship yet")
    first_line = text.splitlines()[0][:90]
    status = (f"Status: {first_line} | Ship score {score}/100 ({verdict}). "
              f"Owner: {', '.join(owners) if owners else 'unassigned'}. "
              f"Top gap: {missing[0] if missing else 'none'}. "
              f"Next: {actions[0] if actions else 'ship and watch the metric'}.")
    coord = coordinate(text) if coordinate else {"findings":[],"dates":[],"agents":[]}
    passed=[k for k,v in checks.items() if v]
    checklist=[{"item":label,"done":checks[key],"weight":w,"evidence":evidence.get(key)}
               for key,label,w,*_ in CHECKS]
    gaps=sorted((c for c in checklist if not c["done"]),key=lambda c:-c["weight"])
    action_by_label={label:act for _,label,_,_,_,act in CHECKS}
    fix_first=[{"item":c["item"],"points":c["weight"],"action":action_by_label[c["item"]]} for c in gaps]
    steps,projected=[],score
    for c in gaps:
        if projected>=80: break
        steps.append(c["item"]); projected=min(100,projected+c["weight"])
    path_to_go={"needed":max(0,80-score),"steps":steps,"projected_score":projected}
    confidence="high" if len(text)>300 else "medium" if len(text)>100 else "low (thin context)"
    return {"score": score, "verdict": verdict, "missing": missing, "risks": risks,
            "owners": owners, "next_actions": actions, "status_update": status, "checks": checks,
            "passed":passed,"checklist":checklist,"confidence":confidence,
            "dates":coord.get("dates",[]),"findings":coord.get("findings",[]),
            "agents":coord.get("agents",[]),"fix_first":fix_first,"path_to_go":path_to_go,
            "go_no_go":"GO" if score>=80 and not coord.get("critical") else "CONDITIONAL GO" if score>=55 else "NO-GO"}


def format_report(r):
    lines = [f"Ship score: {r['score']}/100 - {r['verdict']}  [{r.get('go_no_go','')}]",
             f"Confidence: {r.get('confidence','')} | Agents: {', '.join(r.get('agents',[])) or 'core'}",
             "Owners: " + (", ".join(r["owners"]) or "none named") +
             (" | Dates: "+", ".join(r["dates"]) if r.get("dates") else ""), "", "Checklist:"]
    lines += [f"{'[x]' if c['done'] else '[ ]'} {c['item']} ({c['weight']})" for c in r.get("checklist",[])]
    crit=[f for f in r.get("findings",[]) if f["severity"] in ("critical","high")]
    if crit:
        lines += ["", "Top findings (with evidence):"]
        lines += [f"- [{f['agent']}/{f['severity']}] {f['finding']}" + (f"  Evidence: {f['evidence']}" if f.get("evidence") else "") for f in crit[:6]]
    lines += ["", "Missing:"]
    lines += [f"- {m}" for m in r["missing"]] or ["- Nothing missing."]
    lines += ["", "Risks:"]
    lines += [f"- {x}" for x in r["risks"]] or ["- No risk signals found."]
    if r.get("fix_first"):
        lines += ["", "Fix first (points recoverable):"]
        lines += [f"- {f['item']} (+{f['points']}): {f['action']}" for f in r["fix_first"][:4]]
    ptg=r.get("path_to_go") or {}
    if ptg.get("steps"):
        lines += ["", f"Path to GO: fix {', '.join(ptg['steps'])} -> projected {ptg['projected_score']}/100"
                  + (" (also resolve listed risks)" if r["risks"] else "")]
    lines += ["", "Next actions:"]
    lines += [f"{i}. {a}" for i, a in enumerate(r["next_actions"], 1)] or ["1. Ship it."]
    lines += ["", "Draft status update:", r["status_update"]]
    return "\n".join(lines)


if __name__ == "__main__":
    import sys
    print(format_report(analyze(sys.stdin.read())))

"""ShipReady Context Agent - Fetch.ai / ASI:One agent (Merry Shipmas).

Priority submission. Uses the Agent Chat Protocol so it is usable
directly in ASI:One chat and discoverable on Agentverse.

Run locally:   pip install -r requirements.txt && python agent.py
Demo (no deps): python agent.py --demo   (or pipe context on stdin)
Deploy: register on Agentverse (mailbox agent), set AGENT_SEED env to
your own secret seed phrase, never commit it.
"""
import os
import sys
from datetime import datetime, timezone
from uuid import uuid4


SAMPLE = ("Checkout revamp. Owner: Priya. Due by Fri 2026-12-19. "
          "Acceptance criteria: Given a saved card, when user taps pay, then order confirms. "
          "Tests: QA regression pass. Rollback: feature flag off. Out of scope: refunds. "
          "Depends on payments API. Spec: https://example.com/spec. Metric: conversion +2%.")


def reply_text(user_text):
    report = format_report(analyze(user_text))
    brief = enrich(report, user_text or "")
    return report + ("\n\nExec brief (LLM enrichment):\n" + brief if brief else "")


def run_agent():
    from uagents import Agent, Context, Protocol
    from uagents_core.contrib.protocols.chat import (
        ChatAcknowledgement, ChatMessage, TextContent, chat_protocol_spec)

    agent = Agent(name="shipready-context-agent",
                  seed=os.environ.get("AGENT_SEED", "shipready-dev-seed-change-me"),
                  mailbox=True, publish_agent_details=True)
    proto = Protocol(spec=chat_protocol_spec)

    @proto.on_message(ChatMessage)
    async def handle(ctx: Context, sender: str, msg: ChatMessage):
        await ctx.send(sender, ChatAcknowledgement(
            timestamp=datetime.now(timezone.utc), acknowledged_msg_id=msg.msg_id))
        text = "".join(item.text for item in msg.content
                       if isinstance(item, TextContent)).strip()
        ctx.logger.info(f"ShipReady request from {sender}: {len(text)} chars")
        await ctx.send(sender, ChatMessage(
            timestamp=datetime.now(timezone.utc), msg_id=uuid4(),
            content=[TextContent(type="text", text=reply_text(
                text or "Paste your ticket or team notes and I will score ship-readiness."))]))

    @proto.on_message(ChatAcknowledgement)
    async def ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
        ctx.logger.info(f"Ack from {sender}")

    agent.include(proto, publish_manifest=True)
    print(f"ShipReady agent address: {agent.address}")
    agent.run()


if __name__ == "__main__":
    if "--demo" in sys.argv:
        print(reply_text(SAMPLE))
    elif not sys.stdin.isatty():
        print(reply_text(sys.stdin.read().strip() or SAMPLE))
    else:
        try:
            run_agent()
        except ImportError:
            print("uagents not installed. Run: pip install -r requirements.txt")
            print("Demo mode instead:\n")
            print(reply_text(SAMPLE))
