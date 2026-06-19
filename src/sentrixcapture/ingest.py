"""Bounded ring buffer between the USB read thread and consumers (record/qa/viz).

Stub: defines the fan-out interface. Real impl uses a lock-free SPSC ring + a
dedicated draining thread; backpressure surfaces as health.usb_overruns.
"""
from __future__ import annotations

from collections import deque
from typing import Callable


class FrameBus:
    def __init__(self, capacity: int = 4096):
        self._buf: deque = deque(maxlen=capacity)
        self._subs: list[Callable] = []
        self.overruns = 0

    def subscribe(self, fn: Callable) -> None:
        self._subs.append(fn)

    def publish(self, frame) -> None:
        if len(self._buf) == self._buf.maxlen:
            self.overruns += 1
        self._buf.append(frame)
        for fn in self._subs:
            fn(frame)
