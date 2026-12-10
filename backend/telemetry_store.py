import json
import sqlite3
import threading
from pathlib import Path


class TelemetryStore:
    def __init__(self, path="data/telemetry.sqlite3"):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        with self._connect() as db:
            db.execute("CREATE TABLE IF NOT EXISTS telemetry (id INTEGER PRIMARY KEY, device_id TEXT, seq INTEGER, received_at TEXT, provenance TEXT, tier INTEGER, raw_json TEXT, decoded_json TEXT, UNIQUE(device_id, seq))")
            db.execute("CREATE TABLE IF NOT EXISTS commands (id INTEGER PRIMARY KEY, command_id TEXT UNIQUE, device_id TEXT, body_json TEXT, status TEXT, created_at TEXT, ack_json TEXT)")

    def _connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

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


store = TelemetryStore()
