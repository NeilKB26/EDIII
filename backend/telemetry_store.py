import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from .config import settings
from .ract.service import DDL, stage


class TelemetryStore:
    def __init__(self, path="data/telemetry.sqlite3"):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        with self._connect() as db:
            db.execute("CREATE TABLE IF NOT EXISTS telemetry (id INTEGER PRIMARY KEY, device_id TEXT, seq INTEGER, received_at TEXT, provenance TEXT, tier INTEGER, raw_json TEXT, decoded_json TEXT, UNIQUE(device_id, seq))")
            db.execute("CREATE TABLE IF NOT EXISTS commands (id INTEGER PRIMARY KEY, command_id TEXT UNIQUE, device_id TEXT, body_json TEXT, status TEXT, created_at TEXT, ack_json TEXT)")

            db.execute(
                "CREATE TABLE IF NOT EXISTS baseline_readings (id INTEGER PRIMARY KEY, "
                "device_id TEXT NOT NULL, topic TEXT NOT NULL, received_at TEXT NOT NULL, "
                "payload_json TEXT NOT NULL)"
            )
            db.execute(
                "CREATE INDEX IF NOT EXISTS baseline_device ON baseline_readings(device_id, id)"
            )

            for definition in DDL:
                db.execute(definition)

    def save_baseline(self, message, payload=None, received_at=None):
        with self.lock, self._connect() as db:
            inserted = db.execute(
                "INSERT INTO baseline_readings(device_id, topic, received_at, payload_json) VALUES(?,?,?,?)",
                (message["device_id"], message["topic"], message["received_at"],
                 json.dumps(message["payload"], allow_nan=False)),
            )
            if payload is not None:
                stage(db, inserted.lastrowid, message, payload, received_at or datetime.now(timezone.utc))

    def baseline_history(self, device_id, limit, before_id):
        with self._connect() as db:
            rows = db.execute(
                "SELECT * FROM baseline_readings WHERE (? IS NULL OR device_id = ?) "
                "AND id < ? ORDER BY id DESC LIMIT ?",
                (device_id, device_id, before_id or 2**63 - 1, limit),
            ).fetchall()
        return [{"id": row["id"], "device_id": row["device_id"], "topic": row["topic"],
                 "received_at": row["received_at"], "payload": json.loads(row["payload_json"])}
                for row in rows]

    @contextmanager
    def _connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def save(self, packet, received_at, decoded):
        with self.lock, self._connect() as db:
            db.execute("INSERT INTO telemetry(device_id,seq,received_at,provenance,tier,raw_json,decoded_json) VALUES(?,?,?,?,?,?,?)", (packet["device_id"], packet["seq"], received_at, packet["provenance"], packet["tier"], json.dumps(packet), json.dumps(decoded)))

    def recent(self, limit=100):
        with self._connect() as db:
            return [dict(row) for row in db.execute("SELECT * FROM telemetry ORDER BY id DESC LIMIT ?", (min(max(int(limit), 1), 1000),))]

    def export_csv(self):
        import csv, io
        out = io.StringIO(); writer = csv.writer(out)
        writer.writerow(["device_id", "seq", "received_at", "provenance", "tier", "raw_json", "decoded_json"])
        for row in self.recent(1000): writer.writerow([row[k] for k in ("device_id", "seq", "received_at", "provenance", "tier", "raw_json", "decoded_json")])
        return out.getvalue()


store = TelemetryStore(settings.telemetry_db)
