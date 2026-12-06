import sys, time
sys.path.insert(0, ".")
import numpy as np
from qiskit import QuantumCircuit
from qiskit.quantum_info import Statevector
import tsp_feasible_qaoa as T

# 1. swap gate unit test: beta = pi/2 must map tour (0,1,2,3,4) to (0,2,1,3,4) exactly
n = 5
qc = QuantumCircuit((n - 1) ** 2)
for p, u in enumerate((0, 1, 2, 3, 4)):
    if p: qc.x(T.qubit(u, p, n))
T.swap_gate(qc, np.pi / 2, T.qubit(1, 1, n), T.qubit(2, 2, n), T.qubit(1, 2, n), T.qubit(2, 1, n))
sv = Statevector(qc)
idx = int(np.argmax(np.abs(sv.data)))
print("swap test:", T.decode(idx, n), "amp", np.round(sv.data[idx], 6))
# 2. cost operator: diagonal value equals trip length for every tour
W = T.random_map(n, 3)
H = T.cost_operator(W)
diag = np.real(H.to_matrix(sparse=True).diagonal())
err = max(abs(diag[sum(1 << T.qubit(u, p, n) for p, u in enumerate(t) if p)] - T.trip_length(t, W)) for t in T.all_trips(n))
print("cost operator max error over tours:", err)
# 3. optimize a few maps
for n, seeds in ((4, range(3)), (5, range(2))):
    for s in seeds:
        W = T.random_map(n, 100 + s)
        for reps in (1, 2, 3):
            t = time.time()
            q = T.FeasibleQAOA(W, reps=reps)
            dist = q.optimize()
            broken, best, guess = T.summarize(dist, W)
            print(f"n={n} seed={100+s} p={reps}: broken {broken:.1%} best {best:.1%} guess {guess:.1%} "
                  f"calls {q.calls} {time.time()-t:.0f}s")
    print("gates n=%d p=1:" % n, T.gate_counts(W, 1))
