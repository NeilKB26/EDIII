"""Independently read a public RACT packet. No database or ingestion state required."""
import hashlib
import json
import struct
import zlib
from decimal import Decimal, DecimalException

from .codecs import CODECS, MAX_CHANNEL_BYTES, MAX_VALUES, canonical, decode, inflate, raw

SCHEMA = "fieldlink.ract.v1"
MAGIC = b"RACT"
CHANNELS = ("accel_x_m_s2", "accel_y_m_s2", "accel_z_m_s2", "gyro_x_rad_s", "gyro_y_rad_s", "gyro_z_rad_s")
UNITS = dict(zip(CHANNELS, ("m/s²",) * 3 + ("rad/s",) * 3))
MAX_HEADER = 524288
MAX_ARCHIVE = MAX_VALUES * (8192 + 4)
MAX_PACKET = MAX_HEADER + MAX_ARCHIVE + len(CHANNELS) * MAX_CHANNEL_BYTES + 8
FRAME = struct.Struct(">I")


def metadata_bytes(value):
    return json.dumps(value, ensure_ascii=True, allow_nan=False, separators=(",", ":"), sort_keys=True).encode("ascii")


def fingerprint(data):
    return {"crc32": f"{zlib.crc32(data):08x}", "sha256": hashlib.sha256(data).hexdigest()}


def frame(messages):
    return b"".join(FRAME.pack(len(message)) + message for message in messages)


def source_values(messages):
    rows = [json.loads(message.decode("utf-8"), parse_float=Decimal, parse_int=Decimal)
            for message in messages]
    return {name: [row.get(name) if row.get("schema") == "fieldlink.baseline.v1" else None
                   for row in rows] for name in CHANNELS}


def numeric_content(channels):
    return frame(raw(channels[name]) for name in CHANNELS)


def unpack_frames(data, lengths):
    result = []
    offset = 0
    for length in lengths:
        if type(length) is not int or not 1 <= length <= 8192 or offset + 4 + length > len(data):
            raise ValueError("Invalid MQTT frame length")
        if FRAME.unpack_from(data, offset)[0] != length:
            raise ValueError("MQTT prefix does not match metadata")
        offset += 4
        result.append(data[offset:offset + length])
        offset += length
    if offset != len(data):
        raise ValueError("Trailing MQTT archive bytes")
    return result


def reconstruct(packet, checks=None):
    if len(packet) < 8 or len(packet) > MAX_PACKET or packet[:4] != MAGIC:
        raise ValueError("Invalid packet signature or size")
    header_size = FRAME.unpack_from(packet, 4)[0]
    if not 1 <= header_size <= MAX_HEADER or 8 + header_size > len(packet):
        raise ValueError("Invalid header length")
    header_data = packet[8:8 + header_size]
    meta = json.loads(header_data)
    if not isinstance(meta, dict) or metadata_bytes(meta) != header_data:
        raise ValueError("Malformed or noncanonical metadata")
    if meta.get("schema") != SCHEMA or type(meta.get("version")) is not int or meta["version"] != 1:
        raise ValueError("Unsupported RACT schema")
    if any(not isinstance(meta.get(key), str) or not meta[key] for key in ("device_id", "session_id", "block_id")):
        raise ValueError("Invalid block identity")
    count = meta["sample_count"]
    if type(count) is not int or not 1 <= count <= MAX_VALUES:
        raise ValueError("Invalid sample count")
    sources = meta["sources"]
    if not isinstance(sources, list) or len(sources) != count or any(
        not isinstance(row, dict) or row.get("topic") != f"devices/{meta['device_id']}/telemetry"
        or not isinstance(row.get("received_at"), str)
        for row in sources
    ):
        raise ValueError("Invalid source metadata")
    for source in sources:
        for key in ("sequence", "uptime_ms"):
            value = source.get(key)
            if value is not None and (type(value) is not int or not 0 <= value < 2**63):
                raise ValueError("Invalid source sequence or uptime")
    if (meta.get("first_sequence") != sources[0]["sequence"]
            or meta.get("last_sequence") != sources[-1]["sequence"]
            or meta.get("received_from") != sources[0]["received_at"]
            or meta.get("received_to") != sources[-1]["received_at"]
            or meta.get("units") != UNITS):
        raise ValueError("Invalid source range or units")
    sections = meta["channels"]
    if not isinstance(sections, dict) or set(sections) != set(CHANNELS):
        raise ValueError("Invalid channel descriptors")
    offset = 8 + header_size

    def take(size, limit):
        nonlocal offset
        if type(size) is not int or not 0 <= size <= limit or offset + size > len(packet):
            raise ValueError("Invalid section length")
        data = packet[offset:offset + size]
        offset += size
        return data

    manifest = {key: value for key, value in meta.items() if key != "block_digest"}
    if fingerprint(metadata_bytes(manifest) + packet[offset:]) != meta["block_digest"]:
        raise ValueError("Block integrity check failed")
    archive_desc = meta["archive"]
    compressed = take(archive_desc["length"], MAX_ARCHIVE)
    archive_size = archive_desc["raw_length"]
    if type(archive_size) is not int or not 1 <= archive_size <= MAX_ARCHIVE:
        raise ValueError("Invalid archive bounds")
    if archive_desc["codec"] == "zlib":
        archive = inflate(compressed, archive_size)
    elif archive_desc["codec"] == "raw":
        archive = compressed
    else:
        raise ValueError("Invalid archive codec")
    if len(archive) != archive_size or fingerprint(archive) != meta["archive_digest"]:
        raise ValueError("Archive integrity check failed")
    messages = unpack_frames(archive, [row["length"] for row in sources])
    for source, message in zip(sources, messages):
        received = json.loads(message, parse_float=Decimal)
        if (not isinstance(received, dict) or received.get("device_id") != meta["device_id"]
                or received.get("sequence_number", received.get("sequence")) != source["sequence"]):
            raise ValueError("Source message and frame identity differ")
    if checks is not None:
        checks["byte_exact"] = True
    if sum(map(len, messages)) != meta["source_payload_bytes"]:
        raise ValueError("Original MQTT payload byte total differs")
    originals = source_values(messages)
    channels = {}
    for name in CHANNELS:
        desc = sections[name]
        codec, scale = desc["codec"], desc.get("scale")
        if codec not in CODECS or (codec in ("delta", "delta-rle")) != ("scale" in desc):
            raise ValueError("Invalid codec or scale descriptor")
        data = take(desc["length"], MAX_CHANNEL_BYTES)
        values = decode(codec, data, count, scale)
        expected = originals[name]
        if len(raw(expected)) > MAX_CHANNEL_BYTES:
            expected = [None] * count
            if desc.get("structured_unavailable") is not True:
                raise ValueError("Missing structured fallback marker")
        elif "structured_unavailable" in desc:
            raise ValueError("Unexpected structured fallback marker")
        if len(raw(values)) != desc["raw_length"] or raw(values) != raw(expected):
            raise ValueError(f"Numeric reconstruction differs for {name}")
        channels[name] = values
    complete = sum(all(channels[name][index] is not None for name in CHANNELS) for index in range(count))
    if complete != meta["complete_motion_frames"]:
        raise ValueError("Complete motion frame count differs")
    content = numeric_content(channels)
    if offset != len(packet):
        raise ValueError("Packet length does not match its section descriptors")
    if checks is not None:
        checks.update(structural=True, numeric_exact=True)
    if fingerprint(content) != meta["numeric_digest"]:
        raise ValueError("Numeric integrity check failed")
    if checks is not None:
        checks["integrity"] = True
    return meta, messages, channels


def verify(packet):
    checks = dict.fromkeys(("structural", "integrity", "byte_exact", "numeric_exact"), False)
    try:
        reconstruct(packet, checks)
    except (ValueError, TypeError, KeyError, OverflowError, AttributeError, DecimalException, zlib.error, RecursionError) as exc:
        return {**checks, "verified": False, "error": str(exc)[:180]}
    return {**checks, "verified": True}


def decimal_text(value):
    if value is None:
        return None
    # Encode as a JSON-number token string so downstream parsers can opt into arbitrary precision.
    return str(Decimal(canonical(value)))
