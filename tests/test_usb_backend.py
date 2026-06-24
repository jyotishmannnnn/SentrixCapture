"""CAPUSB-0 — host pyusb reader path, validated without hardware.

A FakeEndpoint (pyusb `read(size, timeout)` contract) is fed REAL wire bytes from
`devicesim.replay_parquet`, then driven through the production chunk -> decode ->
record path. No board, no pyusb dependency needed for these tests.
"""
from __future__ import annotations

import sys
from array import array
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from sentrix_contracts import (FieldFrame, WireMap, bundled_descriptor_path,
                               load_descriptor)
from sentrixcapture import capture, descriptors, devicesim, transport
from sentrixcapture.usb_backend import iter_usb_chunks, parse_get_info


class FakeTimeout(Exception):
    """Stands in for usb.core.USBTimeoutError."""


class FakeEndpoint:
    """Minimal pyusb bulk-IN endpoint: hands out the byte blob in fixed slices,
    then raises a timeout (mimics a drained device)."""
    def __init__(self, data: bytes, chunk: int = 64):
        self._chunks = [data[i:i + chunk] for i in range(0, len(data), chunk)]
        self._i = 0

    def read(self, size, timeout):           # noqa: ARG002 - pyusb signature
        if self._i >= len(self._chunks):
            raise FakeTimeout()
        c = self._chunks[self._i]
        self._i += 1
        return array("B", c)                 # pyusb returns array('B')


def _desc():
    return load_descriptor(bundled_descriptor_path("Mark2_v1"))


def _episode_bytes(tmp_path) -> tuple[bytes, int]:
    """Real wire bytes for a small canonical episode via devicesim."""
    d = _desc()
    mags = [s.sensor_id for s in d.sensors.values() if s.modality == "magnetic"]
    n = 10
    cols = {"t_master_us": pa.array(np.arange(n, dtype=np.int64) * 625),
            "frame_index": pa.array(np.arange(n, dtype=np.int64)),
            "trigger_id": pa.array(np.arange(n, dtype=np.int64))}
    for k, sid in enumerate(mags):
        cols[f"mag.{sid}.bx_uT"] = pa.array(np.full(n, k + 0.5, np.float32))
        cols[f"mag.{sid}.by_uT"] = pa.array(np.full(n, k + 1.0, np.float32))
        cols[f"mag.{sid}.bz_uT"] = pa.array(np.full(n, k + 2.0, np.float32))
    import json
    meta = {b"sentrixsim_meta": json.dumps(
        {"bmm_sensor_ids": mags, "lis_sensor_ids": []}).encode()}
    src = tmp_path / "episode.parquet"
    pq.write_table(pa.table(cols).replace_schema_metadata(meta), src, compression="zstd")
    blob = devicesim.replay_parquet(src, d)
    return bytes(blob), n


# --------------------------------------------------------------------------- #
def test_chunks_reassemble_to_original_stream(tmp_path):
    blob, _ = _episode_bytes(tmp_path)
    ep = FakeEndpoint(blob, chunk=64)
    out = b"".join(iter_usb_chunks(ep, packet_size=64, timeout_exc=FakeTimeout,
                                   stop_on_timeout=True))
    assert out == blob                       # no bytes lost / reordered


def test_usb_chunks_decode_to_frames(tmp_path):
    blob, n = _episode_bytes(tmp_path)
    d = _desc()
    wm = WireMap.from_descriptor(d)
    ep = FakeEndpoint(blob, chunk=50)        # odd size: split mid-packet
    chunks = iter_usb_chunks(ep, packet_size=50, timeout_exc=FakeTimeout,
                             stop_on_timeout=True)
    frames = list(transport.read_stream(chunks, wm))
    fields = [f for f in frames if isinstance(f, FieldFrame)]
    assert len(fields) == n
    assert fields[0].n_mag == d.n_mag        # resync across chunk boundaries worked


def test_usb_chunks_feed_record_session(tmp_path):
    blob, n = _episode_bytes(tmp_path)
    d = _desc()
    dpath = bundled_descriptor_path("Mark2_v1")
    dhash = descriptors.compute_hash(dpath)
    ep = FakeEndpoint(blob, chunk=37)
    chunks = iter_usb_chunks(ep, packet_size=37, timeout_exc=FakeTimeout,
                             stop_on_timeout=True)
    res = capture.record_session(
        d, chunks, out_root=tmp_path / "cap", session_id="s_usb",
        device_uid="glove_usb", descriptor_path=dpath, descriptor_hash=dhash)
    assert res.n_field == n
    t = pq.read_table(res.raw_path)
    assert t.num_rows == n
    assert "mag.bmm_thumb_0.bx_uT" in t.column_names


def test_iter_usb_chunks_stop_and_maxreads():
    ep = FakeEndpoint(b"\x00" * 320, chunk=64)          # 5 chunks available
    assert len(list(iter_usb_chunks(ep, packet_size=64, max_reads=2,
                                    timeout_exc=FakeTimeout))) == 2
    ep2 = FakeEndpoint(b"\x00" * 320, chunk=64)
    flag = {"stop": False}
    got = []
    for c in iter_usb_chunks(ep2, packet_size=64, timeout_exc=FakeTimeout,
                             stop=lambda: flag["stop"]):
        got.append(c)
        flag["stop"] = True                              # stop after first
    assert len(got) == 1


def test_parse_get_info():
    # fw 0.1, descriptor_version=0, calib=1, n_mag=2, n_dyn=1
    raw = bytes([0, 1, 0, 0, 1, 2, 1, 0])
    info = parse_get_info(raw)
    assert info == {"fw_version": "0.1", "descriptor_version": 0,
                    "calib_version": 1, "n_mag": 2, "n_dyn": 1}
    with pytest.raises(Exception):
        parse_get_info(b"\x00\x01")
