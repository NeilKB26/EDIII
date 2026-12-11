import base64
import json
import tempfile
import unittest
import zlib
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend import main, mqtt_client
from backend.config import settings
from backend.ract.benchmark import dataset
from backend.ract.codecs import (INT_LIMIT, Reader, decode, delta_encode, float_encode,
                                 raw, scaled, uleb, unzigzag, zigzag)
from backend.ract.encoder import choose, descriptor, encode_block
from backend.ract.packet import CHANNELS, FRAME, fingerprint, frame, metadata_bytes, reconstruct, verify
from backend.ract.service import RactWorker
from backend.telemetry_store import TelemetryStore


class CodecTests(unittest.TestCase):
    def test_signed_varints_and_large_deltas(self):
        for number in (0, -1, 1, -127, 128, -INT_LIMIT, INT_LIMIT, 2*INT_LIMIT):
            self.assertEqual(Reader(uleb(zigzag(number))).number(), zigzag(number))
            self.assertEqual(unzigzag(zigzag(number)), number)
        for broken in (b"\x80", b"\x80\x00", b"\xff"*11):
            with self.assertRaises(ValueError):
                Reader(broken).number()
        values = [-INT_LIMIT, INT_LIMIT, INT_LIMIT, 0, -2, -4, -6]
        for name in ("delta","delta-rle"):
            for items in ([], values[:1], values):
                encoded = delta_encode(items, name=="delta-rle")
                self.assertEqual(decode(name, encoded, len(items), 0), list(map(Decimal, items)))

    def test_raw_zlib_and_safe_float(self):
        values = [None, Decimal("0.100000000000000000000001"), Decimal("-0"), Decimal("2e-99")]
        data = raw(values)
        for name, payload in (("raw", data), ("zlib", zlib.compress(data))):
            self.assertEqual(raw(decode(name, payload, len(values))), data)
        self.assertIsNone(float_encode([Decimal("0.1")]))
        values = [Decimal("0.5"), Decimal("-1.25"), Decimal("-0"), Decimal("0.5")]
        self.assertEqual(raw(decode("float64-xor",float_encode(values),4)),raw(values))
        self.assertIsNone(scaled([Decimal("1e-19")]))
        self.assertIsNone(scaled([Decimal("1e100")]))
        with self.assertRaises(ValueError):
            decode('zlib', zlib.compress(b'x'*300000), 1)

    def test_selection_uses_descriptors_and_threshold(self):
        candidates = [(descriptor("raw", b"123456", 6), b"123456"),
                      (descriptor("delta", b"1", 6, 18), b"1")]
        self.assertEqual(choose(candidates,0)[0][0]["codec"],"raw")
        for name,numbers in (("delta",list(range(32))),("delta-rle",[5]*32)):
            source=raw(list(map(Decimal,numbers)))
            compressed=delta_encode(numbers,name=="delta-rle")
            options=[(descriptor("raw",source,len(source)),source),
                     (descriptor(name,compressed,len(source),0),compressed)]
            self.assertEqual(choose(options,2)[0][0]["codec"],name)
            self.assertEqual(choose(options,100)[0][0]["codec"],"raw")

    def test_archive_and_decimal_reconstruction(self):
        sources, messages = map(list,zip(*dataset("smooth", 6)))
        messages[0] = b' \n'+messages[0].replace(b'"accel_x_m_s2":0',b'"accel_x_m_s2":1.234567890123456789123e-20')+b' \r\n'
        sources[0]["length"] = len(messages[0])
        packet, detail = encode_block("block","SYNTHETIC","session",sources,messages,partial=True)
        meta, decoded, channels = reconstruct(packet)
        self.assertEqual(decoded,messages)
        self.assertEqual(channels[CHANNELS[0]][0],Decimal("1.234567890123456789123e-20"))
        self.assertEqual(meta["archive_digest"],fingerprint(frame(messages)))
        self.assertTrue(detail["verification"]["verified"])
        self.assertLessEqual(len(packet),detail["raw_packet_bytes"])
        for damaged in (packet[:-1],packet[:10],packet[:-1]+bytes([packet[-1]^1]),b"bad",packet+b"x"):
            self.assertFalse(verify(damaged)["verified"])
        length = FRAME.unpack_from(packet,4)[0]
        header=json.loads(packet[8:8+length])
        content=packet[8+length:]
        for key,value in (("codec","unknown"),("scale",99),("length",-1)):
            edited=json.loads(json.dumps(header))
            edited["channels"][CHANNELS[1]][key]=value
            edited.pop("block_digest")
            edited["block_digest"]=fingerprint(metadata_bytes(edited)+content)
            data=metadata_bytes(edited)
            self.assertFalse(verify(b"RACT"+FRAME.pack(len(data))+data+content)["verified"])


class RactIntegration(unittest.TestCase):
    def seed(self, store, device, seq, uptime, value=0):
        reading = {"schema":"fieldlink.baseline.v1","device_id":device,
                   "sequence_number":seq,"uptime_ms":uptime,"imu_model":"MPU6500",
                   **dict.fromkeys(CHANNELS,value)}
        source=(json.dumps(reading)+"\n").encode()
        store.save_baseline({"device_id":device,"topic":f"devices/{device}/telemetry",
                            "received_at":"test","payload":reading},source,datetime.now(timezone.utc))
        return source

    def test_persistence_separation_and_endpoints(self):
        with tempfile.TemporaryDirectory() as folder:
            store=TelemetryStore(Path(folder)/"test.sqlite3")
            config=replace(settings,ract_block_size=3,ract_retain_raw=False)
            expected=self.seed(store,"ESP32-001",10,1000)
            self.seed(store,"ESP32-001",10,1000)
            self.seed(store,"ESP32-001",12,1200)
            self.seed(store,"ESP32-001",1,20)
            self.seed(store,"ESP32-SIM-001",1,100,None)
            worker=RactWorker(store,config)
            self.assertTrue(worker.process_one())
            self.assertFalse(worker.process_one())
            while worker.process_one(flush=True):
                pass
            self.assertFalse(worker.process_one(flush=True))
            with patch.object(main,"store",store), patch.object(mqtt_client.mqtt_service,"configured",False), TestClient(main.app) as client:
                summary=client.get("/api/ract/summary").json()
                self.assertEqual((summary["blocks"],summary["samples"],summary["failed"],summary["retained_references"]),(3,5,0,0))
                query="/api/ract/blocks?device_id=ESP32-001&limit=1"
                first=client.get(query).json()
                last=client.get(query+"&before_id="+str(first["before_id"])).json()["blocks"][0]
                self.assertNotEqual(last["session_id"],first["blocks"][0]["session_id"])
                url="/api/ract/blocks/"+last["block_id"]
                document=client.get(url).json()
                self.assertEqual([row["order"] for row in document["metadata"]["sources"]],["first","duplicate","gap"])
                self.assertTrue(client.get(url+"/verify").json()["verified"])
                self.assertEqual(client.get(url+"/export?format=raw").content[4:4+len(expected)],expected)
                rows=client.get(url+"/export?format=json").json()["rows"]
                self.assertEqual(rows[0][CHANNELS[0]],"0")
                line=client.get(url+"/export?format=jsonl").text.splitlines()[0]
                self.assertEqual(base64.b64decode(json.loads(line)["payload_base64"]),expected)
                self.assertIn(CHANNELS[0],client.get(url+"/export?format=csv").text)
                self.assertTrue(verify(client.get(url+"/export?format=packet").content)["verified"])
                self.assertEqual(client.get(url+"/export?format=metadata").json(),document)
                self.assertEqual(client.get(url+"/export?format=pickle").status_code,422)
                self.assertEqual(client.get("/api/ract/blocks?codec=unknown").status_code,400)
                self.assertEqual(client.get("/api/ract/blocks/"+"0"*32).status_code,404)
                self.assertEqual(client.post("/api/ract/flush").status_code,202)
                self.assertIn("Every Motion.", client.get("/").text)
                self.assertIn("studio-device", client.get("/overview").text)
                self.assertIn("studio-device", client.get("/?workspace=overview").text)
                self.assertEqual(client.get("/ract").status_code,200)
                self.assertEqual(client.get("/api/ract/protocol").status_code,200)
                self.assertEqual(client.get("/api/ract/benchmarks").status_code,200)

    def test_corrupted_packet_allows_only_labeled_retained_raw(self):
        with tempfile.TemporaryDirectory() as folder:
            store=TelemetryStore(Path(folder)/"ref.sqlite3")
            expected=self.seed(store,"ESP32-001",1,100)
            worker=RactWorker(store,replace(settings,ract_retain_raw=True))
            self.assertTrue(worker.process_one(flush=True))
            with store._connect() as db:
                block=db.execute("SELECT block_id FROM ract_blocks").fetchone()[0]
                db.execute("UPDATE ract_blocks SET packet=?", (b"corrupt",))
            with patch.object(main,"store",store), patch.object(mqtt_client.mqtt_service,"configured",False), TestClient(main.app) as client:
                url="/api/ract/blocks/"+block
                self.assertFalse(client.get(url+"/verify").json()["verified"])
                self.assertEqual(client.get(url+"/export?format=packet").status_code,409)
                raw=client.get(url+"/export?format=raw")
                self.assertEqual(raw.headers["x-fieldlink-verification"],"unverified-source-reference")
                self.assertEqual(raw.content,frame([expected]))

    def test_timeout_and_pending_recovery(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"test.sqlite3"
            self.seed(TelemetryStore(path),"ESP32-001",1,100)
            worker=RactWorker(TelemetryStore(path),replace(settings,ract_timeout=30))
            self.assertFalse(worker.process_one())
            self.assertTrue(worker.process_one(now=datetime.now(timezone.utc)+timedelta(seconds=31)))
            self.assertFalse(worker.process_one(flush=True))
