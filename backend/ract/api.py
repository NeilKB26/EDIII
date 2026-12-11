"""Read-only reconstruction endpoints and a local partial-block flush."""
import base64
import csv
import io
import json
import time
from datetime import datetime, timezone
from pathlib import Path as FilePath
from typing import Literal

from fastapi import APIRouter, HTTPException, Path, Query, Request, Response
from fastapi.responses import FileResponse

from ..device_manager import DeviceManager
from .codecs import CODECS
from .packet import CHANNELS, decimal_text, frame, reconstruct, source_values, verify

router = APIRouter(prefix="/api/ract")
BlockId = Path(pattern=r"^[0-9a-f]{32}$")
DOCS = FilePath(__file__).resolve().parents[2] / "docs"


@router.get("/protocol")
def protocol():
    return FileResponse(DOCS / "ract-packet-spec.md", media_type="text/plain; charset=utf-8",
                        filename="fieldlink-ract-packet-spec.md")


@router.get("/benchmarks")
def benchmarks():
    path = DOCS / "ract-benchmark-results.json"
    if not path.is_file():
        raise HTTPException(404, "No benchmark artifact is available")
    return FileResponse(path, media_type="application/json")


def data_store(request):
    return request.app.state.ract_worker.store


def filters(device_id, session_id, since, until, codec=None, verified=None, result=None):
    clauses, params = [], []
    if device_id is not None and not DeviceManager.valid_device_id(device_id):
        raise HTTPException(400, "Invalid device ID")
    if since and until and stamp(since) > stamp(until):
        raise HTTPException(400, "Date range is reversed")
    for column, operator, value in (
        ("device_id", "=", device_id), ("session_id", "=", session_id),
        ("received_to", ">=", stamp(since) if since else None),
        ("received_from", "<=", stamp(until) if until else None),
        ("verified", "=", verified),
    ):
        if value is not None:
            clauses.append(f"ract_blocks.{column} {operator} ?")
            params.append(value)
    if codec is not None:
        if codec not in CODECS:
            raise HTTPException(400, "Unknown codec")
        clauses.append("EXISTS (SELECT 1 FROM json_each(detail, '$.channel_metrics') AS channel "
                       "WHERE json_extract(channel.value, '$.codec') = ?)")
        params.append(codec)
    if result is not None:
        operator = "<" if result == "smaller" else ">="
        clauses.append(f"json_extract(detail, '$.packet_bytes') {operator} json_extract(detail, '$.raw_packet_bytes')")
    return (" AND ".join(clauses) if clauses else "1"), params


def stamp(value):
    return (value if value.tzinfo else value.replace(tzinfo=timezone.utc)).astimezone(timezone.utc).isoformat(timespec="microseconds")


@router.get("/summary")
def summary(request: Request, device_id: str | None = None, session_id: str | None = None,
            since: datetime | None = None, until: datetime | None = None):
    where, params = filters(device_id, session_id, since, until)
    worker = request.app.state.ract_worker
    key = (where, tuple(params))
    now = time.monotonic()
    with worker.summary_lock:
        cached = worker.summary_cache.get(key)
        if cached and now - cached[0] < 2:
            return cached[1]
        generation = worker.generation
    with worker.store._connect() as db:
        totals = dict(db.execute(
            "SELECT COUNT(*) AS blocks, COALESCE(SUM(sample_count),0) AS samples, "
            "COALESCE(SUM(verified),0) AS verified, "
            "COALESCE(SUM(json_extract(detail,'$.raw_packet_bytes')),0) AS raw_packet_bytes, "
            "COALESCE(SUM(json_extract(detail,'$.packet_bytes')),0) AS packet_bytes, "
            "COALESCE(SUM(json_extract(detail,'$.archive_bytes.raw')),0) AS archive_raw, "
            "COALESCE(SUM(json_extract(detail,'$.archive_bytes.encoded')),0) AS archive_encoded, "
            "COALESCE(SUM(json_extract(detail,'$.numeric_bytes.raw')),0) AS numeric_raw, "
            "COALESCE(SUM(json_extract(detail,'$.numeric_bytes.encoded')),0) AS numeric_encoded "
            f"FROM ract_blocks WHERE {where}", params,
        ).fetchone())
        channels = db.execute(
            "SELECT channel.key AS channel, json_extract(channel.value,'$.codec') AS codec, "
            "COUNT(*) AS blocks, AVG(json_extract(channel.value,'$.delta_entropy_bits')) AS mean_entropy, "
            "SUM(json_extract(channel.value,'$.source_bytes')) AS raw_bytes, "
            "SUM(json_extract(channel.value,'$.encoded_bytes')) AS encoded_bytes "
            "FROM ract_blocks, json_each(detail,'$.channel_metrics') AS channel "
            f"WHERE {where} GROUP BY channel.key, codec ORDER BY channel.key, codec", params,
        ).fetchall()
        pending = db.execute(
            "SELECT COUNT(*) FROM ract_inbox WHERE block_id IS NULL AND (? IS NULL OR device_id=?)",
            (device_id, device_id),
        ).fetchone()[0]
        references = db.execute(
            "SELECT COUNT(*) FROM ract_inbox WHERE block_id IS NOT NULL AND (? IS NULL OR device_id=?)",
            (device_id, device_id),
        ).fetchone()[0]
    totals.update(failed=totals["blocks"]-totals["verified"], pending=pending, retained_references=references,
                  retain_raw_enabled=request.app.state.ract_worker.keep_raw,
                  savings_percent=(100 * (1 - totals["packet_bytes"] / totals["raw_packet_bytes"])
                                   if totals["raw_packet_bytes"] else None),
                  channels=[dict(row) for row in channels], scope="post-ingest representation")
    with worker.summary_lock:
        if generation == worker.generation:
            if len(worker.summary_cache) >= 24:
                worker.summary_cache.clear()
            worker.summary_cache[key] = (now, totals)
    return totals


@router.get("/blocks")
def blocks(request: Request, device_id: str | None = None,
           session_id: str | None = Query(None, pattern=r"^[0-9a-f]{32}$"),
           since: datetime | None = None, until: datetime | None = None,
           codec: str | None = None, verified: bool | None = None,
           result: Literal["smaller", "no-savings"] | None = None,
           before_id: int | None = Query(None, ge=1, le=2**63-1),
           limit: int = Query(30, ge=1, le=100)):
    where, params = filters(device_id, session_id, since, until, codec, verified, result)
    with data_store(request)._connect() as db:
        rows = db.execute(
            "SELECT id,block_id,device_id,session_id,received_from,received_to,sample_count,verified,"
            "json_extract(detail,'$.metadata.partial') AS partial, "
            "json_extract(detail,'$.metadata.complete_motion_frames') AS motion_frames, "
            "json_extract(detail,'$.metadata.provenance') AS provenance, "
            "json_extract(detail,'$.metadata.imu_model') AS imu_model, "
            "json_extract(detail,'$.archive_bytes') AS archive_bytes, "
            "json_extract(detail,'$.numeric_bytes') AS numeric_bytes, "
            "json_extract(detail,'$.packet_bytes') AS packet_bytes, "
            "json_extract(detail,'$.raw_packet_bytes') AS raw_packet_bytes, "
            "json_extract(detail,'$.encode_us') AS encode_us, json_extract(detail,'$.decode_us') AS decode_us, "
            "(SELECT json_group_object(c.key,json_extract(c.value,'$.codec')) FROM json_each(detail,'$.channel_metrics') c) AS codecs, "
            "(SELECT json_group_object(c.key,json_extract(c.value,'$.delta_entropy_bits')) FROM json_each(detail,'$.channel_metrics') c) AS entropy "
            f"FROM ract_blocks WHERE {where} AND id < ? ORDER BY id DESC LIMIT ?",
            (*params, before_id if before_id is not None else 2**63-1, limit + 1),
        ).fetchall()
    results = []
    for row in rows[:limit]:
        entry = dict(row)
        for key in ("archive_bytes", "numeric_bytes", "codecs", "entropy"):
            entry[key] = json.loads(entry[key]) if entry[key] else None
        results.append(entry)
    return {"blocks": results, "before_id": results[-1]["id"] if len(rows) > limit else None}


def find(request, block_id):
    with data_store(request)._connect() as db:
        row = db.execute("SELECT packet, detail FROM ract_blocks WHERE block_id=?", (block_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "RACT block not found")
    return row


@router.get("/blocks/{block_id}")
def detail(request: Request, block_id: str = BlockId):
    return json.loads(find(request, block_id)["detail"])


@router.get("/blocks/{block_id}/verify")
def check(request: Request, block_id: str = BlockId):
    row = find(request, block_id)
    return verify(row["packet"]) if row["packet"] else json.loads(row["detail"])["verification"]


@router.post("/flush", status_code=202)
def flush(request: Request):
    request.app.state.ract_worker.flush()
    return {"queued": True}


@router.get("/blocks/{block_id}/export")
def export(request: Request, block_id: str = BlockId,
           format: Literal["json", "csv", "raw", "jsonl", "packet", "metadata"] = "json"):
    stored = find(request, block_id)
    detail = json.loads(stored["detail"])
    if format == "metadata":
        return detail
    verification = "verified"
    try:
        if not stored["packet"]:
            raise ValueError("Missing encoded packet")
        meta, messages, channels = reconstruct(stored["packet"])
        sources = meta["sources"]
    except Exception as exc:
        if format not in ("raw", "jsonl"):
            raise HTTPException(409, "RACT block could not be verified") from exc
        sources = detail["metadata"]["sources"]
        with data_store(request)._connect() as db:
            refs = db.execute("SELECT source_id,payload FROM ract_inbox WHERE block_id=? ORDER BY source_id",
                              (block_id,)).fetchall()
        if [row["source_id"] for row in refs] != [source["source_id"] for source in sources]:
            raise HTTPException(409, "No retained source evidence is available") from exc
        messages = [row["payload"] for row in refs]
        verification = "unverified-source-reference"
    if format == "raw":
        data, media, suffix = frame(messages), "application/octet-stream", "mqttframes"
    elif format == "packet":
        data, media, suffix = stored["packet"], "application/octet-stream", "ract"
    elif format == "jsonl":
        data = "".join(json.dumps({**source, "payload_base64": base64.b64encode(message).decode("ascii")}) + "\n"
                       for source, message in zip(sources, messages))
        media, suffix = "application/x-ndjson", "jsonl"
    else:
        rows = [{"device_id": meta["device_id"], "session_id": meta["session_id"],
                 "sequence_number": source["sequence"], "timestamp": source["received_at"],
                 "uptime_ms": source["uptime_ms"], "imu_model": source["imu_model"],
                 "provenance": source["provenance"], "sequence_state": source["order"],
                 **{name: decimal_text(channels[name][index]) for name in CHANNELS}}
                for index, source in enumerate(sources)]
        if format == "json":
            return {"units": meta["units"], "rows": rows, "numeric_format": "exact decimal strings",
                    "original_channels": {name: [decimal_text(value) for value in values]
                                          for name, values in source_values(messages).items()}}
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
        data, media, suffix = output.getvalue(), "text/csv", "csv"
    return Response(data, media_type=media, headers={
        "Content-Disposition": f'attachment; filename="{block_id}.{suffix}"',
        "X-Fieldlink-Verification": verification,
    })
