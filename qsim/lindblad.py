"""Classical reference: integrate the Lindblad master equation with QuTiP.

    d rho / dt = -i [H, rho] + sum_k ( L_k rho L_k^dag - 1/2 {L_k^dag L_k, rho} )

Memory cost: the density matrix has 4^n complex entries, and the Liouvillian
superoperator has 16^n (sparse, but still exponential). This is the
classical bottleneck the circuit approach is meant to sidestep.
"""
from __future__ import annotations

import numpy as np
import qutip

from .config import SimulationParams
from .operators import collapse_operators, hamiltonian, initial_statevector


def _qobj(matrix: np.ndarray, n: int) -> qutip.Qobj:
    return qutip.Qobj(matrix, dims=[[2] * n, [2] * n])


def solve(p: SimulationParams, times: np.ndarray) -> list[np.ndarray]:
    """Return rho(t) for each t in ``times`` (Qiskit qubit ordering)."""
    n = p.n_qubits
    H = _qobj(hamiltonian(p).to_matrix(), n)
    c_ops = [_qobj(L.to_matrix(), n) for L in collapse_operators(p)]
    psi0 = initial_statevector(p).data
    rho0 = _qobj(np.outer(psi0, psi0.conj()), n)
    result = qutip.mesolve(
        H, rho0, np.asarray(times, dtype=float), c_ops,
        options={"atol": 1e-10, "rtol": 1e-8, "nsteps": 100000},
    )
    return [np.asarray(s.full()) for s in result.states]


def memory_bytes(n_qubits: int) -> dict:
    """Memory for a dense density matrix and dense Liouvillian (complex128)."""
    return {
        "density_matrix": 16 * 4**n_qubits,
        "liouvillian_dense": 16 * 16**n_qubits,
    }
