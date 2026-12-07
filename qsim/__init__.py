"""Open-quantum-system simulation engine.

Two ways to compute the same physics:

* ``qsim.lindblad``   - classical reference: QuTiP Lindblad master equation.
* ``qsim.strategies`` - quantum circuits: Stinespring dilation + Trotterization.

``qsim.execution`` runs circuits (ideal simulator, noisy fake IBM device, or
real IBM hardware) and ``qsim.metrics`` compares the two.
"""
