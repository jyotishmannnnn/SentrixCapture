"""On-wire codec — authoritative Python mirror of contracts/c/sentrix_frame.h +
the USB framing in docs/USB_PROTOCOL.md. Shared by the host decoder, the device
simulator, and firmware-parity tests. The C firmware MUST produce byte-identical
output; the golden-bytes test pins this contract.

Layout (little-endian, packed — no alignment padding except explicit `x`):
  framing : MAGIC(0x5A78) | VER u8 | LEN u16 | payload[LEN] | CRC32 u32
            CRC32 covers VER..payload (matches transport.iter_packets).
  hdr     : frame_type u8 | schema_version u8 | descriptor_version u16 |
            calib_version u32 | frame_id u64 | t_capture_us u64        (24 B)
  field   : hdr | trigger_id u64 | n_mag u16 | range_flag u8 | _pad u8 |
            mag_sample[n_mag] | valid_bitmap(ceil(n_mag/8))
  mag     : sensor_id u16 | bx f32 | by f32 | bz f32 | temp_c f32 | status u8 (19 B)
  dyn     : hdr | n_dyn u16 | _pad u16 | dyn_sample[n_dyn] | valid_bitmap
  dyn_s   : sensor_id u16 | ax f32 | ay f32 | az f32 | dt_us u32           (18 B)
  sync    : hdr | strobe_seq u64 | edge u8 | _pad[7]
  health  : hdr | die_temp_x100 i16 | supply_mv u16 | usb_over u32 |
            usb_under u32 | buf_hw u32 | uptime_us u64 | n_buses u16 | _pad u16 |
            bus_errors u32[n_buses] | dropout_bitmap

`sensor_id` on the wire is a u16 INDEX into the per-modality descriptor order
(WireMap); the host maps it back to the stable string sensor_id.
"""
from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass

from .frame import DynFrame, DynSample, FieldFrame, HealthFrame, MagSample, SyncEdge

MAGIC = b"\x5a\x78"
FRAMING_VERSION = 1
SCHEMA_VERSION = 1

FRAME_FIELD, FRAME_DYN, FRAME_SYNC, FRAME_HEALTH = 0x01, 0x02, 0x03, 0x04

_HDR = struct.Struct("<BBHIQQ")          # 24
_FIELD_X = struct.Struct("<QHBB")        # 12
_MAG = struct.Struct("<HffffB")          # 19
_DYN_X = struct.Struct("<HH")            # 4
_DYN = struct.Struct("<HfffI")           # 18
_SYNC = struct.Struct("<QB7x")           # 16
_HEALTH_X = struct.Struct("<hHIIIQHH")   # 28


class DecodeError(Exception):
    pass


@dataclass
class WireMap:
    """Bidirectional u16-index <-> string sensor_id, per modality, from a descriptor."""
    mag_ids: list[str]
    dyn_ids: list[str]

    @classmethod
    def from_descriptor(cls, desc) -> "WireMap":
        mag, dyn = [], []
        for s in desc.sensors.values():
            if s.modality == "magnetic":
                mag.append(s.sensor_id)
            elif s.modality == "dynamics":
                dyn.append(s.sensor_id)
        return cls(mag, dyn)

    def mag_index(self, sensor_id: str) -> int:
        return self.mag_ids.index(sensor_id)

    def dyn_index(self, sensor_id: str) -> int:
        return self.dyn_ids.index(sensor_id)


# ---- bitmap helpers ----
def _pack_bitmap(flags: list[bool], n: int) -> bytes:
    out = bytearray((n + 7) // 8)
    for i in range(n):
        if i < len(flags) and flags[i]:
            out[i >> 3] |= 1 << (i & 7)
    return bytes(out)


def _unpack_bitmap(buf: bytes, off: int, n: int) -> tuple[list[bool], int]:
    nbytes = (n + 7) // 8
    bits = [bool(buf[off + (i >> 3)] & (1 << (i & 7))) for i in range(n)]
    return bits, off + nbytes


# ---- framing ----
def frame_packet(payload: bytes) -> bytes:
    head = bytes([FRAMING_VERSION]) + struct.pack("<H", len(payload)) + payload
    crc = zlib.crc32(head) & 0xFFFFFFFF
    return MAGIC + head + struct.pack("<I", crc)


def iter_packets(buf: bytes):
    """Yield (ver, payload) for each CRC-valid packet; resync on MAGIC."""
    i, n = 0, len(buf)
    while i + 5 <= n:
        if buf[i:i + 2] != MAGIC:
            i += 1
            continue
        ver = buf[i + 2]
        (length,) = struct.unpack_from("<H", buf, i + 3)
        start, end = i + 5, i + 5 + length
        if end + 4 > n:
            break
        payload = buf[start:end]
        (crc,) = struct.unpack_from("<I", buf, end)
        if zlib.crc32(buf[i + 2:end]) & 0xFFFFFFFF != crc:
            i += 1
            continue
        yield ver, payload
        i = end + 4


def _hdr(frame_type: int, fr) -> bytes:
    return _HDR.pack(frame_type, SCHEMA_VERSION,
                     int(getattr(fr, "descriptor_version", 0)) & 0xFFFF,
                     int(getattr(fr, "calib_version", 0)) & 0xFFFFFFFF,
                     int(getattr(fr, "frame_id", 0)), int(fr.t_capture_us))


# ---- encoders ----
def encode_field(fr: FieldFrame, wm: WireMap) -> bytes:
    n = len(fr.sensors)
    body = bytearray(_hdr(FRAME_FIELD, fr))
    body += _FIELD_X.pack(int(fr.trigger_id), n, 0, 0)
    for s in fr.sensors:
        body += _MAG.pack(wm.mag_index(s.sensor_id), float(s.bx), float(s.by),
                          float(s.bz), float(s.temp_c if s.temp_c is not None else 0.0),
                          int(s.status) & 0xFF)
    valid = fr.frame_valid if fr.frame_valid else [True] * n
    body += _pack_bitmap(valid, n)
    return frame_packet(bytes(body))


def encode_dyn(fr: DynFrame, wm: WireMap) -> bytes:
    n = len(fr.samples)
    body = bytearray(_hdr(FRAME_DYN, fr))
    body += _DYN_X.pack(n, 0)
    for s in fr.samples:
        body += _DYN.pack(wm.dyn_index(s.sensor_id), float(s.ax), float(s.ay),
                          float(s.az), int(s.dt_us) & 0xFFFFFFFF)
    valid = fr.frame_valid if fr.frame_valid else [True] * n
    body += _pack_bitmap(valid, n)
    return frame_packet(bytes(body))


def encode_sync(e: SyncEdge) -> bytes:
    body = _HDR.pack(FRAME_SYNC, SCHEMA_VERSION, 0, 0, 0, int(e.t_capture_us))
    body += _SYNC.pack(int(e.strobe_seq), 0 if e.edge == "rising" else 1)
    return frame_packet(body)


def encode_health(h: HealthFrame) -> bytes:
    body = bytearray(_HDR.pack(FRAME_HEALTH, SCHEMA_VERSION, 0,
                               int(h.calib_version) & 0xFFFFFFFF, 0, int(h.t_capture_us)))
    bus = h.bus_errors or []
    body += _HEALTH_X.pack(int(round((h.die_temp_c or 0.0) * 100)),
                           int(h.supply_mv or 0), int(h.usb_overruns),
                           int(h.usb_underruns), int(h.buffer_highwater),
                           int(h.uptime_us), len(bus), 0)
    for e in bus:
        body += struct.pack("<I", int(e) & 0xFFFFFFFF)
    return frame_packet(bytes(body))


# ---- decoders ----
def decode_payload(payload: bytes, wm: WireMap):
    ftype = payload[0]
    ft, sv, dver, cver, fid, tus = _HDR.unpack_from(payload, 0)
    off = _HDR.size
    if ft == FRAME_FIELD:
        trig, n, rng, _ = _FIELD_X.unpack_from(payload, off)
        off += _FIELD_X.size
        samples = []
        for _ in range(n):
            wid, bx, by, bz, tc, st = _MAG.unpack_from(payload, off)
            off += _MAG.size
            samples.append(MagSample(wm.mag_ids[wid], bx, by, bz, tc, st))
        valid, off = _unpack_bitmap(payload, off, n)
        return FieldFrame(frame_id=fid, trigger_id=trig, t_capture_us=tus,
                          calib_version=cver, descriptor_version=dver,
                          sensors=samples, frame_valid=valid)
    if ft == FRAME_DYN:
        n, _ = _DYN_X.unpack_from(payload, off)
        off += _DYN_X.size
        samples = []
        for _ in range(n):
            wid, ax, ay, az, dt = _DYN.unpack_from(payload, off)
            off += _DYN.size
            samples.append(DynSample(wm.dyn_ids[wid], ax, ay, az, dt))
        valid, off = _unpack_bitmap(payload, off, n)
        return DynFrame(frame_id=fid, t_capture_us=tus, samples=samples, frame_valid=valid)
    if ft == FRAME_SYNC:
        seq, edge = _SYNC.unpack_from(payload, off)
        return SyncEdge(strobe_seq=seq, t_capture_us=tus,
                        edge="rising" if edge == 0 else "falling")
    if ft == FRAME_HEALTH:
        (dt, mv, uo, uu, hw, up, nb, _) = _HEALTH_X.unpack_from(payload, off)
        off += _HEALTH_X.size
        bus = [struct.unpack_from("<I", payload, off + 4 * i)[0] for i in range(nb)]
        return HealthFrame(t_capture_us=tus, bus_errors=bus, die_temp_c=dt / 100.0,
                           supply_mv=mv, usb_overruns=uo, usb_underruns=uu,
                           buffer_highwater=hw, uptime_us=up, calib_version=cver)
    raise DecodeError(f"unknown frame_type {ft}")


def iter_frames(buf: bytes, wm: WireMap):
    for _ver, payload in iter_packets(buf):
        yield decode_payload(payload, wm)
