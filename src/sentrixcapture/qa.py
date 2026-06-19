"""Live capture QA. Computes ephemeral health metrics (dropout rate, intra-array
skew estimate, thermal, link errors) and gates a take. Derived signals here are
for monitoring ONLY - never written as data."""
from __future__ import annotations

from dataclasses import dataclass

from sentrix_contracts import HealthFrame


@dataclass
class QAThresholds:
    max_dropout_frac: float = 0.01
    max_die_temp_c: float = 75.0
    max_usb_overruns: int = 0


@dataclass
class QAVerdict:
    ok: bool
    reasons: list[str]


def evaluate(health: HealthFrame, dropout_frac: float, th: QAThresholds = QAThresholds()) -> QAVerdict:
    reasons = []
    if dropout_frac > th.max_dropout_frac:
        reasons.append(f"dropout {dropout_frac:.3f} > {th.max_dropout_frac}")
    if health.die_temp_c is not None and health.die_temp_c > th.max_die_temp_c:
        reasons.append(f"die_temp {health.die_temp_c} > {th.max_die_temp_c}")
    if health.usb_overruns > th.max_usb_overruns:
        reasons.append(f"usb_overruns {health.usb_overruns}")
    return QAVerdict(ok=not reasons, reasons=reasons)
