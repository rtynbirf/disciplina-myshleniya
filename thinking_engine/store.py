from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ZERO_HASH = "0" * 64


def canonical_json(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class IntegrityError(RuntimeError):
    pass


class EventStore:
    """SQLite-backed append-only event journal and content-addressed source store.

    This prototype detects accidental/partial tampering. It does NOT protect against
    an attacker who can rewrite the complete database and recompute every hash.
    Export/anchor the head hash outside this database for stronger evidence.
    """
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self.conn = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA synchronous=FULL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.executescript("""
        CREATE TABLE IF NOT EXISTS events (
            seq INTEGER PRIMARY KEY,
            event_id TEXT NOT NULL UNIQUE,
            timestamp TEXT NOT NULL,
            kind TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            prev_hash TEXT NOT NULL,
            event_hash TEXT NOT NULL UNIQUE
        );
        CREATE TABLE IF NOT EXISTS blobs (
            sha256 TEXT PRIMARY KEY,
            content BLOB NOT NULL,
            size INTEGER NOT NULL,
            created_event_id TEXT
        );
        CREATE TABLE IF NOT EXISTS meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        CREATE TRIGGER IF NOT EXISTS events_no_update
        BEFORE UPDATE ON events BEGIN SELECT RAISE(ABORT, 'event journal is append-only'); END;
        CREATE TRIGGER IF NOT EXISTS events_no_delete
        BEFORE DELETE ON events BEGIN SELECT RAISE(ABORT, 'event journal is append-only'); END;
        CREATE TRIGGER IF NOT EXISTS blobs_no_update
        BEFORE UPDATE ON blobs BEGIN SELECT RAISE(ABORT, 'source blobs are immutable'); END;
        CREATE TRIGGER IF NOT EXISTS blobs_no_delete
        BEFORE DELETE ON blobs BEGIN SELECT RAISE(ABORT, 'source blobs are immutable'); END;
        """)

    def close(self) -> None:
        self.conn.close()

    def _head(self) -> tuple[int, str]:
        row = self.conn.execute("SELECT seq,event_hash FROM events ORDER BY seq DESC LIMIT 1").fetchone()
        return (int(row["seq"]), str(row["event_hash"])) if row else (0, ZERO_HASH)

    def append(self, kind: str, payload: dict[str, Any], *, blob: bytes | None = None) -> dict[str, Any]:
        if not kind or not isinstance(payload, dict):
            raise ValueError("kind and object payload are required")
        now = datetime.now(timezone.utc).isoformat(timespec="microseconds")
        event_id = str(uuid.uuid4())
        with self._lock:
            self.conn.execute("BEGIN IMMEDIATE")
            try:
                seq, prev_hash = self._head()
                if blob is not None:
                    blob_hash = sha256(blob)
                    self.conn.execute(
                        "INSERT OR IGNORE INTO blobs(sha256,content,size,created_event_id) VALUES(?,?,?,?)",
                        (blob_hash, sqlite3.Binary(blob), len(blob), event_id),
                    )
                    payload = dict(payload)
                    payload["blob_sha256"] = blob_hash
                    payload["blob_size"] = len(blob)
                body = {
                    "seq": seq + 1,
                    "event_id": event_id,
                    "timestamp": now,
                    "kind": kind,
                    "payload": payload,
                    "prev_hash": prev_hash,
                }
                event_hash = sha256(canonical_json(body))
                self.conn.execute(
                    "INSERT INTO events(seq,event_id,timestamp,kind,payload_json,prev_hash,event_hash) VALUES(?,?,?,?,?,?,?)",
                    (seq + 1, event_id, now, kind, json.dumps(payload, ensure_ascii=False, sort_keys=True), prev_hash, event_hash),
                )
                self.conn.execute("COMMIT")
                return {**body, "hash": event_hash}
            except Exception:
                self.conn.execute("ROLLBACK")
                raise

    def events(self) -> list[dict[str, Any]]:
        rows = self.conn.execute("SELECT * FROM events ORDER BY seq").fetchall()
        return [{
            "seq": r["seq"], "event_id": r["event_id"], "timestamp": r["timestamp"],
            "kind": r["kind"], "payload": json.loads(r["payload_json"]),
            "prev_hash": r["prev_hash"], "hash": r["event_hash"],
        } for r in rows]

    def get_blob(self, blob_hash: str) -> bytes:
        if len(blob_hash) != 64 or any(c not in "0123456789abcdef" for c in blob_hash):
            raise IntegrityError("not a canonical SHA-256 digest")
        row = self.conn.execute("SELECT content FROM blobs WHERE sha256=?", (blob_hash,)).fetchone()
        if row is None:
            raise IntegrityError("source blob not found")
        data = bytes(row["content"])
        if sha256(data) != blob_hash:
            raise IntegrityError("source blob hash mismatch")
        return data

    def verify(self, verify_blobs: bool = True) -> dict[str, Any]:
        prev = ZERO_HASH
        try:
            rows = self.events()
        except Exception as exc:
            return {"ok": False, "at": None, "reason": "LEDGER_PARSE_ERROR", "detail": str(exc)}
        for expected_seq, row in enumerate(rows, 1):
            if row["seq"] != expected_seq:
                return {"ok": False, "at": expected_seq, "reason": "SEQUENCE_GAP"}
            if row["prev_hash"] != prev:
                return {"ok": False, "at": expected_seq, "reason": "PREVIOUS_HASH_MISMATCH"}
            body = {k: row[k] for k in ("seq", "event_id", "timestamp", "kind", "payload", "prev_hash")}
            if sha256(canonical_json(body)) != row["hash"]:
                return {"ok": False, "at": expected_seq, "reason": "EVENT_HASH_MISMATCH"}
            if verify_blobs and row["kind"] == "SOURCE_CAPTURE":
                try:
                    self.get_blob(row["payload"]["blob_sha256"])
                except Exception as exc:
                    return {"ok": False, "at": expected_seq, "reason": "BLOB_INVALID", "detail": str(exc)}
            prev = row["hash"]
        return {"ok": True, "events": len(rows), "head": prev}

    def export_bundle(self) -> dict[str, Any]:
        rows = self.events()
        blobs = {}
        for e in rows:
            if e["kind"] == "SOURCE_CAPTURE":
                h = e["payload"]["blob_sha256"]
                blobs[h] = self.get_blob(h).decode("utf-8", errors="replace")
        check = self.verify()
        return {"format": "DT-EVIDENCE-BUNDLE/1", "exported_at": datetime.now(timezone.utc).isoformat(),
                "verification": check, "events": rows, "text_blobs": blobs}
