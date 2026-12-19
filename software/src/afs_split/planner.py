# SPDX-License-Identifier: Apache-2.0
"""Rank measured or supplied whole-session profiles. No speculative calls."""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Iterable, Optional

from .engine import CUTS


def _valid(number, name, *, positive=False):
    if (type(number) not in (int, float) or not isfinite(number)
            or number < 0 or (positive and number == 0)):
        raise ValueError(f"Invalid {name}: {number!r}")


@dataclass(frozen=True)
class Profile:
    """One entire session with the same task, quality and turn budget.

    Time is in ms, memory in MiB and byte counts include lifecycle frames.
    Edge time includes queueing. Both rates use decimal Mbit/s.
    """

    cut: str
    local_ms: float
    edge_ms: float
    device_mib: float
    exchanges: int
    up_bytes: int
    down_bytes: int

    def __post_init__(self):
        if self.cut not in CUTS:
            raise ValueError("Unknown placement")
        for name in ("local_ms", "edge_ms", "device_mib", "exchanges", "up_bytes", "down_bytes"):
            _valid(getattr(self, name), name)
        for name in ("exchanges", "up_bytes", "down_bytes"):
            if type(getattr(self, name)) is not int:
                raise ValueError(f"{name} must be an integer")
        if self.cut == "E" and any((self.exchanges, self.edge_ms, self.up_bytes, self.down_bytes)):
            raise ValueError("E is fully local")
        if self.cut != "E" and self.exchanges == 0:
            raise ValueError("Remote execution needs at least one exchange")


@dataclass(frozen=True)
class Constraints:
    rtt_ms: float
    uplink_mbps: float
    downlink_mbps: float
    device_mib: float
    deadline_ms: Optional[float] = None
    allowed: tuple[str, ...] = CUTS
    edge_available: bool = True

    def __post_init__(self):
        for k in ("rtt_ms", "device_mib"):
            _valid(getattr(self, k), k)
        for k in ("uplink_mbps", "downlink_mbps"):
            _valid(getattr(self, k), k, positive=True)
        if self.deadline_ms is not None:
            _valid(self.deadline_ms, "deadline_ms")
        if type(self.edge_available) is not bool:
            raise ValueError("edge_available must be a boolean")
        if isinstance(self.allowed, str) or not set(self.allowed) <= set(CUTS):
            raise ValueError("allowed must be a collection of valid cuts")
        object.__setattr__(self, "allowed", tuple(self.allowed))


@dataclass(frozen=True)
class Estimate:
    cut: str
    total_ms: float
    compute_ms: float
    rtt_cost_ms: float
    upload_ms: float
    download_ms: float
    excluded: tuple[str, ...]


def rank(profiles: Iterable[Profile], limits: Constraints) -> list[Estimate]:
    """Return a cost breakdown for every candidate, including excluded ones."""
    rows = []
    seen = set()
    for p in profiles:
        if p.cut in seen:
            raise ValueError(f"Duplicate placement: {p.cut}")
        seen.add(p.cut)
        work = p.local_ms + p.edge_ms
        rtt = p.exchanges * limits.rtt_ms
        up = 8 * p.up_bytes / (1000 * limits.uplink_mbps)
        down = 8 * p.down_bytes / (1000 * limits.downlink_mbps)
        total = work + rtt + up + down
        reasons = []
        if p.cut not in limits.allowed:
            reasons.append("policy")
        if not limits.edge_available and p.cut != "E":
            reasons.append("offline")
        if p.device_mib > limits.device_mib:
            reasons.append("device_memory")
        if limits.deadline_ms is not None and total > limits.deadline_ms:
            reasons.append("deadline")
        rows.append(Estimate(p.cut, total, work, rtt, up, down, tuple(reasons)))
    return sorted(rows, key=lambda r: (bool(r.excluded), r.total_ms, r.cut))


def choose(profiles: Iterable[Profile], limits: Constraints) -> Optional[str]:
    """Return None if no allowed cut fits, never silently violate a budget."""
    valid = [r for r in rank(profiles, limits) if not r.excluded]
    return valid[0].cut if valid else None
