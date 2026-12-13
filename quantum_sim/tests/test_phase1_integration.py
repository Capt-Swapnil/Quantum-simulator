"""End-to-end Phase 1 integration tests across all four quantum_sim components."""
import numpy as np
import pytest
from qiskit import ClassicalRegister
from qiskit.circuit.library import XGate, ZGate
from qiskit.quantum_info import Statevector, random_statevector

from quantum_sim.circuit_builder import (
    build_superdense,
    build_swapping,
    build_swapping_deferred,
    build_teleportation,
    build_teleportation_deferred,
)
from quantum_sim.measurement import interpret, interpret_counts
from quantum_sim.simulator import get_statevector, run_shots
from quantum_sim.state_analysis import (
    bloch_vector,
    fidelity,
    project_outcome,
    purity,
    reduced_state,
    verify_swapping_outcomes,
)

TELEPORT_LABELS: list[tuple[str | np.ndarray, Statevector]] = [
    ("|0>", Statevector([1, 0])),
    ("|1>", Statevector([0, 1])),
    ("|+>", Statevector([1 / np.sqrt(2), 1 / np.sqrt(2)])),
    ("|->", Statevector([1 / np.sqrt(2), -1 / np.sqrt(2)])),
    ("|+i>", Statevector([1 / np.sqrt(2), 1j / np.sqrt(2)])),
    ("|-i>", Statevector([1 / np.sqrt(2), -1j / np.sqrt(2)])),
] + [
    (sv.data, sv) for sv in (random_statevector(2, seed=s) for s in range(10))
]

_GATES = {"X": XGate(), "Z": ZGate()}


@pytest.mark.parametrize("psi_input,target", TELEPORT_LABELS)
def test_teleportation_deferred_all_16_states(psi_input, target):
    sv = get_statevector(build_teleportation_deferred(psi_input, upto_step=4))
    bob_rho = reduced_state(sv, [2])
    assert fidelity(bob_rho, target) >= 0.9999
    assert bloch_vector(bob_rho) == pytest.approx(bloch_vector(target), abs=1e-6)


@pytest.mark.parametrize("psi_input,target", TELEPORT_LABELS[:6])
@pytest.mark.parametrize("m1,m2", [(0, 0), (1, 0), (0, 1), (1, 1)])
def test_teleportation_branching_with_measurement_handler(psi_input, target, m1, m2):
    pre_sv = get_statevector(build_teleportation_deferred(psi_input, upto_step=3))
    branch_sv, prob = project_outcome(pre_sv, [0, 1], [m1, m2])
    assert prob == pytest.approx(0.25, abs=1e-9)

    result = interpret("teleportation", f"{m2}{m1}")
    assert result.bits == {"alice_m1": m1, "alice_m2": m2}
    for gate in result.correction.gates:
        branch_sv = branch_sv.evolve(_GATES[gate], [2])

    assert fidelity(reduced_state(branch_sv, [2]), target) >= 0.9999


@pytest.mark.parametrize("label,expected_bit", [("|0>", "0"), ("|1>", "1")])
def test_teleportation_measured_dynamic_feedforward_aer(label, expected_bit):
    qc = build_teleportation(label, upto_step=4)
    bob_m = ClassicalRegister(1, "bob_m")
    qc.add_register(bob_m)
    qc.measure(2, bob_m[0])

    counts = run_shots(qc, shots=1024, seed=7)
    assert sum(counts.values()) == 1024
    # bob_m was added last, so it appears as the leftmost token in Qiskit keys.
    assert all(key.split()[0] == expected_bit for key in counts)


@pytest.mark.parametrize("message", ["00", "01", "10", "11"])
def test_superdense_end_to_end_1024_shots(message):
    qc = build_superdense(message, upto_step=4)
    counts = run_shots(qc, shots=1024, seed=7)
    assert len(counts) == 1
    bitstring, n_shots = next(iter(counts.items()))
    assert n_shots == 1024
    assert interpret("superdense", bitstring).message == message


def test_swapping_all_four_outcomes_via_state_analysis():
    pre_sv = get_statevector(build_swapping_deferred(upto_step=2))
    outcomes = verify_swapping_outcomes(pre_sv)
    assert len(outcomes) == 4

    for key in [(0, 0), (1, 0), (0, 1), (1, 1)]:
        info = outcomes[key]
        assert info["probability"] == pytest.approx(0.25, abs=1e-9)
        assert info["bell_fidelity"] >= 0.9999
        assert info["charlie_purity"] == pytest.approx(1.0, abs=1e-9)


def test_swapping_deferred_final_bell_state():
    sv = get_statevector(build_swapping_deferred(upto_step=4))
    phi_plus = Statevector([1 / np.sqrt(2), 0, 0, 1 / np.sqrt(2)])
    ab_rho = reduced_state(sv, [0, 3])
    charlie_rho = reduced_state(sv, [1, 2])
    assert fidelity(ab_rho, phi_plus) >= 0.9999
    assert purity(charlie_rho) == pytest.approx(1.0, abs=1e-9)


def test_swapping_measured_shots_and_interpret_counts():
    counts = run_shots(build_swapping(upto_step=2), shots=1024, seed=7)
    rows = interpret_counts("swapping", counts)
    assert len(rows) == 4
    assert sum(r["count"] for r in rows) == 1024
    labels = {r["result"].summary.split(";")[0] for r in rows}
    assert len(labels) == 4
