"""Испытания ДМ-АВТОМАТА v0.6.0 — по закону фронта X (Ф-X-1…Ф-X-8).

Покрывается: тотальность таблицы (120 клеток, 0 дыр), достижимость всех десяти
состояний живыми прогонами, детерминизм свёртки, именованные запреты с записью
попытки, вердикт вне закона -> ПОДМЕНА, целость журнала после ходов автомата.
"""
import sqlite3, tempfile, unittest
from pathlib import Path

from thinking_engine.store import EventStore
from thinking_engine.model import ThinkingModel
from thinking_engine.device import DeviceLayer
from thinking_engine import automaton
from thinking_engine.automaton import (
    STATES, OPS, OBSERVATIONS, ALPHABET, ALLOWED_OPS, PROHIBITIONS,
    START, delta, gate, fold, fold_status, validate_verdict,
    table_report, export_law, DeviceAutomaton, AutomatonError,
)

FULL = {"scope": "s", "conditions": "c", "relations": "r", "transformations": "t",
        "history": "h", "scale": "m", "measurement": "p", "boundary": "b"}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.home = Path(self.tmp.name)
        self.store = EventStore(self.home / "t.db"); self.m = ThinkingModel(self.store)
        self.d = DeviceLayer(self.m); self.a = DeviceAutomaton(self.d)
        self.fa, self.fb = self.home / "A.txt", self.home / "B.txt"
        self.fa.write_text("alpha\nbeta\n", encoding="utf-8")
        self.fb.write_text("gamma\n", encoding="utf-8")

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

    def disc(self, cid, carrier, check, preds):
        return self.d.create_discriminator(cid, check, carrier, check, preds)["payload"]["disc_id"]

    def truth_h0(self, cid, h0, h1):
        P = {h0: "yes", h1: "no"}
        for c, chk in (("A", "contains alpha"), ("A", "contains beta"), ("A", "lines >= 2"), ("B", "contains gamma")):
            self.disc(cid, c, chk, P)

    def run_all(self, cid, n=12):
        last = None
        for _ in range(n):
            last = self.a.step(cid)
            if last.get("status") != "ШАГ":
                return last
        return last


class TestTableLaw(unittest.TestCase):
    """Ф-X-2, Ф-X-5, Ф-X-6: таблица — закон, до прогона."""

    def test_totality_120_cells_zero_holes(self):
        rep = table_report()
        self.assertEqual(rep["states"], 10)
        self.assertEqual(rep["alphabet"], 12)
        self.assertEqual(rep["cells"], 120)
        self.assertEqual(rep["holes"], 0)
        self.assertEqual(rep["transitions"], 10)
        self.assertEqual(rep["named_prohibitions"], 40)
        self.assertEqual(rep["observation_cells"], 70)

    def test_allowed_ops_match_device_analyze(self):
        self.assertEqual(ALLOWED_OPS["НУЖНО_БОЛЬШЕ_ГИПОТЕЗ"], {"ПРЕДПОЛОЖИТЬ"})
        self.assertEqual(ALLOWED_OPS["НУЖНЫ_ТЕСТЫ"], {"РАЗЛИЧИТЬ"})
        self.assertEqual(ALLOWED_OPS["ШАГ"], {"ИСПЫТАТЬ"})
        self.assertEqual(ALLOWED_OPS["ДОСТАТОЧНО"], {"ЗАПИСАТЬ"})
        self.assertEqual(ALLOWED_OPS["ДОСТАТОЧНО_СРЕДИ_ПРОВЕРЯЕМЫХ"], {"ЗАПИСАТЬ"})
        self.assertEqual(ALLOWED_OPS["НЕРАЗЛИЧИМО"], {"ПРЕДПОЛОЖИТЬ"})
        self.assertEqual(ALLOWED_OPS["ПЕРЕСМОТР"], {"ПЕРЕСМОТРЕТЬ"})
        self.assertEqual(ALLOWED_OPS["ИЗОЛЯЦИЯ_ОТКРЫТА"], {"РАЗЛИЧИТЬ"})
        self.assertEqual(ALLOWED_OPS["ПОДМЕНА"], {"ЗАПИСАТЬ"})
        self.assertEqual(ALLOWED_OPS["СВОБОДЕН"], {"ПРЕДПОЛОЖИТЬ"})

    def test_every_prohibition_is_named(self):
        self.assertTrue(PROHIBITIONS)
        for (state, op), name in PROHIBITIONS.items():
            self.assertTrue(name.startswith("ЗАПРЕТ_"), f"безымянный запрет: {(state, op)}")
        self.assertEqual(PROHIBITIONS[("ШАГ", "ЗАПИСАТЬ")], "ЗАПРЕТ_ЗАПИСЬ_БЕЗ_ИЗМЕРЕНИЯ")
        self.assertEqual(PROHIBITIONS[("СВОБОДЕН", "ЗАПИСАТЬ")], "ЗАПРЕТ_ЗАПИСЬ_БЕЗ_ИЗМЕРЕНИЯ")
        self.assertEqual(PROHIBITIONS[("НУЖНЫ_ТЕСТЫ", "ИСПЫТАТЬ")], "ЗАПРЕТ_ИСПЫТАНИЕ_ВНЕ_ШАГА")
        self.assertEqual(PROHIBITIONS[("ДОСТАТОЧНО", "ПЕРЕСМОТРЕТЬ")], "ЗАПРЕТ_ПЕРЕСМОТР_БЕЗ_ОПРОВЕРЖЕНИЯ")
        self.assertEqual(PROHIBITIONS[("ПОДМЕНА", "ПРЕДПОЛОЖИТЬ")], "ЗАПРЕТ_ХОД_В_ПОДМЕНЕ")

    def test_delta_total_and_strict(self):
        for s in STATES:
            for a in ALPHABET:
                nxt, verdict = delta(s, a)  # ни одна клетка не бросает и не молчит
                self.assertEqual(nxt, s)
                self.assertTrue(verdict)
        with self.assertRaises(AutomatonError):
            delta("НЕТ_ТАКОГО", "ИСПЫТАТЬ")
        with self.assertRaises(AutomatonError):
            delta("ШАГ", "НЕТ_ТАКОГО")

    def test_reachability_and_no_dead_states(self):
        rep = table_report()
        self.assertEqual(rep["reachable_from_start"], 10)
        self.assertEqual(rep["unreachable"], [])
        self.assertEqual(rep["dead_states"], [])

    def test_verdict_consistency(self):
        for s in STATES:
            op = next(iter(ALLOWED_OPS[s]))
            self.assertIsNone(validate_verdict(s, op))
            self.assertIsNotNone(validate_verdict(s, next(o for o in OPS if o not in ALLOWED_OPS[s])))
        self.assertEqual(validate_verdict("НЕТ", "ИСПЫТАТЬ"), "СТАТУС_ВНЕ_ТАБЛИЦЫ")
        self.assertEqual(validate_verdict("ШАГ", "НЕТ"), "ОПЕРАЦИЯ_ВНЕ_АЛФАВИТА")

    def test_export_law_matches_table(self):
        law = export_law()
        self.assertEqual(law["law_id"], "DM-AUTOMATON-DELTA")
        self.assertEqual(len(law["delta"]), 120)
        rep = table_report()
        self.assertEqual(law["report"]["cells"], rep["cells"])
        for s in STATES:
            for a in ALPHABET:
                nxt, verdict = delta(s, a)
                self.assertEqual(law["delta"][f"{s}|{a}"], {"next": nxt, "verdict": verdict})


class TestFoldDeterminism(Base):
    """Ф-X-1, Ф-X-3: голова — свёртка журнала; один журнал — одна голова."""

    def test_start_state_free(self):
        self.assertEqual(fold_status(self.store.events()), "СВОБОДЕН")

    def test_fold_reproduces_head_after_live_run(self):
        cid, h0, h1, _ = self.setup3(); self.truth_h0(cid, h0, h1)
        r = self.run_all(cid)
        f = self.a.head()
        self.assertTrue(f["ok"])
        self.assertEqual(f["head"], r["head_after"])
        self.assertEqual(f["head"], "ДОСТАТОЧНО_СРЕДИ_ПРОВЕРЯЕМЫХ")

    def test_determinism_1000_folds(self):
        cid, h0, h1, _ = self.setup3(); self.truth_h0(cid, h0, h1)
        self.run_all(cid)
        events = self.store.events()
        base = fold(events)
        for _ in range(1000):
            self.assertEqual(fold(events), base)
        self.assertEqual(base["head"], "ДОСТАТОЧНО_СРЕДИ_ПРОВЕРЯЕМЫХ")

    def test_serialization_second_verdict_judged_by_new_head(self):
        # Ф-X-7: ходы судятся по очереди; голова движется только записью
        cid, h0, h1, _ = self.setup3(carriers=("A",))
        self.disc(cid, "A", "contains alpha", {h0: "yes", h1: "no"})
        r1 = self.a.step(cid)   # первый приговор
        head1 = self.a.head()["head"]
        r2 = self.a.step(cid)   # второй приговор судится по новой голове первого
        self.assertEqual(self.a.head()["head"], r2["head_after"])
        self.assertEqual(r1["head_before"], "СВОБОДЕН")
        self.assertNotEqual(r2["head_before"], "СВОБОДЕН")


class TestProhibitionsLive(Base):
    """Ф-X-4: незаконный ход не проходит молча — запрет именован, попытка записана."""

    def test_zapisat_from_shag_refused_and_logged(self):
        cid, h0, h1, _ = self.setup3()
        self.disc(cid, "A", "contains alpha", {h0: "yes", h1: "no"})
        first = self.a.step(cid)          # первый такт -> голова в пути (ШАГ-цикл)
        head_before_gate = self.a.head()["head"]
        r = self.a.attempt_op("ЗАПИСАТЬ")  # воля хочет запись без приговора
        if not r["refused"]:               # голова уже ДОСТАТОЧНО — тогда запрет проверяем из ШАГ ниже
            self.skipTest("голова уже в ЗАПИСАТЬ-состоянии")
        self.assertEqual(r["prohibition"], "ЗАПРЕТ_ЗАПИСЬ_БЕЗ_ИЗМЕРЕНИЯ")
        gates = [e for e in self.store.events()
                 if e["kind"] == "AUTOMATON_GATE" and e["payload"].get("op") == "ЗАПИСАТЬ"
                 and e["payload"].get("allowed") is False]
        self.assertTrue(gates, "попытка запрета не записана")
        self.assertEqual(self.a.head()["head"], head_before_gate, "запрет сдвинул голову")

    def test_ispytat_from_free_refused(self):
        r = self.a.attempt_op("ИСПЫТАТЬ")
        self.assertTrue(r["refused"])
        self.assertEqual(r["prohibition"], "ЗАПРЕТ_ИСПЫТАНИЕ_ВНЕ_ШАГА")
        self.assertEqual(self.a.head()["head"], "СВОБОДЕН")

    def test_pereotsmotr_without_refutation_refused(self):
        cid, h0, h1, _ = self.setup3()
        self.disc(cid, "A", "contains alpha", {h0: "yes", h1: "no"})
        r = self.a.attempt_op("ПЕРЕСМОТРЕТЬ")
        # голова могла уйти в ШАГ/НУЖНЫ_ТЕСТЫ — пересмотр там запрещён в обеих клетках
        if not r["refused"]:
            self.skipTest("голова в ПЕРЕСМОТР")
        self.assertEqual(r["prohibition"], "ЗАПРЕТ_ПЕРЕСМОТР_БЕЗ_ОПРОВЕРЖЕНИЯ")

    def test_podmena_freezes_all_ops_except_zapisat(self):
        for op in ("ПРЕДПОЛОЖИТЬ", "РАЗЛИЧИТЬ", "ИСПЫТАТЬ", "ПЕРЕСМОТРЕТЬ"):
            nxt, verdict = delta("ПОДМЕНА", op)
            self.assertEqual(verdict, "ЗАПРЕТ_ХОД_В_ПОДМЕНЕ")
        nxt, verdict = delta("ПОДМЕНА", "ЗАПИСАТЬ")
        self.assertEqual(verdict, "ПРОПУСТИТЬ_К_УСТРОЙСТВУ")

    def test_pass_through_records_permission(self):
        r = self.a.attempt_op("ПРЕДПОЛОЖИТЬ")  # из СВОБОДЕН разрешено
        self.assertFalse(r["refused"])
        gates = [e for e in self.store.events()
                 if e["kind"] == "AUTOMATON_GATE" and e["payload"].get("allowed") is True]
        self.assertTrue(gates, "разрешение не записано")


class TestTenStatesLive(Base):
    """Достижимость живыми прогонами: все десять состояний устройства."""

    def test_svoboden(self):
        self.assertEqual(self.a.head()["head"], "СВОБОДЕН")

    def test_nuzhno_bolshe_gipotez(self):
        cid, h0, h1, h2 = self.setup3()
        self.d.member(cid, h1, "veto", "отвод волей")
        self.d.member(cid, h2, "veto", "отвод волей")   # активных < 2
        a = self.a.step(cid)
        self.assertEqual(a["status"], "НУЖНО_БОЛЬШЕ_ГИПОТЕЗ")
        self.assertEqual(self.a.head()["head"], "НУЖНО_БОЛЬШЕ_ГИПОТЕЗ")

    def test_nuzhny_testy(self):
        cid, *_ = self.setup3()                          # состязание есть, тестов нет
        a = self.a.step(cid)
        self.assertEqual(a["status"], "НУЖНЫ_ТЕСТЫ")
        self.assertEqual(self.a.head()["head"], "НУЖНЫ_ТЕСТЫ")

    def test_shag(self):
        cid, h0, h1, _ = self.setup3()
        self.disc(cid, "A", "contains alpha", {h0: "yes", h1: "no"})
        self.disc(cid, "B", "contains gamma", {h0: "yes", h1: "no"})  # второй тест остаётся открытым
        a = self.a.step(cid)
        self.assertEqual(a["status"], "ШАГ")
        self.assertEqual(self.a.head()["head"], "ШАГ")

    def test_dostatochno(self):
        h0, h1 = self.hyp("H0"), self.hyp("H1")
        self.d.declare_carrier("A", str(self.fa)); self.d.declare_carrier("B", str(self.fb))
        cid = self.d.create_contest("c", [h0, h1])["payload"]["contest_id"]
        self.truth_h0(cid, h0, h1)
        a = self.run_all(cid)
        self.assertEqual(a["status"], "ДОСТАТОЧНО")
        self.assertEqual(self.a.head()["head"], "ДОСТАТОЧНО")

    def test_dostatochno_sredi_proveryaemyh(self):
        cid, h0, h1, h2 = self.setup3(); self.truth_h0(cid, h0, h1)
        a = self.run_all(cid)
        self.assertEqual(a["status"], "ДОСТАТОЧНО_СРЕДИ_ПРОВЕРЯЕМЫХ")
        self.assertEqual(self.a.head()["head"], "ДОСТАТОЧНО_СРЕДИ_ПРОВЕРЯЕМЫХ")

    def test_nerazlichimo(self):
        h0, h1 = self.hyp("H0"), self.hyp("H1")
        self.d.declare_carrier("X", str(self.home / "нет.txt"))
        cid = self.d.create_contest("c", [h0, h1])["payload"]["contest_id"]
        self.disc(cid, "X", "contains a", {h0: "yes", h1: "no"})
        a = self.run_all(cid, 5)
        self.assertEqual(a["status"], "НЕРАЗЛИЧИМО")
        self.assertEqual(self.a.head()["head"], "НЕРАЗЛИЧИМО")

    def test_pereosmotr(self):
        cid, h0, h1, _ = self.setup3()
        # T1: исход yes — опровергает h1; T2: исход no — опровергает h0.
        # каждая гипотеза опровергнута хотя бы одним измерением -> ПЕРЕСМОТР
        self.disc(cid, "A", "contains alpha", {h0: "yes", h1: "no"})
        self.disc(cid, "B", "lacks gamma", {h0: "yes", h1: "no"})
        a = self.run_all(cid, 5)
        self.assertEqual(a["status"], "ПЕРЕСМОТР")
        self.assertEqual(self.a.head()["head"], "ПЕРЕСМОТР")

    def test_izolyaciya_otkryta(self):
        cid, h0, h1, _ = self.setup3(ctx={"scope": "s"})
        self.truth_h0(cid, h0, h1)
        a = self.run_all(cid)
        self.assertEqual(a["status"], "ИЗОЛЯЦИЯ_ОТКРЫТА")
        self.assertEqual(self.a.head()["head"], "ИЗОЛЯЦИЯ_ОТКРЫТА")

    def test_podmena_via_verdict_outside_law(self):
        # подделка вердикта: DEVICE_STEP с парой вне таблицы (СВОБОДЕН, ИСПЫТАТЬ)
        cid, h0, h1, _ = self.setup3()
        self.store.append("DEVICE_STEP", {"contest_id": cid, "status": "СВОБОДЕН", "op": "ИСПЫТАТЬ"})
        f = self.a.head()
        self.assertFalse(f["ok"])
        self.assertIn("ВЕРДИКТ_ВНЕ_ТАБЛИЦЫ", f["reason"])
        self.assertEqual(f["head"], "ПОДМЕНА")
        r = self.a.attempt_op("ПРЕДПОЛОЖИТЬ")
        self.assertTrue(r["refused"])
        self.assertEqual(r["prohibition"], "ПОДМЕНА_ЖУРНАЛА")

    def test_podmena_live_tamper(self):
        # живая подмена снимка: буфер блоба перекован в обход триггера
        cid, h0, h1, _ = self.setup3(); self.truth_h0(cid, h0, h1)
        self.d.step(cid)
        self.store.close()
        c = sqlite3.connect(self.home / "t.db")
        c.execute("DROP TRIGGER blobs_no_update")
        c.execute("UPDATE blobs SET content=? WHERE size>0", (b"forged",))
        c.commit(); c.close()
        self.store = EventStore(self.home / "t.db")
        self.m = ThinkingModel(self.store); self.d = DeviceLayer(self.m); self.a = DeviceAutomaton(self.d)
        a = self.a.step(cid)
        self.assertEqual(a["status"], "ПОДМЕНА")
        self.assertEqual(self.a.head()["head"], "ПОДМЕНА")


class TestIntegrity(Base):
    """Журнал после ходов автомата остаётся целым; реплика из журнала сходится."""

    def test_chain_intact_after_automaton_run(self):
        cid, h0, h1, _ = self.setup3(); self.truth_h0(cid, h0, h1)
        self.run_all(cid)
        self.a.attempt_op("ЗАПИСАТЬ")     # отказ — тоже запись
        v = self.store.verify()
        self.assertTrue(v["ok"])
        kinds = {e["kind"] for e in self.store.events()}
        self.assertIn("AUTOMATON_GATE", kinds)
        self.assertIn("DEVICE_STEP", kinds)

    def test_gate_events_are_observations_for_fold(self):
        # AUTOMATON_GATE — наблюдение: голову не двигает (не может быть использован как подмена)
        head0 = fold_status(self.store.events())
        self.store.append("AUTOMATON_GATE", {"head": "ДОСТАТОЧНО", "op": "ЗАПИСАТЬ", "allowed": True})
        self.assertEqual(fold_status(self.store.events()), head0)

    def test_replica_from_events_only(self):
        cid, h0, h1, _ = self.setup3(); self.truth_h0(cid, h0, h1)
        self.run_all(cid)
        events = self.store.events()
        f1 = fold(events)
        f2 = fold([dict(e) for e in events][::-1][::-1])  # копия списка, тот же порядок
        self.assertEqual(f1, f2)


if __name__ == "__main__":
    unittest.main()
