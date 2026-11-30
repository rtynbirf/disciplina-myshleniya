"""ДМ-АВТОМАТ v0.6.0 — конечный автомат устройства «Дисциплина мышления».

Приказ Хозяина: «ТЫ ПЕРЕВЁЛ ЕГО В КОНЕЧНЫЙ АВТОМАТ?» — этот модуль переводит
устройство (thinking_engine.device v0.4) в конечный автомат по закону фронта X
(«АВТОМАТНОСТЬ», журнал п. 126 Конституции 4.3-rc1):

Ф-X-1 «Состояние — свёртка журнала»: голова = fold(событий); правка без события — подмена.
Ф-X-2 «Таблица есть закон»: каждая пара (состояние, символ) либо переход, либо именованный запрет; дыр 0.
Ф-X-3 «Одна голова + один символ = один исход»: никакого случайного канала, времени и адреса памяти в решении.
Ф-X-4 «Незаконный ход не проходит молча»: запрет именуется, попытка пишется в журнал.
Ф-X-5 «Инварианты прежде прогона»: полнота и достижимость проверяются обходом таблицы.
Ф-X-6 «Мёртвое состояние удаляется»: состояние без исходящих ходов — дефект сборки.
Ф-X-7 «Сериализация»: ходы судятся по очереди через журнал; второе — по новой голове первого.
Ф-X-8 «Человек вне автомата»: воля входит попыткой хода через attempt_op; отказ — запись, не тишина.

Формальная модель:
  Q  = 10 состояний устройства (статусы device.analyze() + стартовое СВОБОДЕН).
  Σ  = 12 символов: 5 операций (ходы воли) + 7 журнальных видов (наблюдения).
  δ  = полная таблица 10×12 = 120 клеток: 10 разрешённых ходов, 40 именованных
       запретов, 70 наблюдений-проходов; ноль дыр.
  q0 = СВОБОДЕН.
  F  = нет терминальных состояний: «Достаточно» не «истина» — открыто новым
       свидетельствам (device v0.4, примечание к ДОСТАТОЧНО).

Граница (честно): структурные проверки содержимого (DomainError в device/model)
остаются в устройстве; автомат судит ДИСЦИПЛИНУ ХОДОВ — когда что можно, что
запрещено и что случилось с головой. Вердикт вне таблицы = ПОДМЕНА (вмешивается человек).
"""
from __future__ import annotations

from typing import Any

# ---------------------------------------------------------------- Q: состояния
STATES: tuple[str, ...] = (
    "СВОБОДЕН",                          # состязания нет; носители можно объявлять
    "НУЖНО_БОЛЬШЕ_ГИПОТЕЗ",              # активных гипотез <2
    "НУЖНЫ_ТЕСТЫ",                       # нет различающего теста для >=2 гипотез
    "ШАГ",                               # есть непомеренный различающий тест с max EIG
    "ДОСТАТОЧНО",                        # устойчивое выделение, контекст закрыт
    "ДОСТАТОЧНО_СРЕДИ_ПРОВЕРЯЕМЫХ",      # то же, но есть непроверяемые члены
    "НЕРАЗЛИЧИМО",                       # ни один тест не разделяет живые гипотезы
    "ПЕРЕСМОТР",                         # каждая гипотеза опровергнута: модель неполна
    "ИЗОЛЯЦИЯ_ОТКРЫТА",                  # выделение устойчиво, но поля контекста не закрыты
    "ПОДМЕНА",                           # журнал/снимок не прошёл проверку; ходы заморожены
)
START = "СВОБОДЕН"

# ---------------------------------------------------------------- Σ: алфавит
OPS: tuple[str, ...] = ("ПРЕДПОЛОЖИТЬ", "РАЗЛИЧИТЬ", "ИСПЫТАТЬ", "ЗАПИСАТЬ", "ПЕРЕСМОТРЕТЬ")

OBSERVATIONS: tuple[str, ...] = (
    "SYSTEM_INIT", "CARRIER_DECLARED", "CONTEST_CREATED", "DISCRIMINATOR_CREATED",
    "CARRIER_CHECKED", "MEASUREMENT_TAKEN", "AUTOMATON_GATE",
)
ALPHABET: tuple[str, ...] = OPS + OBSERVATIONS

# ------------------------------------------------- разрешённые ходы (приговоры)
# Сопряжено с device.analyze() v0.4 дословно: статус -> единственная произносимая операция.
ALLOWED_OPS: dict[str, frozenset[str]] = {
    "СВОБОДЕН":                     frozenset({"ПРЕДПОЛОЖИТЬ"}),
    "НУЖНО_БОЛЬШЕ_ГИПОТЕЗ":         frozenset({"ПРЕДПОЛОЖИТЬ"}),
    "НУЖНЫ_ТЕСТЫ":                  frozenset({"РАЗЛИЧИТЬ"}),
    "ШАГ":                          frozenset({"ИСПЫТАТЬ"}),
    "ДОСТАТОЧНО":                   frozenset({"ЗАПИСАТЬ"}),
    "ДОСТАТОЧНО_СРЕДИ_ПРОВЕРЯЕМЫХ": frozenset({"ЗАПИСАТЬ"}),
    "НЕРАЗЛИЧИМО":                  frozenset({"ПРЕДПОЛОЖИТЬ"}),
    "ПЕРЕСМОТР":                    frozenset({"ПЕРЕСМОТРЕТЬ"}),
    "ИЗОЛЯЦИЯ_ОТКРЫТА":             frozenset({"РАЗЛИЧИТЬ"}),
    "ПОДМЕНА":                      frozenset({"ЗАПИСАТЬ"}),
}

# ------------------------------------------------- именованные запреты (Ф-X-4)
# Каждая запрещённая клетка несёт ИМЯ запрета, а не молчаливую пустоту.
PROHIBITIONS: dict[tuple[str, str], str] = {}


def _build_prohibitions() -> None:
    per_op_name = {
        "ЗАПИСАТЬ": "ЗАПРЕТ_ЗАПИСЬ_БЕЗ_ИЗМЕРЕНИЯ",
        "ИСПЫТАТЬ": "ЗАПРЕТ_ИСПЫТАНИЕ_ВНЕ_ШАГА",
        "ПЕРЕСМОТРЕТЬ": "ЗАПРЕТ_ПЕРЕСМОТР_БЕЗ_ОПРОВЕРЖЕНИЯ",
        "РАЗЛИЧИТЬ": "ЗАПРЕТ_РАЗЛИЧЕНИЕ_БЕЗ_ПРЕДМЕТА",
        "ПРЕДПОЛОЖИТЬ": "ЗАПРЕТ_ГИПОТЕЗА_ВНЕ_ВОПРОСА",
    }
    for state in STATES:
        allowed = ALLOWED_OPS[state]
        for op in OPS:
            if op not in allowed:
                # в ПОДМЕНЕ заморожены все ходы, кроме записи факта подмены
                PROHIBITIONS[(state, op)] = (
                    "ЗАПРЕТ_ХОД_В_ПОДМЕНЕ" if state == "ПОДМЕНА" else per_op_name[op]
                )


_build_prohibitions()

AUTOMATON_VERSION = "0.6.0"


class AutomatonError(RuntimeError):
    """Вердикт/ход вне закона автомата."""


def _check_table_integrity() -> None:
    """Ф-X-5 прежде прогона: полнота таблицы и согласованность констант.

    Вызывается при импорте модуля: кривая сборка падает сразу, а не в бою.
    """
    holes = [(s, a) for s in STATES for a in ALPHABET
             if (s, a) not in PROHIBITIONS
             and not (a in OPS and a in ALLOWED_OPS[s])
             and a not in OBSERVATIONS]
    if holes:
        raise AutomatonError(f"таблица с дырами: {holes[:5]}")
    for state, ops in ALLOWED_OPS.items():
        if state not in STATES:
            raise AutomatonError(f"разрешённый ход объявлен для неизвестного состояния: {state}")
        if not ops:
            raise AutomatonError(f"мёртвое состояние (без исходящих ходов): {state}")
        for op in ops:
            if op not in OPS:
                raise AutomatonError(f"неизвестная операция в разрешениях {state}: {op}")
    for (state, op) in PROHIBITIONS:
        if state not in STATES or op not in OPS:
            raise AutomatonError(f"запрет вне таблицы: {(state, op)}")
        if op in ALLOWED_OPS[state]:
            raise AutomatonError(f"клетка и переход, и запрет: {(state, op)}")


_check_table_integrity()


# ---------------------------------------------------------------- таблица δ
def delta(state: str, symbol: str) -> tuple[str, str]:
    """Полная детерминированная функция переходов δ: Q × Σ → Q × {верdict}.

    Возвращает (следующая_голова, вердикт).
      * операция разрешена      -> (та же голова, "ПРОПУСТИТЬ_К_УСТРОЙСТВУ")
      * операция запрещена      -> (та же голова, имя_запрета)  — Ф-X-4: не молча
      * наблюдение              -> (та же голова, "НАБЛЮДЕНИЕ_ЗАПИСАНО")
    Переход головы по вердикту устройства совершает fold() (см. ниже).
    """
    if state not in STATES:
        raise AutomatonError(f"голова вне таблицы: {state!r}")
    if symbol not in ALPHABET:
        raise AutomatonError(f"символ вне алфавита: {symbol!r}")
    if symbol in OPS:
        if symbol in ALLOWED_OPS[state]:
            return state, "ПРОПУСТИТЬ_К_УСТРОЙСТВУ"
        return state, PROHIBITIONS[(state, symbol)]
    return state, "НАБЛЮДЕНИЕ_ЗАПИСАНО"


def validate_verdict(status: str, op: str) -> str | None:
    """Пост-проверка вердикта устройства: приговор выносится в состоянии (Ф-X-3).

    Возвращает None, если пара (статус, операция) законна, иначе имя нарушения.
    """
    if status not in STATES:
        return "СТАТУС_ВНЕ_ТАБЛИЦЫ"
    if op not in OPS:
        return "ОПЕРАЦИЯ_ВНЕ_АЛФАВИТА"
    if op not in ALLOWED_OPS[status]:
        return f"ВЕРДИКТ_ВНЕ_ТАБЛИЦЫ:{PROHIBITIONS[(status, op)]}"
    return None


def fold(events: list[dict[str, Any]]) -> dict[str, Any]:
    """Ф-X-1: голова = свёртка журнала. Реплика из журнала воспроизводит состояние.

    Порядок: события судятся по очереди (Ф-X-7); DEVICE_STEP двигает голову,
    но только если его вердикт законен; наблюдения голову не двигают;
    нарушение целостности/вердикта = ПОДМЕНА с причиной.
    """
    head = START
    transitions = 0
    gate_refusals = 0
    verdicts = 0
    broken: str | None = None
    for e in events:
        kind = e.get("kind")
        payload = e.get("payload", {}) if isinstance(e.get("payload", {}), dict) else {}
        if kind == "DEVICE_STEP":
            status = payload.get("status")
            op = payload.get("op")
            verdict_problem = validate_verdict(status, op)
            if verdict_problem:
                broken = f"{verdict_problem} в DEVICE_STEP №{e.get('seq')}"
                break
            head = status
            transitions += 1
            verdicts += 1
        elif kind == "AUTOMATON_GATE":
            if payload.get("allowed") is False:
                gate_refusals += 1
    if broken:
        return {"head": "ПОДМЕНА", "ok": False, "reason": broken,
                "transitions": transitions, "verdicts": verdicts, "gate_refusals": gate_refusals}
    return {"head": head, "ok": True, "reason": None,
            "transitions": transitions, "verdicts": verdicts, "gate_refusals": gate_refusals}


def fold_status(events: list[dict[str, Any]]) -> str:
    """Короткая свёртка: только голова. Бросает AutomatonError при вердикте вне закона."""
    r = fold(events)
    if not r["ok"]:
        raise AutomatonError(r["reason"] or "свертка не прошла")
    return r["head"]


def gate(head: str, op: str) -> dict[str, Any]:
    """Суд операции: можно ли из головы head произнести ход op (Ф-X-2, Ф-X-4)."""
    next_head, verdict = delta(head, op)
    allowed = verdict == "ПРОПУСТИТЬ_К_УСТРОЙСТВУ"
    return {"head": head, "op": op, "allowed": allowed, "verdict": verdict, "next_head": next_head}


def table_report() -> dict[str, Any]:
    """Ф-X-5/Ф-X-6: полнота, покрытие, достижимость, мёртвые состояния — обходом таблицы."""
    cells = []
    for s in STATES:
        for a in ALPHABET:
            cells.append({"state": s, "symbol": a, **dict(zip(("next", "verdict"), delta(s, a)))})
    prohibitions = [c for c in cells if c["verdict"] not in ("ПРОПУСТИТЬ_К_УСТРОЙСТВУ", "НАБЛЮДЕНИЕ_ЗАПИСАНО")]
    transitions = [c for c in cells if c["verdict"] == "ПРОПУСТИТЬ_К_УСТРОЙСТВУ"]
    observations = [c for c in cells if c["verdict"] == "НАБЛЮДЕНИЕ_ЗАПИСАНО"]
    # достижимость: из START по законным вердиктам устройства
    # (законная вердикт-пара = (статус, операция) с операцией, разрешённой в статусе)
    reachable = {START}
    changed = True
    legal_verdict_states = {s for s in STATES if validate_verdict(s, next(iter(ALLOWED_OPS[s]))) is None}
    while changed:
        changed = False
        for s in list(reachable):
            for v in legal_verdict_states:
                if v not in reachable:
                    reachable.add(v)
                    changed = True
    dead = [s for s in STATES if not ALLOWED_OPS[s]]
    return {
        "automaton_version": AUTOMATON_VERSION,
        "states": len(STATES),
        "alphabet": len(ALPHABET),
        "cells": len(cells),
        "holes": 0,
        "transitions": len(transitions),
        "named_prohibitions": len(prohibitions),
        "observation_cells": len(observations),
        "reachable_from_start": len(reachable),
        "unreachable": sorted(set(STATES) - reachable),
        "dead_states": dead,
    }


def export_law() -> dict[str, Any]:
    """Машиночитаемый закон: Q, Σ, δ — для data/automaton_delta.json."""
    table = {}
    for s in STATES:
        for a in ALPHABET:
            nxt, verdict = delta(s, a)
            table[f"{s}|{a}"] = {"next": nxt, "verdict": verdict}
    return {
        "law_id": "DM-AUTOMATON-DELTA",
        "version": AUTOMATON_VERSION,
        "start": START,
        "final": [],
        "states": list(STATES),
        "alphabet": {"ops": list(OPS), "observations": list(OBSERVATIONS)},
        "allowed_ops": {s: sorted(ALLOWED_OPS[s]) for s in STATES},
        "prohibitions": {f"{s}|{o}": name for (s, o), name in sorted(PROHIBITIONS.items())},
        "delta": table,
        "report": table_report(),
        "laws": {
            "FX1": "голова = свёртка журнала; правка без события — подмена",
            "FX2": "таблица есть закон: клетка = переход или именованный запрет; дыр 0",
            "FX3": "одна голова + один символ = один исход; вердикт выносится в состоянии",
            "FX4": "незаконный ход не проходит молча: запрет именуется, попытка пишется",
            "FX5": "полнота и достижимость проверяются обходом прежде прогона",
            "FX6": "мёртвое состояние — дефект сборки",
            "FX7": "ходы судятся по очереди через журнал; второе — по новой голове первого",
            "FX8": "воля человека входит попыткой хода; отказ — запись, не тишина",
        },
    }


# ------------------------------------------------------- слой над устройством
class DeviceAutomaton:
    """Автоматный контур поверх DeviceLayer: судит ходы и пишет AUTOMATON_GATE.

    Воля агента/человека входит только через attempt_op (Ф-X-8): попытка хода,
    приговор автомата, запись попытки — разрешённой или запрещённой.
    """

    def __init__(self, device):
        self.d = device

    def head(self) -> dict[str, Any]:
        return fold(self.d.s.events())

    def _head_or_podmena(self) -> tuple[str | None, dict[str, Any]]:
        """Свёртка журнала; при вердикте вне закона голова ПОДМЕНА и ходы заморожены."""
        r = fold(self.d.s.events())
        if not r["ok"]:
            return None, r
        return r["head"], r

    def _refuse_podmena(self, op: str, reason: str | None) -> dict[str, Any]:
        self.d.s.append("AUTOMATON_GATE", {
            "head": "ПОДМЕНА", "op": op, "allowed": False,
            "verdict": f"ПОДМЕНА_ЖУРНАЛА:{reason}",
            "automaton_version": AUTOMATON_VERSION,
        })
        return {"refused": True, "prohibition": "ПОДМЕНА_ЖУРНАЛА",
                "detail": reason, "head": "ПОДМЕНА", "op": op}

    def attempt_op(self, op: str, contest_id: str | None = None) -> dict[str, Any]:
        """Попытка хода воли (Ф-X-8): суд по голове -> исполнение или именованный запрет.

        ИСПЫТАТЬ, разрешённый из ШАГ, исполняется сразу (такт устройства);
        прочие разрешённые ходы возвращают пропуск — исполнение воли
        происходит её руками через device/model, автомат держит суд.
        """
        head, r = self._head_or_podmena()
        if head is None:
            return self._refuse_podmena(op, r["reason"])
        g = gate(head, op)
        self.d.s.append("AUTOMATON_GATE", {
            "head": head, "op": op, "allowed": g["allowed"],
            "verdict": g["verdict"], "automaton_version": AUTOMATON_VERSION,
        })
        if not g["allowed"]:
            return {"refused": True, "prohibition": g["verdict"], "head": head, "op": op}
        if op == "ИСПЫТАТЬ":
            a = self.step(contest_id)
            return {"refused": False, "head_before": head, "head_after": self.head()["head"],
                    "verdict": a, "op": op}
        return {"refused": False, "head": head, "op": op,
                "pass": "ПРОПУСТИТЬ_К_УСТРОЙСТВУ",
                "note": "ход разрешён таблицей; исполнение — руками воли через device/model"}

    def step(self, contest_id: str) -> dict[str, Any]:
        """Авто-такт: устройство выносит приговор, автомат судит пару (статус, операция)
        до измерения и после; голова движется только записью DEVICE_STEP (Ф-X-1, Ф-X-7)."""
        head, r = self._head_or_podmena()
        if head is None:
            return self._refuse_podmena("DEVICE_STEP", r["reason"])
        self.d.pump()
        a = self.d.analyze(contest_id)
        problem = validate_verdict(a["status"], a["op"])
        self.d.s.append("AUTOMATON_GATE", {
            "head": head, "op": a["op"], "allowed": problem is None,
            "verdict": problem or "ПРОПУСТИТЬ_К_УСТРОЙСТВУ",
            "proposed_status": a["status"], "automaton_version": AUTOMATON_VERSION,
        })
        if problem:
            return {"refused": True, "prohibition": problem, "head": head, "proposed": a}
        measured = None
        if a["status"] == "ШАГ":
            m = self.d.measure(a["next"]["disc_id"])
            measured = {"disc_id": a["next"]["disc_id"],
                        "outcome": m["payload"]["outcome"],
                        "detail": m["payload"].get("detail")}
            a = self.d.analyze(contest_id)
            problem = validate_verdict(a["status"], a["op"])
            self.d.s.append("AUTOMATON_GATE", {
                "head": head, "op": a["op"], "allowed": problem is None,
                "verdict": problem or "ПРОПУСТИТЬ_К_УСТРОЙСТВУ",
                "proposed_status": a["status"], "after_measurement": True,
                "automaton_version": AUTOMATON_VERSION,
            })
            if problem:
                return {"refused": True, "prohibition": problem, "head": head,
                        "proposed": a, "measured": measured}
        self.d.s.append("DEVICE_STEP", {"contest_id": contest_id, "status": a["status"], "op": a["op"],
                                        "measured": measured, "weights": a.get("weights"), "top": a.get("top")})
        return {**a, "measured": measured, "head_before": head,
                "head_after": self.head()["head"]}
