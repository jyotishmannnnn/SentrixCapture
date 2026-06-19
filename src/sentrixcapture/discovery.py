"""Glove discovery: enumerate USB devices, read GET_INFO/GET_DESCRIPTOR, derive a
stable device_uid from the serial. Stub - real impl behind the `usb` extra."""
from __future__ import annotations

from dataclasses import dataclass

VENDOR_ID = 0x2E8A  # Raspberry Pi (RP2350) - placeholder until a real VID/PID is assigned
PRODUCT_ID = 0x0001


@dataclass
class DiscoveredDevice:
    device_uid: str
    descriptor_version: str
    calib_version: int
    fw_version: str


def enumerate_devices() -> list[DiscoveredDevice]:
    raise NotImplementedError("USB enumeration stub - requires pyusb (`usb` extra)")
