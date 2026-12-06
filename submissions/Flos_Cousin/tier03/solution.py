"""Tier 3 solution for Flo's Cousin: Deutsch-Jozsa, once per oracle.

With the target in |->, each oracle call puts the phase (-1)^f(x) on input x.
Hadamards after the oracle send all amplitude to |000000> when f is constant
(every phase is the same) and none of it there when f is balanced (the phases
cancel). So one call per oracle classifies it: all-zeros means constant (key
bit 0), anything else means balanced (key bit 1).

The checker runs this file from the repo root. Keep these imports; they work
there, while the notebook's `import helper` does not.
"""
from qiskit import QuantumCircuit, transpile
from qiskit_aer import AerSimulator

from common import keystream, load_locked, xor_bytes
from tier03 import helper

N_INPUTS = 6
N_ORACLES = 24
TARGET = N_INPUTS
SHOTS = 8
SEED = 2026


def dj_circuit(i):
    """Deutsch-Jozsa circuit for oracle i: 7 qubits, one oracle call."""
    qc = QuantumCircuit(N_INPUTS + 1, N_INPUTS)
    qc.x(TARGET)
    qc.h(range(N_INPUTS + 1))
    qc.compose(helper.build_oracle(i), inplace=True)
    qc.h(range(N_INPUTS))
    qc.measure(range(N_INPUTS), range(N_INPUTS))
    return qc


def build_circuit():
    """Return the circuit for oracle 0, as an example for diagrams."""
    return dj_circuit(0)


def key_bit(counts):
    """0 if every shot gave all zeros (constant), 1 if none did (balanced)."""
    zeros = counts.get("0" * N_INPUTS, 0)
    if zeros not in (0, sum(counts.values())):
        raise RuntimeError(f"mixed result breaks the promise: {counts}")
    return 0 if zeros else 1


def solve():
    """Classify all 24 oracles, one circuit and one oracle call each."""
    circuits = [dj_circuit(i) for i in range(N_ORACLES)]
    assert all(helper.count_oracle_calls(qc) == 1 for qc in circuits)
    simulator = AerSimulator()
    result = simulator.run(transpile(circuits, simulator), shots=SHOTS,
                           seed_simulator=SEED).result()
    key_bits = "".join(str(key_bit(result.get_counts(i))) for i in range(N_ORACLES))
    locked = load_locked(3)
    ciphertext = bytes.fromhex(locked["ciphertext_hex"])
    plain = xor_bytes(ciphertext, keystream(key_bits, len(ciphertext)))
    return plain.decode("utf-8")


if __name__ == "__main__":
    print(solve())
