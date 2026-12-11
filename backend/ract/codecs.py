"""Reversible channel codecs. Every decoder is bounded by the declared sample count."""
import json
import math
import struct
import zlib
from decimal import Decimal

MAX_VALUES = 256
MAX_CHANNEL_BYTES = 262144
INT_LIMIT = (1 << 63) - 1
CODECS = ("raw", "delta", "delta-rle", "float64-xor", "zlib")


def canonical(value):
    if value is None:
        return None
    sign, digits, exponent = value.as_tuple()
    if not any(digits):
        return "-0" if sign else "0"
    digits = list(digits)
    while digits[-1] == 0:
        digits.pop()
        exponent += 1
    return ("-" if sign else "") + "".join(map(str, digits)) + "e" + str(exponent)


def raw(values):
    return json.dumps([canonical(value) for value in values], separators=(",", ":")).encode("ascii")


def zigzag(value):
    return 2 * value if value >= 0 else -2 * value - 1


def unzigzag(value):
    return -(value // 2) - 1 if value & 1 else value // 2


def uleb(value):
    if not 0 <= value < 1 << 65:
        raise ValueError("Integer exceeds ULEB128 limit")
    result = bytearray()
    while value >= 128:
        result.append((value & 127) | 128)
        value >>= 7
    result.append(value)
    return bytes(result)


class Reader:
    def __init__(self, data):
        self.data = data
        self.offset = 0

    def number(self):
        start = self.offset
        result = 0
        for shift in range(0, 70, 7):
            if self.offset == len(self.data):
                raise ValueError("Truncated ULEB128")
            byte = self.data[self.offset]
            self.offset += 1
            result |= (byte & 127) << shift
            if byte < 128:
                if self.data[start:self.offset] != uleb(result):
                    raise ValueError("Noncanonical ULEB128")
                return result
        raise ValueError("ULEB128 is too long")

    def end(self):
        if self.offset != len(self.data):
            raise ValueError("Trailing channel bytes")


def scaled(values):
    if any(value is None or (value.is_zero() and value.is_signed()) for value in values):
        return None
    tuples = [Decimal(canonical(value)).as_tuple() for value in values]
    scale = max((max(0, -item.exponent) for item in tuples), default=0)
    if scale > 18:
        return None
    integers = []
    for sign, digits, exponent in tuples:
        if len(digits) + exponent + scale > 19:
            return None
        number = int("".join(map(str, digits))) * 10 ** (exponent + scale)
        if number > INT_LIMIT:
            return None
        integers.append(-number if sign else number)
    return scale, integers


def delta_encode(values, rle=False):
    if not values:
        return b""
    data = bytearray(uleb(zigzag(values[0])))
    deltas = [right - left for left, right in zip(values, values[1:])]
    if rle:
        from itertools import groupby
        for difference, group in groupby(deltas):
            data.extend(uleb(zigzag(difference)))
            data.extend(uleb(sum(1 for _ in group)))
    else:
        for difference in deltas:
            data.extend(uleb(zigzag(difference)))
    return bytes(data)


def float_encode(values):
    result = bytearray()
    previous = 0
    for value in values:
        if value is None:
            return None
        number = float(value)
        if not math.isfinite(number) or canonical(Decimal.from_float(number)) != canonical(value):
            return None
        bits = struct.unpack(">Q", struct.pack(">d", number))[0]
        result.extend(uleb(bits ^ previous))
        previous = bits
    return bytes(result)


def inflate(data, limit):
    stream = zlib.decompressobj()
    result = stream.decompress(data, limit + 1)
    if len(result) > limit or not stream.eof or stream.unused_data or stream.unconsumed_tail:
        raise ValueError("Invalid or oversized zlib stream")
    return result


def decode(codec, data, count, scale=None):
    if type(count) is not int or not 0 <= count <= MAX_VALUES or len(data) > MAX_CHANNEL_BYTES:
        raise ValueError("Invalid channel bounds")
    if codec in ("raw", "zlib"):
        parsed = json.loads(data if codec == "raw" else inflate(data, MAX_CHANNEL_BYTES))
        if not isinstance(parsed, list) or len(parsed) != count:
            raise ValueError("Invalid raw channel length")
        values = []
        for item in parsed:
            if item is None:
                values.append(None)
                continue
            if not isinstance(item, str) or len(item) > 8192:
                raise ValueError("Invalid decimal token")
            value = Decimal(item)
            if not value.is_finite() or canonical(value) != item:
                raise ValueError("Noncanonical decimal")
            values.append(value)
        return values
    reader = Reader(data)
    if codec == "float64-xor":
        previous = 0
        values = []
        for _ in range(count):
            previous ^= reader.number()
            if previous >= 1 << 64:
                raise ValueError("Invalid binary64 word")
            number = struct.unpack(">d", struct.pack(">Q", previous))[0]
            if not math.isfinite(number):
                raise ValueError("Nonfinite binary64")
            values.append(Decimal.from_float(number))
    elif codec in ("delta", "delta-rle"):
        if type(scale) is not int or not 0 <= scale <= 18:
            raise ValueError("Invalid decimal scale")
        integers = [unzigzag(reader.number())] if count else []
        while len(integers) < count:
            step = unzigzag(reader.number())
            run = reader.number() if codec == "delta-rle" else 1
            if not 1 <= run <= count - len(integers):
                raise ValueError("Invalid delta run")
            for _ in range(run):
                integers.append(integers[-1] + step)
        if any(abs(value) > INT_LIMIT for value in integers):
            raise ValueError("Scaled integer exceeds bound")
        values = [Decimal(f"{value}e-{scale}") for value in integers]
    else:
        raise ValueError("Unsupported channel codec")
    reader.end()
    return values
