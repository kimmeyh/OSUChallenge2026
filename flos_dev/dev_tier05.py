"""Dev checks for tier 5 (not part of the submission).

1. Classical: evaluate each byte's gate list on bits for every key; the scratch
   wires must be all ones exactly when ToyCipher decrypts that byte correctly.
2. Quantum: oracle phase on each basis key equals -1 exactly for the right key,
   with scratch and flag returned to zero (statevector on a few keys).
3. Metrics under the scoring config for several variants.
"""
import importlib.util
import os
import sys
import time

root = sys.argv[1]
mode = sys.argv[2] if len(sys.argv) > 2 else "classical"
os.chdir(root)
sys.path.insert(0, root)
spec = importlib.util.spec_from_file_location("sol", "submissions/Flos_Cousin/tier05/solution.py")
sol = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sol)
from common import load_locked  # noqa: E402
from common.toy_cipher import ToyCipher  # noqa: E402

locked = load_locked(5)
ct = bytes.fromhex(locked["ciphertext_hex"])
prefix = locked["public_parameters"]["known_prefix"].encode()


def run_bits(ops, key):
    bits = [0] * sol.N_QUBITS
    for j in range(sol.KEY_BITS):
        bits[j] = key >> j & 1
    for name, *w in ops:
        if name == "x":
            bits[w[0]] ^= 1
        elif name == "cx":
            bits[w[1]] ^= bits[w[0]]
        else:
            bits[w[2]] ^= bits[w[0]] & bits[w[1]]
    return bits


if mode == "classical":
    for full in (False, True):
        inputs = sol.oracle_inputs()
        marked_all = None
        for i, c, p in inputs:
            ops = sol.byte_ops(i, c, p, full_sbox=full)
            marked = set()
            for key in range(2 ** sol.KEY_BITS):
                bits = run_bits(ops, key)
                ok = all(bits[w] for w in sol.SCRATCH)
                truth = ToyCipher(key, sol.KEY_BITS).decrypt_byte(c, i) == p
                assert ok == truth, (full, i, key)
                if ok:
                    marked.add(key)
            print(f"full_sbox={full} byte {i}: {len(marked)} keys pass")
            marked_all = marked if marked_all is None else marked_all & marked
        truth = {k for k in range(1024) if ToyCipher(k, 10).decrypt(ct[:2]) == prefix[:2]}
        assert marked_all == truth
        print(f"full_sbox={full}: both bytes -> {len(marked_all)} key(s); matches ToyCipher")
    print("iterations for 90%:", sol.grover_iterations())

elif mode == "oracle":
    import numpy as np
    from qiskit import QuantumCircuit
    from qiskit.quantum_info import Statevector
    b0, b1 = (sol.byte_ops(*a) for a in sol.oracle_inputs())
    orc = sol.oracle(b0, b1)
    truth = {k for k in range(1024) if ToyCipher(k, 10).decrypt(ct[:2]) == prefix[:2]}
    rng = np.random.default_rng(1)
    for key in sorted(truth) + list(rng.integers(0, 1024, 6)):
        qc = QuantumCircuit(sol.N_QUBITS)
        for j in range(10):
            if key >> j & 1:
                qc.x(j)
        sv = Statevector(qc).evolve(orc)
        idx = int(np.argmax(np.abs(sv.data)))
        print(key, "index ok" if idx == key else f"BAD index {idx}", "phase", np.round(sv.data[idx], 6))

elif mode == "metrics":
    from qiskit import transpile
    def metrics(qc):
        c = transpile(qc, basis_gates=["rz", "sx", "x", "cx"], optimization_level=1, seed_transpiler=12345)
        ops = c.count_ops()
        tot = sum(v for k, v in ops.items() if k not in ("measure", "barrier", "reset"))
        return ops.get("cx", 0), c.depth(lambda x: x.operation.name not in ("measure", "barrier")), tot
    for full, rel, sch in ((True, False, False), (True, True, False), (False, False, False),
                           (False, True, False), (False, True, True)):
        sol.FULL_SBOX, sol.RELATIVE_PHASE, sol.SCHEDULE = full, rel, sch
        print("schedule", sch, end=" ")
        b0, b1 = (sol.byte_ops(*a, full_sbox=full) for a in sol.oracle_inputs())
        t = time.time()
        o = metrics(sol.oracle(b0, b1))
        d = metrics(sol.diffuser())
        g = metrics(sol.build_circuit())
        print(f"full_sbox={full!s:5} relphase={rel!s:5} oracle cx/depth/gates={o} diffuser={d} "
              f"full circuit={g} ({time.time() - t:.0f}s)")
