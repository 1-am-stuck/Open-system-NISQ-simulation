"""Baseline 1: a brand-new ancilla for every channel, qubit and time step.

This is the literal reading of "Stinespring dilation + Trotterization": each
step gets its own environment qubits, which are never touched again.

Ancillas = n_qubits * n_channels * n_steps  (grows with simulated time!)

It is correct but does not scale; it is here as the "worst case" reference
for the ancilla-scaling benchmark.
"""
from qiskit import QuantumCircuit, QuantumRegister

from .base import DilationStrategy, apply_channel, apply_hamiltonian


class NaiveFreshAncilla(DilationStrategy):
    key = "naive"
    name = "Baseline: fresh ancilla per step"
    description = "One new ancilla per channel, per qubit, per Trotter step. Ancillas grow linearly with time."

    def allocate(self, p, n_steps):
        n_anc = p.n_qubits * len(p.channels) * n_steps
        sys = QuantumRegister(p.n_qubits, "sys")
        regs = [sys]
        if n_anc:
            anc = QuantumRegister(n_anc, "anc")
            regs.append(anc)
        qc = QuantumCircuit(*regs)
        return qc, list(sys), (list(anc) if n_anc else [])

    def trotter_step(self, qc, sys, anc, p, step):
        apply_hamiltonian(qc, sys, p, p.dt)
        per_step = len(sys) * len(p.channels)
        idx = step * per_step
        for s in sys:
            for ch in p.channels:
                apply_channel(qc, ch, s, anc[idx], p, p.dt)
                idx += 1
