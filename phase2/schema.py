"""Common ScanSample stream schema shared by ALL PLC adapters."""

from dataclasses import asdict, dataclass
from typing import Any

COLUMNS = [
    "seq",
    "t_ns",
    "dt_ns",
    "rtt_ns",
    "heartbeat",
    "enable",
    "route_bit",
    "present",
    "motor",
    "gate_a",
    "gate_b",
    "position_mm",
    "op",
    "parcel",
    "bin_value",
]


@dataclass(frozen=True)
class ScanSample:
    """Single PLC-agnostic observation record. Never contains ground-truth labels."""

    runtime: str
    mode: str
    protocol: str
    seq: int
    t_ns: int
    dt_ns: int
    rtt_ns: int | None
    heartbeat: int
    inputs: dict[str, bool]
    outputs: dict[str, bool]
    position_mm: float
    op: str = "position"
    parcel: int = 0
    bin_value: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_flat_row(self) -> dict[str, Any]:
        return {
            "seq": self.seq,
            "t_ns": self.t_ns,
            "dt_ns": self.dt_ns,
            "rtt_ns": -1 if self.rtt_ns is None else int(self.rtt_ns),
            "heartbeat": self.heartbeat,
            "enable": int(bool(self.inputs.get("enable"))),
            "route_bit": int(bool(self.inputs.get("route_bit"))),
            "present": int(bool(self.inputs.get("present"))),
            "motor": int(bool(self.outputs.get("motor"))),
            "gate_a": int(bool(self.outputs.get("gate_a"))),
            "gate_b": int(bool(self.outputs.get("gate_b"))),
            "position_mm": float(self.position_mm),
            "op": self.op,
            "parcel": int(self.parcel),
            "bin_value": self.bin_value,
        }


def validate_stream(samples: list[ScanSample]) -> None:
    if not samples:
        raise ValueError("Empty ScanSample stream")
    for idx, s in enumerate(samples, 1):
        if s.seq != idx:
            raise ValueError(f"Sequence gap at {idx}: got {s.seq}")
        if s.dt_ns <= 0:
            raise ValueError(f"Non-positive dt_ns at seq {idx}: {s.dt_ns}")
        if idx > 1 and s.t_ns <= samples[idx - 2].t_ns:
            raise ValueError(f"Non-monotonic t_ns at seq {idx}")
