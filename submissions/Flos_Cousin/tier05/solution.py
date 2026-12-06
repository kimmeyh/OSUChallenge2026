"""Tier 5 solution for Flo's Cousin: Grover search with a reversible cipher oracle.

Decrypting byte i is p = PERM(SBOX(c XOR mask(k, i))). The S-box layer and
PERM are fixed public bijections that do not depend on the key, so
"decrypts to p" is the same test as "mask(k, i) == c XOR SBOX^-1(PERM^-1(p))".
We compute that required mask classically from the public ciphertext and the
known prefix, and the oracle only has to compute mask(k, i) from the key
qubits and compare. This marks exactly the same keys as a full decryption
oracle (set FULL_SBOX = True to build that version for comparison).

Oracle, on 10 key + 8 scratch + 1 flag = 19 qubits (plus 2 idle helper wires):
  1. compute byte 0's comparison into the scratch wires (all ones = match)
  2. flag ^= AND(scratch)                       (byte 0 matched)
  3. uncompute byte 0, compute byte 1's comparison
  4. phase -1 if AND(scratch) and flag          (both bytes matched)
  5. uncompute byte 1, recompute byte 0, clear the flag, uncompute byte 0
Toffolis in compute/uncompute pairs are relative-phase Toffolis (3 CX instead
of 6): each one's phase cancels against its mirror image, because nothing in
between changes the three qubits it acts on.

Grover: H on the key register, then ITERATIONS rounds of (oracle, diffuser).
With one marked key among N = 1024, success after k rounds is
sin^2((2k + 1) asin(1/32)). We use the fewest rounds that give at least 90%.

The checker runs this file from the repo root. Keep these imports; they work
there, while the notebook's `import helper` does not.
"""
import math

from qiskit import QuantumCircuit, transpile
from qiskit_aer import AerSimulator

from common import load_locked
from common.toy_cipher import (ROUND_CONSTANT, SBOX_GATES, ToyCipher, inverse_permute,
                               inverse_sbox_layer, mask_gates)
from tier05 import helper

KEY_BITS = helper.KEY_BITS                 # 10
KEY = list(range(KEY_BITS))                # key qubits 0..9, key bit j = qubit j
SCRATCH = list(range(KEY_BITS, KEY_BITS + 8))
FLAG = KEY_BITS + 8
# Idle helper wires. No gate of ours touches them; the compiler uses them as
# ancillas when it breaks multi-controlled X gates into CX gates, which cuts
# CX count and depth for the cost of more active qubits.
SPARE_WIRES = 2
N_QUBITS = KEY_BITS + 9 + SPARE_WIRES
TARGET_SUCCESS = 0.90
FULL_SBOX = False                          # True builds the baseline oracle with the S-box
RELATIVE_PHASE = True                      # False uses plain Toffolis
SCHEDULE = True                            # False keeps mask_gates' order
SHOTS = 64
SEED = 2026


def grover_iterations(n_marked=1, n_total=2 ** KEY_BITS, target=TARGET_SUCCESS):
    """Fewest Grover rounds k with sin^2((2k+1) theta) >= target."""
    theta = math.asin(math.sqrt(n_marked / n_total))
    k = 0
    while math.sin((2 * k + 1) * theta) ** 2 < target:
        k += 1
    return k


def schedule(ops):
    """Reorder mask gates into parallel layers to cut circuit depth.

    Every mask gate targets a scratch wire and only uses key wires as controls,
    so all of them commute and any order gives the same result. First-fit:
    put each gate (Toffolis first, as they are longest) in the earliest layer
    whose qubits are all free.
    """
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


def byte_ops(i, cipher_byte, known_byte, full_sbox=None):
    """Gate list that leaves the scratch wires all ones iff key decrypts byte i.

    Each op is ("x", q), ("cx", c, t) or ("ccx", a, b, t) on circuit qubits.
    The rotation of the key by 3i bits is only a relabeling of key wires.
    """
    if full_sbox is None:
        full_sbox = FULL_SBOX
    rot = 3 * i
    key_wire = lambda n: KEY[(n - rot) % KEY_BITS]     # rotated key bit n
    ops = []
    for gate in mask_gates(KEY_BITS):                  # scratch ^= mask(k, i) without constant
        if gate[0] == "cx":
            ops.append(("cx", key_wire(gate[1]), SCRATCH[gate[2]]))
        else:
            ops.append(("ccx", key_wire(gate[1]), key_wire(gate[2]), SCRATCH[gate[3]]))
    if SCHEDULE:
        ops = schedule(ops)
    constant = (ROUND_CONSTANT * i) % 256
    if full_sbox:
        start = cipher_byte ^ constant                 # scratch = c ^ mask, then S-box
        target = inverse_permute(known_byte)
        sbox = []
        for nibble in (0, 4):
            for gate in SBOX_GATES:
                wires = [SCRATCH[nibble + b] for b in gate[1:]]
                sbox.append((gate[0], *wires))
        compare = [("x", SCRATCH[j]) for j in range(8) if not target >> j & 1]
        return [("x", SCRATCH[j]) for j in range(8) if start >> j & 1] + ops + sbox + compare
    # Required mask without the round constant: c ^ SBOX^-1(PERM^-1(p)) ^ constant.
    required = cipher_byte ^ inverse_sbox_layer(inverse_permute(known_byte)) ^ constant
    flip = [("x", SCRATCH[j]) for j in range(8) if not required >> j & 1]
    return flip + ops                                  # w_j = NOT(req_j) XOR m_j = 1 iff equal


def apply_ops(qc, ops, inverse=False):
    """Append a gate list (or its inverse) to a circuit."""
    for op in (reversed(ops) if inverse else ops):
        name, *wires = op
        if name == "x":
            qc.x(*wires)
        elif name == "cx":
            qc.cx(*wires)
        elif RELATIVE_PHASE:
            qc.rccx(*wires)        # real, symmetric matrix: its own inverse
        else:
            qc.ccx(*wires)


def oracle(b0, b1):
    """Phase oracle: -1 on keys whose first two decrypted bytes both match."""
    qc = QuantumCircuit(N_QUBITS, name="oracle")
    apply_ops(qc, b0)
    qc.mcx(SCRATCH, FLAG)                               # flag = byte 0 matched
    apply_ops(qc, b0, inverse=True)
    apply_ops(qc, b1)
    qc.h(SCRATCH[-1])                                   # phase flip on AND(scratch, flag)
    qc.mcx(SCRATCH[:-1] + [FLAG], SCRATCH[-1])
    qc.h(SCRATCH[-1])
    apply_ops(qc, b1, inverse=True)
    apply_ops(qc, b0)
    qc.mcx(SCRATCH, FLAG)                               # clear the flag
    apply_ops(qc, b0, inverse=True)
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


def oracle_inputs():
    """Public data for the two known bytes: [(i, cipher_byte, known_byte), ...]."""
    locked = load_locked(5)
    ciphertext = bytes.fromhex(locked["ciphertext_hex"])
    prefix = locked["public_parameters"]["known_prefix"].encode()
    return [(i, ciphertext[i], prefix[i]) for i in range(2)]


def build_circuit(iterations=None):
    """Grover circuit: 19 qubits, measure the 10 key qubits."""
    if iterations is None:
        iterations = grover_iterations()
    b0, b1 = (byte_ops(*args) for args in oracle_inputs())
    orc, dif = oracle(b0, b1), diffuser()
    qc = QuantumCircuit(N_QUBITS, KEY_BITS)
    qc.h(KEY)
    for _ in range(iterations):
        qc.compose(orc, inplace=True)
        qc.compose(dif, inplace=True)
    qc.measure(KEY, range(KEY_BITS))
    return qc


def compile_circuit(qc):
    """Compile for Aer to the scoring basis at optimization level 3.

    Aer runs rz/sx/x/cx natively. Compiling harder here gives a smaller circuit
    than Aer's default pass, and this compiled circuit is the one that runs.
    """
    return transpile(qc, basis_gates=["rz", "sx", "x", "cx"], optimization_level=3,
                     seed_transpiler=SEED)


def solve():
    """Run Grover on Aer, take the most frequent key, check it, decrypt."""
    simulator = AerSimulator()
    counts = simulator.run(compile_circuit(build_circuit()), shots=SHOTS,
                           seed_simulator=SEED).result().get_counts()
    ranked = sorted(counts.items(), key=lambda kv: -kv[1])
    print("top outcomes:", [(int(b, 2), n) for b, n in ranked[:3]], "of", SHOTS)
    locked = load_locked(5)
    ciphertext = bytes.fromhex(locked["ciphertext_hex"])
    prefix = locked["public_parameters"]["known_prefix"].encode()
    key = int(ranked[0][0], 2)
    plain = ToyCipher(key, KEY_BITS).decrypt(ciphertext)
    if not plain.startswith(prefix):                   # classical check of the measured key
        raise RuntimeError(f"most frequent key {key} fails the known prefix")
    return plain.decode("utf-8")


if __name__ == "__main__":
    print(solve())
