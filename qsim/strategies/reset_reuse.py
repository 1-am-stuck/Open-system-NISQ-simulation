"""Baseline 2: one ancilla per (qubit, channel), reset after every step.

This is the standard "collision model" picture: the environment qubit
interacts briefly, is discarded (reset to |0>) and re-used.

Ancillas = n_qubits * n_channels  (constant in time)

It relies on mid-circuit reset, which IBM hardware supports.
"""
from qiskit import QuantumCircuit, QuantumRegister

from .base import DilationStrategy, apply_channel, apply_hamiltonian


class ResetReuse(DilationStrategy):
    key = "reset"
    name = "Baseline: reset & reuse ancillas"
    description = "One ancilla per channel per qubit, reset each step (collision model). Ancillas constant in time."

    def allocate(self, p, n_steps):
        n_anc = p.n_qubits * len(p.channels)
        sys = QuantumRegister(p.n_qubits, "sys")
        regs = [sys]
        if n_anc:
            anc = QuantumRegister(n_anc, "anc")
            regs.append(anc)
        qc = QuantumCircuit(*regs)
        return qc, list(sys), (list(anc) if n_anc else [])

    def trotter_step(self, qc, sys, anc, p, step):
        if step > 0 and anc:
            qc.reset(anc)
        apply_hamiltonian(qc, sys, p, p.dt)
        idx = 0
        for s in sys:
            for ch in p.channels:
                apply_channel(qc, ch, s, anc[idx], p, p.dt)
                idx += 1
