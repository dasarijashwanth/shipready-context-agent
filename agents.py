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
