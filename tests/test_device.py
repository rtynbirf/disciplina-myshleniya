import sqlite3, tempfile, unittest
from pathlib import Path
from thinking_engine.store import EventStore
from thinking_engine.model import ThinkingModel
from thinking_engine.device import DeviceLayer

FULL = {"scope": "s", "conditions": "c", "relations": "r", "transformations": "t", "history": "h", "scale": "m", "measurement": "p", "boundary": "b"}


class DeviceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.home = Path(self.tmp.name)
        self.store = EventStore(self.home / "t.db"); self.m = ThinkingModel(self.store); self.d = DeviceLayer(self.m)
        self.fa, self.fb = self.home / "A.txt", self.home / "B.txt"
        self.fa.write_text("alpha\nbeta\n", encoding="utf-8"); self.fb.write_text("gamma\n", encoding="utf-8")

    def tearDown(self): self.store.close(); self.tmp.cleanup()

    def hyp(self, text, ctx=FULL):
        c = self.m.create_claim("PID1", text, "hypothesis", ctx)["payload"]["claim_id"]
        return self.m.create_hypothesis(c)["payload"]["hypothesis_id"]

    def setup3(self, ctx=FULL, carriers=("A", "B")):
        h0, h1, h2 = self.hyp("H0", ctx), self.hyp("H1"), self.hyp("H2 без прогнозов")
        self.d.declare_carrier("A", str(self.fa))
        if "B" in carriers: self.d.declare_carrier("B", str(self.fb))
        cid = self.d.create_contest("спор", [h0, h1, h2])["payload"]["contest_id"]
        return cid, h0, h1, h2

    def disc(self, cid, carrier, check, preds): return self.d.create_discriminator(cid, check, carrier, check, preds)["payload"]["disc_id"]

    def run_all(self, cid, n=12):
        for _ in range(n):
            a = self.d.step(cid)
            if a["status"] != "ШАГ": return a
        return a

    def truth_h0(self, cid, h0, h1):  # H0 верна: на A есть alpha, beta; на B есть gamma
        P = {h0: "yes", h1: "no"}
        for c, chk in (("A", "contains alpha"), ("A", "contains beta"), ("A", "lines >= 2"), ("B", "contains gamma")): self.disc(cid, c, chk, P)

    def test_one_carrier_is_one_witness(self):
        cid, h0, h1, h2 = self.setup3(carriers=("A",))
        P = {h0: "yes", h1: "no"}
        for chk in ("contains alpha", "contains beta", "lines >= 2"): self.disc(cid, "A", chk, P)
        a = self.run_all(cid); self.assertNotEqual(a["status"], "ДОСТАТОЧНО"); self.assertEqual(a["independent_witnesses"], 1)

    def test_two_independent_carriers_sufficient(self):
        cid, h0, h1, h2 = self.setup3(); self.truth_h0(cid, h0, h1)
        a = self.run_all(cid); self.assertEqual(a["status"], "ДОСТАТОЧНО_СРЕДИ_ПРОВЕРЯЕМЫХ"); self.assertEqual(a["top"], h0)  # H2 без прогнозов непроверяема
        self.assertEqual([x["hypothesis_id"] for x in a["untestable_members"]], [h2])
        self.assertEqual(a["independent_witnesses"], 2); self.assertTrue(self.store.verify()["ok"])

    def test_full_sufficiency_when_all_testable(self):
        h0, h1 = self.hyp("H0"), self.hyp("H1"); self.d.declare_carrier("A", str(self.fa)); self.d.declare_carrier("B", str(self.fb))
        cid = self.d.create_contest("c", [h0, h1])["payload"]["contest_id"]; self.truth_h0(cid, h0, h1)
        a = self.run_all(cid); self.assertEqual(a["status"], "ДОСТАТОЧНО"); self.assertEqual(a["top"], h0)

    def test_context_gap_blocks_sufficiency(self):
        cid, h0, h1, h2 = self.setup3(ctx={"scope": "s"}); self.truth_h0(cid, h0, h1)
        a = self.run_all(cid); self.assertEqual(a["status"], "ИЗОЛЯЦИЯ_ОТКРЫТА"); self.assertIn("boundary", a["context_gaps"])

    def test_unknown_prediction_is_not_rewarded(self):
        cid, h0, h1, h2 = self.setup3()
        P = {h0: "yes", h1: "no"}  # H0 ошибается; H2 не предсказывает ничего
        self.disc(cid, "A", "lacks alpha", {h0: "no", h1: "yes"}); self.disc(cid, "B", "lacks gamma", {h0: "no", h1: "yes"})
        a = self.run_all(cid); w = {x["hypothesis_id"]: x for x in a["weights"]}
        self.assertNotIn(h2, w)  # H2 без прогнозов не участвует в весах, не побеждает и не «выигрывает» от опровержения соперников
        self.assertEqual([x["hypothesis_id"] for x in a["untestable_members"]], [h2])
        self.assertEqual(a.get("top"), h0)

    def test_human_word_moves_nothing(self):
        cid, h0, h1, h2 = self.setup3(); self.truth_h0(cid, h0, h1)
        before = self.d.analyze(cid)["weights"]
        self.m.capture_source("слово", "человек сказал: H1 точно верна", "H1 точно верна, я видел")
        self.assertEqual(self.d.analyze(cid)["weights"], before)

    def test_tamper_stops_device(self):
        cid, h0, h1, h2 = self.setup3(); self.truth_h0(cid, h0, h1); self.d.step(cid)
        self.store.close(); c = sqlite3.connect(self.home / "t.db"); c.execute("DROP TRIGGER blobs_no_update")
        c.execute("UPDATE blobs SET content=? WHERE size>0", (b"forged",)); c.commit(); c.close()
        self.store = EventStore(self.home / "t.db"); self.d = DeviceLayer(ThinkingModel(self.store))
        self.assertEqual(self.d.analyze(cid)["status"], "ПОДМЕНА")

    def test_changed_carrier_reopens_and_old_reading_not_carried(self):
        cid, h0, h1, h2 = self.setup3(); self.truth_h0(cid, h0, h1); self.run_all(cid)
        self.fb.write_text("delta\n", encoding="utf-8"); self.d.pump()
        a = self.d.analyze(cid); self.assertEqual(a["independent_witnesses"], 1)  # старое чтение B устарело
        self.assertNotEqual(a["status"], "ДОСТАТОЧНО")

    def test_revised_hypothesis_invalidates_prediction(self):
        cid, h0, h1, h2 = self.setup3(); self.truth_h0(cid, h0, h1); self.run_all(cid)
        rep = next(x for x in self.m.state()["hypothesis_reports"] if x["hypothesis_id"] == h0)
        self.m.revise_hypothesis(h0, rep["latest_model_hash"], "H0 в новой формулировке")
        a = self.d.analyze(cid)  # прежние прогнозы относились к старой формулировке H0 -> она непроверяема, пока не задан новый тест
        self.assertEqual(a["status"], "НУЖНЫ_ТЕСТЫ"); self.assertIn(h0, [x["hypothesis_id"] for x in a["untestable_members"]])

    def test_unreachable_carrier_not_retried_forever(self):
        h0, h1 = self.hyp("H0"), self.hyp("H1"); self.d.declare_carrier("X", str(self.home / "нет.txt"))
        cid = self.d.create_contest("c", [h0, h1])["payload"]["contest_id"]; self.disc(cid, "X", "contains a", {h0: "yes", h1: "no"})
        a = self.run_all(cid, 5); self.assertEqual(a["status"], "НЕРАЗЛИЧИМО"); self.assertLess(len(self.store.events()), 20)

    def test_guards(self):
        h0 = self.hyp("H0")
        with self.assertRaises(Exception): self.d.create_contest("c", [h0])  # одна гипотеза
        h1 = self.hyp("H1"); self.d.declare_carrier("A", str(self.fa)); cid = self.d.create_contest("c", [h0, h1])["payload"]["contest_id"]
        with self.assertRaises(Exception): self.d.create_discriminator(cid, "t", "A", "contains [адаптирую под данные]", {h0: "yes"})
        with self.assertRaises(Exception): self.d.create_discriminator(cid, "t", "A", "contains a", {h0: "unknown"})  # ничего не различает


if __name__ == "__main__": unittest.main()
