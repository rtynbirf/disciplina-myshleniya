from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path
from typing import Any

from .store import canonical_json, sha256

REGISTRY_PATH = Path(__file__).resolve().parents[1] / "data" / "scalar_practices_v0.5.json"


@lru_cache(maxsize=1)
def load_registry() -> dict[str, Any]:
    data = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    if data.get("registry_id") != "PID0-SCALAR-PRACTICE-REGISTRY":
        raise ValueError("unexpected scalar registry identity")
    return data


def metric_by_id(metric_id: str) -> dict[str, Any] | None:
    return next((m for m in load_registry()["metrics"] if m["id"] == metric_id), None)


def metric_definition_hash(metric: dict[str, Any]) -> str:
    return sha256(canonical_json(metric))


def validate_scalar_input(metric: dict[str, Any], value: Any, unit: str, status: str, reason: str) -> tuple[Any, str]:
    allowed_status = {"MEASURED", "ESTIMATED", "PROXY", "NOT_MEASURABLE", "NOT_APPLICABLE", "UNKNOWN", "NOT_TESTED", "INVALID"}
    if status not in allowed_status:
        raise ValueError("unsupported scalar measurement status")
    reason = (reason or "").strip()
    needs_value = status in {"MEASURED", "ESTIMATED", "PROXY"}
    if not needs_value:
        if not reason:
            raise ValueError(f"status {status} requires a reason")
        return None, (unit or "").strip()
    if value is None or value == "":
        raise ValueError(f"status {status} requires a value")
    vtype = metric.get("value_type")
    if vtype == "numeric":
        try:
            parsed = float(value)
        except (TypeError, ValueError):
            raise ValueError("numeric metric requires a finite number")
        if not math.isfinite(parsed):
            raise ValueError("numeric metric requires a finite number")
        bounds = metric.get("numeric_bounds", {})
        if "min" in bounds and parsed < float(bounds["min"]):
            raise ValueError(f"value is below the declared minimum ({bounds['min']})")
        if "max" in bounds and parsed > float(bounds["max"]):
            raise ValueError(f"value is above the declared maximum ({bounds['max']})")
        if not (unit or "").strip():
            raise ValueError("numeric metric requires an explicit unit")
        if unit.strip() in {"единица измеряемой величины", "задаётся измеряемой характеристикой"}:
            raise ValueError("replace the generic unit placeholder with the actual unit")
        return parsed, unit.strip()
    if vtype == "ordinal":
        text = str(value).strip().upper()
        allowed = {str(x).upper() for x in metric.get("allowed_values", [])}
        if allowed and text not in allowed:
            raise ValueError("value is not in this metric's declared categorical scale")
        return text, (unit or metric.get("unit_default") or "category").strip()
    raise ValueError("unsupported metric value_type")
