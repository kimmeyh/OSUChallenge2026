"""Compare scored metrics when solve() pre-compiles at different levels.

Usage: python compile_test.py <repo_root> <tier> [circuit_fn]
Scored = transpile(pre_compiled, scoring config, level 1), as the checker does.
"""
import importlib.util
import os
import sys
import time

root, tier = sys.argv[1], int(sys.argv[2])
fn = sys.argv[3] if len(sys.argv) > 3 else "build_circuit"
os.chdir(root)
sys.path.insert(0, root)
from qiskit import transpile  # noqa: E402
from qiskit_aer import AerSimulator  # noqa: E402

spec = importlib.util.spec_from_file_location("sol", f"submissions/Flos_Cousin/tier{tier:02d}/solution.py")
sol = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sol)
BASIS = ["rz", "sx", "x", "cx"]


def scored(qc):
    c = transpile(qc, basis_gates=BASIS, optimization_level=1, seed_transpiler=12345)
    ops = {k: v for k, v in c.count_ops().items() if k not in ("measure", "barrier", "reset")}
    depth = c.depth(lambda x: x.operation.name not in ("measure", "barrier", "reset"))
    return ops.get("cx", 0), depth, sum(ops.values())


qc = getattr(sol, fn)()
t = time.time()
print("aer default   ", scored(transpile(qc, AerSimulator())), f"{time.time() - t:.0f}s")
for level in (1, 2, 3):
    t = time.time()
    pre = transpile(qc, basis_gates=BASIS, optimization_level=level, seed_transpiler=12345)
    print(f"basis level {level}", scored(pre), f"{time.time() - t:.0f}s")
