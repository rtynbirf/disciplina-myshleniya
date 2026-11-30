"""УСТРОЙСТВО v0.4 — единый алгоритм поверх журнала v0.3.0 (журнал, развилки, версии гипотез не изменены).

Шаг: выбрать различающий тест с max информацией на единицу затрат -> ИЗМЕРИТЬ насосом (снимок носителя в журнал) -> записать
-> пересчитать -> повторять до ДОСТАТОЧНО / НЕРАЗЛИЧИМО / ПЕРЕСМОТР / ИЗОЛЯЦИЯ_ОТКРЫТА / ПОДМЕНА.

Поправки к v0.3 устройства (см. docs/16_СИНТЕЗ_v0.4.md):
 * неизвестный прогноз = правдоподобие 0.5 (не 1.0): гипотеза без прогноза не выигрывает от опровержения соперников;
 * вероятность ошибки ε НЕ калибрована -> вместо одного числа считается сетка ε и вес даётся интервалом; «достаточно» только если вывод устойчив по всей сетке;
 * независимость = (dependency_group, SHA снимка); k проверок в одной группе весят как одна; группу объявляет человек, по умолчанию «carrier:ИМЯ»;
 * прогноз привязан к хешу версии гипотезы: пересмотренная гипотеза → старый прогноз считается неизвестным;
 * «достаточно» требует закрытых полей контекста утверждения (ошибка изоляции); иначе ИЗОЛЯЦИЯ_ОТКРЫТА;
 * участник, не давший ни одного прогноза, не опровергается и не побеждает: он «непроверяем этим набором» и выводится из весов, но указывается в итоге;
 * только измерения насоса двигают веса; слово человека (источник вручную) записывается, но веса не меняет."""
from __future__ import annotations
import math
import uuid
from typing import Any
from .model import DomainError, context_gaps, _index
from .store import IntegrityError, sha256
from . import pump

EPS_GRID = (0.01, 0.05, 0.1, 0.2)  # ДОПУЩЕНИЕ: детерминированные текстовые проверки ошибаются не чаще 20%; хуже — вывод неприменим
SUFFICIENT_W = 0.9                   # порог решения (параметр, не калибровка)
YN = ("yes", "no")
OPS = {"РАЗЛИЧИТЬ": [2, 4, 8, 22, 85], "ПРЕДПОЛОЖИТЬ": [9, 71, 75, 78], "ИСПЫТАТЬ": [27, 49, 59, 33, 28],
       "ЗАПИСАТЬ": [5, 35, 60, 86], "ПЕРЕСМОТРЕТЬ": [76, 77, 87, 41]}


def _like(pred: str, o: str, eps: float) -> float:
    if pred == o: return 1 - eps
    if pred in YN: return eps
    return 0.5  # прогноза нет: гипотеза «совместима с обоими исходами» и ничего не выигрывает


def _ent(w):
    return -sum(p * math.log2(p) for p in w if p > 0)


class DeviceLayer:
    def __init__(self, model):
        self.m, self.s = model, model.store

    # ---------- чтение журнала ----------
    def _view(self) -> dict[str, Any]:
        ev = self.s.events(); idx = _index(ev)
        v = {"carriers": {}, "contests": {}, "disc": {}, "checks": {}, "errors": {}, "meas": {}, "idx": idx}
        for e in ev:
            p, k = e["payload"], e["kind"]
            if k == "CARRIER_DECLARED": v["carriers"][p["carrier"]] = {**p, "seq": e["seq"]}
            elif k == "CONTEST_CREATED": v["contests"][p["contest_id"]] = {**p, "members": dict(p["members"]), "vetoed": {}, "seq": e["seq"]}
            elif k == "CONTEST_MEMBER" and p["contest_id"] in v["contests"]:
                c = v["contests"][p["contest_id"]]
                if p["action"] == "add": c["members"][p["hypothesis_id"]] = p["model_hash"]; c["vetoed"].pop(p["hypothesis_id"], None)
                else: c["vetoed"][p["hypothesis_id"]] = p["reason"]
            elif k == "DISCRIMINATOR_CREATED": v["disc"][p["disc_id"]] = {**p, "seq": e["seq"]}
            elif k == "CARRIER_CHECKED":
                if p.get("error"): v["errors"][p["carrier"]] = p["error"]
                else: v["checks"][p["carrier"]] = {**p, "seq": e["seq"]}; v["errors"].pop(p["carrier"], None)
            elif k == "MEASUREMENT_TAKEN": v["meas"][p["disc_id"]] = {**p, "seq": e["seq"]}
        return v

    def _hyp_now(self, v, hid):
        vs = v["idx"]["hypotheses"].get(hid)
        return vs[-1] if vs else None

    # ---------- записи (всё пишется в хеш-цепочку) ----------
    def declare_carrier(self, carrier: str, source: str, dependency_group: str = "") -> dict:
        if not carrier.strip() or not source.strip(): raise DomainError("carrier и source обязательны")
        return self.s.append("CARRIER_DECLARED", {"carrier": carrier.strip(), "source": source.strip(),
                             "dependency_group": dependency_group.strip() or f"carrier:{carrier.strip()}"})

    def create_contest(self, name: str, hypothesis_ids: list[str], branch_id: str = "PID1") -> dict:
        v = self._view()
        if len(set(hypothesis_ids)) < 2: raise DomainError("состязание требует ≥2 несовместимых гипотез (одна гипотеза только подтверждается)")
        members = {}
        for h in hypothesis_ids:
            cur = self._hyp_now(v, h)
            if not cur: raise DomainError(f"гипотеза {h} не существует")
            members[h] = cur["model_hash"]
        return self.s.append("CONTEST_CREATED", {"contest_id": "CTS-" + uuid.uuid4().hex[:12], "name": name.strip() or "состязание",
                             "branch_id": branch_id, "members": members})

    def member(self, contest_id: str, hypothesis_id: str, action: str, reason: str = "") -> dict:
        v = self._view(); c = v["contests"].get(contest_id)
        if not c: raise DomainError("состязание не существует")
        if action == "add":  # Случай: новая гипотеза от человека
            cur = self._hyp_now(v, hypothesis_id)
            if not cur: raise DomainError("гипотеза не существует")
            return self.s.append("CONTEST_MEMBER", {"contest_id": contest_id, "hypothesis_id": hypothesis_id, "action": "add", "model_hash": cur["model_hash"]})
        if action == "veto":
            if hypothesis_id not in c["members"] or not reason.strip(): raise DomainError("вето: нужен участник и причина")
            return self.s.append("CONTEST_MEMBER", {"contest_id": contest_id, "hypothesis_id": hypothesis_id, "action": "veto", "reason": reason.strip()})
        raise DomainError("action: add | veto")

    def create_discriminator(self, contest_id: str, title: str, carrier: str, check: str, predictions: dict[str, str], cost: float = 1) -> dict:
        v = self._view(); c = v["contests"].get(contest_id)
        if not c: raise DomainError("состязание не существует")
        if carrier not in v["carriers"]: raise DomainError("носитель не объявлен (declare_carrier)")
        try: pump.validate_check(check)
        except ValueError as exc: raise DomainError(str(exc))
        if not isinstance(cost, (int, float)) or cost <= 0: raise DomainError("cost > 0")
        bad = [h for h in predictions if h not in c["members"]]
        if bad or any(x not in ("yes", "no", "unknown") for x in predictions.values()): raise DomainError("прогнозы: ключи — участники состязания, значения yes/no/unknown")
        if not any(x in YN for x in predictions.values()): raise DomainError("тест без единого прогноза ничего не различает")
        return self.s.append("DISCRIMINATOR_CREATED", {"disc_id": "DSC-" + uuid.uuid4().hex[:12], "contest_id": contest_id, "title": title.strip() or check,
                             "carrier": carrier, "check": check.strip(), "cost": cost, "predictions": predictions,
                             "model_hashes": {h: c["members"][h] for h in predictions}})

    # ---------- насос ----------
    def pump(self) -> list[dict]:
        v = self._view(); out = []
        for name, c in v["carriers"].items():
            try: data = pump.fetch(c["source"])
            except Exception as exc:  # носитель недоступен: фиксируем факт, свидетеля нет
                out.append(self.s.append("CARRIER_CHECKED", {"carrier": name, "error": f"{type(exc).__name__}: {exc}"[:300]})); continue
            text = data.decode("utf-8", "replace"); sh = sha256(text.encode("utf-8"))
            last = v["checks"].get(name); changed = (not last) or last["sha"] != sh; sid = last["source_id"] if last else None
            if changed:
                cap = self.m.capture_source(f"{name}", f"pump:{c['source']}", text, {"carrier": name, "acquisition": "pump"})
                sid = cap["payload"]["source_id"]
            out.append(self.s.append("CARRIER_CHECKED", {"carrier": name, "sha": sh, "changed": changed, "source_id": sid}))
        return out

    def measure(self, disc_id: str) -> dict:
        v = self._view(); d = v["disc"][disc_id]; chk = v["checks"].get(d["carrier"])
        if not chk: raise DomainError("носитель ещё не снят насосом")
        c = v["carriers"][d["carrier"]]
        try: text = self.s.get_blob(chk["sha"]).decode("utf-8", "replace")
        except IntegrityError: return self.s.append("MEASUREMENT_TAKEN", {"disc_id": disc_id, "outcome": "invalid", "detail": "TAMPERED: снимок не совпадает с хешем", "carrier": d["carrier"], "sha": chk["sha"], "source_id": chk["source_id"], "dependency_group": c["dependency_group"], "acquisition": "pump"})
        outcome, detail = pump.evaluate(d["check"], text)
        return self.s.append("MEASUREMENT_TAKEN", {"disc_id": disc_id, "outcome": outcome, "detail": detail, "carrier": d["carrier"], "sha": chk["sha"],
                             "source_id": chk["source_id"], "dependency_group": c["dependency_group"], "acquisition": "pump"})

    # ---------- анализ ----------
    def analyze(self, contest_id: str) -> dict[str, Any]:
        v = self._view(); c = v["contests"].get(contest_id)
        if not c: raise DomainError("состязание не существует")
        integ = self.s.verify()
        act_all = [h for h in c["members"] if h not in c["vetoed"]]
        label = {h: (self._hyp_now(v, h) or {}).get("statement", h) for h in c["members"]}
        discs = [d for d in v["disc"].values() if d["contest_id"] == contest_id]
        base = {"contest_id": contest_id, "name": c["name"], "members": [{"hypothesis_id": h, "statement": label[h], "vetoed": c["vetoed"].get(h)} for h in c["members"]],
                "integrity": integ, "operator_practices": OPS}
        if not integ.get("ok"): return {**base, "status": "ПОДМЕНА", "op": "ЗАПИСАТЬ", "text": f"журнал/снимок не прошёл проверку: {integ.get('reason')}. Веса не считаются."}
        if len(act_all) < 2: return {**base, "status": "НУЖНО_БОЛЬШЕ_ГИПОТЕЗ", "op": "ПРЕДПОЛОЖИТЬ", "text": "активных гипотез <2: добавь гипотезу (Случай — это ты)."}
        def pred(d, h):
            if d["model_hashes"].get(h) != (self._hyp_now(v, h) or {}).get("model_hash"): return "unknown"  # версия гипотезы изменилась
            return d["predictions"].get(h, "unknown")
        untestable = [h for h in act_all if not any(pred(d, h) in YN for d in discs)]
        act = [h for h in act_all if h not in untestable]
        base["untestable_members"] = [{"hypothesis_id": h, "statement": label[h]} for h in untestable]
        if len(act) < 2: return {**base, "status": "НУЖНЫ_ТЕСТЫ", "op": "РАЗЛИЧИТЬ", "text": "нет тестов, по которым ≥2 гипотезы дают прогноз yes/no. Гипотеза без прогнозов не проверяется (добавь различающий тест)."}
        # учитываются только свежие измерения насоса: носитель не менялся после замера, исход yes/no
        used = {}
        for d in discs:
            m = v["meas"].get(d["disc_id"]); chk = v["checks"].get(d["carrier"])
            if m and m["acquisition"] == "pump" and m["outcome"] in YN and chk and m["sha"] == chk["sha"]: used[d["disc_id"]] = m
        groups: dict[tuple, list[str]] = {}
        for did, m in used.items(): groups.setdefault((m["dependency_group"], m["sha"]), []).append(did)
        def post(eps):
            lw = {h: 0.0 for h in act}
            for g, ids in groups.items():
                for did in ids:
                    d = v["disc"][did]
                    for h in act: lw[h] += math.log(_like(pred(d, h), used[did]["outcome"], eps)) / len(ids)
            mx = max(lw.values()); e = {h: math.exp(x - mx) for h, x in lw.items()}; z = sum(e.values())
            return {h: e[h] / z for h in act}
        grid = {eps: post(eps) for eps in EPS_GRID}
        contra = {h: sum(1 for did in used if pred(v["disc"][did], h) in YN and pred(v["disc"][did], h) != used[did]["outcome"]) for h in act}
        matched = {h: sum(1 for g, ids in groups.items() if all(pred(v["disc"][i], h) == used[i]["outcome"] for i in ids)) for h in act}
        interval = {h: [round(min(grid[e][h] for e in EPS_GRID), 3), round(max(grid[e][h] for e in EPS_GRID), 3)] for h in act}
        tops = {max(grid[e], key=grid[e].get) for e in EPS_GRID}
        W = {"weights": [{"hypothesis_id": h, "statement": label[h], "w_interval_over_eps_grid": interval[h], "contradicted_by": contra[h], "matched_independent_groups": matched[h]} for h in act],
             "eps_grid": EPS_GRID, "independent_witnesses": len(groups), "sufficient_w": SUFFICIENT_W, "note": "ε не калибрована; интервал — чувствительность по допущенной сетке, не вероятность истины."}
        if all(contra[h] > 0 for h in act):
            return {**base, **W, "status": "ПЕРЕСМОТР", "op": "ПЕРЕСМОТРЕТЬ", "text": "каждая гипотеза опровергнута хотя бы одним измерением: модель неполна, нужна скрытая переменная или новая гипотеза."}
        mid = grid[0.05]
        def open_(d):
            chk = v["checks"].get(d["carrier"]); m = v["meas"].get(d["disc_id"])
            if chk is None: return d["carrier"] in v["carriers"] and d["carrier"] not in v["errors"]  # не снимали: можно; недоступен: свидетеля не будет
            return (m is None) or (m["sha"] != chk["sha"])      # измеримо и (не мерили | носитель сменился); неизмеримое не повторяем
        def gain(d):
            n = sum(1 for did in used if v["disc"][did]["carrier"] == d["carrier"])
            g = _ent(list(mid.values()))
            for o in YN:
                l = {h: mid[h] * _like(pred(d, h), o, 0.05) for h in act}; P = sum(l.values())
                if P > 0: g -= P * _ent([x / P for x in l.values()])
            return g / (1 + n) / d["cost"]
        cand = sorted(((gain(d), d) for d in discs if open_(d)), key=lambda x: -x[0])
        top = max(mid, key=mid.get)
        if len(tops) == 1 and min(grid[e][top] for e in EPS_GRID) >= SUFFICIENT_W and matched[top] >= 2 and contra[top] == 0 and not (cand and cand[0][0] > 0.05):
            cur = self._hyp_now(v, top); claim = v["idx"]["claims"].get(cur["claim_id"], {}); gaps = context_gaps(claim.get("context", {}))
            if gaps: return {**base, **W, "status": "ИЗОЛЯЦИЯ_ОТКРЫТА", "op": "РАЗЛИЧИТЬ", "top": top, "context_gaps": gaps,
                             "text": f"измерения устойчиво выделяют «{label[top]}» (≥2 независимых свидетеля, вывод не зависит от ε), но поля контекста не закрыты: {', '.join(gaps)}. Фрагмент нельзя принимать за целое."}
            tail = (" Непроверяемые этим набором (не опровергнуты и не опровержимы): " + "; ".join(label[h] for h in untestable) + ".") if untestable else ""
            return {**base, **W, "status": "ДОСТАТОЧНО_СРЕДИ_ПРОВЕРЯЕМЫХ" if untestable else "ДОСТАТОЧНО", "op": "ЗАПИСАТЬ", "top": top,
                    "text": f"«{label[top]}» устойчиво выделена (≥2 независимых свидетеля, вывод един по всей сетке ε, контекст записан). Не «истина»: открыто для новых свидетельств." + tail}
        if not cand or cand[0][0] < 1e-3:
            alive = [label[h] for h in act if interval[h][1] > 0.1]
            return {**base, **W, "status": "НЕРАЗЛИЧИМО", "op": "ПРЕДПОЛОЖИТЬ", "alive": alive,
                    "text": "ни один оставшийся тест не разделяет живые гипотезы: " + " | ".join(alive) + ". Нужен новый носитель/тест (во времени: повторный пульс) или скрытая переменная."}
        d = cand[0][1]
        return {**base, **W, "status": "ШАГ", "op": "ИСПЫТАТЬ", "next": {"disc_id": d["disc_id"], "title": d["title"], "carrier": d["carrier"], "check": d["check"], "gain_per_cost": round(cand[0][0], 3)},
                "text": f"измерить «{d['title']}» на носителе «{d['carrier']}»."}

    def step(self, contest_id: str) -> dict[str, Any]:
        self.pump()
        a = self.analyze(contest_id); measured = None
        if a["status"] == "ШАГ":
            m = self.measure(a["next"]["disc_id"]); measured = {"disc_id": a["next"]["disc_id"], "outcome": m["payload"]["outcome"], "detail": m["payload"].get("detail")}
            a = self.analyze(contest_id)
        self.s.append("DEVICE_STEP", {"contest_id": contest_id, "status": a["status"], "op": a["op"], "measured": measured,
                      "weights": a.get("weights"), "top": a.get("top")})
        return {**a, "measured": measured}

    def overview(self) -> dict[str, Any]:
        v = self._view()
        return {"carriers": list(v["carriers"].values()), "discriminators": list(v["disc"].values()),
                "contests": [self.analyze(cid) for cid in v["contests"]]}
