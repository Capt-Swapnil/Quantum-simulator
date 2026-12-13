"""Quantum state analysis and protocol verification helpers for QIPS.

Provides reduced density-matrix extraction via partial trace, state fidelity,
single-qubit Bloch vectors, subsystem purity, and per-outcome entanglement
swapping verification across all four Bell-measurement branches.
"""
from __future__ import annotations

from collections.abc import Sequence
import numpy as np
from qiskit.circuit.library import XGate, ZGate
from qiskit.quantum_info import (
    DensityMatrix,
    Operator,
    Pauli,
    Statevector,
    partial_trace,
    state_fidelity,
)

from .measurement import correction_for

_PAULI_X = Pauli("X")
_PAULI_Y = Pauli("Y")
_PAULI_Z = Pauli("Z")
_GATES = {"X": XGate(), "Z": ZGate()}


def _to_quantum_state(state: Statevector | DensityMatrix | Sequence[complex]) -> Statevector | DensityMatrix:
    if isinstance(state, (Statevector, DensityMatrix)):
        return state
    arr = np.asarray(state, dtype=complex)
    if arr.ndim == 1:
        return Statevector(arr)
    if arr.ndim == 2:
        return DensityMatrix(arr)
    raise ValueError("state must be a Statevector, DensityMatrix, or 1D/2D array")


def reduced_state(
    sv: Statevector | DensityMatrix,
    keep_qubits: Sequence[int],
) -> DensityMatrix:
    """Return the reduced density matrix keeping only ``keep_qubits``."""
    if not isinstance(sv, (Statevector, DensityMatrix)):
        raise TypeError("sv must be a Statevector or DensityMatrix")
    if isinstance(keep_qubits, (int, np.integer)):
        keep = [int(keep_qubits)]
    else:
        keep = [int(q) for q in keep_qubits]

    if not keep:
        raise ValueError("keep_qubits must not be empty")
    if len(set(keep)) != len(keep):
        raise ValueError("keep_qubits must not contain duplicates")
    if any(q < 0 or q >= sv.num_qubits for q in keep):
        raise ValueError(f"keep_qubits indices must be in range 0..{sv.num_qubits - 1}")

    trace_out = [q for q in range(sv.num_qubits) if q not in keep]
    if not trace_out:
        return DensityMatrix(sv)
    return partial_trace(sv, trace_out)


def fidelity(
    rho: DensityMatrix | Statevector | Sequence[complex],
    target: DensityMatrix | Statevector | Sequence[complex],
) -> float:
    """Compute quantum state fidelity ``F(rho, target)`` in ``[0, 1]``."""
    state_a = _to_quantum_state(rho)
    state_b = _to_quantum_state(target)
    return float(state_fidelity(state_a, state_b))


def bloch_vector(rho: DensityMatrix | Statevector) -> tuple[float, float, float]:
    """Return the ``(x, y, z)`` Bloch vector of a single-qubit state."""
    if not isinstance(rho, (Statevector, DensityMatrix)):
        raise TypeError("rho must be a Statevector or DensityMatrix")
    if rho.num_qubits != 1:
        raise ValueError("bloch_vector requires a single-qubit state")
    dm = DensityMatrix(rho)
    return (
        float(np.real(dm.expectation_value(_PAULI_X))),
        float(np.real(dm.expectation_value(_PAULI_Y))),
        float(np.real(dm.expectation_value(_PAULI_Z))),
    )


def purity(rho: DensityMatrix | Statevector) -> float:
    """Return ``Tr(rho^2)`` (``1.0`` for pure/unentangled states)."""
    if not isinstance(rho, (Statevector, DensityMatrix)):
        raise TypeError("rho must be a Statevector or DensityMatrix")
    dm = DensityMatrix(rho)
    return float(np.real(np.trace(dm.data @ dm.data)))


def project_outcome(
    sv: Statevector,
    qubits: Sequence[int],
    outcomes: Sequence[int],
) -> tuple[Statevector, float]:
    """Project ``sv`` onto computational basis ``outcomes`` on ``qubits``.

    Returns ``(post_measurement_statevector, branch_probability)``.
    """
    if not isinstance(sv, Statevector):
        raise TypeError("sv must be a Statevector")
    if len(qubits) != len(outcomes):
        raise ValueError("qubits and outcomes must have the same length")

    projected = sv
    prob = 1.0
    for q, bit in zip(qubits, outcomes):
        if bit not in (0, 1):
            raise ValueError("outcomes must be 0 or 1")
        proj = np.zeros((2, 2), dtype=complex)
        proj[bit, bit] = 1.0
        projected = projected.evolve(Operator(proj), [int(q)])
        norm_sq = float(np.real(np.vdot(projected.data, projected.data)))
        if norm_sq <= 1e-12:
            raise ValueError(f"Outcome {bit} on qubit {q} has zero probability")
        prob *= norm_sq
        projected = Statevector(projected.data / np.sqrt(norm_sq))
    return projected, prob


def verify_swapping_outcomes(
    sv: Statevector,
    charlie_qubits: tuple[int, int] = (1, 2),
    remote_qubits: tuple[int, int] = (0, 3),
    bob_qubit: int = 3,
) -> dict[tuple[int, int], dict[str, object]]:
    """Verify Alice-Bob ``|Phi+>`` fidelity across all 4 Charlie outcomes.

    Expects the pre-measurement statevector after Charlie's Bell-basis
    operations (e.g., ``build_swapping_deferred(upto_step=2)``).
    """
    phi_plus = Statevector([1.0 / np.sqrt(2), 0.0, 0.0, 1.0 / np.sqrt(2)])
    results: dict[tuple[int, int], dict[str, object]] = {}

    for m1 in (0, 1):
        for m2 in (0, 1):
            branch_sv, prob = project_outcome(sv, charlie_qubits, (m1, m2))
            corr = correction_for(m1, m2)
            for gate in corr.gates:
                branch_sv = branch_sv.evolve(_GATES[gate], [bob_qubit])

            ab_rho = reduced_state(branch_sv, remote_qubits)
            charlie_rho = reduced_state(branch_sv, charlie_qubits)
            results[(m1, m2)] = {
                "probability": prob,
                "correction_gates": corr.gates,
                "bell_fidelity": fidelity(ab_rho, phi_plus),
                "charlie_purity": purity(charlie_rho),
            }
    return results
