# RACT reversible codecs

The canonical RAW representation is a compact JSON array of either null or quoted exact decimal strings. Zero is `0` or `-0`. Nonzero values are a signed integer coefficient without redundant leading/trailing zeros, lowercase `e`, and a base-10 exponent with no redundant characters. For example, 0.125 is `125e-3`. This convention preserves the numeric value and the sign of zero. The archive alone preserves original lexical forms, spacing and bytes.

| ID | Data and inverse |
| --- | --- |
| raw | Canonical array bytes. |
| delta | First scaled signed integer followed by signed differences. Each signed value uses ZigZag and unsigned LEB128. Divide reconstructed integers by 10 raised to the metadata scale exactly. |
| delta-rle | Same first value. Each subsequent signed delta is followed by an unsigned LEB128 run length. Reject zero or oversized runs. |
| float64-xor | Exact IEEE binary64 round trip required for every source decimal. XOR each big-endian bit pattern with the previous pattern, initially zero, then emit ULEB128. The decoder converts the reconstructed binary64 value to its exact decimal expansion. |
| zlib | One zlib stream over the canonical RAW bytes. |

ZigZag maps a nonnegative value to twice that value and a negative value to twice its absolute value minus one. ULEB128 stores least-significant groups of seven bits first, with bit 7 marking continuation. Require canonical encodings and cap at a 65-bit unsigned value. Scaled integers use signed magnitude within ±(2⁶³−1). Binary64 is eligible only when conversion back to exact Decimal reproduces the source. Nulls, high precision decimals and signed zero can safely use RAW or zlib.

Candidate selection compares byte length plus exact serialized descriptor bytes including any scale, length and codec identifier. It measures the complete candidate once and validates the inverse. Constant JSON object-key and section-order overhead cancels when comparing candidates and is counted in the final packet measurement. Ties or savings below the configured threshold choose RAW. Shannon entropy is measured on eligible deltas as −Σ p log₂ p. Entropy appears alongside distribution, zero deltas, repeated share and descriptive statistics. It does not choose the codec.
