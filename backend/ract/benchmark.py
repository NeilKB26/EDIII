"""Reproducible synthetic benchmark and public packet vector."""
import argparse
import json
import random
import statistics
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .encoder import encode_block
from .packet import CHANNELS, SCHEMA, decimal_text, reconstruct


def dataset(kind, count):
    rng = random.Random(1931)
    origin = datetime(2026, 1, 1, tzinfo=timezone.utc)
    for i in range(count):
        if kind == "stationary":
            motion = [rng.randint(-2, 2), 0, 9807, 0, 0, 0]
        elif kind == "smooth":
            motion = [i * 12, i * i, 9807, i * -5, i * 4, i * 2]
        elif kind == "repeated":
            motion = [i // 8] * 6
        elif kind in ("random", "incompressible"):
            bound = 10**16 if kind == "incompressible" else 100000
            motion = [rng.randrange(-bound, bound) for _ in CHANNELS]
        else:
            motion = [(1 if i % 2 else -1) * rng.randrange(1, 12000) for _ in CHANNELS]
        if kind == "missing" and i % 4 == 0:
            motion = [None] * 6
        sequence = i + 1 + (i // 4 if kind == "missing" else 0)
        body = {"schema": "fieldlink.baseline.v1", "simulated": True, "device_id": "SYNTHETIC",
                "sequence_number": sequence, "uptime_ms": i * 100,
                "sensors": {"imu": motion[0] is not None, "ina219": False},
                "usb_input_voltage_v": None, "usb_input_current_ma": None,
                "usb_input_power_w": None, "firmware_version": "benchmark", "wifi_rssi_dbm": None,
                **dict(zip(CHANNELS, motion))}
        raw = json.dumps(body, separators=(",", ":")).encode()
        previous = sequence - 2 if i and kind == "missing" and i % 4 == 0 else sequence - 1
        yield {"source_id": i + 1, "topic": "devices/SYNTHETIC/telemetry",
               "sequence": sequence, "uptime_ms": i * 100,
               "received_at": (origin + timedelta(milliseconds=i*100)).isoformat(),
               "length": len(raw), "imu_model": None, "provenance": "synthetic",
               "order": "first" if not i else "gap" if previous != sequence-1 else "in-order",
               "missing_before": sequence-previous-1 if i else 0}, raw


def run_benchmark(runs=7, vector_dir=None):
    output = []
    for kind in ("stationary", "smooth", "high-variation", "repeated", "random",
                 "incompressible", "partial", "missing"):
        sources, messages = zip(*dataset(kind, 5 if kind == "partial" else 32))
        results = [encode_block(kind, "SYNTHETIC", "benchmark", list(sources), messages,
                                partial=kind == "partial") for _ in range(runs)]
        packet, detail = results[-1]
        if not all(row["verification"]["verified"] for _, row in results):
            raise ValueError(f"Benchmark verification failed for {kind}")
        def timing(key):
            values = [row[key] for _, row in results]
            return {"median": statistics.median(values), "min": min(values), "max": max(values)}
        output.append({"dataset": kind, "provenance": "SYNTHETIC", "runs": runs,
                       "samples": len(sources), "archive": detail["archive_bytes"],
                       "numeric": detail["numeric_bytes"], "raw_packet_bytes": detail["raw_packet_bytes"],
                       "packet_bytes": len(packet), "metadata_bytes": detail["metadata_bytes"],
                       "savings_percent": 100 * (1 - len(packet) / detail["raw_packet_bytes"]),
                       "ratio": detail["raw_packet_bytes"] / len(packet),
                       "encode_us": timing("encode_us"), "decode_us": timing("decode_us"),
                       "verified": detail["verification"]["verified"],
                       "channels": {name: {"codec": metric["codec"], "entropy": metric["delta_entropy_bits"]}
                                    for name, metric in detail["channel_metrics"].items()}})
        if vector_dir and kind == "partial":
            vector_dir.mkdir(parents=True, exist_ok=True)
            (vector_dir / "synthetic-partial.ract").write_bytes(packet)
            meta, original, channels = reconstruct(packet)
            vector = {"schema": SCHEMA, "metadata": meta,
                      "mqtt_payload_utf8": [msg.decode() for msg in original],
                      "numeric": {key: [decimal_text(value) for value in series] for key, series in channels.items()}}
            (vector_dir / "synthetic-partial-decoded.json").write_text(json.dumps(vector, indent=2), encoding="utf-8")
    return output


def historical_numeric(path, device_id, runs=7):
    """Benchmark only the retained JSON projection of historical physical motion."""
    with sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True) as db:
        rows = db.execute(
            "SELECT id, topic, received_at, payload_json FROM baseline_readings WHERE device_id=? "
            "ORDER BY id DESC LIMIT 2000", (device_id,),
        ).fetchall()
    window = []
    for row_id, topic, received_at, payload in reversed(rows):
        body = json.loads(payload)
        if body.get("schema") != "fieldlink.baseline.v1" or body.get("simulated") is not False:
            continue
        if not all(type(body.get(name)) in (int, float) for name in CHANNELS):
            continue
        sequence, uptime = body["sequence_number"], body["uptime_ms"]
        if window and (sequence != window[-1][0]["sequence"] + 1 or uptime <= window[-1][0]["uptime_ms"]):
            window.clear()
        message = payload.encode("utf-8")
        window.append(({"source_id": row_id, "topic": topic, "sequence": sequence, "uptime_ms": uptime,
                        "received_at": received_at, "length": len(message), "imu_model": body.get("imu_model"),
                        "provenance": "historical-physical-projection", "order": "in-order", "missing_before": 0}, message))
        window = window[-32:]
    if not window:
        raise ValueError("No eligible historical physical motion samples")
    sources, messages = zip(*window)
    encoded = [encode_block("study", device_id, "historical", list(sources), messages,
                            partial=len(sources) < 32)[1] for _ in range(runs)]
    result = encoded[-1]
    return {"scope": "historical physical numeric projection only",
            "source": "Stored JSON projection; original wire bytes are unavailable for these rows",
            "frames": len(sources), "runs": runs,
            "numeric_bytes": result["numeric_bytes"],
            "numeric_verified": all(row["verification"]["numeric_exact"] for row in encoded),
            "channels": {name: {"codec": metric["codec"], "raw": metric["source_bytes"],
                                "encoded": metric["encoded_bytes"], "entropy": metric["delta_entropy_bits"]}
                         for name, metric in result["channel_metrics"].items()}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=7, choices=range(1, 101), metavar="1..100")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--vectors", type=Path)
    parser.add_argument('--historical-db', type=Path)
    parser.add_argument('--device', default='ESP32-001')
    args = parser.parse_args()
    measured = historical_numeric(args.historical_db, args.device, args.runs) if args.historical_db else run_benchmark(args.runs, args.vectors)
    result = json.dumps(measured, indent=2)
    if args.output:
        args.output.write_text(result + "\n", encoding="utf-8")
    else:
        print(result)
