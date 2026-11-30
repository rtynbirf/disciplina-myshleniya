"""НАСОС и КЛАПАН (из «Немого свидетеля»): носитель снимается самим устройством, проверка вычисляется по снятым байтам.
Слово без снимка проверкой не является. Поддерживается: contains ТЕКСТ | lacks ТЕКСТ | lines >= N (==, !=, >=, <=, >, <)."""
from __future__ import annotations
import operator, re, subprocess, urllib.request

PLACEHOLDERS = ("[адаптирую", "[entry]", "TODO", "TBD", "???", "...", "…", "{{", "<вставить")
OPS = {"==": operator.eq, "!=": operator.ne, ">=": operator.ge, "<=": operator.le, ">": operator.gt, "<": operator.lt}
CHECK_RE = re.compile(r"^\s*(contains|lacks|lines)\s+(.+?)\s*$")


def validate_check(check: str) -> None:
    if any(p in check for p in PLACEHOLDERS):
        raise ValueError("в проверке заглушка: проверка без содержания не принимается")
    m = CHECK_RE.match(check)
    if not m:
        raise ValueError("проверка: 'contains ТЕКСТ' | 'lacks ТЕКСТ' | 'lines >= N'")
    if m[1] == "lines" and not re.match(r"^(==|!=|>=|<=|>|<)\s*\d+$", m[2]):
        raise ValueError("для lines нужно: lines >= 28")


def fetch(source: str) -> bytes:
    if source.startswith("git:"):
        return subprocess.run(["git", "-C", source[4:], "log", "--all", "--format=%H|%aI|%an|%s"],
                              capture_output=True, check=True).stdout
    if re.match(r"https?://", source):
        req = urllib.request.Request(source, headers={"User-Agent": "thinking-engine/0.4"})
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.read()
    with open(source, "rb") as f:
        return f.read()


def evaluate(check: str, text: str) -> tuple[str, str]:
    """-> ('yes'|'no'|'inconclusive', пояснение). Не разобрано -> inconclusive, а не 'no'."""
    try:
        validate_check(check)
    except ValueError as exc:
        return "inconclusive", str(exc)
    kind, rest = CHECK_RE.match(check).groups()
    if kind in ("contains", "lacks"):
        found = rest.strip("\"' ") in text
        ok = found if kind == "contains" else not found
        return ("yes" if ok else "no"), f"«{rest}» {'найдено' if found else 'не найдено'}"
    op, n = re.match(r"(==|!=|>=|<=|>|<)\s*(\d+)$", rest).groups()
    cnt = len([l for l in text.splitlines() if l.strip()])
    return ("yes" if OPS[op](cnt, int(n)) else "no"), f"строк в снимке: {cnt}"
