"""Dev checks for tiers 8-10 multipliers and the Shor pipeline (not submitted)."""
import importlib.util, os, sys
import numpy as np
root, tier = sys.argv[1], int(sys.argv[2])
os.chdir(root); sys.path.insert(0, root)
spec = importlib.util.spec_from_file_location("sol", f"submissions/Flos_Cousin/tier{tier:02d}/solution.py")
sol = importlib.util.module_from_spec(spec); spec.loader.exec_module(sol)
from qiskit import QuantumCircuit
from qiskit.quantum_info import Operator

def check_multiplier(c, N):
    n = N.bit_length()
    qc = QuantumCircuit(n + 1)
    sol.append_controlled_multiplier(qc, sol.multiplier_gates(c, N, n), n, list(range(n)))
    U = Operator(qc).data
    for ctrl in (0, 1):
        for x in range(N):
            idx = x | ctrl << n
            col = U[:, idx]
            out = int(np.argmax(np.abs(col)))
            want = (c * x % N if ctrl else x) | ctrl << n
            assert out == want and abs(abs(col[out]) - 1) < 1e-9 and abs(col[out] - 1) < 1e-6, (c, N, ctrl, x, out, want, col[out])
    print(f"multiplier c={c} mod {N}: exact permutation (ctrl=1) and identity (ctrl=0), phases +1")

for N, cs in ((15, (7, 4, 13)), (35, (2, 4, 16, 11)), (77, (2, 4, 16)), (83, (3, 11, 81))):
    for c in cs:
        check_multiplier(c, N)
if tier == 8:
    print("N=15 test:", sol.shor(15, bases=(7,)))
