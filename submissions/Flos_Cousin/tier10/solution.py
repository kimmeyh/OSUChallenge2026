"""Tier 10 solution for Flo's Cousin: Shor's discrete-logarithm algorithm.

Alice's secret a satisfies A = g^a (mod p), and g has public prime order q.
Take f(x1, x2) = g^x1 A^x2 = g^(x1 + a x2) (mod p). It is unchanged by
(x1, x2) -> (x1 - a, x2 + 1), so its two-dimensional period hides a.

Phase estimation view: the eigenstates |psi_k> of "multiply by g" have
eigenvalue e^(2 pi i k/q). On the same states, "multiply by A = g^a" has
eigenvalue e^(2 pi i a k/q). The work register starts in |1>, an equal mix of
all |psi_k>. Estimating both phases on the same register gives, for one
random k, y1 / 2^t ~ k/q and y2 / 2^t ~ (a k mod q)/q. Rounding gives k and
a k mod q, and a = (a k) * k^-1 mod q whenever k != 0.

Counting bits: q = 41 is public, and the nearest outcome rounds to the right
k as soon as 2^t > q, so t = 6 bits per register (64 > 41).

Circuit choices (public data only, as in tiers 8 and 9):
1. Controlled multiply by g^(2^j) and by A^(2^j) mod p, each synthesized as a
   reversible circuit of multi-controlled X gates on the 7-qubit work
   register (transformation-based synthesis with don't-cares above p, and the
   fewest positive/negative controls per gate).
2. Two recycled control qubits, one per exponent register, each read out with
   a semiclassical inverse QFT: 7 work + 2 control = 9 qubits (plus one
   idle helper wire, see SPARE_WIRES).
3. The very first multiplication acts on the known state |1>, so it is a few
   CX gates mapping 1 -> g^(2^(t-1)).

The shared secret is then B^a mod p.

The checker runs this file from the repo root. Keep these imports; they work
there, while the notebook's `import helper` does not.
"""
import math
from collections import Counter

from qiskit import QuantumCircuit, transpile
from qiskit_aer import AerSimulator

from common import keystream, load_locked, xor_bytes

TIER = 10
SHOTS = 64
SEED = 2026
# Idle helper wires. No gate of ours touches them; the compiler uses them as
# ancillas when it breaks multi-controlled X gates into CX gates, which cuts
# CX count and depth for the cost of more active qubits.
SPARE_WIRES = 1


# ---------- Reversible synthesis of x -> c x mod N ----------

def apply_gate(v, gate):
    """Classical action of gate (pos, neg, target) on an integer v."""
    pos, neg, t = gate
    return v ^ (1 << t) if (v & pos) == pos and not v & neg else v


def pick_controls(v, t, fixed, n_bits):
    """Fewest controls (greedy) that are true for v and false for every fixed value."""
    pos = neg = 0
    left = list(fixed)
    while left:
        best, best_cut = None, 0
        for k in range(n_bits):
            if k == t or (pos | neg) >> k & 1:
                continue
            cut = sum(1 for j in left if (j >> k & 1) != (v >> k & 1))
            if cut > best_cut:
                best, best_cut = k, cut
        if best is None:
            raise RuntimeError("cannot separate value from fixed values")
        if v >> best & 1:
            pos |= 1 << best
        else:
            neg |= 1 << best
        left = [j for j in left if (j >> best & 1) == (v >> best & 1)]
    return pos, neg


def move_value(src, dst, n_bits):
    """Gates that turn output value src into dst and leave values below dst alone."""
    gates, v = [], src
    for b in range(n_bits):                       # set the bits dst has and v lacks
        if dst >> b & 1 and not v >> b & 1:
            gates.append((*pick_controls(v, b, range(dst), n_bits), b))
            v |= 1 << b
    for b in range(n_bits):                       # clear the bits v has and dst lacks
        if v >> b & 1 and not dst >> b & 1:
            gates.append((*pick_controls(v, b, range(dst), n_bits), b))
            v &= ~(1 << b)
    return gates


def synthesize(perm, n_care, n_bits):
    """Output-side transformation-based synthesis, correct on inputs < n_care."""
    f = list(perm)
    gates = []
    for i in range(n_care):
        if f[i] != i:
            for gate in move_value(f[i], i, n_bits):
                f = [apply_gate(v, gate) for v in f]
                gates.append(gate)
    return gates[::-1]                            # circuit order


def gate_cost(gates):
    return sum(bin(pos | neg).count("1") + 1 for pos, neg, _ in gates)


def multiplier_gates(c, N, n_bits):
    """Cheaper of: synthesize x -> cx, or synthesize x -> c^-1 x and reverse it."""
    size = 2 ** n_bits
    forward = synthesize([c * x % N if x < N else x for x in range(size)], N, n_bits)
    c_inv = pow(c, -1, N)
    backward = synthesize([c_inv * x % N if x < N else x for x in range(size)], N, n_bits)[::-1]
    return min(forward, backward, key=gate_cost)


def append_controlled_multiplier(qc, gates, ctrl, work):
    """Append the gate list with an extra control on every gate."""
    for pos, neg, t in gates:
        bits = [b for b in range(len(work)) if (pos | neg) >> b & 1]
        state = 1 + sum((pos >> b & 1) << (i + 1) for i, b in enumerate(bits))
        qc.mcx([ctrl] + [work[b] for b in bits], work[t], ctrl_state=state)


# ---------- Two-register phase estimation ----------

def counting_bits(q):
    """Smallest t with 2^t > q: the nearest outcome then rounds to the right k."""
    return q.bit_length()


def dlog_circuit(g, A, p, t):
    """Estimate the phases of multiply-by-g and multiply-by-A on one work register.

    Clbits 0..t-1 hold y1 (register for g), clbits t..2t-1 hold y2 (for A).
    """
    n_bits = p.bit_length()
    work = list(range(n_bits))
    c1, c2 = n_bits, n_bits + 1
    qc = QuantumCircuit(n_bits + 2 + SPARE_WIRES, 2 * t)
    qc.x(work[0])                                     # work register = |1>
    for m in range(t):                                # m = bit of y1 and y2 read now
        j = t - 1 - m
        cg, cA = pow(g, 2 ** j, p), pow(A, 2 ** j, p)
        if m > 0:
            qc.reset([c1, c2])
        qc.h([c1, c2])
        if m == 0:                                    # first multiply acts on |1>
            for b in range(n_bits):
                if (1 ^ cg) >> b & 1:
                    qc.cx(c1, work[b])
        else:
            append_controlled_multiplier(qc, multiplier_gates(cg, p, n_bits), c1, work)
        append_controlled_multiplier(qc, multiplier_gates(cA, p, n_bits), c2, work)
        for ctrl, offset in ((c1, 0), (c2, t)):
            for lower in range(m):                    # remove known lower bits
                with qc.if_test((qc.clbits[offset + lower], 1)):
                    qc.p(-2 * math.pi / 2 ** (m - lower + 1), ctrl)
            qc.h(ctrl)
            qc.measure(ctrl, offset + m)
    return qc


def candidates(counts, q, t):
    """Turn each shot (y1, y2) into a candidate a = (a k) * k^-1 mod q."""
    votes = Counter()
    for bits, n in counts.items():
        v = int(bits, 2)
        y1, y2 = v & (2 ** t - 1), v >> t
        k = round(y1 * q / 2 ** t) % q
        ak = round(y2 * q / 2 ** t) % q
        if k:
            votes[ak * pow(k, -1, q) % q] += n
    return votes


def public():
    locked = load_locked(TIER)
    return locked, locked["public_parameters"]


def build_circuit():
    """The two-register discrete-log circuit for the public parameters."""
    _, P = public()
    return dlog_circuit(P["g"], P["A"], P["p"], counting_bits(P["order"]))


def compile_circuit(qc):
    """Compile for Aer to the scoring basis at optimization level 3."""
    return transpile(qc, basis_gates=["rz", "sx", "x", "cx"], optimization_level=3,
                     seed_transpiler=SEED)


def solve():
    """Recover a with the circuit, check g^a = A, rebuild B^a mod p, decrypt."""
    locked, P = public()
    g, A, B, p, q = P["g"], P["A"], P["B"], P["p"], P["order"]
    t = counting_bits(q)
    simulator = AerSimulator()
    counts = simulator.run(compile_circuit(build_circuit()), shots=SHOTS,
                           seed_simulator=SEED).result().get_counts()
    votes = candidates(counts, q, t)
    a, n_votes = votes.most_common(1)[0]
    print(f"{len(counts)} distinct outcomes; top candidates {votes.most_common(3)} of {SHOTS} shots")
    if pow(g, a, p) != A:                             # one check of the measured answer
        raise RuntimeError(f"most common candidate a = {a} fails g^a = A")
    secret = pow(B, a, p)
    ciphertext = bytes.fromhex(locked["ciphertext_hex"])
    width = P["key_width_bits"]
    plain = xor_bytes(ciphertext, keystream(format(secret, f"0{width}b"), len(ciphertext)))
    return plain.decode("utf-8")


if __name__ == "__main__":
    print(solve())
