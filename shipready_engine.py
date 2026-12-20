"""ShipReady Context Agent core engine.

Paste messy team context (ticket, notes, chat thread) -> ship-readiness
score, missing criteria, risks, owners, next actions, status update.
Deterministic heuristics, no API key required. Shared by the Fetch.ai
agent (agent.py) and the web app (app.py / web/index.html JS port).
"""
import re
try:
    from agents import coordinate
except Exception:
    coordinate=None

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
