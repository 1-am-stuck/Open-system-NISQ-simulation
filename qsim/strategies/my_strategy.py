"""YOUR optimized dilation strategy goes here.

Set ``implemented = True`` once ``allocate`` and ``trotter_step`` work.
The web interface, the tests and the benchmarks pick it up automatically.

What you have to work with (see base.py):

    apply_hamiltonian(qc, sys, p, dt)          coherent part exp(-i H dt)
    amplitude_damping_dilation(qc, s, a, prob)  AD channel, ancilla must start in |0>
    dephasing_dilation(qc, s, a, prob)          dephasing channel, ancilla in |0>
    damping_probability(p.gamma1, dt)
    dephasing_probability(p.gamma_phi, dt)

Things the baselines do NOT try (pick one or more, measure the effect):

  * Fewer ancillas: can ONE ancilla serve every channel and every qubit if you
    reset it in between? What does that cost in depth?
  * Merge channels: AD followed by dephasing is a single channel with 3 Kraus
    operators. Can you find a cheaper single dilation unitary for it?
  * Better splitting: second-order (Strang) splitting, e.g.
    half-step H, full dissipator, half-step H. Does the error drop from
    O(dt) to O(dt^2)? Check it with the convergence chart.
  * Hardware-aware: the device already has T1/T2 decay. Can you subtract the
    hardware's own rates from gamma1/gamma_phi so the TOTAL decay matches?
  * Fewer two-qubit gates: CRY costs 2 CNOTs after transpilation. Is there an
    equivalent circuit with one?

Write down a hypothesis, implement it here, and compare against the
baselines in the web UI (fidelity, depth, 2-qubit gates, ancillas).
"""
from qiskit import QuantumCircuit, QuantumRegister

from .base import (  # noqa: F401  (imports you will probably need)
    DilationStrategy,
    amplitude_damping_dilation,
    apply_channel,
    apply_hamiltonian,
    damping_probability,
    dephasing_dilation,
    dephasing_probability,
)


class MyStrategy(DilationStrategy):
    key = "mine"
    name = "My strategy (template)"
    description = "Your own optimized dilation. Edit qsim/strategies/my_strategy.py."
    implemented = False  # <- flip to True when ready

    def allocate(self, p, n_steps):
        # TODO: decide how many ancillas you need.
        sys = QuantumRegister(p.n_qubits, "sys")
        anc = QuantumRegister(1, "anc")
        qc = QuantumCircuit(sys, anc)
        return qc, list(sys), list(anc)

    def trotter_step(self, qc, sys, anc, p, step):
        # TODO: implement one time step.
        raise NotImplementedError("Implement MyStrategy.trotter_step in qsim/strategies/my_strategy.py")
