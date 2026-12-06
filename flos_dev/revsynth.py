"""Prototype: transformation-based synthesis of x -> c*x mod N (MMD, bidirectional).

A gate is (controls_mask, target_bit): flip target_bit when all bits in
controls_mask are 1. Values x >= N never occur, so only inputs/outputs below N
must be fixed ("don't cares" above N).
"""


def apply_gate(value, gate):
    mask, t = gate
    return value ^ (1 << t) if value & mask == mask else value


def steps(src, dst):
    """Gates that move value src to dst without touching values below dst.

    Valid when src > dst and all values < dst are already fixed points.
    First set the bits dst has and src lacks (controls: ones of current value),
    then clear the bits src has and dst lacks (controls: ones of dst).
    """
    gates, v = [], src
    for b in range(v.bit_length() + dst.bit_length() + 1):
        if dst >> b & 1 and not v >> b & 1:
            gates.append((v, b))
            v |= 1 << b
    for b in range(v.bit_length()):
        if v >> b & 1 and not dst >> b & 1:
            gates.append((dst, b))
            v &= ~(1 << b)
    assert v == dst
    return gates


def synthesize(perm, n_care, bidirectional=True):
    """Return a gate list (circuit order) realizing perm on values < n_care."""
    f = list(perm)
    out_gates, in_gates = [], []
    for i in range(n_care):
        if f[i] == i:
            continue
        y = f[i]
        x = f.index(i)
        out = steps(y, i)
        inp = steps(x, i)
        use_out = not bidirectional or _cost(out) <= _cost(inp)
        if use_out:
            for g in out:
                f = [apply_gate(v, g) for v in f]
            out_gates += out
        else:
            for g in inp:
                f = [f[apply_gate(v, g)] for v in range(len(f))]
            in_gates += inp
    assert all(f[i] == i for i in range(n_care))
    return in_gates + out_gates[::-1]


def _cost(gates):
    return sum(bin(m).count("1") + 1 for m, _ in gates)


def verify(gates, perm, n_care):
    for x in range(n_care):
        v = x
        for g in gates:
            v = apply_gate(v, g)
        assert v == perm[x], (x, v, perm[x])


def mult_perm(c, N, n_bits):
    return [c * x % N if x < N else x for x in range(2 ** n_bits)]


if __name__ == "__main__":
    import os
    import sys
    sys.path.insert(0, sys.argv[1])
    os.chdir(sys.argv[1])
    from qiskit import QuantumCircuit, transpile

    def cx_count(gates, n_bits):
        qc = QuantumCircuit(n_bits + 1)
        for mask, t in gates:
            ctrls = [n_bits] + [b for b in range(n_bits) if mask >> b & 1]
            qc.mcx(ctrls, t)
        c = transpile(qc, basis_gates=["rz", "sx", "x", "cx"], optimization_level=3, seed_transpiler=1)
        return c.count_ops().get("cx", 0), c.depth()

    for label, N, base, n_bits in (("t8", 35, 2, 6), ("t9", 77, 2, 7), ("t10 g", 83, 3, 7), ("t10 A", 83, 11, 7)):
        c = base
        for j in range(4):
            perm = mult_perm(c, N, n_bits)
            for bidir in (False, True):
                care = 2 ** n_bits if bidir else N
                g = synthesize(perm, care, bidir)
                verify(g, perm, N)
                print(f"{label} c={c:3d} bidir={bidir!s:5} gates={len(g):3d} cost={_cost(g):4d} cx/depth={cx_count(g, n_bits)}")
            c = c * c % N
