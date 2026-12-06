"""Build tsp_flos_cousin.ipynb (run with .venv-open; then execute with nbconvert).

Usage: python build_tsp_notebook.py
"""
import json
from pathlib import Path

cells = []


def md(text):
    cells.append({"cell_type": "markdown", "metadata": {}, "source": text.strip("\n").splitlines(keepends=True)})


def code(text):
    cells.append({"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [],
                  "source": text.strip("\n").splitlines(keepends=True)})


md(r"""
# Quantum TSP: feasible-subspace QAOA (team Flo's Cousin)

> **Note:** unofficial hobbyist work, done after the challenge closed with AI assistance from Claude Code.
> It was not submitted or judged, and it may contain errors. See the repository README.

**Bottom line.** The starter's QAOA spends most of its measurements on broken trips (84% at 4 cities,
95% at 5 cities). We keep the same qubits but change the circuit so that **every measurement is a real
trip**: the state never leaves the space of valid tours. On the starter's maps this turns
"best trip 0.5% of the time" into a large share, with 0% broken trips. For more cities we use the same
circuit as a local-improvement step inside a classical tour.

**What we changed** (Quantum Alternating Operator Ansatz, Hadfield et al., *Algorithms* 12, 34, 2019):

| Starter (penalty QAOA) | Ours (feasible-subspace QAOA) |
|---|---|
| Start in all bitstrings at once, most of them broken | Start in an equal mix of **valid tours only** |
| Rules enforced by a penalty in the cost | No penalty: cost = trip length only |
| X mixer flips single bits, which breaks tours | Mixer **swaps two cities between neighbouring steps**, which keeps tours valid |

The code is in [`tsp_feasible_qaoa.py`](tsp_feasible_qaoa.py). This notebook runs it and compares.
""")

code(r"""
import itertools, math, time, warnings
import numpy as np
import networkx as nx
import matplotlib.pyplot as plt
from qiskit import transpile
from qiskit.circuit.library import QAOAAnsatz
from qiskit.primitives import StatevectorSampler
from qiskit.quantum_info import Statevector
from qiskit_optimization.applications import Tsp
from qiskit_optimization.converters import QuadraticProgramToQubo
from qiskit_optimization.minimum_eigensolvers import QAOA
from qiskit_optimization.optimizers import COBYLA
from qiskit_optimization.utils import algorithm_globals
import tsp_feasible_qaoa as T

warnings.filterwarnings("ignore")
""")

md(r"""
## 1. The starter's method, for comparison

These two functions are copied from the starter notebook, so the baseline is exactly what it ran.
""")

code(r"""
def to_qubits(W):
    n = len(W)
    problem = Tsp(nx.from_numpy_array(W)).to_quadratic_program()
    problem = problem.substitute_variables(
        constants={f"x_{i}_{p}": int(i == 0 and p == 0) for i in range(n) for p in range(n) if i == 0 or p == 0})
    qubo = QuadraticProgramToQubo().convert(problem)
    H, _ = qubo.to_ising()
    H = H / abs(H.coeffs).max()
    names = [v.name for v in qubo.variables]
    return H, names


def read_trip(bitstring_int, names, n):
    grid = np.zeros((n, n), dtype=int)
    grid[0, 0] = 1
    for q, name in enumerate(names):
        _, city, step = name.split("_")
        grid[int(city), int(step)] = (bitstring_int >> q) & 1
    if (grid.sum(axis=0) == 1).all() and (grid.sum(axis=1) == 1).all():
        return tuple(int(np.argmax(grid[:, s])) for s in range(n))
    return None


def run_starter_qaoa(W, seed=0, reps=2):
    algorithm_globals.random_seed = seed
    H, names = to_qubits(W)
    qaoa = QAOA(sampler=StatevectorSampler(seed=seed), optimizer=COBYLA(maxiter=100), reps=reps)
    result = qaoa.compute_minimum_eigenvalue(H)
    dist = {}
    for k, p in result.eigenstate.items():
        trip = read_trip(k, names, len(W))
        dist[trip] = dist.get(trip, 0) + p
    return dist
""")

md(r"""
## 2. Check the building blocks

Three tests before any optimization:

1. One swap gate at full strength (beta = pi/2) turns tour (0,1,2,3,4) into (0,2,1,3,4) exactly.
2. The cost operator gives the exact trip length for every tour, with no penalty terms.
3. The start state is an equal mix of all (n-1)! tours, and nothing else. It is built only from swap
   gates (an "insertion network": each city moves left with the right probability), so it is valid by
   construction.
""")

code(r"""
n = 5
qc = T.QuantumCircuit((n - 1) ** 2)
for p, u in enumerate((0, 1, 2, 3, 4)):
    if p: qc.x(T.qubit(u, p, n))
T.swap_gate(qc, np.pi / 2, T.qubit(1, 1, n), T.qubit(2, 2, n), T.qubit(1, 2, n), T.qubit(2, 1, n))
sv = Statevector(qc)
print("1. swap gate:", T.decode(int(np.argmax(np.abs(sv.data))), n))

W = T.random_map(n, 3)
diag = np.real(T.cost_operator(W).to_matrix(sparse=True).diagonal())
err = max(abs(diag[sum(1 << T.qubit(u, p, n) for p, u in enumerate(t) if p)] - T.trip_length(t, W))
          for t in T.all_trips(n))
print(f"2. cost operator: largest error over all tours = {err:.1e}")

q = T.FeasibleQAOA(W, reps=1)
start = q.distribution(np.array([0.0, 0.0]))
probs = [start.get(t, 0) for t in T.all_trips(n)]
print(f"3. start state: {len(probs)} tours, each with probability {min(probs):.4f} to {max(probs):.4f} "
      f"(target 1/24 = {1/24:.4f}); broken share {start.get(None, 0):.1e}")
""")

md(r"""
## 3. Same maps, both methods

The starter tested 8 random 4-city maps (seeds 100 to 107) and 3 random 5-city maps (seeds 100 to 102).
We run both methods on exactly those maps. Our angles are optimized with COBYLA on the expected trip
length, one layer at a time: depth p+1 starts from the depth-p angles plus a zero layer, which is the
same state, so a deeper circuit never does worse.

Columns: share of broken measurements, share of measurements that are the best trip, and the
**approximation ratio** (mean measured trip length divided by the optimal length; 1.00 is perfect).
""")

code(r"""
MAPS = {4: range(100, 108), 5: range(100, 103)}   # the starter's maps
rows = []
for n, seeds in MAPS.items():
    for seed in seeds:
        W = T.random_map(n, seed)
        t0 = time.time()
        starter = T.summarize(run_starter_qaoa(W, seed=seed - 100), W)
        start = T.summarize(T.FeasibleQAOA(W, reps=1).distribution(np.zeros(2)), W)
        ours = T.solve_layerwise(W, max_reps=3)
        o1, o2, o3 = (T.summarize(d, W) for _, _, d in ours)
        rows.append((n, seed, starter, o1, o3, start))
        print(f"{n} cities, map {seed}: starter best {starter[1]:6.1%} broken {starter[0]:5.1%} | ours ratio "
              f"{start[3]:.3f} (start) -> {o1[3]:.3f} (p=1) -> {o2[3]:.3f} (p=2) -> {o3[3]:.3f} (p=3), "
              f"best trip {o3[1]:5.1%} | random {o1[2]:.1%}  ({time.time() - t0:.0f}s)")
""")

code(r"""
print(f"{'cities':>6} | {'method':<18} | {'broken':>7} | {'best trip':>9} | {'mean/optimal':>12}")
for n in MAPS:
    sub = [r for r in rows if r[0] == n]
    for label, k in (("starter QAOA p=2", 2), ("ours, even start", 5), ("ours p=1", 3), ("ours p=3", 4)):
        vals = np.array([r[k] for r in sub])
        ratio = "-" if k == 2 else f"{vals[:, 3].mean():.3f}"
        print(f"{n:>6} | {label:<18} | {vals[:, 0].mean():7.1%} | {vals[:, 1].mean():9.1%} | {ratio:>12}")
    print(f"{n:>6} | {'random guess':<18} | {0:7.1%} | {sub[0][3][2]:9.1%} |")

fig, ax = plt.subplots(figsize=(7, 4))
x = np.arange(len(MAPS))
for off, (label, k, color) in zip((-0.27, 0, 0.27), (("starter QAOA", 2, "#c3c2b7"), ("ours, p=1", 3, "#86b6ef"),
                                                       ("ours, p=3", 4, "#2a78d6"))):
    vals = [np.mean([r[k][1] for r in rows if r[0] == n]) for n in MAPS]
    ax.bar(x + off, vals, 0.27, label=label, color=color)
    for xi, v in zip(x, vals):
        ax.text(xi + off, v, f"{v:.0%}", ha="center", va="bottom", fontsize=8)
guess = [rows[[r[0] for r in rows].index(n)][3][2] for n in MAPS]
ax.scatter(x, guess, marker="_", s=900, color="#eb6834", label="random guess", zorder=3)
ax.set_xticks(x, [f"{n} cities" for n in MAPS]); ax.set_ylabel("share of measurements that are the best trip")
ax.legend(frameon=False); ax.set_title("Best-trip share, averaged over the starter's maps")
plt.show()
""")

md(r"""
## 4. Resources: qubits and gates per layer

Both methods use (n-1)^2 qubits. Gates are counted after compiling to `rz, sx, x, cx`. Our circuit is
bigger per layer: each swap is a 4-qubit gate, and the equal-mix start costs extra once. That is the
price of never leaving the valid tours.
""")

code(r"""
def starter_gates(W, reps):
    H, _ = to_qubits(W)
    ans = QAOAAnsatz(H, reps=reps)
    ans = ans.assign_parameters([0.3] * ans.num_parameters)
    c = transpile(ans, basis_gates=["rz", "sx", "x", "cx"], optimization_level=2, seed_transpiler=0)
    return ans.num_qubits, c.count_ops().get("cx", 0), c.depth()

print(f"{'cities':>6} | {'qubits':>6} | {'starter p=1 cx/depth':>21} | {'ours p=1 cx/depth':>18} | {'ours start state cx':>19}")
for n in (4, 5, 6):
    W = T.random_map(n, 100)
    sq, scx, sd = starter_gates(W, 1)
    oq, ocx, od = T.gate_counts(W, 1)
    qc0, _ = T.qaoa_circuit(W, 0)
    start_cx = transpile(qc0, basis_gates=["rz", "sx", "x", "cx"], optimization_level=2).count_ops().get("cx", 0)
    print(f"{n:>6} | {oq:>6} | {scx:>10} / {sd:<8} | {ocx:>8} / {od:<7} | {start_cx:>19}")
""")

md(r"""
## 5. Six cities on a matrix-product-state simulator

A 25-qubit statevector is slow inside an optimization loop. Our state only ever holds valid tours (at
most 120), so a matrix-product-state (MPS) simulator works. Everything here is estimated from 1,000
samples per circuit, as hardware would give it. Claim: every sample is a valid tour, and the mean trip
length moves toward the optimum.

**A scaling lesson we measured:** at 7 cities (36 qubits) one MPS evaluation took 195 s against 4.5 s at
6 cities. An even mix of all 720 tours is highly entangled, and MPS cost grows with entanglement. So
"few valid states" does not make simulation cheap; it is exactly where a quantum device would help.
""")

code(r"""
for n in (6,):
    W = T.random_map(n, 200 + n)
    t0 = time.time()
    q = T.FeasibleQAOA(W, reps=1, method="matrix_product_state", shots=1000)
    start = q.distribution(np.array([0.0, 0.0]))
    dist = q.optimize(x0=np.array([0.5, 0.4]), maxiter=30)
    opt = T.held_karp(W / np.abs(W).max())
    mean = lambda d: sum(p * T.trip_length(t, q.W) for t, p in d.items() if t) / sum(p for t, p in d.items() if t)
    print(f"{n} cities ({(n - 1) ** 2} qubits): broken {dist.get(None, 0):.1%}; mean/optimal "
          f"{mean(start) / opt:.3f} at the start -> {mean(dist) / opt:.3f} after optimizing "
          f"({q.calls} circuits, {time.time() - t0:.0f}s)")
""")

md(r"""
## 6. More cities: quantum window refinement

Qubits grow as (n-1)^2, so a 12-city map would need 121 qubits. Instead we use the circuit for small
pieces of a tour. Start from the classical nearest-neighbour tour, then slide a window of 3 cities along
it. The 3 cities, with fixed cities on both sides, form a tiny problem: the left and right neighbours act
as one "depot" whose leaving and returning distances differ. Our cost operator already treats those
separately, so the same 9-qubit circuit solves it. Keep the new order if the whole tour gets shorter.

We compare with the exact optimum (Held-Karp dynamic programming) and with **2-opt**, the standard
cheap classical improvement. To be honest about it: at these sizes 2-opt is as good or better. The
point is the pattern: a small, always-valid quantum step can be plugged into a classical heuristic.
""")

code(r"""
print(f"{'cities':>6} | {'NN':>6} | {'NN + quantum windows':>21} | {'NN + 2-opt':>10} | circuits")
for n in (8, 10, 12):
    W = T.random_map(n, 300 + n)
    opt = T.held_karp(W)
    nn = T.nearest_neighbor_tour(W)
    qt, runs = T.quantum_window_refine(W, nn)
    to = T.two_opt(W, nn)
    print(f"{n:>6} | {T.trip_length(nn, W) / opt:6.3f} | {T.trip_length(qt, W) / opt:21.3f} | "
          f"{T.trip_length(to, W) / opt:10.3f} | {runs} x 9 qubits")
""")

md(r"""
## 7. Conclusions

* **Broken trips: 0%.** Every gate maps valid tours to valid tours, so the optimizer only works on trip
  length. The starter's penalty QAOA wastes 84 to 95% of its measurements.
* **Trip quality improves with depth.** The mean-to-optimal ratio never gets worse when a layer is added,
  and at p = 3 it is lower than the even start on every map (on 4 of 8 small maps, p = 1 alone does not
  help; p = 2 does). At 4 cities the best trip reaches 80 to 92% (mean 89%) against 33% for a random guess. At 5 cities the best-trip share varies a lot: on
  some maps a shallow circuit concentrates on a near-optimal tour instead of the best one, a known
  limit of low-depth QAOA. The starter reached 0.5% at 5 cities.
* **A trap we hit:** starting from a single tour, one layer can only reach a few tours with certainty
  (every swap is all-or-nothing at beta = 0 or pi/2), and the optimizer collapses onto a tour that does
  not depend on the map. It even scored 100% on two maps by luck and 0% on six others. An exactly even
  start over all tours fixes it.
* **Cost:** about 5 times the starter's CX count per layer (854 against 168 at 5 cities), mostly from the
  multi-controlled rotations in the swap mixer and the even-start network, on the same qubits. Qubits still grow as (n-1)^2, which is
  why larger maps need decomposition (windows) or a more compact encoding.
* **Six cities and larger maps:** at 6 cities (25 qubits, sampled) one layer moved the mean ratio only
  from 1.447 to 1.424. The 3-city quantum windows improved nearest-neighbour tours at 10 and 12 cities,
  but classical 2-opt matched them at 10 and beat them at 12 (1.122 against 1.357).
* **Honest scaling statement:** at these sizes classical methods (exact DP up to ~20 cities, 2-opt and
  Lin-Kernighan far beyond) win. The case for quantum here is structural: constraint-preserving circuits
  waste no shots on invalid answers, which matters more as the valid fraction shrinks
  (1e-2 at 4 cities, 2e-19 at 10).

References: Hadfield et al., *Algorithms* 12, 34 (2019); Zhou et al., *PRX* 10, 021067 (2020);
Barkoutsos et al., *Quantum* 4, 256 (2020); Egger et al., *Quantum* 5, 479 (2021).
""")

nb = {"cells": cells, "metadata": {"kernelspec": {"display_name": "Python 3.14 (.venv-open)", "language": "python",
                                                  "name": "qff-open"},
                                   "language_info": {"name": "python"}},
      "nbformat": 4, "nbformat_minor": 5}
for i, c in enumerate(nb["cells"]):
    c["id"] = f"cell-{i}"
Path(__file__).with_name("tsp_flos_cousin.ipynb").write_text(json.dumps(nb, indent=1) + "\n", encoding="utf-8")
print("wrote tsp_flos_cousin.ipynb")
