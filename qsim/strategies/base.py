"""Common machinery for Stinespring-dilation + Trotter circuits.

A strategy decides two things:

1. ``allocate``      - how many qubits the circuit has and which are ancillas.
2. ``trotter_step``  - the gates applied for ONE time step dt.

Everything else (initial state, snapshot instructions for the simulator,
bookkeeping) is handled by ``DilationStrategy.build``.

Building blocks provided here
-----------------------------
``apply_hamiltonian``          exp(-i H dt), first-order product of Pauli rotations
``amplitude_damping_dilation`` 2-qubit unitary realising the AD channel
``dephasing_dilation``         2-qubit unitary realising the dephasing channel

Both dilations assume the ancilla starts in |0>. After the gate, tracing out
the ancilla leaves the system in exactly the channel output E(rho).
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

import numpy as np
from qiskit import QuantumCircuit
from qiskit.circuit import Qubit
from qiskit_aer.library import SaveDensityMatrix

from ..config import SimulationParams


# --------------------------------------------------------------------------
# channel strengths for one step of length dt (exact solution of each
# dissipator on its own, so the dissipative part alone has no Trotter error)
# --------------------------------------------------------------------------
def damping_probability(gamma1: float, dt: float) -> float:
    """p such that K0 = diag(1, sqrt(1-p)), K1 = sqrt(p)|0><1|."""
    return 1.0 - np.exp(-gamma1 * dt)


def dephasing_probability(gamma_phi: float, dt: float) -> float:
    """q such that E(rho) = (1-q) rho + q Z rho Z; coherence shrinks by 1-2q."""
    return 0.5 * (1.0 - np.exp(-gamma_phi * dt))


# --------------------------------------------------------------------------
# gate-level building blocks
# --------------------------------------------------------------------------
def prepare_initial_state(qc: QuantumCircuit, sys: list[Qubit], p: SimulationParams) -> None:
    if p.initial_state == "zero":
        return
    if p.initial_state == "one":
        qc.x(sys)
    elif p.initial_state == "plus":
        qc.h(sys)
    elif p.initial_state == "ghz":
        qc.h(sys[0])
        for a, b in zip(sys[:-1], sys[1:]):
            qc.cx(a, b)
    else:
        raise ValueError(p.initial_state)


def apply_hamiltonian(qc: QuantumCircuit, sys: list[Qubit], p: SimulationParams, dt: float) -> None:
    """First-order Lie-Trotter product for exp(-i H dt).

    RZ(theta) = exp(-i theta Z / 2), so -(omega/2) Z dt  -> RZ(-omega dt)
    RX(theta) = exp(-i theta X / 2), so  (drive/2) X dt  -> RX(drive dt)
    RZZ(theta)= exp(-i theta ZZ / 2), so J ZZ dt         -> RZZ(2 J dt)
    """
    for q in sys:
        if p.omega:
            qc.rz(-p.omega * dt, q)
        if p.drive:
            qc.rx(p.drive * dt, q)
    if p.coupling:
        for a, b in zip(sys[:-1], sys[1:]):
            qc.rzz(2 * p.coupling * dt, a, b)


def amplitude_damping_dilation(qc: QuantumCircuit, s: Qubit, a: Qubit, prob: float) -> None:
    """|0>_s|0>_a -> |0>|0>,  |1>_s|0>_a -> sqrt(1-p)|1>|0> + sqrt(p)|0>|1>."""
    theta = 2 * np.arcsin(np.sqrt(prob))
    qc.cry(theta, s, a)
    qc.cx(a, s)


def dephasing_dilation(qc: QuantumCircuit, s: Qubit, a: Qubit, prob: float) -> None:
    """Ancilla -> sqrt(1-q)|0> + sqrt(q)|1>, then CZ: Kraus {sqrt(1-q) I, sqrt(q) Z}."""
    phi = 2 * np.arcsin(np.sqrt(prob))
    qc.ry(phi, a)
    qc.cz(a, s)


def apply_channel(qc: QuantumCircuit, channel: str, s: Qubit, a: Qubit, p: SimulationParams, dt: float) -> None:
    if channel == "amplitude_damping":
        amplitude_damping_dilation(qc, s, a, damping_probability(p.gamma1, dt))
    elif channel == "dephasing":
        dephasing_dilation(qc, s, a, dephasing_probability(p.gamma_phi, dt))
    else:
        raise ValueError(channel)


# --------------------------------------------------------------------------
# strategy interface
# --------------------------------------------------------------------------
@dataclass
class StrategyCircuit:
    circuit: QuantumCircuit
    system_qubits: list[Qubit]
    ancilla_qubits: list[Qubit]
    n_steps: int

    @property
    def n_ancillas(self) -> int:
        return len(self.ancilla_qubits)

    @property
    def uses_reset(self) -> bool:
        return any(inst.operation.name == "reset" for inst in self.circuit.data)


class DilationStrategy(ABC):
    key: str = ""
    name: str = ""
    description: str = ""
    # Set False in a template so the UI can say "not implemented yet".
    implemented: bool = True

    def build(self, p: SimulationParams, n_steps: int | None = None, snapshots: bool = False) -> StrategyCircuit:
        """Circuit for ``n_steps`` steps of length ``p.dt``.

        snapshots=True inserts Aer save_density_matrix instructions on the
        system after every step (labels t0 ... tN). Only the Aer simulator
        understands these, so leave it False for hardware.
        """
        n_steps = p.n_steps if n_steps is None else n_steps
        qc, sys, anc = self.allocate(p, n_steps)
        prepare_initial_state(qc, sys, p)
        if snapshots:
            qc.append(SaveDensityMatrix(len(sys), label="t0"), sys)
        for k in range(n_steps):
            self.trotter_step(qc, sys, anc, p, k)
            if snapshots:
                qc.append(SaveDensityMatrix(len(sys), label=f"t{k + 1}"), sys)
        return StrategyCircuit(qc, list(sys), list(anc), n_steps)

    @abstractmethod
    def allocate(self, p: SimulationParams, n_steps: int) -> tuple[QuantumCircuit, list[Qubit], list[Qubit]]:
        """Return (circuit, system qubits, ancilla qubits)."""

    @abstractmethod
    def trotter_step(self, qc: QuantumCircuit, sys: list[Qubit], anc: list[Qubit], p: SimulationParams, step: int) -> None:
        """Append the gates for time step number ``step`` (0-based)."""
