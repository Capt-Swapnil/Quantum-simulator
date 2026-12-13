"""Unit tests for quantum_sim.state_analysis."""
import numpy as np
import pytest
from qiskit import QuantumCircuit
from qiskit.quantum_info import DensityMatrix, Statevector

from quantum_sim.state_analysis import (
    bloch_vector,
    fidelity,
    project_outcome,
    purity,
    reduced_state,
)


@pytest.mark.parametrize(
    "state,expected_bloch",
    [
        ([1, 0], (0.0, 0.0, 1.0)),
        ([0, 1], (0.0, 0.0, -1.0)),
        ([1 / np.sqrt(2), 1 / np.sqrt(2)], (1.0, 0.0, 0.0)),
        ([1 / np.sqrt(2), -1 / np.sqrt(2)], (-1.0, 0.0, 0.0)),
        ([1 / np.sqrt(2), 1j / np.sqrt(2)], (0.0, 1.0, 0.0)),
        ([1 / np.sqrt(2), -1j / np.sqrt(2)], (0.0, -1.0, 0.0)),
    ],
)
def test_bloch_vector_cardinal_states(state, expected_bloch):
    sv = Statevector(state)
    bx, by, bz = bloch_vector(sv)
    assert (bx, by, bz) == pytest.approx(expected_bloch, abs=1e-9)
    assert bloch_vector(DensityMatrix(sv)) == pytest.approx(expected_bloch, abs=1e-9)


def test_reduced_state_bell_pair_is_maximally_mixed():
    qc = QuantumCircuit(2)
    qc.h(0)
    qc.cx(0, 1)
    sv = Statevector.from_instruction(qc)

    rho_0 = reduced_state(sv, [0])
    rho_1 = reduced_state(sv, [1])
    assert rho_0.num_qubits == 1
    assert np.allclose(rho_0.data, 0.5 * np.eye(2))
    assert np.allclose(rho_1.data, 0.5 * np.eye(2))
    assert purity(rho_0) == pytest.approx(0.5, abs=1e-9)
    assert purity(sv) == pytest.approx(1.0, abs=1e-9)


def test_reduced_state_accepts_full_keep_and_rejects_invalid():
    sv = Statevector([1, 0, 0, 0])
    assert fidelity(reduced_state(sv, [0, 1]), sv) == pytest.approx(1.0, abs=1e-9)

    with pytest.raises(ValueError, match="empty"):
        reduced_state(sv, [])
    with pytest.raises(ValueError, match="duplicates"):
        reduced_state(sv, [0, 0])
    with pytest.raises(ValueError, match="range"):
        reduced_state(sv, [2])


def test_bloch_vector_rejects_multiqubit():
    with pytest.raises(ValueError, match="single-qubit"):
        bloch_vector(Statevector([1, 0, 0, 0]))


def test_project_outcome_and_zero_prob_guard():
    sv = Statevector([1, 0, 0, 0])
    proj, prob = project_outcome(sv, [0, 1], [0, 0])
    assert prob == pytest.approx(1.0)
    assert fidelity(proj, sv) == pytest.approx(1.0)

    with pytest.raises(ValueError, match="zero probability"):
        project_outcome(sv, [0], [1])
