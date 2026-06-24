"""CAPUSB-0 — host USB bulk reader (pyusb backend).

Closes the live-USB seam: enumerate the RP2350 glove, drain the bulk-IN frame
pipe (EP 0x81), and yield raw byte chunks that flow straight into the existing,
tested decode/record path (`transport.read_stream` -> `capture.record_session`).
No wire/protocol logic lives here — this is transport plumbing only.

Design: the pyusb endpoint is *injectable*. `iter_usb_chunks` takes any object
exposing pyusb's `ep.read(size, timeout)` contract, so the full chunk -> decode
-> record path is exercisable with a fake endpoint (devicesim bytes) — no board.
`open_bulk_in` / `read_info` are the only parts that touch real hardware and
import pyusb lazily (the optional `usb` extra).

Matches CAPFW-0 firmware: vendor class, VID 0xCAFE / PID 0x4001 (development
placeholders), bulk IN 0x81, EP0 GET_INFO (bRequest 0x01).
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable, Iterator

# Development USB identity (must track firmware usb_descriptors.c / CAPFW-0).
SENTRIX_USB_VID = 0xCAFE
SENTRIX_USB_PID = 0x4001
EP_BULK_IN = 0x81

# Vendor control request numbers (docs/USB_PROTOCOL.md).
REQ_GET_INFO = 0x01


class UsbBackendError(RuntimeError):
    pass


class NoDeviceError(UsbBackendError):
    pass


# --------------------------------------------------------------------------- #
# Chunk reader (hardware-agnostic; testable with a fake endpoint)
# --------------------------------------------------------------------------- #
def iter_usb_chunks(ep_in, *, packet_size: int = 512, timeout_ms: int = 1000,
                    max_reads: int | None = None,
                    stop: Callable[[], bool] | None = None,
                    timeout_exc: type[BaseException] | tuple = (),
                    stop_on_timeout: bool = False) -> Iterator[bytes]:
    """Yield byte chunks from a bulk-IN endpoint.

    `ep_in` is anything with pyusb's ``read(size, timeout) -> buffer`` contract.
    Stops when: `stop()` returns True, `max_reads` reached, a zero-length read is
    returned, or (when `stop_on_timeout`) the endpoint raises `timeout_exc`. For a
    live session leave `stop_on_timeout=False` and pass a `stop` predicate; for a
    bounded drain (a finite device buffer / a fake) set `stop_on_timeout=True`.
    """
    reads = 0
    while True:
        if stop is not None and stop():
            return
        if max_reads is not None and reads >= max_reads:
            return
        try:
            data = ep_in.read(packet_size, timeout_ms)
        except timeout_exc:  # type: ignore[misc]
            if stop_on_timeout:
                return
            continue
        if data is None or len(data) == 0:
            return
        yield bytes(bytearray(data))
        reads += 1


def parse_get_info(raw: bytes) -> dict:
    """Decode the 8-byte GET_INFO reply (firmware usb.c).

    Layout: fw_major, fw_minor, descriptor_version u16 LE, calib u8, n_mag u8,
    n_dyn u8, reserved.
    """
    if len(raw) < 8:
        raise UsbBackendError(f"GET_INFO reply too short: {len(raw)} bytes")
    b = bytes(raw)
    return {
        "fw_version": f"{b[0]}.{b[1]}",
        "descriptor_version": b[2] | (b[3] << 8),
        "calib_version": b[4],
        "n_mag": b[5],
        "n_dyn": b[6],
    }


# --------------------------------------------------------------------------- #
# Real hardware (pyusb; imported lazily so the module + tests load without it)
# --------------------------------------------------------------------------- #
def _usb():
    try:
        import usb.core  # noqa: F401
        import usb.util  # noqa: F401
        return __import__("usb.core", fromlist=["core"]), __import__("usb.util", fromlist=["util"])
    except ImportError as e:  # pragma: no cover - environment-dependent
        raise UsbBackendError(
            "pyusb is required for live USB capture (install sentrixcapture[usb] "
            "+ a libusb backend; on Windows bind WinUSB via Zadig)") from e


def open_bulk_in(vid: int = SENTRIX_USB_VID, pid: int = SENTRIX_USB_PID, *,
                 serial: str | None = None):
    """Find + open the device and return (device, bulk_in_endpoint). Live only."""
    core, util = _usb()
    match = {"idVendor": vid, "idProduct": pid}
    dev = core.find(**match) if serial is None else core.find(
        custom_match=lambda d: d.idVendor == vid and d.idProduct == pid
        and _serial(d) == serial)
    if dev is None:
        raise NoDeviceError(
            f"no Sentrix device at VID={vid:#06x} PID={pid:#06x}"
            + (f" serial={serial!r}" if serial else ""))
    try:  # Linux: release any kernel driver holding the interface
        if hasattr(dev, "is_kernel_driver_active") and dev.is_kernel_driver_active(0):
            dev.detach_kernel_driver(0)
    except Exception:  # noqa: BLE001 - best effort, not all platforms support it
        pass
    dev.set_configuration()
    cfg = dev.get_active_configuration()
    intf = cfg[(0, 0)]
    ep_in = util.find_descriptor(
        intf, custom_match=lambda e: (
            util.endpoint_direction(e.bEndpointAddress) == util.ENDPOINT_IN
            and util.endpoint_type(e.bmAttributes) == util.ENDPOINT_TYPE_BULK))
    if ep_in is None:
        raise UsbBackendError("device has no bulk-IN endpoint (expected 0x81)")
    return dev, ep_in


def _serial(dev) -> str | None:
    try:
        import usb.util
        return usb.util.get_string(dev, dev.iSerialNumber)
    except Exception:  # noqa: BLE001
        return None


def read_info(dev) -> dict:
    """Issue the EP0 GET_INFO vendor request and decode it. Live only."""
    # bmRequestType: device-to-host (0x80) | vendor (0x40) | device (0x00) = 0xC0
    raw = dev.ctrl_transfer(0xC0, REQ_GET_INFO, 0, 0, 8)
    return parse_get_info(bytes(raw))


def live_timeout_exc() -> tuple:
    """The pyusb timeout exception(s), for `iter_usb_chunks(timeout_exc=...)`."""
    core, _ = _usb()
    exc = getattr(core, "USBTimeoutError", None)
    return (exc,) if exc is not None else ()


# --------------------------------------------------------------------------- #
# Convenience: live capture straight to a recorded session
# --------------------------------------------------------------------------- #
def capture_from_usb(descriptor, *, out_root: str | Path, session_id: str,
                     device_uid: str, descriptor_path: str | Path,
                     descriptor_hash: str, vid: int = SENTRIX_USB_VID,
                     pid: int = SENTRIX_USB_PID, serial: str | None = None,
                     emit_mcap: bool = False, packet_size: int = 512,
                     timeout_ms: int = 1000,
                     stop: Callable[[], bool] | None = None, **record_kw):
    """Open the glove, drain EP 0x81, and record a session (live only).

    Thin wiring over the tested `capture.record_session` — the chunk stream is the
    only new piece. Pass a `stop` predicate (e.g. a deadline / Ctrl-C flag) to end
    a live capture; otherwise it runs until the device stops yielding.
    """
    from . import capture
    _dev, ep_in = open_bulk_in(vid, pid, serial=serial)
    chunks = iter_usb_chunks(ep_in, packet_size=packet_size, timeout_ms=timeout_ms,
                             stop=stop, timeout_exc=live_timeout_exc(),
                             stop_on_timeout=stop is None)
    return capture.record_session(
        descriptor, chunks, out_root=out_root, session_id=session_id,
        device_uid=device_uid, descriptor_path=descriptor_path,
        descriptor_hash=descriptor_hash, emit_mcap=emit_mcap, **record_kw)
