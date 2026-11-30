"""Живой прогон устройства на споре «4 или 28 коммитов» (rtynbirf/factum). Два носителя разной природы: история git и объектная база (zamer4).
Запуск: python demo/demo_factum.py   (нужен git и сеть до github.com)"""
import subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from thinking_engine.store import EventStore
from thinking_engine.model import ThinkingModel
from thinking_engine.device import DeviceLayer

work = Path(tempfile.mkdtemp()); clone = work / "factum"
subprocess.run(["git", "clone", "-q", "https://github.com/rtynbirf/factum", str(clone)], check=True)
z = subprocess.run([sys.executable, str(ROOT / "demo" / "zamer4.py"), str(clone)], capture_output=True, text=True).stdout
(work / "zamer4_now.txt").write_text(z, encoding="utf-8")
store = EventStore(work / "home" / "thinking.db"); m = ThinkingModel(store); d = DeviceLayer(m)
ctx = {"scope": "публичный репозиторий rtynbirf/factum, видимый клону", "conditions": "клон с сервера хостинга в момент прогона", "relations": "история коммитов ↔ объектная база",
       "transformations": "бот коммитит сам; история могла быть переписана", "history": "спор GPT/Claude 25–27.11.2026", "scale": "десятки коммитов",
       "measurement": "git log --all; git cat-file по объектной базе", "boundary": "только то, что отдал сервер"}
def hyp(t):
    c = m.create_claim("PID1", t, "hypothesis", ctx)["payload"]["claim_id"]; return m.create_hypothesis(c)["payload"]["hypothesis_id"]
h0 = hyp("Claude: 4 коммита, создан 05.07, есть superseded"); h1 = hyp("GPT: 28+ коммитов, бот пишет сам (пульс)"); h2 = hyp("Носитель пересоздан: старого содержимого клон не видит")
d.declare_carrier("git-история", f"git:{clone}"); d.declare_carrier("объектная-база", str(work / "zamer4_now.txt"))
cid = d.create_contest("4 или 28 коммитов", [h0, h1, h2])["payload"]["contest_id"]
T = [("git-история", "lines >= 28", {h0: "no", h1: "yes"}), ("git-история", "contains factum[bot]", {h0: "no", h1: "yes"}),
     ("git-история", "contains superseded", {h0: "yes", h1: "no", h2: "no"}), ("объектная-база", "contains байтов в базе НЕТ", {h0: "no", h1: "yes", h2: "yes"})]
for c, chk, pr in T: d.create_discriminator(cid, chk, c, chk, pr, 2 if c == "объектная-база" else 1)
for _ in range(10):
    a = d.step(cid); mm = a.get("measured")
    if mm: print(f"измерено {mm['disc_id'][:8]}: {mm['outcome']} ({mm['detail']})")
    print(f"  → [{a['status']}] {a['text'][:150]}")
    if a["status"] != "ШАГ": break
for w in a.get("weights", []): print(f"  {w['statement'][:46]:<46} вес {w['w_interval_over_eps_grid']} опровергнута {w['contradicted_by']} групп {w['matched_independent_groups']}")
print("независимых свидетелей:", a.get("independent_witnesses"), "· журнал:", store.verify())
