"""Strict, provenance-aware decoder and quantization helpers for telemetry v2."""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class DecodeResult:
    packet: dict
    reconstructed: dict
    integrity_ok: bool
    trust_flags: list[str]


def unpack_signed_nibbles(data: bytes, count: int) -> list[int]:
    out = []
    for byte in data:
        for nibble in (byte >> 4, byte & 0x0F):
            out.append(nibble - 16 if nibble & 8 else nibble)
            if len(out) == count:
                return out
    if len(out) != count:
        raise ValueError("packed nibble length mismatch")
    return out


def dequantize(values, scale: float, zero: float = 0.0):
    if not math.isfinite(scale) or scale <= 0 or not math.isfinite(zero):
        raise ValueError("invalid quantization parameters")
    return [(int(v) - zero) * scale for v in values]


def decode(payload: bytes) -> DecodeResult:
    import json
    packet = json.loads(payload.decode("utf-8"))
    if not isinstance(packet, dict) or packet.get("v") != 2:
        raise ValueError("unsupported telemetry version")
    for key in ("device_id", "seq", "provenance", "tier", "motion", "quantization"):
        if key not in packet:
            raise ValueError(f"missing field: {key}")
    if packet["provenance"] not in {"measured", "simulated", "reconstructed"}:
        raise ValueError("invalid provenance")
    q = packet["quantization"]
    reconstructed = {}
    for axis in ("ax_q", "ay_q", "az_q"):
        if axis in packet["motion"]:
            reconstructed[axis[:-2]] = dequantize(packet["motion"][axis], float(q["scale"]), float(q.get("zero", 0)))
    # A claimed algorithm name is not verification; validators must compare the digest.
    integrity = packet.get("integrity", {})
    flags = [] if integrity.get("algorithm") == "none" else ["integrity_not_verified"]
    return DecodeResult(packet, reconstructed, False, flags)
