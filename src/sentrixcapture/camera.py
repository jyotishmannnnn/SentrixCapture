"""Camera capture + genlock alignment. Stub behind the `camera` extra.

Strobe-driven trigger-in where the camera supports it (true genlock); otherwise map
each frame PTS to the nearest strobe edge into frames.parquet (pts_us, strobe_seq).
Capture records the mapping only; SentrixSync reconciles vision<->tactile.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class CameraConfig:
    cam_id: str
    kind: str = "rgbd"          # rgb | rgbd | depth | mono
    model: str = ""
    genlocked: bool = True


def open_camera(cfg: CameraConfig):
    raise NotImplementedError("camera stub - requires pyrealsense2/opencv (`camera` extra)")
