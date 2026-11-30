#!/usr/bin/env python3
"""Create an isolated, clearly synthetic demonstration dataset."""
from __future__ import annotations
import argparse
from pathlib import Path
from thinking_engine.store import EventStore
from thinking_engine.model import ThinkingModel

CONTEXT = {
    "scope": "синтетическая демонстрационная система",
    "conditions": "условия DEMO-C1; не реальные измерения",
    "relations": "параметр X и управляющее воздействие U",
    "transformations": "сравнение состояния до и после условного воздействия",
    "history": "синтетический сценарий, созданный demo_seed.py",
    "scale": "условная модель; два шага",
    "measurement": "синтетическое значение; единица DEMO",
    "boundary": "только демонстрационная модель; не переносить на реальный объект",
}

def main():
    p = argparse.ArgumentParser(description="Создать отдельный синтетический набор для демонстрации интерфейса")
    p.add_argument("--home", default="./data/demo_runtime", help="отдельный каталог; существующая непустая БД не перезаписывается")
    a = p.parse_args()
    home = Path(a.home)
    db = home / "thinking.db"
    if db.exists() and db.stat().st_size:
        p.error(f"в {db} уже есть БД; выберите новый --home, чтобы не смешивать демонстрацию с рабочими данными")
    store = EventStore(db)
    try:
        m = ThinkingModel(store)
        fork = m.create_fork("Демо: становление", "СИНТЕТИЧЕСКИЙ ПРИМЕР — не реальные данные")
        branch = fork["payload"]["branch_id"]
        c1 = m.create_claim(branch, "В DEMO-C1 параметр X увеличивается после воздействия U", "hypothesis", CONTEXT)
        c2 = m.create_claim(branch, "В DEMO-C1 параметр X не увеличивается после воздействия U", "hypothesis", CONTEXT)
        id1, id2 = c1["payload"]["claim_id"], c2["payload"]["claim_id"]
        m.record_contradiction(id1, id2, "Учебное противоречие двух синтетических сценариев; сохраняется без автоматического выбора стороны")
        src1 = m.capture_source("DEMO observation A", "synthetic://demo/A", "SYNTHETIC DEMO ONLY: X_before=1; X_after=2; expected illustration=yes")
        src2 = m.capture_source("DEMO observation B", "synthetic://demo/B", "SYNTHETIC DEMO ONLY: X_before=1; X_after=1; expected illustration=no")
        m.link_evidence(id1, src1["payload"]["source_id"], "supports", "demo-scenario-A", "synthetic fixture", "Демонстрационные числа, не эмпирическое измерение")
        m.link_evidence(id2, src2["payload"]["source_id"], "supports", "demo-scenario-B", "synthetic fixture", "Демонстрационные числа, не эмпирическое измерение")
        h = m.create_hypothesis(id1, "только DEMO-C1", {"synthetic": True})["payload"]
        t = m.create_test(h["hypothesis_id"], h["model_hash"], "DEMO test 1", "Сравнить X до/после в синтетическом примере", "yes", "прочитать синтетический fixture", 1.0)["payload"]
        obs = m.record_observation(t["test_id"], t["test_hash"], "yes", src1["payload"]["source_id"], "demo-scenario-A", "synthetic fixture", "Не является эмпирическим результатом")
        m.create_sampling_plan({
            "population": "синтетические записи demo_seed.py",
            "sampling_frame": "две записи DEMO-A и DEMO-B",
            "unit": "одна синтетическая запись",
            "method": "census",
            "estimand": "proportion",
            "outcome": "условный флаг yes/no",
            "planned_n": 2,
            "notes": "Демонстрация структуры плана; не делать выводов о реальной совокупности.",
        })
        print(f"DEMO_CREATED home={home.resolve()} branch={branch} claims={id1},{id2} hypothesis={h['hypothesis_id']} test={t['test_id']} observation={obs['payload']['observation_id']}")
        print("Все данные синтетические и явно помечены DEMO. Запустите: python run.py --home", str(home), "--port 8765")
    finally:
        store.close()

if __name__ == "__main__": main()
