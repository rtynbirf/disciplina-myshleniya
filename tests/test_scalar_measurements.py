import tempfile
import unittest
from pathlib import Path

from thinking_engine.model import DomainError, ThinkingModel
from thinking_engine.scalars import load_registry, metric_definition_hash
from thinking_engine.store import EventStore


FULL_SCALAR_CONTEXT = {
    "conditions": "Production, client-side request boundary, exclusions documented",
    "relations": "One operation maps to one user-visible transaction",
    "transformations": "No deployment during the observation window",
    "history": "Build 2026.11.30, prior release recorded",
    "scale": "All eligible requests in the 24-hour window",
    "boundary": "Only successful authenticated API requests; health checks excluded",
}


class ScalarMeasurementTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.store = EventStore(self.home / "thinking.db")
        self.model = ThinkingModel(self.store)

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def source(self):
        return self.model.capture_source(
            "Prometheus export + query definition", "test fixture",
            "good_events=99870\ntotal_eligible_events=100000\nwindow=24h\n"
        )

    def valid_data(self, source_id):
        return {
            "metric_id": "SRE-AVAILABILITY-SLI-01",
            "object_scope": "API /v1/records, production cluster A",
            "variant": "eligible request definition v3",
            "value": 99.87,
            "unit": "%",
            "status": "MEASURED",
            "method": "100 * good eligible events / total eligible events",
            "procedure_version": "query-v3 @ commit abc123",
            "time_window": "2026-11-29T00:00Z/2026-11-30T00:00Z",
            **FULL_SCALAR_CONTEXT,
            "uncertainty": "Counting window; no confidence interval estimated",
            "numerator": 99870,
            "denominator": 100000,
            "dependency_group": "prod-cluster-A / prometheus-export-2026-11-30",
            "source_id": source_id,
            "target_or_comparator": "SLO 99.5% for this API",
            "target_basis": "Approved service SLO ADR-017",
        }

    def test_registry_is_versioned_and_all_references_resolve(self):
        registry = load_registry()
        self.assertEqual(registry["registry_version"], "0.5.0")
        self.assertEqual(len(registry["frameworks"]), 15)
        self.assertEqual(len(registry["metrics"]), 24)
        framework_ids = {f["id"] for f in registry["frameworks"]}
        metric_ids = {m["id"] for m in registry["metrics"]}
        self.assertEqual(len(metric_ids), 24)
        for metric in registry["metrics"]:
            self.assertTrue(metric["frameworks"])
            self.assertTrue(set(metric["frameworks"]).issubset(framework_ids))
            self.assertIn("practice_class", metric)
            self.assertIn("aggregation_policy", metric)
            self.assertEqual(metric["aggregation_policy"], "NO_DEFAULT_AGGREGATION")

    def test_valid_scalar_measurement_is_append_only_and_bound_to_source(self):
        src = self.source()
        data = self.valid_data(src["payload"]["source_id"])
        event = self.model.record_scalar_measurement(data)
        payload = event["payload"]
        self.assertEqual(event["kind"], "SCALAR_MEASUREMENT_RECORDED")
        self.assertEqual(payload["source_sha256"], src["payload"]["blob_sha256"])
        self.assertEqual(payload["metric_definition_sha256"], metric_definition_hash(
            next(m for m in load_registry()["metrics"] if m["id"] == data["metric_id"])
        ))
        self.assertEqual(payload["context_gaps"], [])
        self.assertEqual(self.model.state()["scalar_measurements"][0]["measurement_id"], payload["measurement_id"])
        self.assertTrue(self.store.verify()["ok"])
        exported = self.store.export_bundle()
        self.assertIn(event["event_id"], {e["event_id"] for e in exported["events"]})
        self.assertIn(src["payload"]["blob_sha256"], exported["text_blobs"])

    def test_numeric_measurement_requires_source_method_unit_and_dependency_group(self):
        base = self.valid_data(self.source()["payload"]["source_id"])
        for key in ("method", "source_id", "dependency_group", "unit"):
            data = dict(base)
            data[key] = ""
            with self.subTest(missing=key), self.assertRaises(DomainError):
                self.model.record_scalar_measurement(data)

    def test_unmeasured_status_is_not_zero_and_requires_reason(self):
        event = self.model.record_scalar_measurement({
            "metric_id": "SRE-AVAILABILITY-SLI-01",
            "object_scope": "API /v2/unknown, production",
            "status": "UNKNOWN",
            "status_reason": "Metrics endpoint was not deployed in the observation period",
        })
        self.assertIsNone(event["payload"]["value"])
        self.assertEqual(event["payload"]["status"], "UNKNOWN")
        self.assertIsNone(event["payload"]["source_sha256"])
        self.assertIn("conditions", event["payload"]["context_gaps"])
        with self.assertRaises(DomainError):
            self.model.record_scalar_measurement({
                "metric_id": "SRE-AVAILABILITY-SLI-01",
                "object_scope": "API /v2/unknown",
                "status": "NOT_TESTED",
            })

    def test_unknown_metric_and_unknown_ordinal_value_are_rejected(self):
        with self.assertRaises(DomainError):
            self.model.record_scalar_measurement({"metric_id": "MADE-UP", "object_scope": "x", "status": "UNKNOWN", "status_reason": "test"})
        with self.assertRaises(DomainError):
            self.model.record_scalar_measurement({
                "metric_id": "EVID-GRADE-01", "object_scope": "Outcome mortality",
                "value": "VERY_HIGH", "unit": "GRADE category", "status": "MEASURED",
                "method": "GRADE domain assessment", "source_id": self.source()["payload"]["source_id"],
                "dependency_group": "review-1",
            })

    def test_nan_infinity_and_declared_bounds_are_rejected(self):
        src = self.source()["payload"]["source_id"]
        base = self.valid_data(src)
        for value in (float("nan"), float("inf"), -1, 100.1):
            data = dict(base, value=value)
            with self.subTest(value=value), self.assertRaises(DomainError):
                self.model.record_scalar_measurement(data)

    def test_current_operational_practice_extensions_are_exactly_scoped(self):
        registry = load_registry()
        dora = [m for m in registry["metrics"] if m["id"].startswith("DORA-")]
        self.assertEqual(len(dora), 5)
        self.assertEqual({m["family"] for m in dora}, {"Поставка программного обеспечения"})
        slsa = next(m for m in registry["metrics"] if m["id"] == "SLSA-BUILD-LEVEL-01")
        self.assertEqual(slsa["allowed_values"], ["BUILD_L0", "BUILD_L1", "BUILD_L2", "BUILD_L3"])
        otel = next(m for m in registry["metrics"] if m["id"] == "OTEL-SEMCONV-CHECK-01")
        self.assertNotIn("NOT_TESTED", otel["allowed_values"])
        self.assertNotIn("NOT_APPLICABLE", otel["allowed_values"])

    def test_project_derived_metric_is_explicitly_labelled(self):
        registry = load_registry()
        metric = next(m for m in registry["metrics"] if m["id"] == "PROV-LINEAGE-COVERAGE-01")
        self.assertEqual(metric["definition_status"], "project_derived_from_source_practice")
        self.assertEqual(metric["formula_origin"], "project_defined_not_prescribed_by_referenced_standard")
        self.assertIn("проект", metric["title"].lower())


if __name__ == "__main__":
    unittest.main()
