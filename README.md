# Quantum Information Protocol Simulator

## Install

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements.txt
```

Run all project tests with:

```bash
python -m pytest -q
```

---

## Simulator Wrapper (`quantum_sim/simulator.py`)

Component B of Phase 1, owned by Tamohar.

The exact verification path accepts a measurement-free circuit and returns a
Qiskit `Statevector`. Use `build_teleportation_deferred` for teleportation
verification; it replaces Alice's classical feed-forward with coherent CX/CZ
corrections. The shot-based path accepts a measured circuit and returns Aer
counts. Use `quantum_sim.measurement.interpret` to convert Qiskit bitstrings to
named protocol outcomes.

```python
from quantum_sim.circuit_builder import build_teleportation_deferred, build_superdense
from quantum_sim.simulator import get_statevector, run_shots

state = get_statevector(build_teleportation_deferred("|+i>", upto_step=4))
counts = run_shots(build_superdense("11", upto_step=4), shots=1024)
```

---

## State Analysis Tools (`quantum_sim/state_analysis.py`)

Component C of Phase 1: reduced-state extraction (`reduced_state`), state fidelity (`fidelity`), single-qubit Bloch vectors (`bloch_vector`), subsystem purity (`purity`), outcome projection (`project_outcome`), and all-4-outcome entanglement-swapping verification (`verify_swapping_outcomes`).

```python
from quantum_sim import (
    build_swapping_deferred,
    build_teleportation_deferred,
    bloch_vector,
    fidelity,
    get_statevector,
    reduced_state,
    verify_swapping_outcomes,
)

sv = get_statevector(build_teleportation_deferred("|+i>", upto_step=4))
bob_rho = reduced_state(sv, [2])
print("Bob Bloch vector:", bloch_vector(bob_rho))

swap_sv = get_statevector(build_swapping_deferred(upto_step=2))
print("Swapping outcomes:", verify_swapping_outcomes(swap_sv))
```

---

## Measurement Handler (`quantum_sim/measurement.py`)

Component D of Phase 1, owned by Samruddhi.

Turns Qiskit measurement bitstrings into named results and the correction each party must apply, for all three protocols (teleportation, superdense coding, entanglement swapping).

### Why this exists

Qiskit bitstrings are **little-endian**: classical bit 0 is the rightmost character. Getting this wrong silently breaks the corrections. All bit-order handling lives in one function, `parse_bitstring`, so the rest of the project never has to think about it.

```
clbit index:   2  1  0
bitstring:    "1  0  1"   ->  clbit0 = 1, clbit1 = 0, clbit2 = 1
```

If a circuit uses several `ClassicalRegister`s, Aer puts spaces between them and the register added last appears leftmost. The handler strips the spaces and reverses the string, which always gives global clbit order.

### All APIs

| Function | What it does |
| --- | --- |
| `parse_bitstring(bitstring, names)` | `"10"`, `("a","b")` -> `{"a": 0, "b": 1}` |
| `interpret(protocol, bitstring)` | Returns a `MeasurementResult`: named `bits`, `correction`, `summary`, and `message` (superdense only) |
| `interpret_counts(protocol, counts)` | Aer histogram -> list of `{bitstring, result, count, probability}`, most frequent first |
| `correction_for(m1, m2, target="Bob")` | Teleportation-style correction as a `Correction` |
| `decode_superdense(m1, m2)` | Message string, e.g. `"10"` |

`protocol` is one of `"teleportation"`, `"superdense"`, `"swapping"`. Bad bitstrings (wrong length, non-binary characters) or an unknown protocol raise `ValueError`.

### Conventions the circuits must follow

These are the contract between the Circuit Builder and this module. Bits are listed in **clbit index order** (index 0 first).

| Protocol | clbit 0 | clbit 1 |
| --- | --- | --- |
| Teleportation | `alice_m1` (measures `alice_in`) | `alice_m2` (measures `alice_bell`) |
| Superdense | `bob_m1` | `bob_m2` |
| Swapping | `charlie_m1` (measures `charlie_1`) | `charlie_m2` (measures `charlie_2`) |

#### Corrections

Bob (the far qubit) applies **X if m2 = 1, then Z if m1 = 1**.

| m1 | m2 | Correction |
| --- | --- | --- |
| 0 | 0 | none (I) |
| 1 | 0 | Z |
| 0 | 1 | X |
| 1 | 1 | X then Z |

For swapping, `(m1, m2)` also names Charlie's Bell outcome: (0,0) Φ⁺, (1,0) Φ⁻, (0,1) Ψ⁺, (1,1) Ψ⁻. This assumes Charlie does CX(charlie_1, charlie_2) then H(charlie_1) before measuring.

#### Superdense coding

Encoding convention: `00` -> `I`, `01` -> `X`, `10` -> `Z`, `11` -> `ZX` on Alice's qubit (`Y = iXZ` differs only by a global phase). Bob undoes the Bell pair with `CX(alice, bob)` then `H(alice)`, and measures **Alice's qubit into clbit 0** and **Bob's qubit into clbit 1**. Because Qiskit prints little-endian bitstrings (`clbit1 clbit0`), bitstring `"01"` decodes to `"10"` and `"10"` decodes to `"01"` via `f"{m1}{m2}"`.

### Usage

```python
from quantum_sim.measurement import interpret, interpret_counts

r = interpret("teleportation", "10")
r.bits                  # {'alice_m1': 0, 'alice_m2': 1}
r.correction.gates      # ('X',)
r.correction.text       # 'Bob applies X'

interpret("swapping", "11").summary
# "Charlie's Bell measurement gave |Ψ⁻⟩; Bob applies X then Z"

interpret("superdense", "01").message   # '10'

# From a shot-based run
counts = {"00": 260, "01": 250, "10": 270, "11": 244}
for row in interpret_counts("teleportation", counts):
    print(row["bitstring"], row["result"].correction.text, row["probability"])
```

### Measurement Tests

```bash
python -m pytest quantum_sim/tests -q
```

- `quantum_sim/tests/test_measurement.py`: unit tests. Little-endian mapping (including against real Aer output and the two-register case), every outcome of each protocol, bad input, and counts ordering.
- `quantum_sim/tests/test_measurement_integration.py`: end-to-end on real protocol circuits.
  - Teleportation: 16 states x 4 outcomes, fidelity >= 0.9999 after the handler's correction.
  - Swapping: all 4 outcomes give Alice-Bob |Φ⁺⟩ fidelity >= 0.9999, with Charlie's qubits unentangled.
  - Superdense: all 4 messages decode correctly in 1024/1024 shots.
  - Endianness guard: a deliberately flipped bit order must fail teleportation.
