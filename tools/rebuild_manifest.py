"""Пересборка MANIFEST.json и SHA256SUMS.txt — машинно и детерминированно.

MANIFEST.json охватывает все файлы пакета, кроме самого MANIFEST.json и
корневого SHA256SUMS.txt; кэши и runtime-базы исключаются. Порядок файлов —
сортированный; JSON — канонический (sort_keys, ensure_ascii=False).
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

EXCLUDE_NAMES = {"MANIFEST.json", "SHA256SUMS.txt"}
EXCLUDE_DIRS = {".git", ".github", "__pycache__", "data/runtime", "data/demo_runtime"}
EXCLUDE_SUFFIXES = {".db", ".pyc", ".db-wal", ".db-shm", ".zip"}


def included(path: Path) -> bool:
    rel = path.relative_to(ROOT)
    parts = rel.parts
    if any(p in EXCLUDE_DIRS for p in parts[:-1] + parts[:1]):
        if parts[0] in EXCLUDE_DIRS or any(p in EXCLUDE_DIRS for p in parts[:-1]):
            return False
    if path.name in EXCLUDE_NAMES:
        return False
    if path.suffix in EXCLUDE_SUFFIXES:
        return False
    return path.is_file()


def main() -> None:
    files = sorted(p for p in ROOT.rglob("*") if included(p))
    entries = []
    for p in files:
        rel = str(p.relative_to(ROOT)).replace("\\", "/")
        data = p.read_bytes()
        entries.append({"path": rel, "size_bytes": len(data),
                        "sha256": hashlib.sha256(data).hexdigest()})
    manifest = {
        "package": "DISCIPLINA_MYSHLENIYA",
        "version": "0.6.1-prototype",
        "created": "2026-11-30",
        "purpose": "Local prototype: the thinking device translated into a finite automaton (DM-automaton v0.6.0) with a version-pinned scalar practice registry v0.5.1 (record statuses, honest date-check flags) and append-only journal",
        "manifest_scope": "All package files except MANIFEST.json and root SHA256SUMS.txt; generated caches, runtime databases, legacy archives and the CI directory excluded.",
        "file_count": len(entries),
        "files": entries,
    }
    (ROOT / "MANIFEST.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8")
    sums = "".join(f"{e['sha256']}  {e['path']}\n" for e in entries)
    (ROOT / "SHA256SUMS.txt").write_text(sums, encoding="utf-8")
    print(f"OK: {len(entries)} файлов в манифесте")
    for bad in ("MANIFEST.json", "SHA256SUMS.txt"):
        if bad in {e['path'] for e in entries}:
            sys.exit(f"ОШИБКА: {bad} попал в собственный манифест")


if __name__ == "__main__":
    main()
