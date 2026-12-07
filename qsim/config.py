"""Simulation parameters shared by the Lindblad reference and the circuits."""
from __future__ import annotations

import math
from dataclasses import dataclass, asdict

INITIAL_STATES = {
    "plus": "|+>  on every qubit (shows dephasing and damping)",
    "one": "|1>  on every qubit (shows energy decay)",
    "ghz": "GHZ (|0..0> + |1..1>)/sqrt2 (entangled, fragile)",
    "zero": "|0>  on every qubit (ground state)",
}


@dataclass
class SimulationParams:
    """Model: n qubits in a chain.

    H = sum_i [ -(omega/2) Z_i + (drive/2) X_i ] + J * sum_i Z_i Z_{i+1}

    Lindblad jump operators per qubit:
        L_ad  = sqrt(gamma1)       * sigma_-   (amplitude damping, |1> -> |0>)
        L_phi = sqrt(gamma_phi/2)  * Z         (pure dephasing)

    With this convention the populations decay as exp(-gamma1 t) and the
    coherences as exp(-(gamma1/2 + gamma_phi) t), i.e. T1 = 1/gamma1 and
    1/T2 = gamma1/2 + gamma_phi.
    """

    n_qubits: int = 1
    initial_state: str = "plus"
    omega: float = 1.0
    drive: float = 0.5
    coupling: float = 0.0
    gamma1: float = 0.2
    gamma_phi: float = 0.1
    t_final: float = 10.0
    n_steps: int = 20

    @property
    def dt(self) -> float:
        return self.t_final / self.n_steps

    @property
    def channels(self) -> list[str]:
        """Dissipative channels that are switched on (rate > 0)."""
        out = []
        if self.gamma1 > 0:
            out.append("amplitude_damping")
        if self.gamma_phi > 0:
            out.append("dephasing")
        return out

    def validate(self) -> None:
        for name in ("omega", "drive", "coupling", "gamma1", "gamma_phi", "t_final"):
            if not math.isfinite(getattr(self, name)):
                raise ValueError(f"{name} must be a finite number")
        if not 1 <= self.n_qubits <= 4:
            raise ValueError("n_qubits must be between 1 and 4")
        if self.initial_state not in INITIAL_STATES:
            raise ValueError(f"unknown initial_state {self.initial_state!r}")
        if self.gamma1 < 0 or self.gamma_phi < 0:
            raise ValueError("decay rates must be non-negative")
        if self.t_final <= 0:
            raise ValueError("t_final must be positive")
        if not 1 <= self.n_steps <= 200:
            raise ValueError("n_steps must be between 1 and 200")

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "SimulationParams":
        fields = cls.__dataclass_fields__
        kwargs = {}
        for k, f in fields.items():
            if k in d and d[k] is not None and d[k] != "":
                kwargs[k] = type(f.default)(d[k])
        p = cls(**kwargs)
        p.validate()
        return p
