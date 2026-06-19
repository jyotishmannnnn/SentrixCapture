"""Load + validate topology descriptors. Thin wrapper over sentrix_contracts that
adds JSON-Schema validation and hash computation."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from sentrix_contracts import Descriptor, load_descriptor

_SCHEMA_DIR = Path(__file__).resolve().parents[2] / "contracts" / "schemas"
_DESC_DIR = Path(__file__).resolve().parents[2] / "contracts" / "descriptors"


def descriptor_path(version: str) -> Path:
    return _DESC_DIR / f"{version}.json"


def load(version_or_path: str) -> Descriptor:
    p = Path(version_or_path)
    if not p.exists():
        p = descriptor_path(version_or_path)
    return load_descriptor(p)


def compute_hash(path: str | Path) -> str:
    """sha256 over the canonicalized body (descriptor_hash field zeroed)."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    raw.pop("descriptor_hash", None)
    canon = json.dumps(raw, sort_keys=True, separators=(",", ":")).encode()
    return "sha256:" + hashlib.sha256(canon).hexdigest()


def validate(path: str | Path) -> list[str]:
    """Validate against topology_descriptor.schema.json. Returns list of errors."""
    try:
        import jsonschema  # optional dep
    except ImportError:
        import warnings
        warnings.warn("jsonschema not installed; skipped schema validation (structural load still ran)")
        return []
    schema = json.loads((_SCHEMA_DIR / "topology_descriptor.schema.json").read_text("utf-8"))
    inst = json.loads(Path(path).read_text("utf-8"))
    v = jsonschema.Draft202012Validator(schema)
    return [f"{'/'.join(map(str, e.path))}: {e.message}" for e in v.iter_errors(inst)]
