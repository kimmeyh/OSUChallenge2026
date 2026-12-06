"""Tier 4 solution for Flo's Cousin: Simon's algorithm.

H on the input register, one oracle call, H again, then measure the input.
Every measured y satisfies y.s = 0 (mod 2): the input register collapses to
(|x> + |x XOR s>)/sqrt(2), and the Hadamards cancel every y with y.s = 1.
With 9 independent equations, the only nonzero solution is s. We solve the
system with Gaussian elimination over GF(2).

The checker runs this file from the repo root. Keep these imports; they work
there, while the notebook's `import helper` does not.
"""
from qiskit import QuantumCircuit, transpile
from qiskit_aer import AerSimulator

from common import keystream, load_locked, xor_bytes
from tier04 import helper

N = 10
SHOTS = 32          # each shot is one oracle query; we need 9 independent y
SEED = 2026


def build_circuit():
    """Simon circuit: 20 qubits, one oracle call, measure the 10 inputs."""
    qc = QuantumCircuit(2 * N, N)
    qc.h(range(N))
    qc.compose(helper.build_oracle(), inplace=True)   # output register starts in |0>
    qc.h(range(N))
    qc.measure(range(N), range(N))
    return qc


def gf2_rref(rows, n_bits):
    """Reduce rows (ints) to reduced row echelon form over GF(2).

    Returns {pivot_bit: row}, where each row has exactly one pivot bit and no
    other row has that bit set.
    """
    pivots = {}
    for row in rows:
        for bit, prow in pivots.items():          # clear existing pivot bits
            if row >> bit & 1:
                row ^= prow
        if row == 0:
            continue
        bit = row.bit_length() - 1
        for other in pivots:                      # clear the new pivot elsewhere
            if pivots[other] >> bit & 1:
                pivots[other] ^= row
        pivots[bit] = row
    return pivots


def nullspace_vector(rows, n_bits):
    """Return the nonzero s with y.s = 0 for every y, when rank is n_bits - 1."""
    pivots = gf2_rref(rows, n_bits)
    free = [b for b in range(n_bits) if b not in pivots]
    if len(free) != 1:
        raise RuntimeError(f"rank {len(pivots)}: need {n_bits - 1} independent equations")
    s = 1 << free[0]                              # set the free bit to 1
    for bit, row in pivots.items():               # each pivot bit = its row's free part
        if row >> free[0] & 1:
            s |= 1 << bit
    return s


def compile_circuit(qc):
    """Compile for Aer to the scoring basis at optimization level 3.

    Aer runs rz/sx/x/cx natively. Compiling harder here gives a smaller circuit
    than Aer's default pass, and this compiled circuit is the one that runs.
    """
    return transpile(qc, basis_gates=["rz", "sx", "x", "cx"], optimization_level=3,
                     seed_transpiler=SEED)


def solve():
    """Collect equations y.s = 0 from measurements, solve for s, decrypt."""
    simulator = AerSimulator()
    counts = simulator.run(compile_circuit(build_circuit()), shots=SHOTS,
                           seed_simulator=SEED).result().get_counts()
    ys = [int(bits, 2) for bits in counts]
    s = nullspace_vector(ys, N)
    assert all(bin(y & s).count("1") % 2 == 0 for y in ys)
    locked = load_locked(4)
    ciphertext = bytes.fromhex(locked["ciphertext_hex"])
    plain = xor_bytes(ciphertext, keystream(format(s, "010b"), len(ciphertext)))
    return plain.decode("utf-8")


if __name__ == "__main__":
    print(solve())
