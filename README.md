# ShipReady Context Agent

Paste messy team context (ticket, notes, chat thread) and get a
ship-readiness score out of 100, what is missing, risks, named owners,
next actions, and a draft status update. No API key needed: the scoring
engine is deterministic, so the same context always scores the same.

Built Dec 15, 2026 for two hackathons, one core:

1. **Merry Shipmas (Fetch.ai, extended to Dec 20, 2026 11:59 PM PST)** - priority. `agent.py`
   is a Fetch.ai uAgent speaking the Agent Chat Protocol, so it works in
   ASI:One chat and registers on Agentverse (mailbox agent).
2. **Fireworks Ultra-fast Buildathon (ends Dec 20, 2026)** - `web/index.html`
   + `app.py` web version of the same engine.

## Architecture (multi-agent)
Risk agent (TBD/blocked/scope-creep/urgency, with evidence quotes) +
Docs agent (acceptance/runbook/rollback/metric presence) +
Owner agent (owners + concrete dates) -> Coordinator merges by severity
into go / conditional-go / no-go, checklist, confidence, next actions.
Optional LLM enrichment: set `SHIPREADY_LLM_API_KEY` (any OpenAI-compatible
endpoint, e.g. Fireworks) for an exec-brief rewrite; no key = deterministic,
never fails. See `agents.py`, `llm.py`, `VIDEO_SCRIPT.md`.

## How it scores

Nine checks, weighted to 100: acceptance criteria (18), named owner (14),
deadline (12), test/QA plan (12), rollback plan (10), scope boundaries
(10), dependencies (8), docs/links (8), success metric (8). Risk signals
(TBD, blocked, asap, vague language, scope creep) deduct 4 points each.
Every missing check becomes a concrete next action.

## Run it

Fetch.ai agent (Merry Shipmas):

```bash
pip install -r requirements.txt
AGENT_SEED="your own secret seed phrase" python agent.py
```

Then register the printed agent address on Agentverse and chat with it in
ASI:One: paste any ticket and it replies with the full report.

No-dependency demo (works without uagents installed):

```bash
python agent.py --demo
cat sample.txt | python agent.py
```

Web app (Fireworks):

```bash
python app.py          # http://localhost:8000
```

`web/index.html` is also fully static (JS port of the engine), so it can
deploy as-is to any static host. `POST /api/analyze {"text": "..."}`
returns the JSON report from the Python engine.

Web UI (polished Dec 15, 2026): ready/conditional/messy one-click samples, color-coded
GO / CONDITIONAL GO / NO-GO verdict, 9-check checklist with weights,
missing/risks/next-actions cards, draft status update, copy-report button,
Ctrl+Enter to score, and a Fireworks + Nexus section explaining the
deterministic-default / optional-Fireworks-enrichment split. The JS engine
mirrors `shipready_engine.py` (same patterns, weights, risk deductions);
verified in Node against the Python engine on all three samples Dec 20:
ready 100 GO, conditional 68 CONDITIONAL GO, messy 0 NO-GO, identical
owners, risk counts, checks, and path-to-GO.

## Files

- `shipready_engine.py` - core scoring engine
- `agents.py` - Risk/Docs/Owner specialists + Coordinator
- `llm.py` - optional LLM enrichment (env key only)
- `VIDEO_SCRIPT.md` - 60s demo script
- `agent.py` - Fetch.ai / ASI:One agent (Agent Chat Protocol, mailbox)
- `app.py` - stdlib web server, no dependencies
- `web/index.html` - static web UI with JS engine port
- `tests/test_shipready.py` - unit tests (stdlib unittest)
- `sample.txt` - sample messy context to try

## Tests

```bash
python -m unittest discover -s tests -v
```

## Still needed from the builder (sign-ins only)

- Done Dec 15: agent live https://agentverse.ai/agents/details/agent1qdht9t09w0mrqsjutvnh8qzwnnt469anv6xsxc06pwvwhcxmtpf2u0rtr0v/profile, ASI:One screenshot still needed
- Fireworks Nexus claimed + used during build (eligibility), demo video,
  redacted Nexus dashboard screenshot
- Public GitHub repo for both submissions

## Build Progress

- Dec 15, 2026: deterministic 9-check engine, Risk/Docs/Owner agents +
  Coordinator, Fetch.ai agent, static web UI, 10 tests.
- Dec 20, 2026: negation-aware checks ("no tests yet", "rollback: none",
  "metric: TBD" no longer pass), dependency vs waiting risk split
  ("depends on API" no longer docks a ready ticket), contradiction risk
  (claimed ready while blocked), evidence quote per checklist item,
  fix-first ranking with points recoverable, path-to-GO projection,
  conditional sample, report download (.md), LLM exec-brief wired into
  agent reply and `POST /api/analyze` (still key-gated, off by default),
  `/api/health`, request size/JSON guards, Agentverse paste regenerated.
  Tests: 20/20 (`python -m unittest discover -s tests -v`). Python/JS
  parity verified in Node on ready/conditional/messy samples.
