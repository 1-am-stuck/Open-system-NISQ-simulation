"""Pauli-basis quantum state tomography for the system qubits.

On hardware we cannot read out a density matrix directly. We measure every
system qubit in X, Y or Z (3^n settings), estimate all 4^n Pauli expectation
values, invert linearly and project onto the nearest physical state.

The 3^n cost is why fidelity-based validation only works for small n; for
larger systems you would compare a few observables instead (see README).
"""
from __future__ import annotations

from itertools import product

import numpy as np
from qiskit import ClassicalRegister, QuantumCircuit
from qiskit.quantum_info import Pauli

BASES = ("X", "Y", "Z")


def settings(n: int) -> list[tuple[str, ...]]:
    """setting[i] is the basis for system qubit i."""
    return list(product(BASES, repeat=n))


def add_measurement(qc: QuantumCircuit, sys, setting: tuple[str, ...]) -> QuantumCircuit:
    qc = qc.copy()
    creg = ClassicalRegister(len(sys), "c")
    qc.add_register(creg)
    for q, b in zip(sys, setting):
        if b == "X":
            qc.h(q)
        elif b == "Y":
            qc.sdg(q)
            qc.h(q)
    qc.measure(sys, creg)
    return qc


def _expectation(counts: dict[str, int], support: list[int]) -> float:
    shots = sum(counts.values())
    total = 0
    for bits, c in counts.items():
        bits = bits.replace(" ", "")
        parity = sum(int(bits[-1 - i]) for i in support) % 2
        total += c if parity == 0 else -c
    return total / shots


def _project_to_simplex(v: np.ndarray) -> np.ndarray:
    """Euclidean projection of v onto {x >= 0, sum x = 1}."""
    u = np.sort(v)[::-1]
    css = np.cumsum(u)
    k = np.arange(1, len(v) + 1)
    rho = np.nonzero(u - (css - 1) / k > 0)[0][-1]
    theta = (css[rho] - 1) / (rho + 1)
    return np.maximum(v - theta, 0)


def reconstruct(n: int, data: dict[tuple[str, ...], dict[str, int]]) -> np.ndarray:
    """Density matrix (Qiskit ordering) from counts per measurement setting."""
    dim = 2**n
    rho = np.zeros((dim, dim), dtype=complex)
    for P in product("IXYZ", repeat=n):  # P[i] acts on qubit i
        support = [i for i, x in enumerate(P) if x != "I"]
        if not support:
            ev = 1.0
        else:
            vals = [
                _expectation(c, support)
                for s, c in data.items()
                if all(P[i] == s[i] for i in support)
            ]
            ev = float(np.mean(vals))
        label = "".join(reversed(P))  # Qiskit labels are big-endian
        rho += ev * Pauli(label).to_matrix()
    rho /= dim
    # nearest physical state (Smolin, Gambetta, Smith 2012)
    rho = (rho + rho.conj().T) / 2
    w, V = np.linalg.eigh(rho)
    w = _project_to_simplex(w.real)
    return (V * w) @ V.conj().T
