"""Prototype 2: output-side MMD with minimal mixed-polarity controls.

Gate = (pos_mask, neg_mask, target): flip target when all pos bits are 1 and
all neg bits are 0. Each gate must leave the already-fixed values (0..i-1)
unchanged; values not yet fixed may change. Greedy set cover picks few controls.
"""


def apply_gate(v, g):
    pos, neg, t = g
    return v ^ (1 << t) if (v & pos) == pos and not (v & neg) else v


def pick_controls(v, t, fixed, n_bits):
    """Fewest literals true for v that rule out every value in fixed (greedy)."""
    pos = neg = 0
    left = [j for j in fixed if (j & ~(1 << t)) != (v & ~(1 << t)) or True]
    left = [j for j in fixed]
    while left:
        best, best_cut = None, -1
        for k in range(n_bits):
            if k == t or (pos | neg) >> k & 1:
                continue
            cut = sum(1 for j in left if (j >> k & 1) != (v >> k & 1))
            if cut > best_cut:
                best, best_cut = k, cut
        assert best_cut > 0, "cannot separate"
        if v >> best & 1:
            pos |= 1 << best
        else:
            neg |= 1 << best
        left = [j for j in left if (j >> best & 1) == (v >> best & 1)]
    return pos, neg


def steps(src, dst, n_bits):
    gates, v = [], src
    fixed = range(dst)
    for b in range(n_bits):
        if dst >> b & 1 and not v >> b & 1:
            gates.append((*pick_controls(v, b, fixed, n_bits), b))
            v |= 1 << b
    for b in range(n_bits):
        if v >> b & 1 and not dst >> b & 1:
            gates.append((*pick_controls(v, b, fixed, n_bits), b))
            v &= ~(1 << b)
    return gates


def synthesize(perm, n_care, n_bits):
    f = list(perm)
    gates = []
    for i in range(n_care):
        if f[i] != i:
            for g in steps(f[i], i, n_bits):
                f = [apply_gate(v, g) for v in f]
                gates.append(g)
    assert all(f[i] == i for i in range(n_care))
    return gates[::-1]


def verify(gates, perm, n_care):
    for x in range(n_care):
        v = x
        for g in gates:
            v = apply_gate(v, g)
        assert v == perm[x], (x, v, perm[x])


if __name__ == "__main__":
    import os, sys
    sys.path.insert(0, sys.argv[1]); os.chdir(sys.argv[1])
    from qiskit import QuantumCircuit, transpile

    def cx_count(gates, n_bits):
        qc = QuantumCircuit(n_bits + 1)
        for pos, neg, t in gates:
            ctrls = [b for b in range(n_bits) if (pos | neg) >> b & 1]
            state = "".join("1" if pos >> b & 1 else "0" for b in reversed(ctrls)) + "1"
            qc.mcx(ctrls[::-1][::-1] and [n_bits] + ctrls, t,
                   ctrl_state="".join("1" if pos >> b & 1 else "0" for b in reversed(ctrls)) + "1")
        c = transpile(qc, basis_gates=["rz", "sx", "x", "cx"], optimization_level=3, seed_transpiler=1)
        return c.count_ops().get("cx", 0), c.depth()

    for label, N, base, n_bits in (("t8", 35, 2, 6), ("t9", 77, 2, 7), ("t10 g", 83, 3, 7), ("t10 A", 83, 11, 7)):
        c = base
        for j in range(4):
            perm = [c * x % N if x < N else x for x in range(2 ** n_bits)]
            inv = pow(c, -1, N)
            best = None
            for name, p, rev in (("fwd", perm, False), ("inv", [inv * x % N if x < N else x for x in range(2 ** n_bits)], True)):
                g = synthesize(p, N, n_bits)
                if rev:
                    g = g[::-1]
                verify(g, perm, N)
                lits = sum(bin(a | b).count("1") + 1 for a, b, _ in g)
                print(f"{label} c={c:3d} {name} gates={len(g):3d} literals={lits:4d} cx/depth={cx_count(g, n_bits)}")
            c = c * c % N
