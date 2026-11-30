#!/usr/bin/env python3
"""Замер №4 (автор: Claude) — маркеры его t1/t3 в объектной базе клона. Аргумент: путь к клону.
Оговорка: клон содержит только то, что отдал сервер; объекты, недостижимые на сервере, он не видит."""
import subprocess, sys
GIT = ["git", "-C", sys.argv[1] if len(sys.argv) > 1 else "."]
MARKERS = [("PHILOSOPHICAL_TERMS", b"PHILOSOPHICAL_TERMS"), ("складка = я", "складка = я".encode()),
           ("фактом", "фактом".encode()), ("superseded", b"superseded"),
           ("факт-и-насмешка", "факт-и-насмешка".encode())]
out = subprocess.run(GIT + ["cat-file", "--batch-all-objects", "--batch-check=%(objectname) %(objecttype)"],
                     capture_output=True, check=True).stdout.decode()
objs = [l.split() for l in out.splitlines() if l.strip()]
blobs = [s for s, t in objs if t == "blob"]; commits = [s for s, t in objs if t == "commit"]
print(f"объектов в базе: blobs={len(blobs)} commits={len(commits)}")
hits = {n: 0 for n, _ in MARKERS}
for s in blobs:
    d = subprocess.run(GIT + ["cat-file", "blob", s], capture_output=True).stdout
    for n, m in MARKERS:
        if m in d: hits[n] += 1
for s in commits:
    d = subprocess.run(GIT + ["cat-file", "commit", s], capture_output=True).stdout
    for n, m in MARKERS:
        if m in d: hits[n] += 1
for n, c in hits.items():
    print(f"  {n}: {'НАЙДЕНО × %d' % c if c else 'НЕ НАЙДЕНО'}")
print("ИТОГ:", "байты в базе ЕСТЬ" if any(hits.values()) else "байтов в базе НЕТ")
sys.exit(0 if any(hits.values()) else 1)
