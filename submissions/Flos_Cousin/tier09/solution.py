"""Tier 9 solution for Flo's Cousin: Shor's algorithm for N = 77.

Factoring reduces to order finding. For a base a with gcd(a, N) = 1, find the
smallest r with a^r = 1 (mod N). If r is even and a^(r/2) != -1 (mod N), then
gcd(a^(r/2) - 1, N) and gcd(a^(r/2) + 1, N) are the factors.

Order finding is phase estimation of U_a: |x> -> |a x mod N>. Its eigenvalues
are e^(2 pi i s/r), and the work register's start state |1> is an equal mix of
the eigenstates, so each shot returns some y with y / 2^t close to s / r.
Continued fractions turn y / 2^t into s / r.

How many counting bits t? N is an RSA modulus pq, so r divides
lcm(p-1, q-1) < N/2. Continued fractions is guaranteed when 2^t > r^2, and
2^t >= N^2/4 ensures that from public data only: t = 11 for N = 77.

Circuit choices (all public-data constructions):
1. Controlled U_a^(2^j) = controlled "multiply by c_j = a^(2^j) mod N". Each is
   synthesized as a reversible circuit of multi-controlled X gates
   (transformation-based synthesis, Miller-Maslov-Dueck, output side). Inputs
   x >= N never occur, so they are don't-cares. Each gate uses the fewest
   positive/negative controls that leave already-fixed values alone. We also
   synthesize multiply-by-c^-1 and reverse it, and keep the cheaper one.
2. One recycled control qubit (Kitaev / semiclassical QFT): for each bit of y,
   reset the control, H, controlled multiply, classically controlled phase
   corrections from the bits already measured, H, measure. Same outcome
   distribution as the textbook circuit with t counting qubits, using
   n + 1 = 8 qubits (plus one idle helper wire, see SPARE_WIRES).
3. The first multiplication acts on the known start state |1>, so it only has
   to map |1> to |c> when the control is 1: a few CX gates.

The checker runs this file from the repo root. Keep these imports; they work
there, while the notebook's `import helper` does not.
"""
import math
from fractions import Fraction

from qiskit import QuantumCircuit, transpile
from qiskit_aer import AerSimulator

from common import keystream, load_locked, xor_bytes

TIER = 9
SHOTS = 32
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


# ---------- Order finding circuit ----------

def order_finding_circuit(a, N, t):
    """Semiclassical phase estimation of multiply-by-a, one recycled control qubit."""
    n_bits = N.bit_length()
    work = list(range(n_bits))
    ctrl = n_bits
    qc = QuantumCircuit(n_bits + 1 + SPARE_WIRES, t)
    qc.x(work[0])                                     # work register = |1>
    for m in range(t):                                # m = bit of y read now
        j = t - 1 - m                                 # this round applies U^(2^j)
        c = pow(a, 2 ** j, N)
        if m > 0:
            qc.reset(ctrl)
        qc.h(ctrl)
        if m == 0:                                    # acts on |1>: map 1 -> c
            for b in range(n_bits):
                if (1 ^ c) >> b & 1:
                    qc.cx(ctrl, work[b])
        else:
            append_controlled_multiplier(qc, multiplier_gates(c, N, n_bits), ctrl, work)
        for lower in range(m):                        # remove known lower bits
            with qc.if_test((qc.clbits[lower], 1)):
                qc.p(-2 * math.pi / 2 ** (m - lower + 1), ctrl)
        qc.h(ctrl)
        qc.measure(ctrl, m)                           # clbit m = bit m of y
    return qc


def counting_bits(N):
    """Smallest t with 2^t >= N^2 / 4 (enough because r < N/2 for N = pq)."""
    return math.ceil(math.log2(N * N / 4))


def find_order(a, N, counts, t):
    """Continued fractions on each shot; accept r only if a^r = 1 (mod N)."""
    denominators = set()
    for bits in counts:
        y = int(bits, 2)
        if y:
            denominators.add(Fraction(y, 2 ** t).limit_denominator(N).denominator)
    candidates = set(denominators)
    for d1 in denominators:                           # lcm of pairs of shot results
        for d2 in denominators:
            candidates.add(math.lcm(d1, d2))
    for r in sorted(candidates):
        if pow(a, r, N) == 1:
            return r
    return None


def factor_from_order(a, r, N):
    if r % 2:
        return None
    half = pow(a, r // 2, N)
    if half == N - 1:
        return None
    p = math.gcd(half - 1, N)
    return (p, N // p) if 1 < p < N else None


def compile_circuit(qc):
    """Compile for Aer to the scoring basis at optimization level 3."""
    return transpile(qc, basis_gates=["rz", "sx", "x", "cx"], optimization_level=3,
                     seed_transpiler=SEED)


def shor(N, bases=(2, 3, 5, 7, 11, 13)):
    """Try bases in order until a run of the circuit yields a factorization."""
    simulator = AerSimulator()
    t = counting_bits(N)
    for a in bases:
        if math.gcd(a, N) != 1:                       # skip: the circuit must find the factors
            continue
        counts = simulator.run(compile_circuit(order_finding_circuit(a, N, t)), shots=SHOTS,
                               seed_simulator=SEED).result().get_counts()
        r = find_order(a, N, counts, t)
        factors = factor_from_order(a, r, N) if r else None
        print(f"a = {a}: {len(counts)} distinct outcomes, order r = {r}, factors = {factors}")
        if factors:
            return (*factors, a, r)
    raise RuntimeError("no base gave a factorization")


def build_circuit():
    """The order-finding circuit for the public N, with base a = 2."""
    N = load_locked(TIER)["public_parameters"]["N"]
    return order_finding_circuit(2, N, counting_bits(N))


def solve():
    """Factor N with the circuit, derive d, unwrap k, decrypt."""
    locked = load_locked(TIER)
    params = locked["public_parameters"]
    N, e, wrapped, width = params["N"], params["e"], params["wrapped_key"], params["key_width_bits"]
    p, q, _, _ = shor(N)
    d = pow(e, -1, (p - 1) * (q - 1))
    k = pow(wrapped, d, N)
    ciphertext = bytes.fromhex(locked["ciphertext_hex"])
    plain = xor_bytes(ciphertext, keystream(format(k, f"0{width}b"), len(ciphertext)))
    return plain.decode("utf-8")


if __name__ == "__main__":
    print(solve())
