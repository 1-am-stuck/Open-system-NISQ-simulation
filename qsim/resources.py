"""Circuit resource counting and scaling benchmarks."""
from __future__ import annotations

from dataclasses import replace

from qiskit import transpile

from .config import SimulationParams
from .lindblad import memory_bytes
from .strategies import STRATEGIES, StrategyCircuit

LOGICAL_BASIS = ["rz", "sx", "x", "cx", "reset", "measure"]


def count(sc: StrategyCircuit, backend=None) -> dict:
    """Resources after transpiling to CX+single-qubit gates (logical, all-to-all)
    or, if ``backend`` is given, to that device (includes routing SWAPs)."""
    qc = sc.circuit.copy()
    qc.data = [i for i in qc.data if not i.operation.name.startswith("save_")]
    if backend is None:
        t = transpile(qc, basis_gates=LOGICAL_BASIS, optimization_level=1, seed_transpiler=7)
    else:
        t = transpile(qc, backend=backend, optimization_level=1, seed_transpiler=7)
    ops = t.count_ops()
    two_q = sum(1 for i in t.data if i.operation.num_qubits == 2)
    return {
        "system_qubits": len(sc.system_qubits),
        "ancilla_qubits": sc.n_ancillas,
        "total_qubits": len(sc.system_qubits) + sc.n_ancillas,
        "depth": t.depth(),
        "two_qubit_gates": two_q,
        "resets": int(ops.get("reset", 0)),
        "gate_counts": {k: int(v) for k, v in ops.items()},
    }


def scaling(p: SimulationParams, max_steps: int = 40, max_qubits: int = 8) -> dict:
    """Resource growth of every implemented strategy vs steps and vs system size."""
    steps_list = sorted({1, 2, 5, 10, 20, max_steps} | set(range(0, max_steps + 1, 10)) - {0})
    steps_list = [s for s in steps_list if s <= max_steps]
    qubits_list = list(range(1, max_qubits + 1))
    out = {"steps": steps_list, "qubits": qubits_list, "strategies": {}}
    for key, strat in STRATEGIES.items():
        if not strat.implemented:
            continue
        vs_steps = [count(strat.build(p, n_steps=s)) for s in steps_list]
        vs_qubits = []
        for nq in qubits_list:
            pq = replace(p, n_qubits=nq, initial_state=p.initial_state)
            vs_qubits.append(count(strat.build(pq, n_steps=p.n_steps)))
        out["strategies"][key] = {
            "name": strat.name,
            "vs_steps": vs_steps,
            "vs_qubits": vs_qubits,
        }
    out["classical_memory"] = [memory_bytes(nq) for nq in qubits_list]
    return out
