"""Feasible-subspace QAOA for the Travelling Salesman Problem (team Flo's Cousin).

Quantum Alternating Operator Ansatz (Hadfield et al., Algorithms 12, 34, 2019):
keep the one-hot encoding "city u is visited at step p", but

* start in a valid tour (a permutation matrix), not in |+>^n,
* use a cost layer with the trip length only (no penalty terms), and
* use a mixer made of "swap two cities between neighbouring steps" gates.

Every gate maps valid tours to valid tours, so the state never leaves the
(n-1)! dimensional space of real trips: no measurement is a broken trip, and
the optimizer spends all its effort on trip length.

Qubit layout: city 0 is fixed at step 0. For cities u = 1..n-1 and steps
p = 1..n-1, qubit index = (u - 1) * (n - 1) + (p - 1).
"""
import itertools
import math

import numpy as np
from qiskit import QuantumCircuit, transpile
from qiskit.circuit import ParameterVector
from qiskit.circuit.library import PauliEvolutionGate
from qiskit.quantum_info import SparsePauliOp
from qiskit_aer import AerSimulator
from scipy.optimize import minimize


# ---------- Problem helpers (same map generator as the starter notebook) ----------

def random_map(n_cities, seed):
    rng = np.random.default_rng(seed)
    W = np.triu(rng.uniform(0, 1, size=(n_cities, n_cities)), k=1)
    return W + W.T


def trip_length(tour, W):
    return sum(W[tour[k], tour[(k + 1) % len(tour)]] for k in range(len(tour)))


def all_trips(n):
    return [(0,) + p for p in itertools.permutations(range(1, n))]


def qubit(u, p, n):
    return (u - 1) * (n - 1) + (p - 1)


# ---------- Circuit pieces ----------

def cost_operator(W):
    """H_C = trip length as a diagonal Pauli-Z operator (no penalty terms)."""
    n = len(W)
    nq = (n - 1) ** 2
    terms = {}

    def add(label_qubits, coeff):
        key = tuple(sorted(label_qubits))
        terms[key] = terms.get(key, 0.0) + coeff

    def add_product(i, j, w):                    # w * x_i x_j, x = (1 - Z)/2
        add((), w / 4)
        add((i,), -w / 4)
        add((j,), -w / 4)
        add((i, j), w / 4)

    def add_single(i, w):                        # w * x_i
        add((), w / 2)
        add((i,), -w / 2)

    for v in range(1, n):                        # leaving city 0, and coming back
        add_single(qubit(v, 1, n), W[0, v])
        add_single(qubit(v, n - 1, n), W[v, 0])
    for p in range(1, n - 1):
        for u in range(1, n):
            for v in range(1, n):
                if u != v:
                    add_product(qubit(u, p, n), qubit(v, p + 1, n), W[u, v])
    paulis, coeffs = [], []
    for key, c in terms.items():
        if abs(c) < 1e-12:
            continue
        label = ["I"] * nq
        for q in key:
            label[nq - 1 - q] = "Z"
        paulis.append("".join(label))
        coeffs.append(c)
    return SparsePauliOp(paulis, coeffs)


def swap_gate(qc, beta, a, b, c, d):
    """exp(-i beta (|1100><0011| + h.c.)) on qubits (a, b, c, d).

    a = (u, p), b = (v, p+1), c = (u, p+1), d = (v, p): it swaps cities u and v
    between steps p and p+1. Three CX gates map the two states to |1011> and
    |0011>, which differ only on qubit a, so an RX on a, controlled on
    b' = 0, c' = 1, d' = 1, does the rotation. Then the CX gates are undone.
    """
    for t in (b, c, d):
        qc.cx(a, t)
    qc.x(b)
    qc.mcrx(2 * beta, [b, c, d], a)
    qc.x(b)
    for t in (d, c, b):
        qc.cx(a, t)


def mixer(qc, beta, n):
    """Swap every pair of cities between neighbouring steps (odd then even steps)."""
    for parity in (1, 0):
        for p in range(1, n - 1):
            if p % 2 != parity:
                continue
            for u, v in itertools.combinations(range(1, n), 2):
                swap_gate(qc, beta, qubit(u, p, n), qubit(v, p + 1, n),
                          qubit(u, p + 1, n), qubit(v, p, n))


def uniform_start(qc, n, start_tour):
    """Turn the start tour into an equal superposition of all (n-1)! tours.

    Insertion network: for i = 2..n-1, the city that starts at step i moves left
    one step at a time. At step p it moves on with probability (p-1)/p
    (a partial swap with beta = asin(sqrt((p-1)/p))), so it ends at each of the
    steps 1..i with probability 1/i, and the earlier cities keep their order.
    Every tour comes from exactly one path, so there is no interference and each
    tour has probability exactly 1/(n-1)!. Every gate is a feasible swap.
    """
    for i in range(2, n):
        new = start_tour[i]
        earlier = start_tour[1:i]
        for p in range(i, 1, -1):
            beta = math.asin(math.sqrt((p - 1) / p))
            for e in earlier:                    # the city now at step p-1
                swap_gate(qc, beta, qubit(e, p - 1, n), qubit(new, p, n),
                          qubit(e, p, n), qubit(new, p - 1, n))


def qaoa_circuit(W, reps, start_tour=None, uniform=True):
    """Parameterized feasible-subspace QAOA circuit with `reps` layers.

    With uniform=True the circuit first spreads the start tour over all tours
    (the natural QAOA start: every valid answer equally likely). Starting from
    one basis state instead, a single optimized layer can only reach a few
    tours with certainty (at beta = 0 or pi/2 every swap is all-or-nothing),
    so the optimizer collapses onto a tour that does not depend on the map.
    """
    n = len(W)
    nq = (n - 1) ** 2
    if start_tour is None:
        start_tour = tuple(range(n))             # 0, 1, 2, ..., n-1: no classical help
    gammas = ParameterVector("g", reps)
    betas = ParameterVector("b", reps)
    H = cost_operator(W)
    qc = QuantumCircuit(nq)
    for p, u in enumerate(start_tour):
        if p > 0:
            qc.x(qubit(u, p, n))
    if uniform:
        uniform_start(qc, n, start_tour)
    for k in range(reps):
        qc.append(PauliEvolutionGate(H, time=gammas[k]), range(nq))
        mixer(qc, betas[k], n)
    return qc, list(gammas) + list(betas)


def decode(index, n):
    """Basis state index -> tour, or None if it is not a valid tour."""
    grid = np.zeros((n, n), dtype=int)
    grid[0, 0] = 1
    for u in range(1, n):
        for p in range(1, n):
            grid[u, p] = (index >> qubit(u, p, n)) & 1
    if (grid.sum(axis=0) == 1).all() and (grid.sum(axis=1) == 1).all():
        return tuple(int(np.argmax(grid[:, s])) for s in range(n))
    return None


# ---------- Running and optimizing ----------

class FeasibleQAOA:
    """Optimize the angles with exact simulated probabilities (noiseless Aer)."""

    def __init__(self, W, reps=2, method="statevector", alpha=1.0, seed=0, shots=None,
                 start_tour=None):
        self.W = W / np.abs(W).max()
        self.n = len(W)
        self.reps = reps
        self.alpha = alpha                       # CVaR fraction; 1.0 = expected length
        self.seed = seed
        self.shots = shots                       # None: exact probabilities; int: sample
        self.start_tour = start_tour
        qc, self.params = qaoa_circuit(self.W, reps, start_tour)
        self.sim = AerSimulator(method=method)
        self.template = transpile(qc, basis_gates=["rz", "sx", "x", "cx"], optimization_level=2,
                                  seed_transpiler=seed)
        self.calls = 0

    def distribution(self, x):
        """{tour: probability} from the simulated state for angles x."""
        qc = self.template.assign_parameters(dict(zip(self.params, x)))
        self.calls += 1
        dist = {}
        if self.shots:                           # large maps: estimate from samples
            qc.measure_all()
            counts = self.sim.run(qc, shots=self.shots,
                                  seed_simulator=self.seed + self.calls).result().get_counts()
            for bits, c in counts.items():
                tour = decode(int(bits.replace(" ", ""), 2), self.n)
                dist[tour] = dist.get(tour, 0.0) + c / self.shots
            return dist
        qc.save_probabilities_dict()
        probs = self.sim.run(qc).result().data(0)["probabilities"]
        for key, pr in probs.items():
            index = int(key, 16) if isinstance(key, str) else int(key)
            tour = decode(index, self.n)
            dist[tour] = dist.get(tour, 0.0) + pr
        return dist

    def cvar(self, dist):
        """Mean length of the best alpha fraction of the probability mass."""
        items = sorted((trip_length(t, self.W), p) for t, p in dist.items() if t is not None)
        broken = sum(p for t, p in dist.items() if t is None)
        total, acc = 0.0, 0.0
        for length, p in items:
            take = min(p, self.alpha - acc)
            if take <= 0:
                break
            total += take * length
            acc += take
        return total / max(acc, 1e-12) + 10 * broken

    def optimize(self, x0=None, maxiter=150):
        """COBYLA on the CVaR objective. Default start: a linear ramp (annealing-like)."""
        if x0 is None and self.reps == 1:        # coarse grid, then refine
            grid = [(g, b) for g in np.linspace(0.2, 3.0, 6) for b in np.linspace(0.1, 1.5, 6)]
            x0 = np.array(min(grid, key=lambda gb: self.cvar(self.distribution(np.array(gb)))))
        elif x0 is None:
            delta = 0.8
            ramp = [(k + 0.5) / self.reps for k in range(self.reps)]
            x0 = np.array([delta * r for r in ramp] + [delta * (1 - r) for r in ramp])
        res = minimize(lambda x: self.cvar(self.distribution(x)), x0, method="COBYLA",
                       options={"maxiter": maxiter, "rhobeg": 0.3, "tol": 1e-4})
        self.x = res.x
        return self.distribution(res.x)

    def sample(self, shots=1000):
        """Sample tours from the optimized circuit (what hardware would give)."""
        qc = self.template.assign_parameters(dict(zip(self.params, self.x)))
        qc.measure_all()
        counts = self.sim.run(qc, shots=shots, seed_simulator=self.seed).result().get_counts()
        out = {}
        for bits, c in counts.items():
            tour = decode(int(bits.replace(" ", ""), 2), self.n)
            out[tour] = out.get(tour, 0) + c
        return out


def nearest_neighbor_tour(W):
    """Classical O(n^2) heuristic: always go to the closest unvisited city."""
    tour, left = [0], set(range(1, len(W)))
    while left:
        nxt = min(left, key=lambda v: W[tour[-1], v])
        tour.append(nxt)
        left.remove(nxt)
    return tuple(tour)


def interpolate(x, reps):
    """INTERP warm start (Zhou et al., PRX 10, 021067, 2020): angles for reps+1 layers."""
    def grow(a):
        a = list(a) + [0.0]
        p = reps
        return [((i) / p) * (a[i - 1] if i > 0 else 0) + ((p - i) / p) * a[i] for i in range(p + 1)]
    return np.array(grow(x[:reps]) + grow(x[reps:]))


def solve_layerwise(W, max_reps=3, **kwargs):
    """Optimize p = 1, 2, ..., max_reps.

    Depth p+1 starts from the depth-p angles plus a new layer with zero angles,
    which is the same state, so a deeper circuit never scores worse.
    Returns a list of (reps, solver, distribution).
    """
    out, x = [], None
    for reps in range(1, max_reps + 1):
        q = FeasibleQAOA(W, reps=reps, **kwargs)
        if x is None:
            dist = q.optimize()
        else:
            k = reps - 1
            x0 = np.concatenate([x[:k], [0.0], x[k:], [0.0]])
            dist = q.optimize(x0=x0)
        x = q.x
        out.append((reps, q, dist))
    return out


def summarize(dist, W):
    """(share broken, share best trip, random-guess share of best trip, mean/optimal length)."""
    lengths = {t: trip_length(t, W) for t in all_trips(len(W))}
    best_len = min(lengths.values())
    broken = sum(p for t, p in dist.items() if t is None)
    best = sum(p for t, p in dist.items() if t is not None and math.isclose(trip_length(t, W), best_len))
    guess = np.mean([math.isclose(l, best_len) for l in lengths.values()])
    valid = 1 - broken
    mean = sum(p * trip_length(t, W) for t, p in dist.items() if t is not None) / max(valid, 1e-12)
    return broken, best, guess, mean / best_len


def gate_counts(W, reps):
    """Qubits and transpiled two-qubit gate count / depth for one circuit."""
    qc, params = qaoa_circuit(W / np.abs(W).max(), reps)
    qc = qc.assign_parameters({p: 0.3 for p in params})
    c = transpile(qc, basis_gates=["rz", "sx", "x", "cx"], optimization_level=2, seed_transpiler=0)
    return qc.num_qubits, c.count_ops().get("cx", 0), c.depth()


# ---------- More cities: quantum window refinement ----------

def held_karp(W):
    """Exact optimal tour length by dynamic programming, O(n^2 2^n). For checking only."""
    n = len(W)
    best = {(1 << 0 | 1 << j, j): W[0, j] for j in range(1, n)}
    for size in range(3, n + 1):
        nxt = {}
        for (mask, j), cost in best.items():
            for k in range(1, n):
                if not mask >> k & 1:
                    key = (mask | 1 << k, k)
                    val = cost + W[j, k]
                    if val < nxt.get(key, float("inf")):
                        nxt[key] = val
        best = nxt
    full = (1 << n) - 1
    return min(cost + W[j, 0] for (mask, j), cost in best.items() if mask == full)


def two_opt(W, tour):
    """Classical 2-opt local search, the standard cheap baseline."""
    tour = list(tour)
    improved = True
    while improved:
        improved = False
        for i in range(1, len(tour) - 1):
            for j in range(i + 1, len(tour)):
                new = tour[:i] + tour[i:j + 1][::-1] + tour[j + 1:]
                if trip_length(new, W) < trip_length(tour, W) - 1e-12:
                    tour, improved = new, True
    return tuple(tour)


def window_matrix(W, tour, i, k):
    """Sub-problem for cities tour[i:i+k] between fixed ends tour[i-1] and tour[i+k].

    Depot 0 of the small problem stands for both ends: leaving it costs the
    distance from the left end, coming back costs the distance to the right end.
    The cost operator already treats "leave 0" and "return to 0" separately, so
    an open path between two fixed cities is a small cycle problem.
    """
    n = len(tour)
    cities = [tour[(i + m) % n] for m in range(k)]
    left, right = tour[(i - 1) % n], tour[(i + k) % n]
    Wp = np.zeros((k + 1, k + 1))
    for a, ca in enumerate(cities, start=1):
        Wp[0, a] = W[left, ca]
        Wp[a, 0] = W[ca, right]
        for b, cb in enumerate(cities, start=1):
            if a != b:
                Wp[a, b] = W[ca, cb]
    return Wp, cities


def quantum_window_refine(W, tour, k=3, reps=1, shots=256, sweeps=2, seed=0):
    """Slide a window of k cities along the tour; a feasible-subspace QAOA circuit
    on k^2 qubits proposes new orders, and the shortest sampled order is kept if
    it shortens the whole tour. Returns (tour, number of circuits run)."""
    tour = list(tour)
    n = len(tour)
    runs = 0
    for _ in range(sweeps):
        for i in range(1, n - k + 1):            # keep city 0 at the start
            Wp, cities = window_matrix(W, tour, i, k)
            q = FeasibleQAOA(Wp, reps=reps, seed=seed)
            q.optimize()
            samples = q.sample(shots)
            runs += 1
            best_sub = min((t for t in samples if t is not None), key=lambda t: trip_length(t, Wp))
            new_order = [cities[c - 1] for c in best_sub[1:]]
            candidate = tour[:i] + new_order + tour[i + k:]
            if trip_length(candidate, W) < trip_length(tour, W) - 1e-12:
                tour = candidate
    return tuple(tour), runs
