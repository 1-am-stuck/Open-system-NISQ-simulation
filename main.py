"""Web interface: compare Lindblad master equation vs Stinespring-dilation circuits.

Run:
    .venv/bin/python main.py          then open http://127.0.0.1:8050
"""
from __future__ import annotations

import re
import traceback
import warnings

from flask import Flask, jsonify, render_template, request

from qsim import execution, pipeline, resources
from qsim.config import INITIAL_STATES, SimulationParams
from qsim.strategies import STRATEGIES, get_strategy

warnings.filterwarnings("ignore", category=UserWarning, module="qutip")

app = Flask(__name__, template_folder="web/templates", static_folder="web/static")
app.config["TEMPLATES_AUTO_RELOAD"] = True
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0
# Reject requests whose Host header is not local (blocks DNS-rebinding attacks).
app.config["TRUSTED_HOSTS"] = ["127.0.0.1", "localhost"]
app.config["MAX_CONTENT_LENGTH"] = 64 * 1024

MAX_SHOTS = 100_000
MAX_POINTS = 21
JOB_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def _int(body: dict, key: str, default: int, lo: int, hi: int) -> int:
    value = int(body.get(key, default))
    if not lo <= value <= hi:
        raise ValueError(f"{key} must be between {lo} and {hi}")
    return value


def _params() -> tuple[SimulationParams, dict]:
    # Only accept application/json. A cross-site page can send text/plain
    # without a CORS preflight; requiring JSON forces one, which fails
    # because this server sends no CORS headers.
    if not request.is_json:
        raise ValueError("request body must be application/json")
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        raise ValueError("request body must be a JSON object")
    return SimulationParams.from_dict(body.get("params") or {}), body


def _error(e: Exception, status: int = 400):
    if not isinstance(e, (ValueError, NotImplementedError, FileNotFoundError)):
        traceback.print_exc()  # details stay in the server log
        return jsonify({"error": f"Internal error ({type(e).__name__}). See the server log."}), 500
    return jsonify({"error": f"{type(e).__name__}: {e}"}), status


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/api/options")
def options():
    return jsonify({
        "initial_states": INITIAL_STATES,
        "strategies": [
            {"key": s.key, "name": s.name, "description": s.description, "implemented": s.implemented}
            for s in STRATEGIES.values()
        ],
        "backends": [{"key": "ideal", "name": "Ideal simulator (exact, no hardware noise)"}]
        + [{"key": k, "name": f"Noisy fake device: {v[1]}"} for k, v in execution.FAKE_BACKENDS.items()],
        "defaults": SimulationParams().to_dict(),
    })


@app.post("/api/run")
def run():
    try:
        p, body = _params()
        return jsonify(pipeline.compare(
            p, body.get("strategy", "reset"), backend=body.get("backend", "ideal"),
            shots=_int(body, "shots", 2000, 1, MAX_SHOTS),
            max_points=_int(body, "max_points", 8, 2, MAX_POINTS),
        ))
    except Exception as e:  # noqa: BLE001
        return _error(e)


@app.post("/api/convergence")
def convergence():
    try:
        p, body = _params()
        return jsonify(pipeline.convergence(p, body.get("strategy", "reset")))
    except Exception as e:  # noqa: BLE001
        return _error(e)


@app.post("/api/scaling")
def scaling():
    try:
        p, body = _params()
        return jsonify(resources.scaling(p, max_steps=max(40, p.n_steps)))
    except Exception as e:  # noqa: BLE001
        return _error(e)


@app.post("/api/ibm/submit")
def ibm_submit():
    try:
        p, body = _params()
        if p.n_qubits > 3:
            raise ValueError("Hardware tomography is limited to 3 system qubits (3^n settings).")
        strategy = get_strategy(body.get("strategy", "reset"))
        return jsonify(execution.submit_ibm(
            strategy, p, body.get("ibm_backend") or None,
            shots=_int(body, "shots", 2000, 1, MAX_SHOTS),
            max_points=_int(body, "max_points", 6, 2, MAX_POINTS),
        ))
    except Exception as e:  # noqa: BLE001
        return _error(e)


@app.get("/api/ibm/jobs")
def ibm_jobs():
    return jsonify(execution.list_ibm_jobs())


@app.get("/api/ibm/job/<job_id>")
def ibm_job(job_id: str):
    try:
        if not JOB_ID_RE.match(job_id):
            raise ValueError("invalid job id")
        return jsonify(pipeline.ibm_result(job_id))
    except Exception as e:  # noqa: BLE001
        return _error(e)


if __name__ == "__main__":
    import os

    # not 5000: macOS AirPlay Receiver listens there.
    # Bound to localhost only: the API has no authentication and can spend
    # your IBM Quantum credits, so never expose it on 0.0.0.0.
    app.run(host="127.0.0.1", debug=False, port=int(os.environ.get("PORT", 8050)), threaded=True)
