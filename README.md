# Open Quantum System Simulator: Lindblad vs Dilation Circuits

Simulate a dissipative (open) quantum system two ways and compare them side by side in a local web app:

| Method | Tool | What it computes |
|---|---|---|
| Classical reference | QuTiP `mesolve` | Lindblad master equation, density matrix of size 4^n |
| Quantum circuit | Qiskit + Aer, IBM Qiskit Runtime | Stinespring dilation (ancilla qubits) + Trotterization |

The app shows the gap between the two as an **error budget**:

* **Algorithmic error**: ideal circuit vs Lindblad (Trotter splitting)
* **Hardware error**: noisy device vs ideal circuit (gate, readout and T1/T2 noise, finite shots)
* **Cost**: ancilla qubits, depth and two-qubit gates, and how they scale with system size and simulated time

Circuits can run on an exact simulator, on noisy local copies of IBM devices (no account needed), or on real IBM Quantum hardware.

## Quick start

Requires Python 3.12 (Qiskit and QuTiP wheels are not yet available for newer versions). Using [uv](https://docs.astral.sh/uv/):

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python main.py             # then open http://127.0.0.1:8050
```

Or with plain pip:

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python main.py
```

* The default port is 8050 (macOS AirPlay uses 5000). Set the `PORT` environment variable to change it.
* `http://127.0.0.1:8050/#autorun=fake_fez` runs a comparison on a noisy fake device as soon as the page loads.

### Tests

```bash
.venv/bin/python -m pytest -q
```

The tests check each dilation circuit against its Kraus map, check the Lindblad solver against analytic T1/T2 decay, check that Trotter error disappears when all terms commute and shrinks as steps increase, and check that tomography recovers known states. They run automatically on every implemented strategy.

## Running on real IBM Quantum hardware (optional)

1. Create an account at [quantum.cloud.ibm.com](https://quantum.cloud.ibm.com) and copy your API key.
2. Provide credentials through the environment (never put them in the code):

   ```bash
   export IBM_QUANTUM_TOKEN=...       # your API key
   export IBM_QUANTUM_INSTANCE=...    # optional: CRN of your instance
   .venv/bin/python main.py
   ```

   Alternatively, save an account once with `QiskitRuntimeService.save_account(...)`. It is stored in `~/.qiskit/`, outside this repository.
3. In the page, open **Real IBM Quantum hardware**, submit a job, and press **Fetch** later. Jobs wait in a queue, so results arrive asynchronously. Local job records are written to `jobs/`, which git ignores.

Each job contains `time points × 3^n` circuits, because the app runs full state tomography. The free Open Plan includes roughly 10 minutes of QPU time per month, so keep n at 1 or 2 and use few time points.

## The model

A chain of n qubits:

```
H     = Σ_i [ -(ω/2) Z_i + (Ω/2) X_i ] + J Σ_i Z_i Z_{i+1}
L_ad  = sqrt(γ1)    σ⁻      amplitude damping,  T1 = 1/γ1
L_φ   = sqrt(γφ/2)  Z       pure dephasing,     1/T2 = γ1/2 + γφ
```

One Trotter step of length dt applies exp(-iH dt) and then each dissipator as a quantum channel, using one ancilla that starts in |0⟩:

* **Amplitude damping**: p = 1 − exp(−γ1 dt). Circuit: `CRY(2 asin √p)` from system to ancilla, then `CX` from ancilla to system.
* **Dephasing**: q = (1 − exp(−γφ dt)) / 2. Circuit: `RY(2 asin √q)` on the ancilla, then `CZ`.

Each channel is exact on its own, so all error in the ideal circuit comes from splitting non-commuting terms (the drive Ω and the coupling J). With Ω = J = 0 the fidelity is 1.

### Built-in strategies

| Strategy | Ancillas | Notes |
|---|---|---|
| Fresh ancilla per step (`naive`) | n × channels × steps | Literal dilation. The ancilla count grows with simulated time. |
| Reset and reuse (`reset`) | n × channels | Collision model. Ancillas are reset after every step. |
| Your strategy (`mine`) | your choice | Template in `qsim/strategies/my_strategy.py` |

## Project layout

```
main.py                         Flask server and JSON API
qsim/config.py                  SimulationParams (shared by both methods)
qsim/operators.py               Hamiltonian, jump operators, initial states (Qiskit qubit order)
qsim/lindblad.py                QuTiP reference solution
qsim/strategies/base.py         DilationStrategy interface and gate building blocks
qsim/strategies/naive.py        baseline: fresh ancilla per step
qsim/strategies/reset_reuse.py  baseline: reset and reuse ancillas
qsim/strategies/my_strategy.py  template for a new strategy
qsim/execution.py               ideal simulator, noisy fake IBM devices, real IBM hardware
qsim/tomography.py              Pauli state tomography and projection to a physical state
qsim/metrics.py                 fidelity, trace distance, populations, coherences
qsim/resources.py               qubit, depth and two-qubit-gate counts, scaling sweeps
qsim/pipeline.py                end-to-end comparison and convergence study
web/                            page and charts (Chart.js)
tests/test_physics.py           physics sanity tests
```

## Adding your own strategy

1. Open `qsim/strategies/my_strategy.py`.
2. Implement `allocate` (which qubits exist) and `trotter_step` (the gates for one step).
3. Set `implemented = True`.
4. Run `pytest`. The tests pick up the new strategy automatically.
5. Reload the page. The strategy appears in the dropdown and in every scaling chart.

To compare several ideas, copy the file, give each class a unique `key`, and register it in `STRATEGIES` in `qsim/strategies/__init__.py`.

### Ideas to try

| Idea | Expected effect | Metric to watch |
|---|---|---|
| Strang (second-order) splitting | Convergence slope goes from −1 to −2 | convergence chart |
| Optimal step count on noisy hardware | Total error has a minimum versus N | total error vs N on a fake device |
| One shared ancilla with resets | Fewer qubits, more depth | qubits vs depth |
| Merge damping and dephasing into one channel | Fewer two-qubit gates per step | two-qubit gates |
| Cheaper damping unitary (KAK / `TwoQubitBasisDecomposer`) | Fewer CNOTs | two-qubit gates |
| Hardware-aware rates: γ_sim = γ_target − γ_device | The device's own decay no longer biases the result | hardware vs Lindblad fidelity |
| Error mitigation (readout correction, dynamical decoupling, ZNE) | Smaller hardware error | hardware error |
| Observables or classical shadows instead of full tomography | Validation works beyond 3 qubits | circuits per time point |

## Limitations

* **No classical speed-up at these sizes.** At 1 to 4 system qubits QuTiP finishes in milliseconds. The useful comparison is resource scaling: circuit qubits grow as O(n) and gates as O(n·N), while classical memory grows as O(4^n).
* **Validation is exponential.** Full tomography needs 3^n measurement settings, so fidelity checks stop near 3 to 4 qubits.
* **Hardware noise is comparable to the simulated noise.** Current devices decohere at rates similar to the ones being simulated. The error budget in the app is designed to measure this.

## Security notes

This is a **local, single-user tool**. The API has no authentication, and when IBM credentials are set it can submit jobs that spend your QPU time. For that reason:

* The server binds to `127.0.0.1` only and rejects requests whose `Host` header is not `localhost` or `127.0.0.1` (protection against DNS rebinding).
* POST endpoints accept only `application/json`, so other websites cannot send requests to the API from your browser (CSRF).
* Numeric inputs (qubits, steps, shots, time points, rates) are checked on the server.

Do not expose the server on `0.0.0.0` or put it behind a public proxy. Keep your IBM token in environment variables or `~/.qiskit/`, never in the repository.

## References

Check the details before citing.

* G. Lindblad, Commun. Math. Phys. 48, 119 (1976): the Lindblad master equation.
* W. F. Stinespring, Proc. AMS 6, 211 (1955): the dilation theorem.
* R. Sweke et al., Phys. Rev. A 91, 062308 (2015): universal simulation of Markovian open systems.
* R. Cleve and C. Wang, ICALP 2017: efficient algorithms for Lindblad evolution.
* Z. Hu, R. Xia and S. Kais, Sci. Rep. 10, 3301 (2020): open-system dynamics on quantum devices via dilation.
* G. García-Pérez, M. A. C. Rossi and S. Maniscalco, npj Quantum Inf. 6, 1 (2020): IBM Q as an open-system testbed.
* K. Head-Marsden et al., Phys. Rev. Research 3, 013182 (2021): non-Markovian dynamics on NISQ devices.
* F. Ciccarello et al., Phys. Rep. 954, 1 (2022): review of quantum collision models.
* J. A. Smolin, J. M. Gambetta and G. Smith, PRL 108, 070502 (2012): the projection used in the tomography code.

## License

No license has been chosen yet. Add a `LICENSE` file (for example MIT or Apache-2.0) before publishing if you want others to be able to reuse the code.
