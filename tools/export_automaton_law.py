"""Экспорт машиночитаемого закона ДМ-автомата в data/automaton_delta.json.

Закон пишется генератором, а не рукой: таблица δ = 120 клеток выводится из
thinking_engine.automaton и сверяется с собой же при сборке (python verify.py
и tests/test_automaton.py::test_export_law_matches_table).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from thinking_engine.automaton import export_law

TARGET = ROOT / "data" / "automaton_delta.json"


def main() -> None:
    law = export_law()
    report = law["report"]
    assert report["holes"] == 0, "таблица с дырами — сборка отказана"
    assert report["cells"] == report["states"] * report["alphabet"] == 120
    assert report["reachable_from_start"] == report["states"]
    assert report["dead_states"] == []
    TARGET.write_text(json.dumps(law, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                      encoding="utf-8")
    print(f"OK {TARGET.relative_to(ROOT)}: клеток={report['cells']} "
          f"переходов={report['transitions']} запретов={report['named_prohibitions']} "
          f"наблюдений={report['observation_cells']} дыр={report['holes']}")


if __name__ == "__main__":
    main()
