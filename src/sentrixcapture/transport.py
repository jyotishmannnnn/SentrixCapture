"""USB framing decode. Delegates to the shared authoritative codec
(sentrix_contracts.wire) so host and firmware never drift. Real USB I/O (pyusb)
plugs in behind `read_stream`; decode is pure and unit-testable from bytes.
"""
from __future__ import annotations

from typing import Iterable, Iterator

from sentrix_contracts import WireMap, iter_frames, iter_packets
from sentrix_contracts.wire import MAGIC, decode_payload

__all__ = ["MAGIC", "iter_packets", "decode_payload", "decode_stream", "read_stream"]


def decode_stream(buf: bytes, wiremap: WireMap) -> Iterator:
    """Decode a whole byte buffer into frame dataclasses."""
    yield from iter_frames(buf, wiremap)


def _consume(buf: bytes, wiremap: WireMap):
    """Decode complete packets from the front of `buf`. Return (frames, n_consumed)
    where n_consumed is the offset past the last fully-decoded packet."""
    import struct
    import zlib
    frames, i, n = [], 0, len(buf)
    while i + 5 <= n:
        if buf[i:i + 2] != MAGIC:
            i += 1
            continue
        (length,) = struct.unpack_from("<H", buf, i + 3)
        end = i + 5 + length
        if end + 4 > n:
            break  # partial packet; wait for more bytes
        (crc,) = struct.unpack_from("<I", buf, end)
        if zlib.crc32(buf[i + 2:end]) & 0xFFFFFFFF == crc:
            frames.append(decode_payload(buf[i + 5:end], wiremap))
        i = end + 4
    return frames, i


def read_stream(chunks: Iterable[bytes], wiremap: WireMap) -> Iterator:
    """Decode frames from a (possibly chunked / live) byte source, carrying a
    resync buffer across chunk boundaries. A real USB backend yields bulk-IN
    transfers here; the device simulator yields one chunk."""
    buf = bytearray()
    for chunk in chunks:
        buf += chunk
        frames, consumed = _consume(bytes(buf), wiremap)
        for fr in frames:
            yield fr
        del buf[:consumed]
