import json
import tempfile
import unittest
from pathlib import Path

from thinking_engine.store import EventStore
from thinking_engine.model import ThinkingModel, DomainError, context_gaps
from thinking_engine.statistics import describe_numeric, describe_binary
from thinking_engine.matrix import merged_matrix, audit_matrix


FULL_CONTEXT = {
    "scope": "система X", "conditions": "условия C", "relations": "связь A-B",
    "transformations": "до/после воздействия", "history": "эксперимент 1",
    "scale": "масштаб M", "measurement": "прибор P; единица U",
    "boundary": "область B",
}


class SystemTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.store = EventStore(self.home / "thinking.db")
        self.model = ThinkingModel(self.store)

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_single_pid1_is_created_once(self):
        ThinkingModel(self.store)
        events = self.store.events()
        init = [e for e in events if e["kind"] == "SYSTEM_INIT"]
        self.assertEqual(len(init), 1)
        self.assertEqual(init[0]["payload"]["pid0"]["id"], "PID0")
        self.assertEqual(init[0]["payload"]["pid1"]["id"], "PID1")
        self.assertEqual(init[0]["payload"]["relation"], "PID0 → PID1")

    def test_fork_paths_trace_to_pid1(self):
        a = self.model.create_fork("A", "Первая ветвь")
        aid = a["payload"]["branch_id"]
        b = self.model.create_fork("A1", "Подветвь", aid)
        bid = b["payload"]["branch_id"]
        self.assertEqual(self.model.branch_path(bid, {x["id"]:x for x in self.model.state()["branches"]}), ["PID1", aid, bid])

    def test_nonexistent_parent_rejected(self):
        with self.assertRaises(DomainError):
            self.model.create_fork("bad", "", "FORK-does-not-exist")

    def test_absolute_true_status_is_rejected(self):
        with self.assertRaises(DomainError):
            self.model.create_claim("PID1", "claim", "hypothesis", FULL_CONTEXT, status="TRUE")

    def test_nonempty_journal_without_pid1_is_not_repaired_by_guessing(self):
        other_home = Path(self.tmp.name) / "orphan"
        st = EventStore(other_home / "thinking.db")
        st.append("ORPHAN_EVENT", {"x": 1})
        with self.assertRaises(DomainError):
            ThinkingModel(st)
        st.close()

    def test_claim_context_gaps_reported_not_hidden(self):
        e = self.model.create_claim("PID1", "Тезис без контекста", "hypothesis", {})
        audit = self.model.audit()
        item = next(x for x in audit["claims"] if x["claim_id"] == e["payload"]["claim_id"])
        self.assertIn("scope", item["gaps"])
        self.assertIn("evidence_link", item["gaps"])
        self.assertEqual(item["status"], "ISOLATION_RISK_OPEN")

    def test_explicit_not_applicable_requires_reason(self):
        ctx = dict(FULL_CONTEXT)
        ctx["measurement"] = "неприменимо"
        self.assertIn("measurement_reason", context_gaps(ctx))
        ctx["measurement_reason"] = "нет количественной величины в данном утверждении"
        self.assertNotIn("measurement_reason", context_gaps(ctx))

    def test_contradiction_preserves_both_claims(self):
        a = self.model.create_claim("PID1", "A", "hypothesis", FULL_CONTEXT)
        b = self.model.create_claim("PID1", "не-A", "hypothesis", FULL_CONTEXT)
        rel = self.model.record_contradiction(a["payload"]["claim_id"], b["payload"]["claim_id"], "Разные результаты")
        s = self.model.state()
        self.assertEqual(len(s["claims"]), 2)
        self.assertEqual(len(s["contradictions"]), 1)
        self.assertEqual(rel["payload"]["resolution"], "PRESERVED_UNRESOLVED")
        self.assertEqual({c["status"] for c in s["claims"]}, {"UNASSESSED"})

    def test_source_has_real_sha256_and_evidence_needs_dependency(self):
        src = self.model.capture_source("Источник", "fixture", "исходный текст")
        h = src["payload"]["blob_sha256"]
        self.assertEqual(len(h), 64)
        self.assertEqual(self.store.get_blob(h), "исходный текст".encode())
        with self.assertRaises(Exception):
            self.store.conn.execute("UPDATE blobs SET content=? WHERE sha256=?", (b"forged", h))
        claim = self.model.create_claim("PID1", "Тезис", "observation", FULL_CONTEXT)
        with self.assertRaises(DomainError):
            self.model.link_evidence(claim["payload"]["claim_id"], src["payload"]["source_id"], "records", "", "copy")
        self.model.link_evidence(claim["payload"]["claim_id"], src["payload"]["source_id"], "records", "study-1", "direct observation")
        self.assertTrue(self.store.verify()["ok"])

    def test_sample_plan_requires_population_and_estimand(self):
        with self.assertRaises(DomainError):
            self.model.create_sampling_plan({"population":"", "sampling_frame":"frame", "unit":"unit", "method":"simple_random", "estimand":"mean", "outcome":"y"})
        e = self.model.create_sampling_plan({"population":"all units", "sampling_frame":"registry", "unit":"unit", "method":"cluster", "estimand":"proportion", "outcome":"success", "planned_n":100})
        self.assertIn("analysis_warning", e["payload"])

    def test_event_tampering_detected(self):
        self.store.append("TEST", {"x": 1})
        self.assertTrue(self.store.verify()["ok"])
        with self.assertRaises(Exception):
            self.store.conn.execute("UPDATE events SET payload_json=? WHERE seq=1", (json.dumps({"x": 2}),))
        self.store.conn.execute("DROP TRIGGER events_no_update")  # simulate out-of-band database tampering
        self.store.conn.execute("UPDATE events SET payload_json=? WHERE seq=1", (json.dumps({"x": 2}),))
        self.assertFalse(self.store.verify()["ok"])

    def test_matrix_has_90_records_and_separate_enrichment(self):
        rows = merged_matrix()
        a = audit_matrix()
        self.assertEqual(len(rows), 90)
        self.assertEqual(rows[0]["n"], 1)
        self.assertEqual(rows[-1]["n"], 90)
        self.assertIn("source", rows[0]["v021_enrichment"])
        self.assertEqual(a["records"], 90)

    def test_verify_reports_unparseable_ledger(self):
        self.store.append("TEST", {"x": 1})
        self.store.conn.execute("DROP TRIGGER events_no_update")
        self.store.conn.execute("UPDATE events SET payload_json=? WHERE seq=1", ("not-json",))
        result = self.store.verify()
        self.assertFalse(result["ok"])
        self.assertEqual(result["reason"], "LEDGER_PARSE_ERROR")

    def test_hypothesis_test_observation_are_version_bound(self):
        claim = self.model.create_claim("PID1", "Гипотеза A", "hypothesis", FULL_CONTEXT)
        hyp = self.model.create_hypothesis(claim["payload"]["claim_id"], "область X", {"assumption": "C"})
        h1 = hyp["payload"]
        test = self.model.create_test(h1["hypothesis_id"], h1["model_hash"], "Тест 1", "описание", "yes", "измерение")
        src = self.model.capture_source("наблюдение", "fixture", "yes")
        obs = self.model.record_observation(test["payload"]["test_id"], test["payload"]["test_hash"], "yes", src["payload"]["source_id"], "study-A", "прямое наблюдение")
        h2 = self.model.revise_hypothesis(h1["hypothesis_id"], h1["model_hash"], "Новая версия гипотезы", assumptions={"assumption": "changed"})
        reports = self.model.state()["hypothesis_reports"]
        report = next(x for x in reports if x["hypothesis_id"] == h1["hypothesis_id"])
        self.assertEqual(report["latest_version"], 2)
        self.assertEqual(len(report["versions"]), 2)
        self.assertEqual(len(report["versions"][0]["observations"]), 1)
        self.assertEqual(len(report["versions"][1]["observations"]), 0)
        self.assertNotEqual(h1["model_hash"], h2["payload"]["model_hash"])

    def test_unknown_prediction_and_missing_observation_are_not_confirmation(self):
        claim = self.model.create_claim("PID1", "Гипотеза без предсказания", "hypothesis", FULL_CONTEXT)
        hyp = self.model.create_hypothesis(claim["payload"]["claim_id"])["payload"]
        test = self.model.create_test(hyp["hypothesis_id"], hyp["model_hash"], "Тест неизвестного", "описание", "unknown", "осмотр")["payload"]
        self.model.record_observation(test["test_id"], test["test_hash"], "missing", None, "group-x", "наблюдение")
        report = self.model.state()["hypothesis_reports"][0]["versions"][0]
        self.assertEqual(report["observations"][0]["comparison"], "NO_COMPARABLE_OBSERVATION")

    def test_observation_cannot_attach_to_wrong_test_hash(self):
        claim = self.model.create_claim("PID1", "Гипотеза", "hypothesis", FULL_CONTEXT)
        hyp = self.model.create_hypothesis(claim["payload"]["claim_id"])["payload"]
        test = self.model.create_test(hyp["hypothesis_id"], hyp["model_hash"], "T", "D", "yes", "M")["payload"]
        with self.assertRaises(DomainError):
            self.model.record_observation(test["test_id"], "0"*64, "missing", None, "g", "method")

    def test_statistics_are_descriptive_not_population_inference(self):
        r = describe_numeric([1, 2, 3, 4])
        self.assertEqual(r["mean"], 2.5)
        self.assertEqual(r["inference"], "NOT_PERFORMED")
        b = describe_binary([1, 0, 1, 1])
        self.assertEqual(b["sample_proportion"], 0.75)
        self.assertIn("wilson_95", b)

    def test_unique_fixed_point_is_not_created_by_fork(self):
        self.model.create_fork("F1", "branch")
        state = self.model.state()
        self.assertEqual(sum(1 for b in state["branches"] if b["id"] == "PID1"), 1)


if __name__ == "__main__":
    unittest.main()
