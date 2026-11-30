from __future__ import annotations
import argparse, json, mimetypes, os, sys, zipfile, io
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
from .store import EventStore
from .model import ThinkingModel, DomainError
from .matrix import merged_matrix, audit_matrix
from .device import DeviceLayer
from .automaton import DeviceAutomaton, export_law, table_report

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "prototype" / "assets"

class Handler(BaseHTTPRequestHandler):
    server_version = "ThinkingEngine/0.6.0-automaton"

    def _host_allowed(self):
        host = (self.headers.get("Host") or "").lower()
        allowed = {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}", f"[::1]:{self.server.server_port}"}
        if host not in allowed:
            self._json({"error": "Host header rejected; local prototype accepts loopback hostnames only"}, 403)
            return False
        origin = self.headers.get("Origin")
        if origin:
            allowed_origins = {f"http://127.0.0.1:{self.server.server_port}", f"http://localhost:{self.server.server_port}", f"http://[::1]:{self.server.server_port}"}
            if origin not in allowed_origins:
                self._json({"error": "cross-origin request rejected"}, 403)
                return False
        return True

    def _json(self, data, status=200):
        raw = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(status); self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw))); self.send_header("Cache-Control", "no-store")
        self.end_headers(); self.wfile.write(raw)

    def _read_json(self):
        length = int(self.headers.get("Content-Length", "0"))
        if length > 5_000_000: raise DomainError("request too large (max 5 MB)")
        data = self.rfile.read(length)
        try: return json.loads(data or b"{}")
        except Exception as exc: raise DomainError(f"invalid JSON: {exc}")

    def do_GET(self):
        if not self._host_allowed(): return
        path = urlparse(self.path).path
        try:
            if path == "/": return self._file(ASSETS / "index.html")
            if path.startswith("/assets/"): return self._file(ASSETS / path.split("/assets/",1)[1])
            if path == "/api/state": return self._json(self.app.model.state())
            if path == "/api/matrix": return self._json({"items": merged_matrix(), "audit": audit_matrix()})
            if path == "/api/scalar-metrics": return self._json(self.app.model.scalar_registry())
            if path == "/api/audit": return self._json(self.app.model.audit())
            if path == "/api/device": return self._json(self.app.device.overview())
            if path == "/api/automaton": return self._json({"head": self.app.automaton.head(), "table": table_report()})
            if path == "/api/automaton/law": return self._json(export_law())
            if path == "/api/events": return self._json({"events": self.app.store.events()})
            if path == "/api/verify": return self._json(self.app.store.verify())
            if path == "/api/export.zip": return self._export_zip()
            self._json({"error": "not found"}, 404)
        except Exception as exc: self._json({"error": str(exc)}, 500)

    def _file(self, path: Path):
        if not path.resolve().is_relative_to(ASSETS.resolve()): return self._json({"error":"not found"},404)
        if not path.is_file(): return self._json({"error":"not found"},404)
        raw = path.read_bytes(); ctype = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript",): ctype += "; charset=utf-8"
        self.send_response(200); self.send_header("Content-Type",ctype); self.send_header("Content-Length",str(len(raw)))
        self.send_header("X-Content-Type-Options","nosniff")
        if path.suffix == ".html": self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
        self.end_headers(); self.wfile.write(raw)

    def do_POST(self):
        if not self._host_allowed(): return
        path = urlparse(self.path).path
        try:
            d = self._read_json(); m = self.app.model
            if path == "/api/forks":
                e = m.create_fork(d.get("name",""),d.get("description",""),d.get("parent_id","PID1")); return self._json(e,201)
            if path == "/api/claims":
                e = m.create_claim(d.get("branch_id","PID1"),d.get("statement",""),d.get("kind","hypothesis"),d.get("context",{}),d.get("status","UNASSESSED")); return self._json(e,201)
            if path == "/api/sources":
                e = m.capture_source(d.get("name",""),d.get("source_label","user supplied"),d.get("content",""),d.get("context",{})); return self._json(e,201)
            if path == "/api/evidence":
                e = m.link_evidence(d.get("claim_id",""),d.get("source_id",""),d.get("relation","records"),d.get("dependency_group",""),d.get("method",""),d.get("conditions","")); return self._json(e,201)
            if path == "/api/contradictions":
                e = m.record_contradiction(d.get("claim_a",""),d.get("claim_b",""),d.get("description","")); return self._json(e,201)
            if path == "/api/sampling-plans":
                e = m.create_sampling_plan(d); return self._json(e,201)
            if path == "/api/scalar-measurements":
                e = m.record_scalar_measurement(d); return self._json(e,201)
            if path == "/api/hypotheses":
                e = m.create_hypothesis(d.get("claim_id",""),d.get("domain",""),d.get("assumptions",{})); return self._json(e,201)
            if path == "/api/hypotheses/revise":
                e = m.revise_hypothesis(d.get("hypothesis_id",""),d.get("previous_model_hash",""),d.get("statement",""),d.get("domain"),d.get("assumptions")); return self._json(e,201)
            if path == "/api/tests":
                e = m.create_test(d.get("hypothesis_id",""),d.get("model_hash",""),d.get("title",""),d.get("description",""),d.get("expected_outcome","unknown"),d.get("method",""),d.get("cost")); return self._json(e,201)
            if path == "/api/observations":
                e = m.record_observation(d.get("test_id",""),d.get("test_hash",""),d.get("outcome","missing"),d.get("source_id"),d.get("dependency_group",""),d.get("method",""),d.get("conditions","")); return self._json(e,201)
            dv = self.app.device
            if path == "/api/device/carrier": return self._json(dv.declare_carrier(d.get("carrier",""),d.get("source",""),d.get("dependency_group","")),201)
            if path == "/api/device/contest": return self._json(dv.create_contest(d.get("name",""),d.get("hypothesis_ids",[]),d.get("branch_id","PID1")),201)
            if path == "/api/device/member": return self._json(dv.member(d.get("contest_id",""),d.get("hypothesis_id",""),d.get("action",""),d.get("reason","")),201)
            if path == "/api/device/discriminator": return self._json(dv.create_discriminator(d.get("contest_id",""),d.get("title",""),d.get("carrier",""),d.get("check",""),d.get("predictions",{}),d.get("cost",1)),201)
            av = self.app.automaton
            if path == "/api/device/step": return self._json(av.step(d.get("contest_id","")))
            if path == "/api/device/attempt": return self._json(av.attempt_op(d.get("op",""), d.get("contest_id")))
            if path == "/api/device/pump": return self._json({"carriers": dv.pump()})
            self._json({"error":"not found"},404)
        except DomainError as exc: self._json({"error":str(exc)},400)
        except Exception as exc: self._json({"error":str(exc)},500)

    def _export_zip(self):
        bundle = self.app.store.export_bundle()
        bio = io.BytesIO()
        with zipfile.ZipFile(bio,"w",zipfile.ZIP_DEFLATED) as z:
            z.writestr("events.json",json.dumps(bundle,ensure_ascii=False,indent=2))
            z.writestr("HEAD.sha256",str(bundle["verification"].get("head",""))+"\n")
            z.writestr("NOTICE.txt","Head hash is not an external signature. Store it separately to detect full-database rewrite.\n")
        raw=bio.getvalue(); self.send_response(200); self.send_header("Content-Type","application/zip")
        self.send_header("Content-Disposition","attachment; filename=thinking-evidence-export.zip")
        self.send_header("Content-Length",str(len(raw))); self.end_headers(); self.wfile.write(raw)

    def log_message(self, fmt, *args):
        print("[http]",fmt % args)

class App:
    def __init__(self, home):
        self.store = EventStore(Path(home)/"thinking.db")
        self.model = ThinkingModel(self.store)
        self.device = DeviceLayer(self.model)
        self.automaton = DeviceAutomaton(self.device)


def main(argv=None):
    p=argparse.ArgumentParser(description="Дисциплина мышления — локальный прототип")
    p.add_argument("--home",default="./data/runtime",help="каталог хранения состояния")
    p.add_argument("--host",default="127.0.0.1",help="по умолчанию только localhost")
    p.add_argument("--port",type=int,default=8765)
    a=p.parse_args(argv)
    if a.host not in ("127.0.0.1","localhost","::1"):
        p.error("prototype binds to localhost only; remote exposure is intentionally disabled")
    handler=Handler; handler.app=App(a.home)
    server=ThreadingHTTPServer((a.host,a.port),handler)
    print(f"Дисциплина мышления v0.6.0 (ДМ-автомат): http://{a.host}:{a.port}")
    print(f"Хранилище: {Path(a.home).resolve()}/thinking.db")
    try: server.serve_forever()
    except KeyboardInterrupt: print("\nОстановка")
    finally: server.server_close(); handler.app.store.close()

if __name__ == "__main__": main()
