"""Tier 6 solution for Flo's Cousin: Grover search with many marked keys.

Same oracle idea as tier 5, widened to a 14-bit key, and it checks only the
first byte 'Q'. The S-box layer and PERM do not depend on the key, so
"byte 0 decrypts to Q" is the same test as "mask(k, 0) == required mask",
with the required mask computed classically from the public data.

Many keys pass a one-byte test. We do not know their number M, so we estimate
it: an 8-bit test passes about 1 key in 2^8, so M is about 2^14 / 2^8 = 64.
With M marked keys among N, the Grover angle is theta = asin(sqrt(M/N)) and
success after k rounds is sin^2((2k + 1) theta). For M = 64 we take the
fewest rounds with at least 90% success: 10 rounds (about 94%), against 25 for
a single marked key. If M is off by a factor of 2 either way, the success is
still above 50% (see the notebook), so the guess does not need to be exact.

Each shot gives one of the ~64 passing keys, about uniformly. We take enough
shots to see all of them, decrypt the full message with each, and keep the
one whose checksum (sum of plaintext bytes mod 256) matches the public value.

Oracle, on 14 key + 8 scratch = 22 qubits (plus 2 idle helper wires): compute
byte 0's comparison into the
scratch wires, phase -1 on AND(scratch), uncompute. Toffolis are relative-phase
Toffolis (3 CX instead of 6), cancelled by their mirror in the uncompute.

The checker runs this file from the repo root. Keep these imports; they work
there, while the notebook's `import helper` does not.
"""
import math

from qiskit import QuantumCircuit, transpile
from qiskit_aer import AerSimulator

from common import load_locked
from common.toy_cipher import (ROUND_CONSTANT, ToyCipher, inverse_permute,
                               inverse_sbox_layer, mask_gates)
from tier06 import helper

KEY_BITS = helper.KEY_BITS                 # 14
KEY = list(range(KEY_BITS))                # key bit j = qubit j
SCRATCH = list(range(KEY_BITS, KEY_BITS + 8))
# Idle helper wires. No gate of ours touches them; the compiler uses them as
# ancillas when it breaks multi-controlled X gates into CX gates, which cuts
# CX count and depth for the cost of more active qubits.
SPARE_WIRES = 2
N_QUBITS = KEY_BITS + 8 + SPARE_WIRES
TEST_BITS = 8                              # the oracle tests one byte
TARGET_SUCCESS = 0.90
SHOTS = 1024
SEED = 2026


def estimated_marked():
    """Expected number of keys that pass an 8-bit test: 2^14 / 2^8 = 64."""
    return 2 ** (KEY_BITS - TEST_BITS)


def grover_iterations(n_marked=None, n_total=2 ** KEY_BITS, target=TARGET_SUCCESS):
    """Fewest Grover rounds k with sin^2((2k+1) theta) >= target."""
    if n_marked is None:
        n_marked = estimated_marked()
    theta = math.asin(math.sqrt(n_marked / n_total))
    k = 0
    while math.sin((2 * k + 1) * theta) ** 2 < target:
        k += 1
    return k


def schedule(ops):
    """Reorder commuting mask gates into parallel layers to cut depth (first-fit)."""
    layers = []
    for op in sorted(ops, key=lambda op: op[0] != "ccx"):
        wires = set(op[1:])
        for layer in layers:
            if not wires & layer[0]:
                layer[0].update(wires)
                layer[1].append(op)
                break
        else:
            layers.append((wires, [op]))
    return [op for _, layer_ops in layers for op in layer_ops]


def byte0_ops(cipher_byte, known_byte):
    """Gate list that leaves the scratch wires all ones iff the key decrypts byte 0."""
    ops = []
    for gate in mask_gates(KEY_BITS):                  # scratch ^= mask(k, 0)
        if gate[0] == "cx":
            ops.append(("cx", KEY[gate[1]], SCRATCH[gate[2]]))
        else:
            ops.append(("ccx", KEY[gate[1]], KEY[gate[2]], SCRATCH[gate[3]]))
    required = cipher_byte ^ inverse_sbox_layer(inverse_permute(known_byte)) ^ ROUND_CONSTANT * 0
    flip = [("x", SCRATCH[j]) for j in range(8) if not required >> j & 1]
    return flip + schedule(ops)


def apply_ops(qc, ops, inverse=False):
    """Append a gate list (or its inverse); rccx is its own inverse."""
    for name, *wires in (reversed(ops) if inverse else ops):
        if name == "x":
            qc.x(*wires)
        elif name == "cx":
            qc.cx(*wires)
        else:
            qc.rccx(*wires)


def oracle(ops):
    """Phase oracle: -1 on keys whose first byte decrypts to the known byte."""
    qc = QuantumCircuit(N_QUBITS, name="oracle")
    apply_ops(qc, ops)
    qc.h(SCRATCH[-1])                                   # phase flip on AND(scratch)
    qc.mcx(SCRATCH[:-1], SCRATCH[-1])
    qc.h(SCRATCH[-1])
    apply_ops(qc, ops, inverse=True)
    return qc


def diffuser():
    """Reflection about the uniform superposition of the key register."""
    qc = QuantumCircuit(N_QUBITS, name="diffuser")
    qc.h(KEY)
    qc.x(KEY)
    qc.h(KEY[-1])
    qc.mcx(KEY[:-1], KEY[-1])
    qc.h(KEY[-1])
    qc.x(KEY)
    qc.h(KEY)
    return qc


def public_data():
    locked = load_locked(6)
    params = locked["public_parameters"]
    return bytes.fromhex(locked["ciphertext_hex"]), params["known_prefix"].encode(), params["checksum"]


def build_circuit(iterations=None):
    """Grover circuit: 22 qubits, measure the 14 key qubits."""
    if iterations is None:
        iterations = grover_iterations()
    ciphertext, prefix, _ = public_data()
    orc, dif = oracle(byte0_ops(ciphertext[0], prefix[0])), diffuser()
    qc = QuantumCircuit(N_QUBITS, KEY_BITS)
    qc.h(KEY)
    for _ in range(iterations):
        qc.compose(orc, inplace=True)
        qc.compose(dif, inplace=True)
    qc.measure(KEY, range(KEY_BITS))
    return qc


def compile_circuit(qc):
    """Compile for Aer to the scoring basis at optimization level 3."""
    return transpile(qc, basis_gates=["rz", "sx", "x", "cx"], optimization_level=3,
                     seed_transpiler=SEED)


def solve():
    """Run Grover, keep keys that pass byte 0, filter them by checksum, decrypt."""
    simulator = AerSimulator()
    counts = simulator.run(compile_circuit(build_circuit()), shots=SHOTS,
                           seed_simulator=SEED).result().get_counts()
    ciphertext, prefix, checksum = public_data()
    measured = {int(bits, 2): n for bits, n in counts.items()}
    passing = {k: n for k, n in measured.items()
               if ToyCipher(k, KEY_BITS).decrypt_byte(ciphertext[0], 0) == prefix[0]}
    share = sum(passing.values()) / SHOTS
    print(f"{len(measured)} distinct keys measured; {len(passing)} pass byte 0 "
          f"({share:.0%} of shots)")
    winners = [k for k in passing
               if helper.checksum(ToyCipher(k, KEY_BITS).decrypt(ciphertext)) == checksum]
    if len(winners) != 1:
        raise RuntimeError(f"expected one key to pass the checksum, got {winners}")
    return ToyCipher(winners[0], KEY_BITS).decrypt(ciphertext).decode("utf-8")


if __name__ == "__main__":
    print(solve())
