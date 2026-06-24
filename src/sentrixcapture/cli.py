"""SentrixCapture CLI. Engine-as-library is primary; this is a thin client."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__, descriptors


def _cmd_version(_):
    print(f"SentrixCapture {__version__}")


def _cmd_inspect(args):
    desc = descriptors.load(args.descriptor)
    from sentrix_contracts import mag_columns, dyn_columns
    print(f"descriptor : {desc.descriptor_version}  ({desc.device_class})")
    print(f"modalities : {', '.join(desc.modalities)}")
    print(f"n_mag      : {desc.n_mag}")
    print(f"n_dyn      : {desc.n_dyn}")
    print(f"clusters   : {', '.join(desc.clusters)}")
    print(f"columns    : {len(mag_columns(desc)) + len(dyn_columns(desc))} payload columns")


def _cmd_validate(args):
    errs = descriptors.validate(descriptors.descriptor_path(args.descriptor)
                                if not args.descriptor.endswith(".json") else args.descriptor)
    h = descriptors.compute_hash(descriptors.descriptor_path(args.descriptor)
                                 if not args.descriptor.endswith(".json") else args.descriptor)
    if errs:
        print("INVALID:")
        for e in errs:
            print(f"  - {e}")
        sys.exit(1)
    print(f"valid. hash = {h}")


def _cmd_discover(_):
    print("USB discovery requires the `usb` extra (pyusb). Stub in v0.1.0.")


def _cmd_record(args):
    from . import capture
    if args.from_usb:
        # Live USB capture (CAPUSB-0). Needs the `usb` extra + a real glove.
        from . import descriptors, usb_backend
        dpath = descriptors.descriptor_path(args.descriptor) \
            if not str(args.descriptor).endswith(".json") else Path(args.descriptor)
        desc = descriptors.load(str(args.descriptor))
        res = usb_backend.capture_from_usb(
            desc, out_root=args.out, session_id=args.session,
            device_uid=args.device_uid, descriptor_path=dpath,
            descriptor_hash=descriptors.compute_hash(dpath), emit_mcap=args.mcap)
    elif args.from_sim:
        res = capture.record_replay(args.from_sim, args.descriptor, out_root=args.out,
                                    session_id=args.session, device_uid=args.device_uid,
                                    emit_mcap=args.mcap)
    else:
        print("Provide --from-sim <episode.parquet> (hardware-free replay) or "
              "--from-usb (live glove, needs the `usb` extra + a board). See docs/DESKTOP.md.")
        return
    print(json.dumps({
        "session_dir": str(res.session_dir),
        "manifest": str(res.manifest_path),
        "field_frames": res.n_field, "sync_edges": res.n_sync,
        "health_frames": res.n_health,
        "mcap": str(res.mcap_path) if res.mcap_path else None,
    }, indent=2))


def main(argv=None):
    p = argparse.ArgumentParser(prog="sentrixcapture")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("version").set_defaults(fn=_cmd_version)
    sp = sub.add_parser("inspect"); sp.add_argument("descriptor"); sp.set_defaults(fn=_cmd_inspect)
    sp = sub.add_parser("validate-descriptor"); sp.add_argument("descriptor"); sp.set_defaults(fn=_cmd_validate)
    sub.add_parser("discover").set_defaults(fn=_cmd_discover)
    rp = sub.add_parser("record", help="record a session (live USB or --from-sim replay)")
    rp.add_argument("--from-sim", default=None, help="SentrixSim raw parquet to replay over the wire")
    rp.add_argument("--from-usb", action="store_true",
                    help="live capture from a connected glove (CAPUSB-0; needs the `usb` extra)")
    rp.add_argument("--descriptor", default="Mark2_v1", help="topology descriptor version or path")
    rp.add_argument("--session", default="s001")
    rp.add_argument("--device-uid", default="glove_sim")
    rp.add_argument("--out", default="./captures")
    rp.add_argument("--mcap", action="store_true",
                    help="also write raw.mcap (needs the `mcap` extra)")
    rp.set_defaults(fn=_cmd_record)
    args = p.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
