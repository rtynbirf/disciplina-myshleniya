from __future__ import annotations

from collections import defaultdict
from typing import Any
from .store import EventStore, canonical_json, sha256
from .scalars import load_registry, metric_by_id, metric_definition_hash, validate_scalar_input

# These are the project's declared axioms, not claims produced by the software.
AXIOMS = {
    "UNI": "1",
    "VERS": "FORK",
    "PID0": "БЫТИЕ",
    "PID1": "СОЗНАНИЕ",
    "PID1_role": "ЧЕЛОВЕК = ОПЫТ = ХОЗЯИН; субъект выбора и цели",
    "direction": "PID0 → PID1",
    "fixed_point": "PID1 is the single unique fixed point from which forks branch",
    "truth_point": "Единственная неподвижная точка истины в процессе = PID1",
    "system_relation": "Система под Человеком; Человек не подчиняется системе как её функция",
    "truth": "ИСТИНА ЕДИНА; branches do not become independent origins of truth",
    "contradictions": "Единство удерживает различия и противоречия в отношениях; ветви не стирают друг друга",
    "unity": "Единство не уничтожает различия; единство делает возможными отношения, в которых различия возникают, определяются и преобразуются.",
    "resource_semantics": "В рамках проекта: РЕ = повтор; SOURCE = источник; РЕСУРС = повторяющийся / возобновляемый источник. Это проектное смысловое правило, не заявление об общепринятой этимологии.",
    "isolation_error": "Универсальный инвариант: отделение фрагмента от единого основания и определяющих его отношений/условий с последующим принятием фрагмента за самодостаточное целое.",
}

CONTEXT_FIELDS = ("scope", "conditions", "relations", "transformations", "history", "scale", "measurement", "boundary")


class DomainError(ValueError):
    pass


def _index(events: list[dict[str, Any]]) -> dict[str, Any]:
    branches: dict[str, dict[str, Any]] = {}
    claims: dict[str, dict[str, Any]] = {}
    sources: dict[str, dict[str, Any]] = {}
    contradictions: list[dict[str, Any]] = []
    samples: list[dict[str, Any]] = []
    evidence: list[dict[str, Any]] = []
    hypotheses: dict[str, list[dict[str, Any]]] = {}
    tests: dict[str, dict[str, Any]] = {}
    observations: list[dict[str, Any]] = []
    scalar_measurements: list[dict[str, Any]] = []
    for e in events:
        p = e["payload"]
        if e["kind"] == "SYSTEM_INIT":
            branches.setdefault("PID1", {"id": "PID1", "name": "PID1 — СОЗНАНИЕ / единственная точка", "parent_id": "PID0", "kind": "fixed_point", "event_seq": e["seq"]})
        elif e["kind"] == "FORK_CREATED":
            branches[p["branch_id"]] = {**p, "id": p["branch_id"], "event_seq": e["seq"]}
        elif e["kind"] == "CLAIM_CREATED":
            claims[p["claim_id"]] = {**p, "evidence": [], "event_seq": e["seq"]}
        elif e["kind"] == "SOURCE_CAPTURE":
            sources[p["source_id"]] = {**p, "event_seq": e["seq"]}
        elif e["kind"] == "EVIDENCE_LINKED":
            evidence.append({**p, "event_seq": e["seq"]})
            if p["claim_id"] in claims:
                claims[p["claim_id"]]["evidence"].append({**p, "event_seq": e["seq"]})
        elif e["kind"] == "CONTRADICTION_RECORDED":
            contradictions.append({**p, "event_seq": e["seq"]})
        elif e["kind"] == "SAMPLING_PLAN_CREATED":
            samples.append({**p, "event_seq": e["seq"]})
        elif e["kind"] == "HYPOTHESIS_VERSION_CREATED":
            hypotheses.setdefault(p["hypothesis_id"], []).append({**p, "event_seq": e["seq"]})
        elif e["kind"] == "TEST_VERSION_CREATED":
            tests[p["test_id"]] = {**p, "event_seq": e["seq"], "observations": []}
        elif e["kind"] == "OBSERVATION_RECORDED":
            observations.append({**p, "event_seq": e["seq"]})
            if p["test_id"] in tests:
                tests[p["test_id"]]["observations"].append({**p, "event_seq": e["seq"]})
        elif e["kind"] == "SCALAR_MEASUREMENT_RECORDED":
            scalar_measurements.append({**p, "event_seq": e["seq"], "event_hash": e["hash"]})
    return {"branches": branches, "claims": claims, "sources": sources, "contradictions": contradictions,
            "samples": samples, "evidence": evidence, "hypotheses": hypotheses, "tests": tests,
            "observations": observations, "scalar_measurements": scalar_measurements}


def context_gaps(context: dict[str, Any]) -> list[str]:
    """Return missing contextual dimensions; explicit 'неприменимо: причина' is allowed."""
    gaps = []
    for field in CONTEXT_FIELDS:
        value = context.get(field)
        if value is None or value == "" or value == [] or value == {}:
            gaps.append(field)
        elif isinstance(value, str) and value.strip().lower() in {"unknown", "неизвестно"}:
            gaps.append(field)
        elif isinstance(value, str) and value.strip().lower() in {"n/a", "неприменимо"} and not context.get(field + "_reason"):
            gaps.append(field + "_reason")
    return gaps


class ThinkingModel:
    def __init__(self, store: EventStore):
        self.store = store
        self.ensure_initialized()

    def ensure_initialized(self) -> None:
        events = self.store.events()
        init = [e for e in events if e["kind"] == "SYSTEM_INIT"]
        if len(init) > 1:
            raise DomainError("more than one PID1 initialization event: singleton invariant violated")
        if not init:
            if events:
                raise DomainError("non-empty event journal has no SYSTEM_INIT; root PID1 cannot be inferred safely")
            self.store.append("SYSTEM_INIT", {
                "pid0": {"id": "PID0", "name": "БЫТИЕ", "role": "условия, среда, отношения и история существования"},
                "pid1": {"id": "PID1", "name": "СОЗНАНИЕ", "role": "единственная неподвижная точка / Хозяин процесса"},
                "relation": "PID0 → PID1",
                "axioms": AXIOMS,
            })

    def state(self) -> dict[str, Any]:
        events = self.store.events()
        idx = _index(events)
        branch_list = list(idx["branches"].values())
        for b in branch_list:
            b["path_to_pid1"] = self.branch_path(b["id"], idx["branches"])
        claim_list = list(idx["claims"].values())
        for c in claim_list:
            c["context_gaps"] = context_gaps(c.get("context", {}))
        verify = self.store.verify()
        return {
            "axioms": AXIOMS,
            "pid0": {"id": "PID0", "name": "БЫТИЕ", "determines": "PID1"},
            "pid1": idx["branches"].get("PID1"),
            "branches": branch_list,
            "claims": claim_list,
            "sources": list(idx["sources"].values()),
            "contradictions": idx["contradictions"],
            "sampling_plans": idx["samples"],
            "hypotheses": [v for versions in idx["hypotheses"].values() for v in versions],
            "tests": list(idx["tests"].values()),
            "observations": idx["observations"],
            "scalar_measurements": idx["scalar_measurements"],
            "hypothesis_reports": self.hypothesis_reports(idx),
            "event_count": len(events),
            "head_hash": verify.get("head"),
            "integrity": verify,
        }

    @staticmethod
    def branch_path(branch_id: str, branches: dict[str, dict[str, Any]]) -> list[str]:
        if branch_id == "PID1":
            return ["PID1"]
        path = []
        seen = set()
        current = branch_id
        while current != "PID1":
            if current in seen or current not in branches:
                raise DomainError("fork ancestry is broken or cyclic")
            seen.add(current)
            path.append(current)
            current = branches[current].get("parent_id")
            if current == "PID0":
                raise DomainError("fork cannot bypass PID1 fixed point")
        return ["PID1"] + list(reversed(path))

    def create_fork(self, name: str, description: str, parent_id: str = "PID1") -> dict[str, Any]:
        if not name.strip():
            raise DomainError("fork name is required")
        idx = _index(self.store.events())
        if parent_id != "PID1" and parent_id not in idx["branches"]:
            raise DomainError("parent fork does not exist")
        self.branch_path(parent_id, idx["branches"])
        import uuid
        p = {"branch_id": "FORK-" + uuid.uuid4().hex[:12], "name": name.strip(),
             "description": description.strip(), "parent_id": parent_id, "kind": "fork"}
        return self.store.append("FORK_CREATED", p)

    def create_claim(self, branch_id: str, statement: str, kind: str, context: dict[str, Any], status: str = "UNASSESSED") -> dict[str, Any]:
        if not statement.strip():
            raise DomainError("claim text is required")
        idx = _index(self.store.events())
        if branch_id not in idx["branches"]:
            raise DomainError("claim branch does not exist")
        self.branch_path(branch_id, idx["branches"])
        if kind not in {"observation", "measurement", "hypothesis", "interpretation", "inference", "decision", "model", "other"}:
            raise DomainError("unsupported claim kind")
        allowed_status = {"UNASSESSED", "UNKNOWN", "INCONCLUSIVE", "SUPPORTED_IN_CONTEXT", "OPPOSED_IN_CONTEXT", "MIXED_EVIDENCE", "WITHDRAWN"}
        if status not in allowed_status:
            raise DomainError("unsupported status; the prototype does not assign absolute TRUE/FALSE")
        import uuid
        p = {"claim_id": "CLM-" + uuid.uuid4().hex[:12], "branch_id": branch_id,
             "statement": statement.strip(), "kind": kind, "status": status,
             "context": context, "context_gaps_at_creation": context_gaps(context)}
        return self.store.append("CLAIM_CREATED", p)

    def capture_source(self, name: str, source_label: str, content: str, context: dict[str, Any] | None = None) -> dict[str, Any]:
        if not name.strip() or content is None:
            raise DomainError("source name and content are required")
        import uuid
        raw = content.encode("utf-8")
        p = {"source_id": "SRC-" + uuid.uuid4().hex[:12], "name": name.strip(),
             "source_label": source_label.strip(), "media_type": "text/plain; charset=utf-8", "context": context or {}}
        return self.store.append("SOURCE_CAPTURE", p, blob=raw)

    def link_evidence(self, claim_id: str, source_id: str, relation: str, dependency_group: str, method: str, conditions: str = "") -> dict[str, Any]:
        idx = _index(self.store.events())
        if claim_id not in idx["claims"]:
            raise DomainError("claim does not exist")
        if source_id not in idx["sources"]:
            raise DomainError("source does not exist")
        if relation not in {"supports", "opposes", "contextualizes", "records"}:
            raise DomainError("unsupported evidence relation")
        if not dependency_group.strip():
            raise DomainError("dependency_group is required; independence is never inferred")
        if not method.strip():
            raise DomainError("evidence acquisition method is required")
        p = {"evidence_id": "EVD-" + __import__("uuid").uuid4().hex[:12], "claim_id": claim_id,
             "source_id": source_id, "source_sha256": idx["sources"][source_id]["blob_sha256"],
             "relation": relation, "dependency_group": dependency_group.strip(),
             "method": method.strip(), "conditions": conditions.strip()}
        return self.store.append("EVIDENCE_LINKED", p)

    def scalar_registry(self) -> dict[str, Any]:
        """Return the version-pinned registry of evidence-grounded measurement practices."""
        return load_registry()

    def record_scalar_measurement(self, data: dict[str, Any]) -> dict[str, Any]:
        metric_id = str(data.get("metric_id", "")).strip()
        metric = metric_by_id(metric_id)
        if metric is None:
            raise DomainError("unknown metric_id; choose a metric from the versioned registry")
        object_scope = str(data.get("object_scope", "")).strip()
        method = str(data.get("method", "")).strip()
        status = str(data.get("status", "MEASURED")).strip().upper()
        reason = str(data.get("status_reason", "")).strip()
        if not object_scope:
            raise DomainError("object_scope is required")
        try:
            value, unit = validate_scalar_input(metric, data.get("value"), str(data.get("unit", "")), status, reason)
        except ValueError as exc:
            raise DomainError(str(exc))
        is_value_status = status in {"MEASURED", "ESTIMATED", "PROXY"}
        if is_value_status and not method:
            raise DomainError("measurement method is required for measured, estimated or proxy values")
        if is_value_status and not str(data.get("source_id", "")).strip():
            raise DomainError("a captured source snapshot is required for measured, estimated or proxy values")
        dependency_group = str(data.get("dependency_group", "")).strip()
        if is_value_status and not dependency_group:
            raise DomainError("dependency_group is required; independence is never inferred")
        idx = _index(self.store.events())
        source_id = str(data.get("source_id", "")).strip() or None
        if source_id and source_id not in idx["sources"]:
            raise DomainError("source_id does not exist in this journal")
        source = idx["sources"].get(source_id) if source_id else None
        try:
            numerator = float(data["numerator"]) if str(data.get("numerator", "")).strip() else None
            denominator = float(data["denominator"]) if str(data.get("denominator", "")).strip() else None
        except (TypeError, ValueError):
            raise DomainError("numerator and denominator must be numeric")
        if (numerator is not None and not __import__("math").isfinite(numerator)) or (denominator is not None and not __import__("math").isfinite(denominator)):
            raise DomainError("numerator and denominator must be finite")
        if denominator is not None and denominator <= 0:
            raise DomainError("denominator must be greater than zero")
        if (numerator is None) != (denominator is None):
            raise DomainError("numerator and denominator must be supplied together")
        if numerator is not None and numerator < 0:
            raise DomainError("numerator cannot be negative")
        payload = {
            "measurement_id": "SCM-" + __import__("uuid").uuid4().hex[:12],
            "metric_id": metric_id,
            "metric_title": metric["title"],
            "metric_registry_version": load_registry()["registry_version"],
            "metric_definition_sha256": metric_definition_hash(metric),
            "framework_ids": metric.get("frameworks", []),
            "object_scope": object_scope,
            "variant": str(data.get("variant", "")).strip(),
            "value_type": metric["value_type"],
            "value": value,
            "unit": unit,
            "status": status,
            "status_reason": reason,
            "method": method,
            "procedure_version": str(data.get("procedure_version", "")).strip(),
            "time_window": str(data.get("time_window", "")).strip(),
            "conditions": str(data.get("conditions", "")).strip(),
            "context": {
                "scope": object_scope,
                "conditions": str(data.get("conditions", "")).strip(),
                "relations": str(data.get("relations", "")).strip(),
                "transformations": str(data.get("transformations", "")).strip(),
                "history": str(data.get("history", "")).strip(),
                "scale": str(data.get("scale", "")).strip(),
                "measurement": method or reason,
                "boundary": str(data.get("boundary", "")).strip(),
            },
            "context_gaps": context_gaps({
                "scope": object_scope,
                "conditions": str(data.get("conditions", "")).strip(),
                "relations": str(data.get("relations", "")).strip(),
                "transformations": str(data.get("transformations", "")).strip(),
                "history": str(data.get("history", "")).strip(),
                "scale": str(data.get("scale", "")).strip(),
                "measurement": method or reason,
                "boundary": str(data.get("boundary", "")).strip(),
            }),
            "relations": str(data.get("relations", "")).strip(),
            "transformations": str(data.get("transformations", "")).strip(),
            "history": str(data.get("history", "")).strip(),
            "scale": str(data.get("scale", "")).strip(),
            "boundary": str(data.get("boundary", "")).strip(),
            "uncertainty": str(data.get("uncertainty", "")).strip(),
            "numerator": numerator,
            "denominator": denominator,
            "target_or_comparator": str(data.get("target_or_comparator", "")).strip(),
            "target_basis": str(data.get("target_basis", "")).strip(),
            "dependency_group": dependency_group,
            "source_id": source_id,
            "source_sha256": source.get("blob_sha256") if source else None,
            "notes": str(data.get("notes", "")).strip(),
        }
        if payload["target_or_comparator"] and not payload["target_basis"]:
            raise DomainError("target_basis is required when a target/comparator is supplied")
        return self.store.append("SCALAR_MEASUREMENT_RECORDED", payload)

    def record_contradiction(self, claim_a: str, claim_b: str, description: str) -> dict[str, Any]:
        idx = _index(self.store.events())
        if claim_a == claim_b or claim_a not in idx["claims"] or claim_b not in idx["claims"]:
            raise DomainError("two distinct existing claims are required")
        p = {"relation_id": "REL-" + __import__("uuid").uuid4().hex[:12], "claim_a": claim_a,
             "claim_b": claim_b, "relation": "contradicts", "description": description.strip(),
             "resolution": "PRESERVED_UNRESOLVED"}
        return self.store.append("CONTRADICTION_RECORDED", p)

    def audit(self) -> dict[str, Any]:
        idx = _index(self.store.events())
        items = []
        for c in idx["claims"].values():
            gaps = context_gaps(c.get("context", {}))
            if not c.get("evidence"):
                gaps.append("evidence_link")
            items.append({"claim_id": c["claim_id"], "branch_id": c["branch_id"], "gaps": gaps,
                          "status": "CONTEXT_RECORDED" if not gaps else "ISOLATION_RISK_OPEN"})
        # Contradictions remain intact; a mismatch in context is not silently resolved.
        relation_notes = []
        for r in idx["contradictions"]:
            a, b = idx["claims"][r["claim_a"]], idx["claims"][r["claim_b"]]
            ga, gb = context_gaps(a.get("context", {})), context_gaps(b.get("context", {}))
            relation_notes.append({"relation_id": r["relation_id"], "claim_a": r["claim_a"], "claim_b": r["claim_b"],
                                   "context_comparability": "NOT_ESTABLISHED" if ga or gb else "CONTEXT_FIELDS_RECORDED",
                                   "resolution": "PRESERVED_UNRESOLVED"})
        return {"principle": AXIOMS["isolation_error"], "claims": items, "contradictions": relation_notes,
                "note": "Audit выявляет зарегистрированные пробелы контекста; отсутствие пробелов не доказывает истину или полноту реальности."}


    def create_hypothesis(self, claim_id: str, domain: str = "", assumptions: dict[str, Any] | None = None) -> dict[str, Any]:
        idx = _index(self.store.events())
        if claim_id not in idx["claims"]:
            raise DomainError("hypothesis claim does not exist")
        claim = idx["claims"][claim_id]
        if claim["kind"] != "hypothesis":
            raise DomainError("source claim must have kind=hypothesis")
        if any(v.get("claim_id") == claim_id for versions in idx["hypotheses"].values() for v in versions):
            raise DomainError("this claim already has a hypothesis identity")
        import uuid
        hid = "HYP-" + uuid.uuid4().hex[:12]
        body = {"hypothesis_id": hid, "claim_id": claim_id, "version": 1,
                "statement": claim["statement"], "domain": domain.strip(), "assumptions": assumptions or {}}
        body["model_hash"] = sha256(canonical_json(body))
        return self.store.append("HYPOTHESIS_VERSION_CREATED", body)

    def revise_hypothesis(self, hypothesis_id: str, previous_model_hash: str, statement: str,
                          domain: str | None = None, assumptions: dict[str, Any] | None = None) -> dict[str, Any]:
        idx = _index(self.store.events())
        versions = idx["hypotheses"].get(hypothesis_id, [])
        if not versions:
            raise DomainError("hypothesis does not exist")
        previous = versions[-1]
        if previous["model_hash"] != previous_model_hash:
            raise DomainError("revision base is not the latest immutable hypothesis version")
        if not statement.strip():
            raise DomainError("revised hypothesis statement is required")
        body = {"hypothesis_id": hypothesis_id, "claim_id": previous["claim_id"],
                "version": previous["version"] + 1, "statement": statement.strip(),
                "domain": previous.get("domain", "") if domain is None else domain.strip(),
                "assumptions": previous.get("assumptions", {}) if assumptions is None else assumptions}
        body["model_hash"] = sha256(canonical_json(body))
        return self.store.append("HYPOTHESIS_VERSION_CREATED", body)

    def create_test(self, hypothesis_id: str, model_hash: str, title: str, description: str,
                    expected_outcome: str, method: str, cost: float | None = None) -> dict[str, Any]:
        idx = _index(self.store.events())
        version = next((v for v in idx["hypotheses"].get(hypothesis_id, []) if v["model_hash"] == model_hash), None)
        if version is None:
            raise DomainError("test must reference an existing immutable hypothesis version")
        if not title.strip() or not method.strip():
            raise DomainError("test title and method are required")
        if expected_outcome not in {"yes", "no", "unknown"}:
            raise DomainError("expected_outcome must be yes/no/unknown")
        if cost not in (None, "") and (not isinstance(cost, (int, float)) or cost < 0):
            raise DomainError("cost must be nonnegative")
        import uuid
        body = {"test_id": "TST-" + uuid.uuid4().hex[:12], "hypothesis_id": hypothesis_id,
                "hypothesis_model_hash": model_hash, "title": title.strip(), "description": description.strip(),
                "expected_outcome": expected_outcome, "method": method.strip(), "cost": cost}
        body["test_hash"] = sha256(canonical_json(body))
        return self.store.append("TEST_VERSION_CREATED", body)

    def record_observation(self, test_id: str, test_hash: str, outcome: str, source_id: str | None,
                           dependency_group: str, method: str, conditions: str = "") -> dict[str, Any]:
        idx = _index(self.store.events())
        test = idx["tests"].get(test_id)
        if test is None or test["test_hash"] != test_hash:
            raise DomainError("observation must reference the exact immutable test version")
        if outcome not in {"yes", "no", "inconclusive", "missing", "invalid", "not_run"}:
            raise DomainError("unsupported observation outcome")
        if outcome in {"yes", "no"}:
            if not source_id or source_id not in idx["sources"]:
                raise DomainError("yes/no observation requires an existing captured source")
        elif source_id and source_id not in idx["sources"]:
            raise DomainError("source does not exist")
        if not dependency_group.strip() or not method.strip():
            raise DomainError("dependency_group and observation method are required")
        body = {"observation_id": "OBS-" + __import__("uuid").uuid4().hex[:12],
                "test_id": test_id, "test_hash": test_hash,
                "hypothesis_id": test["hypothesis_id"], "hypothesis_model_hash": test["hypothesis_model_hash"],
                "outcome": outcome, "source_id": source_id,
                "source_sha256": idx["sources"][source_id]["blob_sha256"] if source_id else None,
                "dependency_group": dependency_group.strip(), "method": method.strip(), "conditions": conditions.strip()}
        return self.store.append("OBSERVATION_RECORDED", body)

    @staticmethod
    def hypothesis_reports(idx: dict[str, Any]) -> list[dict[str, Any]]:
        reports = []
        for hid, versions in idx["hypotheses"].items():
            latest = versions[-1]
            version_reports = []
            for version in versions:
                vtests = [t for t in idx["tests"].values() if t["hypothesis_id"] == hid and t["hypothesis_model_hash"] == version["model_hash"]]
                observations = []
                for test in vtests:
                    for obs in test["observations"]:
                        if obs["test_hash"] != test["test_hash"]:
                            continue
                        expected, actual = test["expected_outcome"], obs["outcome"]
                        if actual not in {"yes", "no"}:
                            comparison = "NO_COMPARABLE_OBSERVATION"
                        elif expected == "unknown":
                            comparison = "NO_PREDICTION"
                        elif expected == actual:
                            comparison = "OBSERVATION_MATCHES_TEST_PREDICTION"
                        else:
                            comparison = "OBSERVATION_CONFLICTS_WITH_TEST_PREDICTION"
                        observations.append({"test_id": test["test_id"], "observation_id": obs["observation_id"],
                                             "expected": expected, "actual": actual, "comparison": comparison,
                                             "dependency_group": obs["dependency_group"]})
                groups = [o["dependency_group"] for o in observations if o["actual"] in {"yes", "no"}]
                repeated = sorted({g for g in groups if groups.count(g) > 1})
                version_reports.append({"model_hash": version["model_hash"], "version": version["version"],
                                        "statement": version["statement"], "tests": vtests,
                                        "observations": observations, "repeated_dependency_groups": repeated})
            reports.append({"hypothesis_id": hid, "latest_version": latest["version"],
                             "latest_model_hash": latest["model_hash"], "versions": version_reports})
        return reports

    def create_sampling_plan(self, data: dict[str, Any]) -> dict[str, Any]:
        required = ("population", "sampling_frame", "unit", "method", "estimand", "outcome")
        missing = [k for k in required if not str(data.get(k, "")).strip()]
        if missing:
            raise DomainError("sampling plan missing: " + ", ".join(missing))
        methods = {"census", "simple_random", "stratified", "cluster", "systematic", "convenience", "purposive", "case_control", "panel", "sequential"}
        estimands = {"mean", "proportion", "variance", "median", "quantile", "rate", "regression_parameter", "treatment_effect", "time_to_event", "network_parameter", "distribution", "other"}
        if data["method"] not in methods:
            raise DomainError("unknown sampling method")
        if data["estimand"] not in estimands:
            raise DomainError("unknown estimand")
        size = data.get("planned_n")
        if size not in (None, "") and (not isinstance(size, int) or size <= 0):
            raise DomainError("planned_n must be a positive integer")
        p = {**data, "sampling_plan_id": "SMP-" + __import__("uuid").uuid4().hex[:12],
             "representativeness_status": "NOT_ESTABLISHED_BY_METHOD_NAME_ALONE"}
        if p["method"] == "convenience":
            p["bias_warning"] = "Доступность участников не доказывает репрезентативность; описать механизм отбора и ограничения переноса."
        if p["method"] == "systematic":
            p["bias_warning"] = "Проверить периодичность порядка списка и согласование шага отбора с этой периодичностью."
        if p["method"] == "cluster":
            p["analysis_warning"] = "Учесть внутрикластерную зависимость; обычные формулы независимой выборки могут занижать неопределённость."
        return self.store.append("SAMPLING_PLAN_CREATED", p)
