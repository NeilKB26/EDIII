"""Evaluate complete representations and independently verify the winning block."""
import math
import statistics
import time
import zlib
from collections import Counter
from decimal import Decimal
from itertools import groupby

from .codecs import canonical, decode, delta_encode, float_encode, raw, scaled
from .packet import (CHANNELS, FRAME, MAGIC, MAX_CHANNEL_BYTES, MAX_HEADER, SCHEMA, UNITS,
                     fingerprint, frame, metadata_bytes, numeric_content, source_values, verify)


def describe(values, integer_values):
    finite = [value for value in values if value is not None]
    deltas = [] if integer_values is None else [
        b - a for a, b in zip(integer_values, integer_values[1:])
    ]
    distribution = Counter(deltas)
    entropy = -sum((n / len(deltas)) * math.log2(n / len(deltas)) for n in distribution.values())
    counts = Counter(canonical(value) for value in finite)
    result = {"unique": len(counts), "delta_entropy_bits": entropy if deltas else None,
              "zero_deltas": distribution.get(0, 0),
              "repeated_percent": 100 * (1 - len(counts) / len(finite)) if finite else None,
              "delta_distribution": [[str(key), count] for key, count in sorted(distribution.items())],
              "rle_run_distribution": sorted(Counter(
                  sum(1 for _ in group) for _, group in groupby(deltas)
              ).items()),
              "scaled_deltas": [str(delta) for delta in deltas] if integer_values is not None else None}
    floats = [float(value) for value in finite]
    if floats and max(map(abs, floats)) < 1e150:
        result.update(min=str(min(finite)), max=str(max(finite)), mean=statistics.fmean(floats),
                      variance=statistics.pvariance(floats))
    return result


def descriptor(codec, payload, original_size, scale=None):
    result = {"codec": codec, "length": len(payload), "raw_length": original_size}
    if scale is not None:
        result["scale"] = scale
    return result


def choose(candidates, threshold):
    cost = {desc["codec"]: len(payload) + len(metadata_bytes(desc)) for desc, payload in candidates}
    winner = min(candidates, key=lambda item: cost[item[0]["codec"]])
    original = cost["raw"]
    best = cost[winner[0]["codec"]]
    if original <= best or (original - best) * 100 < original * threshold:
        winner = candidates[0]
    return winner, cost


def encode_block(block_id, device_id, session_id, sources, messages, *, minimum_savings=2, partial=False):
    started = time.perf_counter_ns()
    channels = source_values(messages)
    archive = frame(messages)
    archive_winner, archive_cost = choose([
        (descriptor("raw", archive, len(archive)), archive),
        (descriptor("zlib", (shortened := zlib.compress(archive)), len(archive)), shortened),
    ], minimum_savings)
    sections, data, metrics = {}, [], {}
    unavailable = set()
    for name, values in channels.items():
        before = time.perf_counter_ns()
        original = raw(values)
        if len(original) > MAX_CHANNEL_BYTES:
            unavailable.add(name)
            values = channels[name] = [None] * len(values)
            original = raw(values)
        possibilities = [("raw", original, None), ("zlib", zlib.compress(original), None)]
        scaled_values = scaled(values)
        if scaled_values is not None:
            scale, integers = scaled_values
            possibilities.extend([("delta", delta_encode(integers), scale),
                                  ("delta-rle", delta_encode(integers, True), scale)])
        floats = float_encode(values)
        if floats is not None:
            possibilities.append(("float64-xor", floats, None))
        marker = {"structured_unavailable": True} if name in unavailable else {}
        valid = [({**descriptor(codec, value, len(original), scale), **marker}, value)
                 for codec, value, scale in possibilities
                 if raw(decode(codec, value, len(values), scale)) == original]
        winner, costs = choose(valid, minimum_savings)
        desc, encoded = winner
        sections[name] = desc
        data.append(encoded)
        chosen = desc["codec"]
        metrics[name] = {"codec": chosen, "candidates": costs, "source_bytes": costs["raw"],
                         "encoded_bytes": costs[chosen], "byte_difference": costs["raw"] - costs[chosen],
                         "savings_percent": 100 * (1 - costs[chosen] / costs["raw"]),
                         "encode_us": (time.perf_counter_ns()-before)//1000,
                         "reason": "Raw retained under the savings threshold" if chosen == "raw"
                         else "Smallest eligible representation including its descriptor",
                         **describe(values, scaled_values[1] if scaled_values is not None else None)}
    archive_desc, archive_data = archive_winner
    meta = {"schema": SCHEMA, "version": 1, "device_id": device_id, "session_id": session_id,
            "block_id": block_id, "sample_count": len(sources), "sources": sources, "partial": partial,
            "complete_motion_frames": sum(all(channels[name][index] is not None for name in CHANNELS)
                                          for index in range(len(sources))),
            "source_payload_bytes": sum(len(message) for message in messages),
            "first_sequence": sources[0]["sequence"], "last_sequence": sources[-1]["sequence"],
            "received_from": sources[0]["received_at"], "received_to": sources[-1]["received_at"],
            "imu_model": sources[0].get("imu_model"), "provenance": sources[0].get("provenance"),
            "units": UNITS, "source_precision": "exact decimal value represented by the received JSON",
            "archive": archive_desc, "channels": sections, "archive_digest": fingerprint(archive),
            "numeric_digest": fingerprint(numeric_content(channels))}
    encoded_body = archive_data + b"".join(data)
    meta["block_digest"] = fingerprint(metadata_bytes(meta) + encoded_body)
    header = metadata_bytes(meta)
    if len(header) > MAX_HEADER:
        raise ValueError("Block header too large")
    result = MAGIC + FRAME.pack(len(header)) + header + encoded_body
    baseline = {**meta, "archive": descriptor("raw", archive, len(archive)),
                "channels": {name: {**descriptor("raw", value := raw(channels[name]), len(value)),
                                    **({"structured_unavailable": True} if name in unavailable else {})}
                             for name in CHANNELS}}
    raw_total = 8 + len(metadata_bytes(baseline)) + len(archive) + sum(len(raw(v)) for v in channels.values())
    started_verify = time.perf_counter_ns()
    verification = verify(result)
    return result, {"metadata": meta, "channel_metrics": metrics, "packet_bytes": len(result),
                    "raw_packet_bytes": raw_total, "metadata_bytes": 8 + len(header),
                    "archive_bytes": {"raw": archive_cost["raw"], "encoded": archive_cost[archive_desc["codec"]]},
                    "numeric_bytes": {"raw": sum(row["source_bytes"] for row in metrics.values()),
                                      "encoded": sum(row["encoded_bytes"] for row in metrics.values())},
                    "encode_us": (started_verify - started)//1000,
                    "decode_us": (time.perf_counter_ns() - started_verify)//1000,
                    "verification": verification}
