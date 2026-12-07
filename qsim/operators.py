"""Operators built with Qiskit's SparsePauliOp.

Everything is expressed in *Qiskit's* little-endian qubit order (qubit 0 is the
rightmost tensor factor). Using the same ordering for QuTiP and for the
circuits means density matrices can be compared entry by entry.
"""
from __future__ import annotations

import numpy as np
from qiskit.quantum_info import SparsePauliOp, Statevector

from .config import SimulationParams


def pauli(label: str, qubit: int, n: int, coeff: complex = 1.0) -> SparsePauliOp:
    return SparsePauliOp.from_sparse_list([(label, [qubit], coeff)], num_qubits=n)


def hamiltonian(p: SimulationParams) -> SparsePauliOp:
    n = p.n_qubits
    terms = []
    for i in range(n):
        terms.append(("Z", [i], -p.omega / 2))
        terms.append(("X", [i], p.drive / 2))
    for i in range(n - 1):
        terms.append(("ZZ", [i, i + 1], p.coupling))
    return SparsePauliOp.from_sparse_list(terms, num_qubits=n).simplify()


def sigma_minus(qubit: int, n: int) -> SparsePauliOp:
    """|0><1| on one qubit = (X + iY) / 2."""
    return SparsePauliOp.from_sparse_list(
        [("X", [qubit], 0.5), ("Y", [qubit], 0.5j)], num_qubits=n
    )


def collapse_operators(p: SimulationParams) -> list[SparsePauliOp]:
    ops = []
    for i in range(p.n_qubits):
        if p.gamma1 > 0:
            ops.append(np.sqrt(p.gamma1) * sigma_minus(i, p.n_qubits))
        if p.gamma_phi > 0:
            ops.append(np.sqrt(p.gamma_phi / 2) * pauli("Z", i, p.n_qubits))
    return ops


def initial_statevector(p: SimulationParams) -> Statevector:
    n = p.n_qubits
    if p.initial_state == "zero":
        return Statevector.from_label("0" * n)
    if p.initial_state == "one":
        return Statevector.from_label("1" * n)
    if p.initial_state == "plus":
        return Statevector.from_label("+" * n)
    if p.initial_state == "ghz":
        v = np.zeros(2**n, dtype=complex)
        v[0] = v[-1] = 1 / np.sqrt(2)
        return Statevector(v)
    raise ValueError(p.initial_state)
