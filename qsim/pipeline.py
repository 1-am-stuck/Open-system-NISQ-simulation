"""High-level comparison: Lindblad reference vs dilation circuits."""
from __future__ import annotations

import time
from dataclasses import replace

import numpy as np

from . import execution, lindblad, metrics, resources
from .config import SimulationParams
from .strategies import get_strategy


def _curve(times, states, n, reference=None, ideal=None) -> dict:
    out = {"times": list(map(float, times)), **metrics.observable_series(states, n)}
    out["purity"] = [metrics.purity(r) for r in states]
    if reference is not None:
        out["fidelity"] = [metrics.fidelity(a, b) for a, b in zip(reference, states)]
        out["trace_distance"] = [metrics.trace_distance(a, b) for a, b in zip(reference, states)]
    if ideal is not None:
        out["fidelity_vs_ideal"] = [metrics.fidelity(a, b) for a, b in zip(ideal, states)]
    return out


def compare(p: SimulationParams, strategy_key: str, backend: str = "ideal",
            shots: int = 2000, max_points: int = 8) -> dict:
    strategy = get_strategy(strategy_key)
    n = p.n_qubits
    timings = {}

    t0 = time.perf_counter()
    # dense grid that contains every Trotter step time, so charts line up
    refine = max(1, int(np.ceil(200 / p.n_steps)))
    dense_t = np.linspace(0, p.t_final, p.n_steps * refine + 1)
    dense = lindblad.solve(p, dense_t)
    timings["lindblad_s"] = time.perf_counter() - t0

    t0 = time.perf_counter()
    ideal = execution.run_ideal(strategy, p)
    timings["circuit_ideal_s"] = time.perf_counter() - t0
    ref_at_steps = lindblad.solve(p, np.array(ideal["times"]))

    result = {
        "params": p.to_dict(),
        "strategy": {"key": strategy.key, "name": strategy.name},
        "backend": backend,
        "reference": _curve(dense_t, dense, n),
        "ideal": _curve(ideal["times"], ideal["states"], n, reference=ref_at_steps),
        "ideal_method": ideal["method"],
        "resources": resources.count(ideal["circuit"]),
        "memory": lindblad.memory_bytes(n),
        "circuit_diagram": strategy.build(p, n_steps=min(2, p.n_steps))
        .circuit.draw(output="text", fold=-1).single_string(),
    }

    if backend in execution.FAKE_BACKENDS:
        t0 = time.perf_counter()
        hw = execution.run_fake(strategy, p, backend, shots=shots, max_points=max_points)
        timings["circuit_hardware_s"] = time.perf_counter() - t0
        result["hardware"] = hardware_curve(p, hw, ideal)
    timings["total_s"] = sum(timings.values())
    result["timings"] = timings
    return result


def hardware_curve(p: SimulationParams, hw: dict, ideal: dict) -> dict:
    """Curve for tomography results, with fidelity vs Lindblad and vs ideal circuit.

    fidelity vs ideal circuit isolates the HARDWARE error;
    fidelity of ideal circuit vs Lindblad isolates the ALGORITHMIC error.
    """
    ref = lindblad.solve(p, np.array(hw["times"]))
    idx = [int(round(t / p.dt)) for t in hw["times"]]
    ideal_states = [ideal["states"][k] for k in idx]
    curve = _curve(hw["times"], hw["states"], p.n_qubits, reference=ref, ideal=ideal_states)
    curve["backend"] = hw.get("backend")
    curve["n_circuits"] = hw.get("n_circuits")
    curve["device_resources"] = hw.get("device_resources")
    return curve


def ibm_result(job_id: str) -> dict:
    fetched = execution.fetch_ibm(job_id)
    if fetched.get("status") != "DONE":
        return {"status": fetched["status"], "job_id": job_id}
    rec = fetched["record"]
    p = SimulationParams.from_dict(rec["params"])
    base = compare(p, rec["strategy"], backend="ideal")
    ideal = execution.run_ideal(get_strategy(rec["strategy"]), p)
    base["hardware"] = hardware_curve(p, fetched, ideal)
    base["backend"] = f"ibm:{rec['backend']}"
    base["status"] = "DONE"
    return base


def convergence(p: SimulationParams, strategy_key: str) -> dict:
    """Final-time error vs number of Trotter steps (ideal simulator)."""
    strategy = get_strategy(strategy_key)
    rho_T = lindblad.solve(p, np.array([0.0, p.t_final]))[-1]
    steps, infid, tdist = [], [], []
    max_n = 128 if p.n_qubits <= 3 else 16  # 4-qubit density matrices are slow
    for N in (1, 2, 4, 8, 16, 32, 64, 128):
        if N > max_n:
            break
        q = replace(p, n_steps=N)
        try:
            ideal = execution.run_ideal(strategy, q)
        except ValueError:
            continue  # too many qubits to simulate (e.g. naive strategy)
        rho = ideal["states"][-1]
        steps.append(N)
        infid.append(max(1 - metrics.fidelity(rho_T, rho), 1e-16))
        tdist.append(max(metrics.trace_distance(rho_T, rho), 1e-16))
    slope = None
    if len(steps) >= 3:
        x, y = np.log(steps[-3:]), np.log(tdist[-3:])
        slope = float(np.polyfit(x, y, 1)[0])
    return {"steps": steps, "infidelity": infid, "trace_distance": tdist,
            "order_estimate": slope}
