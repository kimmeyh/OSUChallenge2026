"""Transverse-field Ising chain: VQE ground states and a fidelity probe of the
quantum phase transition (team Flo's Cousin).

Model (open chain of N spins):  H = -J sum_i Z_i Z_{i+1} - h sum_i X_i,  J = 1.
At h = 0 the ground state is ferromagnetic (all up / all down); at large h all
spins point along +X (paramagnet). In the infinite chain the quantum phase
transition is at h = J.

Ansatz: Hamiltonian Variational Ansatz (HVA; Ho & Hsieh, SciPost Phys. 6, 029
(2019); Wiersema et al., PRX Quantum 1, 020319 (2020)). Start in |+>^N (the
ground state at h -> infinity) and apply L layers of
    exp(-i gamma_l sum ZZ) then exp(-i beta_l sum X).
Every gate commutes with the spin-flip parity prod X, so the state stays in
the same symmetry sector as the true finite-chain ground state.

Probe: fidelity susceptibility chi_F(h) = (1 - F(h, h + dh)) / dh^2 with
F = |<psi(h)|psi(h + dh)>|^2. It peaks at the transition and needs no order
parameter (Zanardi & Paunkovic, PRE 74, 031123 (2006); Gu, IJMPB 24, 4371
(2010)). F is measured with a compute-uncompute circuit: prepare psi(h),
undo psi(h + dh), and count how often all qubits return to the start state.
"""
import numpy as np
from qiskit import QuantumCircuit, transpile
from qiskit.circuit import ParameterVector
from qiskit.quantum_info import SparsePauliOp, Statevector
from qiskit_aer import AerSimulator
from scipy.optimize import minimize
from scipy.sparse.linalg import eigsh


def hamiltonian(n, h, J=1.0):
    """H = -J sum Z_i Z_{i+1} - h sum X_i on an open chain, as a SparsePauliOp."""
    terms = [("ZZ", [i, i + 1], -J) for i in range(n - 1)] + [("X", [i], -h) for i in range(n)]
    return SparsePauliOp.from_sparse_list(terms, num_qubits=n)


def exact_ground(n, h, J=1.0):
    """Exact ground energy and state by sparse diagonalization (the classical check).

    The two lowest states are nearly degenerate in the ordered phase; we take
    the one with spin-flip parity +1, the sector the ansatz lives in.
    """
    H = hamiltonian(n, h, J).to_matrix(sparse=True)
    vals, vecs = eigsh(H, k=4, which="SA")
    order = np.argsort(vals)
    parity = SparsePauliOp("X" * n).to_matrix(sparse=True)
    for k in order:
        v = vecs[:, k]
        if np.real(np.vdot(v, parity @ v)) > 0:
            return vals[k], v
    raise RuntimeError("no parity +1 state among the lowest four")


def hva_circuit(n, layers):
    """Parameterized HVA circuit: |+>^n, then layers of ZZ and X rotations."""
    gammas = ParameterVector("gamma", layers)
    betas = ParameterVector("beta", layers)
    qc = QuantumCircuit(n)
    qc.h(range(n))
    for l in range(layers):
        for start in (0, 1):                     # even bonds, then odd bonds
            for i in range(start, n - 1, 2):
                qc.rzz(2 * gammas[l], i, i + 1)  # exp(-i gamma Z Z)
        qc.rx(2 * betas[l], range(n))            # exp(-i beta X)
    return qc, list(gammas) + list(betas)


def _fwht(psi, n):
    """Apply H on every qubit (normalized Walsh-Hadamard transform)."""
    a = psi.copy()
    for i in range(n):
        a = a.reshape(-1, 2, 2 ** i)
        a = np.stack((a[:, 0] + a[:, 1], a[:, 0] - a[:, 1]), axis=1)
    return a.reshape(-1) / 2 ** (n / 2)


class TFIMVQE:
    """VQE for one chain length.

    The optimizer needs thousands of energy evaluations, so it uses a fast
    exact simulation of this specific circuit: the ZZ layer is a diagonal
    phase, and the X layer is a diagonal phase between two Walsh-Hadamard
    transforms. `check_simulator` compares it with Qiskit's Statevector of
    the real circuit. Everything that is measured afterwards (overlaps) runs
    as circuits on Aer.
    """

    def __init__(self, n, layers=None, J=1.0):
        self.n = n
        self.J = J
        self.layers = layers or (3 * n) // 2      # 1.5 N layers: see the notebook's depth check
        self.circuit, self.params = hva_circuit(n, self.layers)
        idx = np.arange(2 ** n)
        spins = 1 - 2 * ((idx[:, None] >> np.arange(n)) & 1)       # +1 for |0>, -1 for |1>
        self.d_zz = (spins[:, :-1] * spins[:, 1:]).sum(axis=1)      # sum Z_i Z_{i+1}
        self.d_z = spins.sum(axis=1)                                # sum Z_i

    def state(self, theta):
        L = self.layers
        psi = np.full(2 ** self.n, 2 ** (-self.n / 2), dtype=complex)    # |+>^n
        for l in range(L):
            psi = psi * np.exp(-1j * theta[l] * self.d_zz)
            psi = _fwht(_fwht(psi, self.n) * np.exp(-1j * theta[L + l] * self.d_z), self.n)
        return psi

    def apply_h(self, psi, h):
        """H psi = -J D_zz psi - h WHT(D_z WHT(psi))."""
        return -self.J * self.d_zz * psi - h * _fwht(self.d_z * _fwht(psi, self.n), self.n)

    def energy(self, theta, h):
        psi = self.state(theta)
        return float(np.real(np.vdot(psi, self.apply_h(psi, h))))

    def energy_and_grad(self, theta, h):
        """Energy and exact gradient by adjoint differentiation.

        Each layer is exp(-i t G) with G diagonal (ZZ layer) or diagonal in the
        Hadamard basis (X layer). dE/dt = 2 Re <lambda| -i G |psi>, where psi
        is the state just after that gate and lambda = (later gates)^dag H psi_final.
        """
        L, n = self.layers, self.n
        psi = self.state(theta)
        lam = self.apply_h(psi, h)
        energy = float(np.real(np.vdot(psi, lam)))
        grad = np.zeros_like(theta)
        for l in reversed(range(L)):
            # X layer (parameter L + l): work in the Hadamard basis, where it is diagonal.
            psi_h, lam_h = _fwht(psi, n), _fwht(lam, n)
            grad[L + l] = 2 * np.real(np.vdot(lam_h, -1j * self.d_z * psi_h))
            phase = np.exp(1j * theta[L + l] * self.d_z)
            psi, lam = _fwht(psi_h * phase, n), _fwht(lam_h * phase, n)
            # ZZ layer (parameter l): diagonal in the computational basis.
            grad[l] = 2 * np.real(np.vdot(lam, -1j * self.d_zz * psi))
            phase = np.exp(1j * theta[l] * self.d_zz)
            psi, lam = psi * phase, lam * phase
        return energy, grad

    def check_simulator(self, seed=1):
        """Largest difference between the fast simulator and Qiskit's Statevector."""
        theta = np.random.default_rng(seed).uniform(-1, 1, 2 * self.layers)
        ref = Statevector(self.circuit.assign_parameters(dict(zip(self.params, theta)))).data
        return float(np.max(np.abs(ref - self.state(theta))))

    def _sweep(self, fields, seed):
        rng = np.random.default_rng(seed)
        out, theta = {}, None
        for h in fields:
            starts = [rng.normal(0, 0.3, 2 * self.layers) for _ in range(2)]
            if theta is not None:
                starts.insert(0, theta)
            best = min((minimize(self.energy_and_grad, x0, args=(h,), jac=True, method="L-BFGS-B",
                                 options={"gtol": 1e-10, "ftol": 1e-14, "maxiter": 5000})
                        for x0 in starts), key=lambda r: r.fun)
            theta = best.x
            out[h] = (theta.copy(), best.fun)
        return out

    def sweep(self, fields, seed=0):
        """Ground states for each field. Two sweeps (h down, then h up), each field
        warm-started from its neighbour's angles plus random restarts; keep the
        lower energy. Returns {h: (theta, energy)}."""
        down = self._sweep(sorted(fields, reverse=True), seed)
        up = self._sweep(sorted(fields), seed + 1)
        return {h: min(down[h], up[h], key=lambda r: r[1]) for h in fields}


def overlap_circuit(vqe, theta_a, theta_b):
    """|<psi(b)|psi(a)>|^2 = probability of all zeros after U(a), U(b)^dagger, measure.

    U includes the initial Hadamards, so U|0> = psi and U^dagger psi(b) = |0>.
    """
    ua = vqe.circuit.assign_parameters(dict(zip(vqe.params, theta_a)))
    ub = vqe.circuit.assign_parameters(dict(zip(vqe.params, theta_b)))
    qc = ua.compose(ub.inverse())
    qc.measure_all()
    return qc


def measured_fidelities(vqe, thetas, shots=200_000, noise_model=None, seed=0, normalize=False,
                        method="automatic"):
    """Fidelities between consecutive field values, measured on Aer with shots.

    normalize=True also runs each "self-overlap" circuit U(a) U(a)^dagger, whose
    ideal result is exactly 1, and divides by it. The two circuits have the same
    gates, so this removes most of the loss caused by noise (a simple echo-style
    mitigation). Circuits are compiled at optimization level 0, so the compiler
    cannot cancel U(a) against U(a)^dagger.
    Returns (fidelities, self_overlaps) when normalize=True, else fidelities.
    """
    sim = AerSimulator(method=method, noise_model=noise_model, seed_simulator=seed)
    pairs = list(zip(thetas[:-1], thetas[1:]))
    circuits = [overlap_circuit(vqe, a, b) for a, b in pairs]
    if normalize:
        circuits += [overlap_circuit(vqe, a, a) for a, _ in pairs]
    compiled = transpile(circuits, basis_gates=["rz", "sx", "x", "cx"], optimization_level=0)
    result = sim.run(compiled, shots=shots).result()
    zero = "0" * vqe.n
    probs = np.array([result.get_counts(i).get(zero, 0) / shots for i in range(len(circuits))])
    if not normalize:
        return probs
    raw, self_overlap = probs[:len(pairs)], probs[len(pairs):]
    return raw / self_overlap, self_overlap


def susceptibility(fields, fidelities):
    """chi_F at the midpoints: (1 - F) / dh^2."""
    fields = np.asarray(fields)
    dh = np.diff(fields)
    mids = (fields[:-1] + fields[1:]) / 2
    return mids, (1 - np.asarray(fidelities)) / dh ** 2
