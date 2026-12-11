# RACT benchmark methodology

Run from the checkout root:

```powershell
.\.venv\Scripts\python.exe -m backend.ract.benchmark --runs 7 --output docs/ract-benchmark-results.json --vectors docs/ract-vectors
```

The seeded suite covers stationary-like, smooth, high-variation, repeated, random, large random integers (numeric stress), partial, and missing-sample datasets. These are **SYNTHETIC**. Every packet includes the source archive and six channel representations. Original packet size is the complete packet with RAW archive/channels. Encoded size includes its actual header, lengths, metadata and sections. Savings are 100 × (raw − encoded) / raw. Ratio is raw / encoded. Archive and numeric component sizes include their descriptors and are shown separately from packet totals. The archive may shrink even for a high-entropy numeric dataset because JSON key names and message structure repeat.

To measure the stored numeric representation of historical physical samples separately, pass `--historical-db data/telemetry.sqlite3 --device ESP32-001 --output docs/ract-historical-results.json`. This read-only study reports only structured numeric bytes. Original MQTT bytes and original on-wire numeric spelling are unavailable for these legacy rows.

Timing includes candidate evaluation and packet assembly, followed by independent reconstruction and verification. The checked-in [benchmark results](ract-benchmark-results.json) contain measurements from seven runs, with median, minimum and maximum in microseconds. Absolute timing depends on the host. There is no implied improvement in ESP32 transmission size, power, or motion accuracy.
