# Independent RACT reconstruction

The firmware sends ArduinoJson-rendered SI values derived from float sensor computations. Raw MPU6500 counts are absent from the wire message. The structured reference parses the original decimal tokens as Decimal, then uses an exact canonical form. The decoder reconstructs those represented numerical values. It does not infer pre-serialization precision, untransmitted sensor counts, or missing samples.

The archive decoder reconstructs accepted source bytes and message boundaries exactly, including whitespace and numeric spelling. Integrity compares archive and numeric digests and verifies that every decoded available numeric channel matches an independently reparsed source value. Structural, archive, numeric and integrity outcomes are available separately. A digest cannot establish who sent the data.

Run the stand-alone decoder using the [synthetic vector](ract-vectors/synthetic-partial.ract). The [expected output](ract-vectors/synthetic-partial-decoded.json) includes both exact original payload text and canonical decoded values. Parser input bounds, unknown codec tests, length checks and corruption tests are covered by the Python suite.
