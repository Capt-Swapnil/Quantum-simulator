# Handling Measurement in Statevector Simulation: Deferred Measurement vs. Branching

**Project:** Quantum Information Protocol Simulator (QIPS) — Phase 1  
**Package:** `quantum_sim` (`circuit_builder.py`, `simulator.py`, `state_analysis.py`, `measurement.py`)

---

## 1. Why Statevector Simulation Rejects Mid-Circuit Measurements

A pure-state quantum simulator evolves a complex amplitude vector $|\psi\rangle \in \mathbb{C}^{2^n}$ under unitary operators $U$. Mid-circuit projective measurements and classically conditioned feed-forward gates (`qc.if_test(...)`) map a pure state to a probabilistic ensemble of post-measurement branches (a classical mixture), which cannot be represented by a single `Statevector`.

Accordingly, `quantum_sim` separates **exact verification** from **shot-based execution**:
- `get_statevector(qc)` in `quantum_sim/simulator.py` accepts only measurement-free unitary circuits and raises `ValueError` if any `measure` or classical control instruction is present.
- `run_shots(qc, shots=1024)` executes measured circuits (including dynamic `if_test` feed-forward) on Qiskit's `AerSimulator` and returns shot histograms interpreted by `quantum_sim/measurement.py`.

---

## 2. Two Complementary Verification Strategies

To verify Teleportation and Entanglement Swapping analytically to machine precision ($F \ge 0.9999$), `quantum_sim` supports both **deferred measurement** and **explicit state branching**:

### A. Deferred Measurement (`build_teleportation_deferred`, `build_swapping_deferred` at steps 3–4)
By the **principle of deferred measurement**, classically controlled corrections conditioned on measurement outcomes commute with delaying the measurement until the end of the circuit, provided the classical controls are replaced by coherent quantum-controlled gates:
- **Teleportation:** Classical `if (alice_m2 == 1): X(bob)` and `if (alice_m1 == 1): Z(bob)` are replaced by `CX(alice_bell, bob)` and `CZ(alice_in, bob)`.
- **Entanglement Swapping:** Classical `if (charlie_m2 == 1): X(bob)` and `if (charlie_m1 == 1): Z(bob)` are replaced by `CX(charlie_2, bob)` and `CZ(charlie_1, bob)`.

After applying these coherent gates, tracing out the auxiliary qubits with `reduced_state(sv, keep_qubits)` directly yields Bob's recovered state $|\psi\rangle$ (for teleportation) or the remote Alice–Bob Bell pair $|\Phi^+\rangle$ (for swapping) with $F = 1.0$.

### B. Explicit Branching (`project_outcome`, `verify_swapping_outcomes`)
Deferred measurement verifies the *unconditional* ensemble output, but it does not directly expose each individual measurement outcome or validate the classical correction rules in `measurement.py`. For that, we use **state branching**:
1. Run `get_statevector` up to the Bell-basis rotation *immediately before* measurement (`build_teleportation_deferred(..., upto_step=3)` or `build_swapping_deferred(upto_step=2)`).
2. Project onto each computational-basis outcome $(m_1, m_2) \in \{0,1\}^2$ via `project_outcome(sv, qubits, (m1, m2))` and renormalize to obtain the conditional state $|\psi_{m_1 m_2}\rangle$ and branch probability $p_{m_1 m_2} = 0.25$.
3. Query `measurement.interpret(protocol, f"{m2}{m1}")` (respecting Qiskit's little-endian classical bit ordering) and evolve the target qubit by the returned `X`/`Z` correction gates.
4. Verify $F \ge 0.9999$ on **every individual branch** and check subsystem purity $\mathrm{Tr}(\rho_{\text{aux}}^2) = 1.0$ to confirm that the measured qubits are disentangled from the target qubits.

---

## 3. Summary Comparison

| Aspect | Deferred Measurement | Explicit Branching | Shot-Based Aer (`run_shots`) |
| --- | --- | --- | --- |
| Circuit form | Unitary (`CX`/`CZ`) | Unitary pre-measurement + projection | Measured + `if_test` feed-forward |
| Verifies individual outcomes | No (ensemble average) | Yes (all 4 outcomes checked) | Yes (sampled counts) |
| Exercises `measurement.py` | No | Yes (correction lookup per branch) | Yes (`interpret` / `interpret_counts`) |
| Role in QIPS | Exact unitary verification | Exact per-branch & endianness validation | Educational step-by-step display |
