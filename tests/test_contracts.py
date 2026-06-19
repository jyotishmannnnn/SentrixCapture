"""Topology-driven contract tests. The acceptance principle: counts/columns come
from the descriptor, never from code. A second descriptor with a different count
must work with NO code change.

Canonical Mark2_v1 is generated from SentrixSim's build_topology (see
contracts/tools/gen_mark2_v1.py), so sensor_ids are the simulator's
(bmm_<finger>_<k> / lis_<finger>)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "contracts" / "python"))
sys.path.insert(0, str(ROOT / "src"))

from sentrix_contracts import load_descriptor, mag_columns, dyn_columns, column_for, parse_column, FieldFrame, MagSample
from sentrixcapture import record


def _mark2():
    return load_descriptor(ROOT / "contracts" / "descriptors" / "Mark2_v1.json")


def test_mark2_counts():
    d = _mark2()
    assert d.descriptor_version == "Mark2_v1"
    assert d.n_mag == 21
    assert d.n_dyn == 3


def test_columns_sensor_id_keyed():
    d = _mark2()
    cols = mag_columns(d) + dyn_columns(d)
    # 21 mag * 3 B  +  3 dyn * (3 accel + 1 temp) = 63 + 12 = 75
    assert len(cols) == 21 * 3 + 3 * 4
    assert "mag.bmm_thumb_0.bx_uT" in cols
    assert "dyn.lis_thumb.ax_g" in cols
    assert "dyn.lis_thumb.temp_c" in cols
    # no ordinal Layout-B name baked into any column
    assert not any(c.startswith("tactile.b") for c in cols)


def test_column_roundtrip():
    assert parse_column(column_for("bmm_index_2", "bz")) == ("bmm_index_2", "bz")
    assert parse_column("dyn.lis_index.temp_c") == ("lis_index", "temp")
    assert parse_column("t_capture_us") is None


def test_neighbors_from_descriptor():
    d = _mark2()
    assert set(d.neighbors("bmm_thumb_0")) == {"bmm_thumb_1", "bmm_thumb_2", "bmm_thumb_3"}
    assert d.cluster_of("bmm_index_0").id == "index"


def test_record_table_shape():
    d = _mark2()
    fr = FieldFrame(frame_id=0, trigger_id=0, t_capture_us=1000, calib_version=1,
                    descriptor_version=1,
                    sensors=[MagSample(s.sensor_id, 1.0, 2.0, 3.0, 25.0)
                             for s in d.sensors.values() if s.modality == "magnetic"])
    cols = record.field_frames_to_arrays(d, [fr])
    assert cols["mag.bmm_thumb_0.bx_uT"] == [1.0]
    assert cols["t_capture_us"] == [1000]
    assert len(cols["bmm_thumb_0.valid"]) == 1


def test_topology_independent_of_count():
    """Simulate a hypothetical smaller revision by trimming the descriptor in-memory.
    Column generation must adapt with zero code change."""
    d = _mark2()
    keep = [s for s in d.sensors.values() if s.modality == "magnetic"][:5]
    d.sensors = {s.sensor_id: s for s in keep}
    assert d.n_mag == 5
    assert len(mag_columns(d)) == 5 * 3
