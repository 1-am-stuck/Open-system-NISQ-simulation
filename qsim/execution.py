"""Run dilation circuits on three kinds of backend.

ideal     Aer simulator, density matrices saved directly (no shot noise).
          Shows the ALGORITHMIC error (Trotter splitting) only.
fake      A noisy local copy of a real IBM device (qiskit_ibm_runtime
          fake provider) + state tomography. Shows algorithmic + hardware
          noise, without needing an account.
ibm       Real IBM Quantum hardware via Qiskit Runtime SamplerV2 + tomography.
          Jobs queue, so this is asynchronous: submit, then fetch.
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import replace
from pathlib import Path

import numpy as np
from qiskit import transpile
from qiskit.transpiler import generate_preset_pass_manager
from qiskit_aer import AerSimulator
from qiskit_ibm_runtime import SamplerV2
from qiskit_ibm_runtime import fake_provider

from . import tomography
from .config import SimulationParams
from .strategies import DilationStrategy

JOBS_DIR = Path(__file__).resolve().parent.parent / "jobs"

FAKE_BACKENDS = {
    "fake_brisbane": ("FakeBrisbane", "IBM Brisbane (Eagle r3, 127 q)"),
    "fake_torino": ("FakeTorino", "IBM Torino (Heron r1, 133 q)"),
    "fake_fez": ("FakeFez", "IBM Fez (Heron r2, 156 q)"),
}

MAX_DM_QUBITS = 12
MAX_SV_QUBITS = 24
MAX_MPS_QUBITS = 63


# ---------------------------------------------------------------- ideal
def run_ideal(strategy: DilationStrategy, p: SimulationParams, n_steps: int | None = None) -> dict:
    """Exact reduced density matrices of the system after every step."""
    sc = strategy.build(p, n_steps=n_steps, snapshots=True)
    total = sc.circuit.num_qubits
    if total <= MAX_DM_QUBITS:
        method = "density_matrix"
    elif not sc.uses_reset and total <= MAX_SV_QUBITS:
        method = "statevector"  # pure global state; reduced state is exact
    elif not sc.uses_reset and total <= MAX_MPS_QUBITS:
        method = "matrix_product_state"  # low entanglement, many qubits
    else:
        raise ValueError(
            f"Circuit has {total} qubits, too large to simulate exactly "
            f"(limits: {MAX_DM_QUBITS} with resets, {MAX_MPS_QUBITS} without). "
            "That is the ancilla-scaling problem in action."
        )
    sim = AerSimulator(method=method)
    tqc = transpile(sc.circuit, sim, optimization_level=0)
    data = sim.run(tqc, shots=1).result().data(0)
    states = [np.asarray(data[f"t{k}"]) for k in range(sc.n_steps + 1)]
    dt = p.dt
    return {
        "times": [k * dt for k in range(sc.n_steps + 1)],
        "states": states,
        "method": method,
        "circuit": sc,
    }


# ------------------------------------------------- shot-based (tomography)
def sample_indices(n_steps: int, max_points: int) -> list[int]:
    if n_steps + 1 <= max_points:
        return list(range(n_steps + 1))
    return sorted({int(round(x)) for x in np.linspace(0, n_steps, max_points)})


def tomography_circuits(strategy: DilationStrategy, p: SimulationParams, indices: list[int]):
    circuits, meta = [], []
    for k in indices:
        sc = strategy.build(p, n_steps=k)
        for s in tomography.settings(p.n_qubits):
            circuits.append(tomography.add_measurement(sc.circuit, sc.system_qubits, s))
            meta.append((k, s))
    return circuits, meta


def _counts_from_result(result) -> list[dict]:
    return [pub.data.c.get_counts() for pub in result]


def _reconstruct_all(p: SimulationParams, meta, counts) -> dict:
    grouped: dict[int, dict] = {}
    for (k, s), c in zip(meta, counts):
        grouped.setdefault(k, {})[tuple(s)] = c
    ks = sorted(grouped)
    return {
        "times": [k * p.dt for k in ks],
        "states": [tomography.reconstruct(p.n_qubits, grouped[k]) for k in ks],
    }


def get_fake_backend(key: str):
    cls_name = FAKE_BACKENDS[key][0]
    return getattr(fake_provider, cls_name)()


def run_fake(strategy: DilationStrategy, p: SimulationParams, backend_key: str,
             shots: int = 2000, max_points: int = 8) -> dict:
    backend = get_fake_backend(backend_key)
    indices = sample_indices(p.n_steps, max_points)
    circuits, meta = tomography_circuits(strategy, p, indices)
    pm = generate_preset_pass_manager(optimization_level=1, backend=backend, seed_transpiler=7)
    isa = pm.run(circuits)
    sampler = SamplerV2(mode=backend)
    result = sampler.run(isa, shots=shots).result()
    out = _reconstruct_all(p, meta, _counts_from_result(result))
    out["n_circuits"] = len(circuits)
    out["backend"] = FAKE_BACKENDS[backend_key][1]
    out["device_resources"] = _device_resources(isa[-1])
    return out


def _device_resources(isa_circuit) -> dict:
    ops = isa_circuit.count_ops()
    return {
        "depth": isa_circuit.depth(),
        "two_qubit_gates": sum(1 for i in isa_circuit.data if i.operation.num_qubits == 2),
        "gate_counts": {k: int(v) for k, v in ops.items()},
    }


# ------------------------------------------------------------- IBM real
def _service():
    from qiskit_ibm_runtime import QiskitRuntimeService

    token = os.environ.get("IBM_QUANTUM_TOKEN")
    if token:
        return QiskitRuntimeService(
            channel="ibm_quantum_platform",
            token=token,
            instance=os.environ.get("IBM_QUANTUM_INSTANCE") or None,
        )
    return QiskitRuntimeService()  # uses an account saved with save_account()


def submit_ibm(strategy: DilationStrategy, p: SimulationParams, backend_name: str | None,
               shots: int = 2000, max_points: int = 6) -> dict:
    service = _service()
    if backend_name:
        backend = service.backend(backend_name)
    else:
        backend = service.least_busy(operational=True, simulator=False)
    indices = sample_indices(p.n_steps, max_points)
    circuits, meta = tomography_circuits(strategy, p, indices)
    pm = generate_preset_pass_manager(optimization_level=1, backend=backend, seed_transpiler=7)
    isa = pm.run(circuits)
    job = SamplerV2(mode=backend).run(isa, shots=shots)
    JOBS_DIR.mkdir(exist_ok=True)
    record = {
        "job_id": job.job_id(),
        "backend": backend.name,
        "strategy": strategy.key,
        "params": p.to_dict(),
        "meta": [[k, list(s)] for k, s in meta],
        "shots": shots,
        "submitted": time.time(),
        "device_resources": _device_resources(isa[-1]),
    }
    (JOBS_DIR / f"{job.job_id()}.json").write_text(json.dumps(record, indent=1))
    return {"job_id": job.job_id(), "backend": backend.name, "n_circuits": len(isa)}


def fetch_ibm(job_id: str) -> dict:
    path = (JOBS_DIR / f"{job_id}.json").resolve()
    if path.parent != JOBS_DIR or not path.exists():
        raise FileNotFoundError(f"no local record for job {job_id}")
    record = json.loads(path.read_text())
    job = _service().job(job_id)
    status = str(job.status())
    if status not in ("DONE", "JobStatus.DONE"):
        return {"job_id": job_id, "status": status, "record": record}
    p = SimulationParams.from_dict(record["params"])
    meta = [(k, tuple(s)) for k, s in record["meta"]]
    out = _reconstruct_all(p, meta, _counts_from_result(job.result()))
    out.update(status="DONE", record=record, backend=record["backend"],
               device_resources=record["device_resources"])
    return out


def list_ibm_jobs() -> list[dict]:
    if not JOBS_DIR.exists():
        return []
    recs = [json.loads(f.read_text()) for f in JOBS_DIR.glob("*.json")]
    return sorted(
        ({k: r[k] for k in ("job_id", "backend", "strategy", "submitted")} for r in recs),
        key=lambda r: -r["submitted"],
    )


def without_dissipation(p: SimulationParams) -> SimulationParams:
    return replace(p, gamma1=0.0, gamma_phi=0.0)
