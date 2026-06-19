"""Firmware byte-contract anchor. Independently reconstructs the expected on-wire
bytes from the sentrix_frame.h layout (a second implementation) and asserts the
shared codec matches. The C firmware (firmware/src/wire.c) MUST emit these exact
bytes — this test is the executable spec it targets."""
import sys
import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "contracts" / "python"))

from sentrix_contracts import FieldFrame, MagSample, SyncEdge, WireMap, encode_field, encode_sync

MAGIC = b"\x5a\x78"


def _packet(payload: bytes) -> bytes:
    head = b"\x01" + struct.pack("<H", len(payload)) + payload
    return MAGIC + head + struct.pack("<I", zlib.crc32(head) & 0xFFFFFFFF)


def test_field_frame_exact_bytes():
    wm = WireMap(mag_ids=["m0", "m1"], dyn_ids=[])
    fr = FieldFrame(frame_id=1, trigger_id=2, t_capture_us=3, calib_version=4,
                    descriptor_version=5,
                    sensors=[MagSample("m0", 1.0, 2.0, 3.0, 4.0, 0),
                             MagSample("m1", 5.0, 6.0, 7.0, 8.0, 1)])
    # hdr: <BBHIQQ  (frame_type=1, schema=1, dver=5, calib=4, fid=1, t=3)
    payload = struct.pack("<BBHIQQ", 1, 1, 5, 4, 1, 3)
    # field extra: <QHBB (trigger=2, n_mag=2, range=0, pad=0)
    payload += struct.pack("<QHBB", 2, 2, 0, 0)
    payload += struct.pack("<HffffB", 0, 1.0, 2.0, 3.0, 4.0, 0)
    payload += struct.pack("<HffffB", 1, 5.0, 6.0, 7.0, 8.0, 1)
    payload += bytes([0b00000011])           # validity bitmap, 2 valid -> ceil(2/8)=1 byte
    assert encode_field(fr, wm) == _packet(payload)


def test_sync_frame_exact_bytes():
    e = SyncEdge(strobe_seq=9, t_capture_us=42, edge="falling")
    payload = struct.pack("<BBHIQQ", 3, 1, 0, 0, 0, 42)   # hdr, frame_type=3 sync
    payload += struct.pack("<QB7x", 9, 1)                  # strobe_seq, edge=1(falling)
    assert encode_sync(e) == _packet(payload)
