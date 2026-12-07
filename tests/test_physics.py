"""Sanity checks. Run with:  .venv/bin/python -m pytest -q

When you implement MyStrategy, these tests run on it automatically.
"""
import numpy as np
import pytest
from qiskit import QuantumCircuit
from qiskit.quantum_info import DensityMatrix, Kraus, partial_trace

from qsim import execution, lindblad, metrics, pipeline, tomography
from qsim.config import SimulationParams
from qsim.strategies import STRATEGIES
from qsim.strategies.base import (
    amplitude_damping_dilation, damping_probability,
    dephasing_dilation, dephasing_probability,
)

IMPLEMENTED = [k for k, s in STRATEGIES.items() if s.implemented]
RNG = np.random.default_rng(1)


def random_qubit_state():
    a = RNG.normal(size=(2, 2)) + 1j * RNG.normal(size=(2, 2))
    rho = a @ a.conj().T
    return rho / np.trace(rho)


def apply_dilation(builder, rho, prob):
    """System = qubit 0, ancilla = qubit 1 in |0>; trace out the ancilla."""
    qc = QuantumCircuit(2)
    builder(qc, qc.qubits[0], qc.qubits[1], prob)
    full = DensityMatrix(np.kron(np.diag([1, 0]), rho)).evolve(qc)
    return np.asarray(partial_trace(full, [1]))


@pytest.mark.parametrize("prob", [0.0, 0.1, 0.5, 0.99])
def test_amplitude_damping_matches_kraus(prob):
    K = Kraus([np.array([[1, 0], [0, np.sqrt(1 - prob)]]), np.array([[0, np.sqrt(prob)], [0, 0]])])
    rho = random_qubit_state()
    expected = np.asarray(DensityMatrix(rho).evolve(K))
    assert np.allclose(apply_dilation(amplitude_damping_dilation, rho, prob), expected)


@pytest.mark.parametrize("prob", [0.0, 0.2, 0.5])
def test_dephasing_matches_kraus(prob):
    Z = np.diag([1, -1])
    rho = random_qubit_state()
    expected = (1 - prob) * rho + prob * Z @ rho @ Z
    assert np.allclose(apply_dilation(dephasing_dilation, rho, prob), expected)


def test_rates_match_lindblad_definitions():
    dt = 0.3
    assert np.isclose(1 - damping_probability(0.7, dt), np.exp(-0.7 * dt))
    assert np.isclose(1 - 2 * dephasing_probability(0.4, dt), np.exp(-0.4 * dt))


def test_lindblad_analytic_t1_t2():
    p = SimulationParams(n_qubits=1, initial_state="plus", omega=0, drive=0, gamma1=0.3, gamma_phi=0.2)
    t = 2.0
    rho = lindblad.solve(p, np.array([0, t]))[-1]
    # start in |+>: P1 = 0.5 e^{-g1 t}, |rho01| = 0.5 e^{-(g1/2+gphi) t}
    assert np.isclose(rho[1, 1].real, 0.5 * np.exp(-0.3 * t), atol=1e-6)
    assert np.isclose(abs(rho[0, 1]), 0.5 * np.exp(-(0.15 + 0.2) * t), atol=1e-6)


@pytest.mark.parametrize("key", IMPLEMENTED)
def test_commuting_case_is_exact(key):
    """If H commutes with the noise, Trotterization has no error at all."""
    p = SimulationParams(n_qubits=2, initial_state="ghz", drive=0.0, coupling=0.0, n_steps=4)
    r = pipeline.compare(p, key)
    assert min(r["ideal"]["fidelity"]) > 1 - 1e-9


@pytest.mark.parametrize("key", IMPLEMENTED)
def test_converges_with_more_steps(key):
    p = SimulationParams(n_qubits=1, drive=0.8, n_steps=4)
    c = pipeline.convergence(p, key)
    assert c["trace_distance"][-1] < c["trace_distance"][1]


def test_tomography_recovers_state():
    p = SimulationParams(n_qubits=2, initial_state="ghz", coupling=0.3, n_steps=3)
    strat = STRATEGIES["reset"]
    exact = execution.run_ideal(strat, p)["states"][-1]
    from qiskit_aer.primitives import SamplerV2
    circuits, meta = execution.tomography_circuits(strat, p, [3])
    res = SamplerV2(seed=3).run(circuits, shots=20000).result()
    rho = tomography.reconstruct(2, {tuple(s): pub.data.c.get_counts() for (_, s), pub in zip(meta, res)})
    assert metrics.fidelity(rho, exact) > 0.99
