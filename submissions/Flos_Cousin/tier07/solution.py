"""Tier 7 solution for Flo's Cousin: quantum phase estimation (QPE).

U has eigenvalue e^(2 pi i phi) on the supplied eigenstate, and phi = k / 2^14
exactly. Counting qubit j (in |+>) controls U^(2^j) on the eigenstate. Phase
kickback leaves the eigenstate alone and gives counting qubit j the phase
e^(2 pi i 2^j phi). An inverse QFT turns those 14 phases into the 14 bits of k.

Two construction choices:
1. U^(2^j) is built from the matrix of U by repeated squaring and applied as
   one controlled 2x2 gate (the tier rules allow this). The matrix includes
   U's global phase, which matters once U is controlled. We never compute its
   eigenvalues; the phase is still read by the circuit.
2. The inverse QFT is done semiclassically (Griffiths and Niu, 1996): measure
   the counting qubits one at a time, starting with the one that holds the
   lowest bit of k, and undo the already-known lower bits with classically
   controlled phase gates. This gives the same outcome distribution as the full
   inverse QFT, but replaces its ~91 controlled-phase gates (two CX each) with
   one-qubit gates. Set SEMICLASSICAL = False for the textbook version.

Because phi has an exact 14-bit expansion, every shot returns k.

The checker runs this file from the repo root. Keep these imports; they work
there, while the notebook's `import helper` does not.
"""
import math

from qiskit import QuantumCircuit, transpile
from qiskit.circuit.library import QFTGate, UnitaryGate
from qiskit.quantum_info import Operator
from qiskit_aer import AerSimulator

from common import keystream, load_locked, xor_bytes
from tier07 import helper

T = 14                                     # counting qubits = key bits
TARGET = T                                 # eigenstate qubit
SEMICLASSICAL = True
SHOTS = 8
SEED = 2026


def controlled_powers():
    """Controlled-U^(2^j) gates for j = 0..T-1, from the matrix of U (with global phase)."""
    matrix = Operator(helper.build_unitary()).data
    gates = []
    for j in range(T):
        gates.append(UnitaryGate(matrix, label=f"U^{2 ** j}").control(1))
        matrix = matrix @ matrix                           # U^(2^(j+1))
    return gates


def build_circuit(semiclassical=None):
    """QPE circuit: 14 counting qubits + 1 eigenstate qubit."""
    if semiclassical is None:
        semiclassical = SEMICLASSICAL
    qc = QuantumCircuit(T + 1, T)
    qc.compose(helper.build_eigenstate(), [TARGET], inplace=True)
    qc.h(range(T))
    for j, gate in enumerate(controlled_powers()):
        qc.append(gate, [j, TARGET])
    if not semiclassical:
        qc.append(QFTGate(T).inverse(), range(T))
        qc.measure(range(T), range(T))
        return qc
    # Counting qubit j holds phase 2^j * phi mod 1 = 0.k_{m} k_{m-1} ... k_0
    # (binary) with m = T-1-j. Qubit T-1 holds 0.k_0, so it reads k_0 first.
    for m in range(T):                                     # m = bit of k being read
        j = T - 1 - m
        for lower in range(m):                             # remove known lower bits
            with qc.if_test((qc.clbits[lower], 1)):
                qc.p(-2 * math.pi / 2 ** (m - lower + 1), j)
        qc.h(j)
        qc.measure(j, m)                                   # clbit m = bit m of k
    return qc


def compile_circuit(qc):
    """Compile for Aer to the scoring basis at optimization level 3."""
    return transpile(qc, basis_gates=["rz", "sx", "x", "cx"], optimization_level=3,
                     seed_transpiler=SEED)


def solve():
    """Run QPE on Aer, read k, decrypt."""
    simulator = AerSimulator()
    counts = simulator.run(compile_circuit(build_circuit()), shots=SHOTS,
                           seed_simulator=SEED).result().get_counts()
    if len(counts) != 1:
        raise RuntimeError(f"expected one outcome for an exact phase, got {counts}")
    k = int(next(iter(counts)), 2)                         # clbit m = bit m of k
    locked = load_locked(7)
    ciphertext = bytes.fromhex(locked["ciphertext_hex"])
    plain = xor_bytes(ciphertext, keystream(format(k, "014b"), len(ciphertext)))
    return plain.decode("utf-8")


if __name__ == "__main__":
    print(solve())
