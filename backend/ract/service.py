"""Durable bounded SQLite work queue and background block formation."""
import hashlib
import json
import logging
import threading
from datetime import datetime, timezone
from uuid import uuid4

from .codecs import MAX_VALUES
from .encoder import encode_block

log = logging.getLogger(__name__)

DDL = (
    """CREATE TABLE IF NOT EXISTS ract_inbox (
       source_id INTEGER PRIMARY KEY, device_id TEXT NOT NULL, topic TEXT NOT NULL,
       received_at TEXT NOT NULL, sequence INTEGER, uptime_ms INTEGER, imu_model TEXT,
       provenance TEXT NOT NULL, payload BLOB NOT NULL, block_id TEXT)""",
    "CREATE INDEX IF NOT EXISTS ract_pending ON ract_inbox(block_id, device_id, source_id)",
    """CREATE TABLE IF NOT EXISTS ract_blocks (
       id INTEGER PRIMARY KEY, block_id TEXT NOT NULL UNIQUE, device_id TEXT NOT NULL,
       session_id TEXT NOT NULL, received_from TEXT NOT NULL, received_to TEXT NOT NULL,
       sample_count INTEGER NOT NULL, verified INTEGER NOT NULL, packet BLOB, detail TEXT NOT NULL)""",
    "CREATE INDEX IF NOT EXISTS ract_by_device ON ract_blocks(device_id, id)",
    """CREATE TABLE IF NOT EXISTS ract_streams (
       device_id TEXT PRIMARY KEY, session_id TEXT NOT NULL, sequence INTEGER, uptime_ms INTEGER,
       provenance TEXT NOT NULL)""",
)


def stage(db, source_id, message, payload, received_at):
    body = message["payload"]
    provenance = "simulated" if message["device_id"].startswith("ESP32-SIM-") else "physical"
    sequence = body.get("sequence_number", body.get("sequence"))
    uptime = body.get("uptime_ms")
    model = body.get("imu_model")
    db.execute(
        "INSERT INTO ract_inbox VALUES(?,?,?,?,?,?,?,?,?,NULL)",
        (source_id, message["device_id"], message["topic"], received_at.isoformat(timespec="microseconds"),
         sequence if type(sequence) is int and 0 <= sequence < 2**63 else None,
         uptime if type(uptime) is int and 0 <= uptime < 2**63 else None,
         model if model in ("MPU6050", "MPU6500") else None, provenance, payload),
    )


def boundary(state, row):
    if state is None:
        return True
    previous, current = state["sequence"], row["sequence"]
    up, new_up = state["uptime_ms"], row["uptime_ms"]
    if state["provenance"] != row["provenance"]:
        return True
    if previous is None or current is None or current > previous:
        return False
    if up is not None and new_up is not None:
        return new_up < up and (current <= 2 or up - new_up >= 30000)
    return current <= 1 and previous > 1


def ordered_source(row, state):
    sequence = row["sequence"]
    previous = state["sequence"] if state else None
    if sequence is None:
        order = "missing-sequence"
    elif previous is None:
        order = "first"
    elif sequence == previous:
        order = "duplicate"
    elif sequence < previous:
        order = "out-of-order"
    elif sequence > previous + 1:
        order = "gap"
    else:
        order = "in-order"
    return {"source_id": row["source_id"], "topic": row["topic"], "sequence": sequence,
            "uptime_ms": row["uptime_ms"], "imu_model": row["imu_model"],
            "provenance": row["provenance"], "received_at": row["received_at"],
            "length": len(row["payload"]), "order": order,
            "missing_before": sequence - previous - 1 if order == "gap" else 0}


class RactWorker:
    def __init__(self, store, config):
        self.store = store
        self.block_size = min(MAX_VALUES, max(1, config.ract_block_size))
        self.timeout = max(.1, config.ract_timeout)
        self.threshold = min(100, max(0, config.ract_minimum_savings))
        self.keep_raw = config.ract_retain_raw
        self.summary_lock = threading.Lock()
        self.summary_cache = {}
        self.generation = 0
        self.stop_event = threading.Event()
        self.flush_event = threading.Event()
        self.thread = threading.Thread(target=self.run, name="fieldlink-ract", daemon=True)

    def start(self):
        self.thread.start()

    def stop(self):
        self.stop_event.set()
        self.thread.join(3)

    def flush(self):
        self.flush_event.set()

    def run(self):
        while not self.stop_event.is_set():
            flush = self.flush_event.is_set()
            if flush:
                self.flush_event.clear()
            try:
                processed = 0
                while not self.stop_event.is_set() and self.process_one(flush):
                    processed += 1
                    if processed == 16:
                        if flush:
                            self.flush_event.set()
                        break
            except Exception:
                log.exception("RACT worker could not complete a batch")
            self.stop_event.wait(.25)

    def process_one(self, flush=False, now=None):
        now = now or datetime.now(timezone.utc)
        with self.store._connect() as db:
            devices = db.execute(
                "SELECT device_id, MIN(source_id) AS first FROM ract_inbox WHERE block_id IS NULL "
                "GROUP BY device_id ORDER BY first LIMIT 64"
            ).fetchall()
            job = next((candidate for device in devices
                        if (candidate := self.prepare(db, device["device_id"], flush, now))), None)
        if job is None:
            return False
        rows, sources, state = job
        device, session = rows[0]["device_id"], state["session_id"]
        block_id = hashlib.sha256(f"{device}:{session}:{rows[0]['source_id']}".encode()).hexdigest()[:32]
        packet = None
        try:
            packet, detail = encode_block(block_id, device, session, sources,
                                          [row["payload"] for row in rows],
                                          minimum_savings=self.threshold,
                                          partial=len(rows) < self.block_size)
        except (ValueError, TypeError, OverflowError, ArithmeticError) as exc:
            # Preserve evidence for failed blocks even when raw references are normally disabled.
            detail = {"metadata": {"block_id": block_id, "device_id": device, "session_id": session,
                                   "sources": sources, "sample_count": len(rows), "partial": len(rows) < self.block_size},
                      "verification": {"verified": False, "error": type(exc).__name__}}
        verified = detail["verification"]["verified"]
        with self.store._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            pending = db.execute("SELECT block_id FROM ract_inbox WHERE source_id=?", (rows[0]["source_id"],)).fetchone()
            if pending is None or pending["block_id"] is not None:
                return True
            ids = [(row["source_id"],) for row in rows]
            db.execute("INSERT INTO ract_blocks(block_id,device_id,session_id,received_from,received_to,sample_count,verified,packet,detail) VALUES(?,?,?,?,?,?,?,?,?)",
                       (block_id, device, session, sources[0]["received_at"], sources[-1]["received_at"],
                        len(rows), verified, packet, json.dumps(detail, allow_nan=False)))
            db.execute("INSERT OR REPLACE INTO ract_streams VALUES(?,?,?,?,?)",
                       (device, session, state["sequence"], state["uptime_ms"], state["provenance"]))
            if self.keep_raw or not verified:
                db.executemany("UPDATE ract_inbox SET block_id=? WHERE source_id=?",
                               ((block_id, source_id) for (source_id,) in ids))
            else:
                db.executemany("DELETE FROM ract_inbox WHERE source_id=?", ids)
        with self.summary_lock:
            self.generation += 1
            self.summary_cache.clear()
        return True

    def prepare(self, db, device, flush, now):
        pending = db.execute(
            "SELECT * FROM ract_inbox WHERE device_id=? AND block_id IS NULL ORDER BY source_id LIMIT ?",
            (device, self.block_size),
        ).fetchall()
        prior = db.execute("SELECT * FROM ract_streams WHERE device_id=?", (device,)).fetchone()
        if not pending:
            return None
        if boundary(prior, pending[0]):
            prior = None
        state = dict(prior) if prior is not None else {
            "session_id": uuid4().hex, "sequence": None, "uptime_ms": None,
            "provenance": pending[0]["provenance"],
        }
        rows, sources = [], []
        split = False
        for row in pending:
            if rows and boundary(state, row):
                split = True
                break
            info = ordered_source(row, state)
            rows.append(row)
            sources.append(info)
            if info["order"] not in ("duplicate", "out-of-order") and row["sequence"] is not None:
                state["sequence"] = row["sequence"]
                state["uptime_ms"] = row["uptime_ms"]
        aged = (now - datetime.fromisoformat(rows[0]["received_at"])).total_seconds() >= self.timeout
        if flush or split or aged or len(rows) == self.block_size:
            return rows, sources, state
        return None
