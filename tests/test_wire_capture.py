"""Real host path: wire codec round-trips, CRC resync, and a full
device-sim -> decode -> record -> manifest capture loop (hardware-free)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "contracts" / "python"))
sys.path.insert(0, str(ROOT / "src"))

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from sentrix_contracts import (load_descriptor, FieldFrame, MagSample, SyncEdge,
                               HealthFrame, WireMap, encode_field, encode_sync,
                               encode_health, iter_frames, frame_packet)
from sentrixcapture import capture, descriptors


def _desc():
    return load_descriptor(ROOT / "contracts" / "descriptors" / "Mark2_v1.json")


def test_field_frame_wire_roundtrip():
    d = _desc()
    wm = WireMap.from_descriptor(d)
    mags = [s.sensor_id for s in d.sensors.values() if s.modality == "magnetic"]
    fr = FieldFrame(frame_id=5, trigger_id=5, t_capture_us=12345, calib_version=2,
                    descriptor_version=42,
                    sensors=[MagSample(sid, j + 0.5, j + 1.25, j + 2.0, 25.0)
                             for j, sid in enumerate(mags)])
    out = list(iter_frames(encode_field(fr, wm), wm))
    assert len(out) == 1
    got = out[0]
    assert got.frame_id == 5 and got.trigger_id == 5 and got.t_capture_us == 12345
    assert got.calib_version == 2 and got.descriptor_version == 42
    assert [s.sensor_id for s in got.sensors] == mags
    assert got.sensors[3].bx == 3.5 and got.sensors[3].bz == 5.0


def test_sync_and_health_roundtrip():
    d = _desc()
    wm = WireMap.from_descriptor(d)
    buf = encode_sync(SyncEdge(strobe_seq=7, t_capture_us=999, edge="falling"))
    buf += encode_health(HealthFrame(t_capture_us=1000, die_temp_c=42.5, supply_mv=3300,
                                     usb_overruns=2, bus_errors=[0, 1, 3], calib_version=1))
    frames = list(iter_frames(buf, wm))
    assert isinstance(frames[0], SyncEdge) and frames[0].strobe_seq == 7
    assert frames[0].edge == "falling"
    assert isinstance(frames[1], HealthFrame)
    assert abs(frames[1].die_temp_c - 42.5) < 1e-6
    assert frames[1].bus_errors == [0, 1, 3]


def test_crc_corruption_drops_only_bad_packet():
    d = _desc()
    wm = WireMap.from_descriptor(d)
    p1 = frame_packet(b"\x01\x01" + b"\x00" * 30)  # junk but well-framed payload
    good = encode_sync(SyncEdge(strobe_seq=1, t_capture_us=5, edge="rising"))
    corrupt = bytearray(p1)
    corrupt[8] ^= 0xFF                              # flip a payload byte -> CRC fails
    frames = list(iter_frames(bytes(corrupt) + good, wm))
    # the corrupt packet is skipped; the good one still decodes
    assert any(isinstance(f, SyncEdge) and f.strobe_seq == 1 for f in frames)


def _write_input_parquet(path, d):
    mags = [s.sensor_id for s in d.sensors.values() if s.modality == "magnetic"]
    liss = [s.sensor_id for s in d.sensors.values() if s.modality == "dynamics"]
    n = 12
    cols = {"t_capture_us": pa.array(np.arange(n, dtype=np.int64) * 625),
            "frame_index": pa.array(np.arange(n, dtype=np.int64)),
            "trigger_id": pa.array(np.arange(n, dtype=np.int64))}
    for k, sid in enumerate(mags):
        cols[f"mag.{sid}.bx_uT"] = pa.array(np.full(n, k + 0.5, np.float32))
        cols[f"mag.{sid}.by_uT"] = pa.array(np.full(n, k + 1.0, np.float32))
        cols[f"mag.{sid}.bz_uT"] = pa.array(np.full(n, k + 2.0, np.float32))
    import json
    meta = {b"sentrixsim_meta": json.dumps(
        {"bmm_sensor_ids": mags, "lis_sensor_ids": liss}).encode()}
    pq.write_table(pa.table(cols).replace_schema_metadata(meta), path, compression="zstd")
    return mags, n


def test_full_capture_loop_replay(tmp_path):
    d = _desc()
    src = tmp_path / "episode.parquet"
    mags, n = _write_input_parquet(src, d)

    res = capture.record_replay(src, "Mark2_v1", out_root=tmp_path / "cap",
                                session_id="s001")
    assert res.n_field == n
    assert res.n_sync > 0 and res.n_health > 0
    assert res.manifest_path.exists()

    out = pq.read_table(res.raw_path)
    cs = out.column_names
    # recorded raw.parquet is sensor_id-keyed and matches the input field over the wire
    assert "mag.bmm_thumb_0.bx_uT" in cs
    assert out.num_rows == n
    col2 = np.asarray(out.column(f"mag.{mags[2]}.bx_uT").to_pylist(), np.float32)
    assert np.allclose(col2, 2 + 0.5)
    # descriptor snapshot copied next to the raw artifact
    assert (res.raw_path.parent / "descriptor.json").exists()
    # manifest carries device + ts_column contract for SentrixSync
    import json
    man = json.loads(res.manifest_path.read_text())
    assert man["devices"][0]["ts_column"] == "t_capture_us"
