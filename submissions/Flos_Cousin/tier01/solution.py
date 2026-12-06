"""Tier 1 solution for Flo's Cousin: Bernstein-Vazirani.

The oracle maps |x>|t> to |x>|t XOR s.x>. With the target in |->, the oracle
puts the phase (-1)^(s.x) on each input x (phase kickback). Hadamards before
and after turn that phase pattern into the basis state |s>, so one oracle call
reads all 24 bits of s.

The checker runs this file from the repo root. Keep these imports; they work
there, while the notebook's `import helper` does not.
"""
from qiskit import QuantumCircuit, transpile
from qiskit_aer import AerSimulator

from common import load_locked, xor_repeating
from tier01 import helper

N_BITS = 24
TARGET = N_BITS
SHOTS = 16
SEED = 2026


def build_circuit():
    """Return the Bernstein-Vazirani circuit: 25 qubits, one oracle call."""
    qc = QuantumCircuit(N_BITS + 1, N_BITS)
    qc.x(TARGET)
    qc.h(range(N_BITS + 1))          # inputs to |+>, target to |->
    qc.compose(helper.build_oracle(), inplace=True)
    qc.h(range(N_BITS))              # undo the superposition on the inputs
    qc.measure(range(N_BITS), range(N_BITS))
    return qc


def recover_key(counts):
    """Return s from the measured counts.

    Classical bit j holds qubit j, and Qiskit prints bit 0 on the right, so
    int(bitstring, 2) is s directly. Every shot must agree (no noise).
    """
    if len(counts) != 1:
        raise RuntimeError(f"expected one outcome, got {counts}")
    return int(next(iter(counts)), 2)


def compile_circuit(qc):
    """Compile for Aer to the scoring basis at optimization level 3.

    Aer runs rz/sx/x/cx natively. Compiling harder here gives a smaller circuit
    than Aer's default pass, and this compiled circuit is the one that runs.
    """
    return transpile(qc, basis_gates=["rz", "sx", "x", "cx"], optimization_level=3,
                     seed_transpiler=SEED)


def solve():
    """Run the circuit on Aer and return the decrypted line."""
    qc = build_circuit()
    assert helper.count_oracle_calls(qc) == 1
    simulator = AerSimulator()
    counts = simulator.run(compile_circuit(qc), shots=SHOTS,
                           seed_simulator=SEED).result().get_counts()
    s = recover_key(counts)
    locked = load_locked(1)
    key = s.to_bytes(3, "big")
    plain = xor_repeating(bytes.fromhex(locked["ciphertext_hex"]), key)
    return plain.decode("utf-8")


if __name__ == "__main__":
    print(solve())
