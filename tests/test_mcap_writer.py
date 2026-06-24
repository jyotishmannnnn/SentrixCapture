"""CAPMCAP-1 — MCAP writer round-trip + record-path integration."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

pytest.importorskip("mcap")
from mcap.reader import make_reader

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from sentrix_contracts import (DynFrame, DynSample, FieldFrame, HealthFrame,
                               MagSample, SyncEdge)
from sentrixcapture.mcap_writer import CHANNELS, write_mcap, write_mcap_from_frames


def _read(path: Path) -> dict[str, list]:
    msgs: dict[str, list] = {}
    times: dict[str, list] = {}
    with open(path, "rb") as fh:
        for _schema, channel, message in make_reader(fh).iter_messages():
            msgs.setdefault(channel.topic, []).append(json.loads(message.data))
            times.setdefault(channel.topic, []).append(message.log_time)
    return msgs, times


def _frames():
    fields = [FieldFrame(
        frame_id=7, trigger_id=3, t_capture_us=1000, calib_version=2,
        descriptor_version=1,
        sensors=[MagSample("m0", 1.0, 2.0, 3.0, 25.0, 0),
                 MagSample("m1", 4.0, 5.0, 6.0, None, 0)],
        frame_valid=[True, False], sat_mask=[False, True])]
    dyns = [DynFrame(frame_id=7, t_capture_us=1000,
                     samples=[DynSample("a0", 0.1, 0.2, 0.3, 625)], frame_valid=[True])]
    edges = [SyncEdge(strobe_seq=11, t_capture_us=1000, edge="rising")]
    healths = [HealthFrame(t_capture_us=1000, die_temp_c=30.5, supply_mv=3300,
                           bus_errors=[0, 1], dropout_mask=[False, True],
                           usb_overruns=2, uptime_us=999, fw_version="fw1",
                           descriptor_version=1, calib_version=2)]
    return fields, dyns, edges, healths


def test_roundtrip_all_channels(tmp_path):
    fields, dyns, edges, healths = _frames()
    p = write_mcap(tmp_path / "raw.mcap", fields=fields, dyns=dyns, edges=edges,
                   healths=healths)
    assert p.exists()
    msgs, times = _read(p)

    assert set(msgs) == set(CHANNELS)
    tac = msgs["tactile_field"][0]
    assert tac["sensor_ids"] == ["m0", "m1"]
    assert tac["B_uT"][0] == [1.0, 2.0, 3.0]
    assert tac["temp_c"] == [25.0, None]
    assert tac["valid"] == [True, False]
    assert tac["saturated"] is True
    assert msgs["dynamics_accel"][0]["accel_g"][0] == pytest.approx([0.1, 0.2, 0.3])
    assert msgs["dynamics_accel"][0]["dt_us"] == [625]
    assert msgs["sync_strobe"][0] == {"t_us": 1000, "strobe_seq": 11, "edge": "rising"}
    assert msgs["health"][0]["die_temp_c"] == 30.5
    assert msgs["health"][0]["bus_errors"] == [0, 1]
    # log_time is t_capture_us in ns
    assert times["tactile_field"][0] == 1000 * 1000


def test_from_frames_splits_by_type(tmp_path):
    fields, dyns, edges, healths = _frames()
    mixed = [*fields, *dyns, *edges, *healths]
    p = write_mcap_from_frames(mixed, tmp_path / "m.mcap")
    msgs, _ = _read(p)
    assert {k: len(v) for k, v in msgs.items()} == {
        "tactile_field": 1, "dynamics_accel": 1, "sync_strobe": 1, "health": 1}


def test_empty_streams_still_register_channels(tmp_path):
    fields, _, _, _ = _frames()
    p = write_mcap(tmp_path / "only_field.mcap", fields=fields)  # no dyn/sync/health
    # all four channels registered (self-describing) even with no messages
    topics = set()
    with open(p, "rb") as fh:
        reader = make_reader(fh)
        for ch in reader.get_summary().channels.values():
            topics.add(ch.topic)
    assert set(CHANNELS) <= topics


# ---- record-path integration: record_replay --mcap ----
def _desc():
    from sentrixcapture import descriptors
    from sentrix_contracts import bundled_descriptor_path
    return descriptors.load(str(bundled_descriptor_path("Mark2_v1")))


def _write_episode(path, d):
    mags = [s.sensor_id for s in d.sensors.values() if s.modality == "magnetic"]
    liss = [s.sensor_id for s in d.sensors.values() if s.modality == "dynamics"]
    n = 8
    cols = {"t_capture_us": pa.array(np.arange(n, dtype=np.int64) * 625),
            "frame_index": pa.array(np.arange(n, dtype=np.int64)),
            "trigger_id": pa.array(np.arange(n, dtype=np.int64))}
    for k, sid in enumerate(mags):
        cols[f"mag.{sid}.bx_uT"] = pa.array(np.full(n, k + 0.5, np.float32))
        cols[f"mag.{sid}.by_uT"] = pa.array(np.full(n, k + 1.0, np.float32))
        cols[f"mag.{sid}.bz_uT"] = pa.array(np.full(n, k + 2.0, np.float32))
    meta = {b"sentrixsim_meta": json.dumps(
        {"bmm_sensor_ids": mags, "lis_sensor_ids": liss}).encode()}
    pq.write_table(pa.table(cols).replace_schema_metadata(meta), path, compression="zstd")
    return n


def test_record_replay_emits_mcap(tmp_path):
    from sentrixcapture import capture
    d = _desc()
    src = tmp_path / "episode.parquet"
    n = _write_episode(src, d)
    res = capture.record_replay(src, "Mark2_v1", out_root=tmp_path / "cap",
                                session_id="s001", emit_mcap=True)
    assert res.mcap_path is not None and res.mcap_path.exists()
    msgs, _ = _read(res.mcap_path)
    assert len(msgs.get("tactile_field", [])) == n
    # manifest now truthfully references the mcap
    man = json.loads(res.manifest_path.read_text())
    assert man["devices"][0]["raw_mcap_ref"] == "raw.mcap"
