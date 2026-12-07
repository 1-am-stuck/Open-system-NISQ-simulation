# Open Quantum System Simulator: Lindblad vs Dilation Circuits

A prototype that simulates a dissipative open quantum system in two ways and compares them in a web page.

| Method | Tool | What it computes |
|---|---|---|
| Reference | QuTiP `mesolve` | Lindblad master equation, density matrix of size 4^n |
| Circuit | Qiskit + Aer, IBM Runtime | Stinespring dilation (ancilla qubits) + Trotter steps |

## Run it

```bash
uv venv --python 3.12 .venv          # qiskit/qutip have no wheels for 3.15 yet
uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python main.py             # open http://127.0.0.1:8050
.venv/bin/python -m pytest -q        # physics sanity tests
```

Port 8050 is used because macOS AirPlay occupies 5000. Set `PORT` to change it.
`http://127.0.0.1:8050/#autorun=fake_fez` runs a comparison immediately on load.

### Real IBM hardware

```bash
export IBM_QUANTUM_TOKEN=...          # from quantum.cloud.ibm.com
export IBM_QUANTUM_INSTANCE=...       # optional CRN of your instance
.venv/bin/python main.py
```

Open "Real IBM Quantum hardware" in the left panel, submit, and press Fetch later. Job records are kept in `jobs/`.
The free Open Plan gives roughly 10 minutes of QPU time per month. One job is
`time points x 3^n` circuits, so keep n at 1 or 2 and use few time points.

## The model

```
H = sum_i [ -(omega/2) Z_i + (Omega/2) X_i ] + J sum_i Z_i Z_{i+1}
L_ad  = sqrt(gamma1)      sigma_-     (amplitude damping, T1 = 1/gamma1)
L_phi = sqrt(gamma_phi/2) Z           (pure dephasing, 1/T2 = gamma1/2 + gamma_phi)
```

One Trotter step of length dt applies exp(-i H dt), then each dissipator as a channel:

* **Amplitude damping**: p = 1 - exp(-gamma1 dt). Circuit: `CRY(2 asin(sqrt p))` system to ancilla, then `CX` ancilla to system.
* **Dephasing**: q = (1 - exp(-gamma_phi dt))/2. Circuit: `RY(2 asin(sqrt q))` on ancilla, then `CZ`.

Each channel is exact on its own. All error in the ideal circuit comes from splitting
non-commuting pieces (the drive Omega and coupling J). Set both to 0 and fidelity is 1.

## Layout

```
main.py                     Flask server and JSON API
qsim/config.py              SimulationParams (shared by both methods)
qsim/operators.py           H, jump operators, initial states (Qiskit qubit order)
qsim/lindblad.py            QuTiP reference solution
qsim/strategies/base.py     DilationStrategy interface + gate building blocks
qsim/strategies/naive.py    baseline: fresh ancilla per step (ancillas grow with time)
qsim/strategies/reset_reuse.py  baseline: reset and reuse ancillas (collision model)
qsim/strategies/my_strategy.py  <-- YOUR METHOD GOES HERE
qsim/execution.py           ideal simulator / noisy fake IBM devices / real IBM
qsim/tomography.py          Pauli tomography + projection to a physical state
qsim/metrics.py             fidelity, trace distance, populations, coherences
qsim/resources.py           qubit, depth and 2-qubit-gate counts, scaling sweeps
qsim/pipeline.py            ties it together, convergence study
web/                        page, charts (Chart.js)
tests/test_physics.py       checks dilations against Kraus maps and Lindblad analytics
```

## Adding your own method

1. Open `qsim/strategies/my_strategy.py`.
2. Implement `allocate` (which qubits exist) and `trotter_step` (gates for one step).
3. Set `implemented = True`.
4. Run `pytest`. The tests run on every implemented strategy automatically.
5. Reload the page. Your strategy appears in the dropdown and in every scaling chart.

To compare several ideas, copy the file, give each class a unique `key`, and add it to
`STRATEGIES` in `qsim/strategies/__init__.py`.

## Research roadmap

The page measures three things for every strategy. Each optimization should move one of them
without hurting the others too much.

* **Algorithmic error**: ideal circuit vs Lindblad. Trotter splitting.
* **Hardware error**: device vs ideal circuit. Grows with depth, 2-qubit gates and resets.
* **Cost**: ancillas, depth, 2-qubit gates on the routed device.

### Step 1: baseline numbers
Record the baselines for 1 and 2 qubits on the ideal simulator and one fake device.
These are the numbers your method has to beat.

### Step 2: pick one or two optimizations, each with a hypothesis

| Idea | Hypothesis to test | Metric to watch |
|---|---|---|
| Strang (2nd-order) splitting: half H, dissipators, half H | error slope goes from -1 to -2, so fewer steps reach the same accuracy | convergence slope, depth at fixed accuracy |
| Optimal step count on noisy hardware | total error vs N has a minimum: few steps means Trotter error, many steps means gate noise | total error vs N on a fake device |
| One shared ancilla with reset between uses | ancillas drop from n x channels to 1 | qubits vs depth trade-off; resets are slow on IBM and let the system idle |
| Merge AD and dephasing per qubit into one channel | one dilation instead of two, fewer 2-qubit gates | 2-qubit gates per step |
| Cheaper AD unitary via KAK decomposition (`TwoQubitBasisDecomposer`) | CRY+CX can be compiled with fewer CNOTs | 2-qubit gates per step |
| Hardware-aware rates: gamma_sim = gamma_target - gamma_device (from backend T1/T2) | the device's own decay stops biasing the result | hardware-vs-Lindblad fidelity |
| Error mitigation: readout correction, dynamical decoupling, zero-noise extrapolation | hardware error shrinks without changing the algorithm | hardware error |
| Observables or classical shadows instead of full tomography | validation scales past 3 qubits | circuits per time point |

The hardware-aware idea maps most directly to your stated goal of separating simulated noise
from intrinsic hardware noise. It is also the least explored, so it is the strongest candidate
for a novel contribution.

### Step 3: real hardware
Run the best strategy and one baseline on a real device with the same settings, then report all
three error components. Repeat runs on different days, since device calibrations drift.

## Is this viable research?

Yes, as a methods and benchmarking project. The core technique is established, so the
contribution has to be a measured improvement, not the dilation itself.

Points to frame carefully:

* **Classical cost claim.** At the sizes NISQ hardware can validate (about 1 to 4 system qubits),
  QuTiP finishes in milliseconds. You cannot show a speed advantage. Frame the result as resource
  scaling: circuit qubits grow as O(n) and gates as O(n N), while classical memory grows as O(4^n).
* **Validation is exponential too.** Full tomography needs 3^n settings. Fidelity checks therefore
  stop near 3 to 4 qubits unless you switch to observables or shadows.
* **Hardware noise is the same size as the simulated noise.** On current devices the circuits
  decohere at rates comparable to the ones you want to simulate. That is the central obstacle, and
  the error budget on the page is built to quantify it.

## Starting literature

Verify details before citing.

* Lindblad, Commun. Math. Phys. 48, 119 (1976): the master equation.
* Stinespring, Proc. AMS 6, 211 (1955): dilation theorem.
* Sweke et al., Phys. Rev. A 91, 062308 (2015): universal simulation of Markovian open systems.
* Cleve and Wang, ICALP 2017: efficient algorithms for Lindblad evolution.
* Hu, Xia and Kais, Sci. Rep. 10, 3301 (2020): open dynamics on quantum devices via dilation.
* García-Pérez, Rossi and Maniscalco, npj Quantum Inf. 6, 1 (2020): IBM Q as an open-system testbed.
* Head-Marsden et al., Phys. Rev. Research 3, 013182 (2021): non-Markovian dynamics on NISQ devices.
* Ciccarello et al., Phys. Rep. 954, 1 (2022): review of quantum collision models.
* Smolin, Gambetta and Smith, PRL 108, 070502 (2012): projection used in the tomography code.
