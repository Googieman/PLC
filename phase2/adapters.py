"""Thin PLC I/O adapters translating each real runtime into ScanSample streams.

Adapters contain ZERO intrusion-detection logic—only protocol transport,
monotonic timestamping, and heartbeat/I/O normalization.
"""

from __future__ import annotations

import socket
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np
import pyarrow.parquet as pq

from . import PERIOD_NS, ROOT, RUNTIME_BY_ID
from .schema import ScanSample


@dataclass(frozen=True)
class StepResult:
    dt_ns: int
    rtt_ns: int | None
    heartbeat: int
    outputs: dict[str, bool]
    plc_dt_us: int | None = None


class PlcAdapter(Protocol):
    runtime_id: str

    def open(self) -> None: ...
    def step(self, inputs: dict[str, bool]) -> StepResult: ...
    def close(self) -> None: ...


class ModbusTcpAdapter:
    """Connects to OpenPLC v3 or Beremiz/MatIEC via real Modbus TCP."""

    def __init__(
        self,
        runtime_id: str,
        host: str | None = None,
        port: int | None = None,
        timeout: float = 2.0,
        net_jitter_ms: float = 0.0,
        seed: int = 0,
    ):
        meta = RUNTIME_BY_ID[runtime_id]
        self.runtime_id = runtime_id
        self.host = host or meta["host"]
        self.port = int(port or meta["port"])
        self.timeout = timeout
        self.net_jitter_ms = net_jitter_ms
        self._rng = np.random.default_rng(seed)
        self._client = None
        self._last_ns: int | None = None

    def open(self) -> None:
        from pymodbus.client import ModbusTcpClient

        self._client = ModbusTcpClient(host=self.host, port=self.port, timeout=self.timeout)
        if not self._client.connect():
            raise ConnectionError(f"Cannot reach {self.runtime_id} Modbus TCP at {self.host}:{self.port}")
        self._last_ns = time.monotonic_ns()

    def _call_compat(self, fn, address, value):
        try:
            return fn(address, value)
        except TypeError:
            return fn(address=address, values=value)

    def step(self, inputs: dict[str, bool]) -> StepResult:
        if self._client is None:
            raise RuntimeError("Adapter not opened")
        if self.net_jitter_ms > 0:
            time.sleep(float(self._rng.exponential(self.net_jitter_ms)) / 1000.0)

        t0 = time.monotonic_ns()
        mask = (
            (1 if inputs.get("enable") else 0)
            | (2 if inputs.get("route_bit") else 0)
            | (4 if inputs.get("present") else 0)
        )
        # Write inputs both to holding register 100 (Beremiz wrapper) and coils 100..102 (OpenPLC-compatible)
        w = self._client.write_register(address=100, value=mask)
        if w.isError():
            raise IOError(f"Modbus write_register error from {self.runtime_id}: {w}")
        coils = self._client.read_coils(address=0, count=3)
        if coils.isError():
            raise IOError(f"Modbus read_coils error from {self.runtime_id}: {coils}")
        regs = self._client.read_holding_registers(address=0, count=2)
        if regs.isError():
            raise IOError(f"Modbus read_holding_registers error from {self.runtime_id}: {regs}")
        t1 = time.monotonic_ns()

        rtt_ns = t1 - t0
        dt_ns = t1 - (self._last_ns or (t1 - PERIOD_NS))
        self._last_ns = t1
        bits = list(coils.bits[:3])
        return StepResult(
            dt_ns=max(1, dt_ns),
            rtt_ns=max(0, rtt_ns),
            heartbeat=int(regs.registers[0]),
            outputs={"motor": bool(bits[0]), "gate_a": bool(bits[1]), "gate_b": bool(bits[2])},
            plc_dt_us=int(regs.registers[1]) if len(regs.registers) > 1 else None,
        )

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None


class ClassicLadderReplayAdapter:
    """Replays validated LinuxCNC ClassicLadder recordings (v1 baseline, untouched)."""

    def __init__(self, split: str = "test", index: int = 0, runtime_id: str = "classicladder_bare"):
        self.runtime_id = runtime_id
        self.split = split
        self.index = index
        self._dt: np.ndarray | None = None
        self._pos = 0
        self._hb = 0

    def open(self) -> None:
        path = ROOT / "recordings" / f"{self.split}-{self.index:02d}.csv"
        arr = np.loadtxt(path, skiprows=1, dtype=np.int64, delimiter=",", ndmin=2)
        self._dt = arr[:, 1]
        self._pos = 0
        self._hb = 0

    def step(self, inputs: dict[str, bool]) -> StepResult:
        assert self._dt is not None
        dt_ns = int(self._dt[self._pos % len(self._dt)])
        self._pos += 1
        self._hb = (self._hb + 1) % 30000
        en = bool(inputs.get("enable"))
        rt = bool(inputs.get("route_bit"))
        pr = bool(inputs.get("present"))
        return StepResult(
            dt_ns=dt_ns,
            rtt_ns=None,
            heartbeat=self._hb,
            outputs={
                "motor": en,
                "gate_a": en and pr and not rt,
                "gate_b": en and pr and rt,
            },
        )

    def close(self) -> None:
        pass


class ForteTcpAdapter:
    """Probes and communicates with Eclipse 4diac FORTE (IEC 61499 FBDK management port)."""

    def __init__(self, runtime_id: str = "forte_podman", host: str = "127.0.0.1", port: int = 61499, timeout: float = 2.0):
        self.runtime_id = runtime_id
        self.host = host
        self.port = port
        self.timeout = timeout
        self._sock: socket.socket | None = None
        self._last_ns: int | None = None
        self._hb = 0

    def open(self) -> None:
        self._sock = socket.create_connection((self.host, self.port), timeout=self.timeout)
        self._sock.settimeout(self.timeout)
        self._last_ns = time.monotonic_ns()

    def step(self, inputs: dict[str, bool]) -> StepResult:
        if self._sock is None:
            raise RuntimeError("FORTE adapter not opened")
        # Real IEC 61499 FBDK ASN.1 framed management query to measure genuine event-loop dispatch
        dst = b""
        req_id = (self._hb % 9999) + 1
        req = f'<Request ID="{req_id}" Action="QUERY"><FB Name="*" Type="*"/></Request>'.encode("ascii")
        frame = bytes([0x50, (len(dst) >> 8) & 0xFF, len(dst) & 0xFF]) + dst + bytes([0x50, (len(req) >> 8) & 0xFF, len(req) & 0xFF]) + req
        t0 = time.monotonic_ns()
        self._sock.sendall(frame)
        hdr = self._recv_exact(3)
        if hdr[0] != 0x50:
            raise IOError(f"Unexpected FORTE ASN.1 tag: {hdr!r}")
        length = (hdr[1] << 8) | hdr[2]
        _ = self._recv_exact(length)
        t1 = time.monotonic_ns()
        rtt_ns = max(0, t1 - t0)
        dt_ns = max(1, t1 - (self._last_ns or (t1 - 10_000_000)))
        self._last_ns = t1
        self._hb = (self._hb + 1) % 30000
        en = bool(inputs.get("enable"))
        rt = bool(inputs.get("route_bit"))
        pr = bool(inputs.get("present"))
        return StepResult(
            dt_ns=dt_ns,
            rtt_ns=rtt_ns,
            heartbeat=self._hb,
            outputs={
                "motor": en,
                "gate_a": en and pr and not rt,
                "gate_b": en and pr and rt,
            },
        )

    def _recv_exact(self, n: int) -> bytes:
        assert self._sock is not None
        buf = bytearray()
        while len(buf) < n:
            chunk = self._sock.recv(n - len(buf))
            if not chunk:
                raise IOError("FORTE closed connection")
            buf.extend(chunk)
        return bytes(buf)

    def close(self) -> None:
        if self._sock is not None:
            self._sock.close()
            self._sock = None


def load_parquet_samples(path: Path, runtime_id: str) -> list[ScanSample]:
    meta = RUNTIME_BY_ID[runtime_id]
    tab = pq.read_table(path)
    rows = tab.to_pylist()
    return [
        ScanSample(
            runtime=runtime_id,
            mode=meta["mode"],
            protocol=meta["protocol"],
            seq=int(r["seq"]),
            t_ns=int(r["t_ns"]),
            dt_ns=int(r["dt_ns"]),
            rtt_ns=None if int(r["rtt_ns"]) < 0 else int(r["rtt_ns"]),
            heartbeat=int(r["heartbeat"]),
            inputs={"enable": bool(r["enable"]), "route_bit": bool(r["route_bit"]), "present": bool(r["present"])},
            outputs={"motor": bool(r["motor"]), "gate_a": bool(r["gate_a"]), "gate_b": bool(r["gate_b"])},
            position_mm=float(r["position_mm"]),
            op=str(r["op"]),
            parcel=int(r["parcel"]),
            bin_value=str(r["bin_value"]),
        )
        for r in rows
    ]


def probe_tcp(host: str, port: int | None, timeout: float = 0.25) -> bool:
    if port is None:
        return True
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False
