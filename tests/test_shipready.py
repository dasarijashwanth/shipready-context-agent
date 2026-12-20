import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from shipready_engine import analyze, extract_owners, format_report  # noqa: E402
from agent import reply_text, SAMPLE  # noqa: E402

MESSY = "We should probably ship the new checkout asap. Someone fix payments. TBD on design."
READY = SAMPLE


class TestEngine(unittest.TestCase):
    def test_empty(self):
        r = analyze("")
        self.assertEqual(r["score"], 0)
        self.assertTrue(r["next_actions"])

    def test_messy_scores_low_with_risks(self):
        r = analyze(MESSY)
        self.assertLess(r["score"], 30)
        self.assertTrue(r["risks"])
        self.assertIn("No named owner", " ".join(r["missing"]))

    def test_ready_scores_high(self):
        r = analyze(READY)
        self.assertGreaterEqual(r["score"], 80)
        self.assertEqual(r["verdict"], "Ship it")

    def test_owners_extracted(self):
        self.assertIn("Priya", extract_owners(READY))
        self.assertIn("sam.dev", extract_owners("ping @sam.dev please"))

    def test_every_gap_has_action(self):
        r = analyze(MESSY)
        self.assertGreaterEqual(len(r["next_actions"]), len(r["missing"]))

    def test_report_and_agent_reply(self):
        out = reply_text(MESSY)
        self.assertIn("Ship score:", out)
        self.assertIn("Next actions:", format_report(analyze(READY)))

    def test_score_bounds(self):
        for t in [MESSY, READY, "blocked urgent tbd maybe " * 20]:
            self.assertTrue(0 <= analyze(t)["score"] <= 100)


class TestMultiAgent(unittest.TestCase):
    def test_agents_and_evidence(self):
        from agents import coordinate, RiskAgent, DocsAgent, OwnerAgent
        c=coordinate(MESSY)
        self.assertEqual(c["agents"],["Risk","Docs","Owner","Coordinator"])
        self.assertTrue(any(f["evidence"] for f in c["findings"]))
        self.assertTrue(RiskAgent().run(MESSY)); self.assertTrue(DocsAgent().run(READY))
        self.assertIn("Priya",OwnerAgent().run(READY)["owners"])
    def test_richer_report(self):
        r=analyze(READY)
        self.assertEqual(r["go_no_go"],"GO"); self.assertEqual(len(r["checklist"]),9)
        self.assertIn("Checklist:",format_report(r)); self.assertIn("2026-12-19",r["dates"])
        self.assertEqual(analyze(MESSY)["go_no_go"],"NO-GO")
    def test_llm_off_by_default(self):
        import os; os.environ.pop("SHIPREADY_LLM_API_KEY",None)
        from llm import enrich; self.assertIsNone(enrich("x","y"))

if __name__ == "__main__":
    unittest.main()


class TestDec20Improvements(unittest.TestCase):
    def test_negated_checks_do_not_pass(self):
        r = analyze("Checkout. No tests yet. Rollback: none. Metric: TBD. Owner: Priya.")
        self.assertFalse(r["checks"]["tests"]); self.assertFalse(r["checks"]["rollback"])
        self.assertFalse(r["checks"]["metrics"]); self.assertTrue(r["checks"]["owner"])

    def test_positive_after_negated_mention_passes(self):
        r = analyze("Earlier no tests. Now tests: QA regression pass.")
        self.assertTrue(r["checks"]["tests"])

    def test_depends_on_is_dependency_not_risk(self):
        r = analyze(READY)
        self.assertEqual(r["score"], 100); self.assertEqual(r["risks"], [])
        self.assertIn("Waiting on", " ".join(analyze("Waiting on vendor reply.")["risks"]))

    def test_contradiction_claimed_ready_but_blocked(self):
        r = analyze("Ready to ship. Blocked on payments. TBD design.")
        self.assertTrue(any("Contradiction" in x for x in r["risks"]))

    def test_fix_first_and_path_to_go(self):
        r = analyze("Owner: Priya. Due by 2026-12-22. Tests: QA pass.")
        self.assertEqual(r["fix_first"][0]["item"], "Acceptance criteria")
        self.assertEqual(r["fix_first"][0]["points"], 18)
        self.assertTrue(r["path_to_go"]["steps"])
        self.assertGreaterEqual(r["path_to_go"]["projected_score"], 80)
        self.assertIn("Path to GO", format_report(r))

    def test_checklist_evidence_quotes(self):
        r = analyze(READY)
        ev = {c["item"]: c["evidence"] for c in r["checklist"]}
        self.assertIn("Priya", ev["Named owner"]); self.assertTrue(all(ev.values()))

    def test_empty_full_shape(self):
        r = analyze("  ")
        for k in ("go_no_go", "checklist", "fix_first", "path_to_go", "confidence"):
            self.assertIn(k, r)
        self.assertEqual(len(r["checklist"]), 9)

    def test_owner_stoplist_and_concrete_dates(self):
        self.assertEqual(extract_owners("Owner: The Team"), [])
        self.assertEqual(analyze(READY)["dates"], ["2026-12-19"])

    def test_docs_agent_negation(self):
        from agents import DocsAgent
        f = {x["finding"]: x for x in DocsAgent().run("No runbook. Rollback: none.")}
        self.assertIn("Runbook missing", f); self.assertIn("Rollback missing", f)

    def test_llm_wiring_in_reply(self):
        import agent as agent_mod
        orig = agent_mod.enrich
        try:
            agent_mod.enrich = lambda report, ctx: "Brief here."
            self.assertIn("Exec brief (LLM enrichment):\nBrief here.", agent_mod.reply_text(MESSY))
            agent_mod.enrich = lambda report, ctx: None
            self.assertNotIn("Exec brief", agent_mod.reply_text(MESSY))
        finally:
            agent_mod.enrich = orig
