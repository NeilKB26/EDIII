"""Decode a Fieldlink RACT packet from a checkout without starting the backend."""
import argparse
import base64
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.ract.packet import MAX_PACKET, decimal_text, reconstruct, verify


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packet", type=Path)
    args = parser.parse_args()
    with args.packet.open("rb") as stream:
        packet = stream.read(MAX_PACKET + 1)
    status = verify(packet)
    if not status["verified"]:
        parser.exit(1, json.dumps(status) + "\n")
    meta, messages, channels = reconstruct(packet)
    print(json.dumps({
        "verification": status, "metadata": meta,
        "mqtt_payload_base64": [base64.b64encode(message).decode("ascii") for message in messages],
        "channels": {key: [decimal_text(value) for value in series] for key, series in channels.items()},
    }, indent=2))


if __name__ == "__main__":
    main()
