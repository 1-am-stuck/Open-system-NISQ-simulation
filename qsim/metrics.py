"""Comparison metrics between density matrices."""
from __future__ import annotations

from functools import lru_cache

import numpy as np
from qiskit.quantum_info import DensityMatrix, state_fidelity

from .operators import pauli


def fidelity(a: np.ndarray, b: np.ndarray) -> float:
    """Uhlmann fidelity F = (Tr sqrt(sqrt(a) b sqrt(a)))^2, in [0, 1]."""
    return float(np.clip(state_fidelity(DensityMatrix(a), DensityMatrix(b), validate=False), 0, 1))


def trace_distance(a: np.ndarray, b: np.ndarray) -> float:
    return float(0.5 * np.abs(np.linalg.eigvalsh(a - b)).sum())


@lru_cache(maxsize=None)
def _paulis(n: int):
    return [
        {b: pauli(b, i, n).to_matrix() for b in "XYZ"} for i in range(n)
    ]


def observables(rho: np.ndarray, n: int) -> dict[str, list[float]]:
    """Per-qubit excited population P(|1>) and coherence |rho_01|."""
    pop, coh = [], []
    for ops in _paulis(n):
        ex, ey, ez = (float(np.real(np.trace(rho @ ops[b]))) for b in "XYZ")
        pop.append((1 - ez) / 2)
        coh.append(float(np.hypot(ex, ey) / 2))
    return {"population": pop, "coherence": coh}


def observable_series(states: list[np.ndarray], n: int) -> dict[str, list[list[float]]]:
    """{'population': [[q0(t0), q0(t1), ...], [q1...]], 'coherence': ...}"""
    obs = [observables(r, n) for r in states]
    return {
        key: [[o[key][q] for o in obs] for q in range(n)]
        for key in ("population", "coherence")
    }


def purity(rho: np.ndarray) -> float:
    return float(np.real(np.trace(rho @ rho)))
