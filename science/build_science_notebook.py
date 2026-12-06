"""Build tfim_flos_cousin.ipynb (run with .venv-open; then execute with nbconvert)."""
import json
from pathlib import Path

cells = []


def md(text):
    cells.append({"cell_type": "markdown", "metadata": {}, "source": text.strip("\n").splitlines(keepends=True)})


def code(text):
    cells.append({"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [],
                  "source": text.strip("\n").splitlines(keepends=True)})


md(r"""
# Finding a quantum phase transition without knowing what to look for

**Team Flo's Cousin, Quantum Computing for Science track**

> **Note:** unofficial hobbyist work, done after the challenge closed with AI assistance from Claude Code.
> It was not submitted or judged, and it may contain errors. See the repository README.

**Bottom line.** We locate the quantum critical point of a magnetic spin chain using only overlaps
between neighbouring ground states, measured with a quantum circuit. No order parameter is needed.
On a noiseless simulator, the measured peak lands within one field step (0.05) of exact
diagonalization, and the peak drifts toward the known critical field as the chain grows. With realistic
hardware noise, a simple correction removes the bias, but the number of shots needed grows sharply.
We measure by how much.

## The scientific question

The **transverse-field Ising model** (TFIM) is the textbook quantum phase transition:

$$H = -J\sum_i Z_i Z_{i+1} - h\sum_i X_i .$$

At small field h the spins align (a ferromagnet). At large h they all point along the field
(a paramagnet). In an infinite chain the switch happens sharply at **h = J**, driven by quantum
fluctuations, not temperature.

**It is a real material.** Cobalt niobate, CoNb$_2$O$_6$, is a chain magnet described by this model.
Coldea *et al.* (*Science* 327, 177, 2010) tuned it through the critical point with a ~5.5 T transverse
field and saw the predicted E$_8$ excitation spectrum.

**Why the probe matters.** For the TFIM we know the order parameter (the magnetization). For many
models of current interest (frustrated magnets, spin liquids, models with topological order) we do not
know what to measure. The **fidelity** F = |&lt;psi(h)|psi(h+dh)&gt;|^2 between neighbouring ground
states needs no such knowledge: the ground state changes fastest at a transition, so the
**fidelity susceptibility** chi_F = (1 - F)/dh^2 peaks there (Zanardi & Paunkovic, *PRE* 74, 031123,
2006; Gu, *IJMPB* 24, 4371, 2010).

**The quantum part.** A quantum computer can prepare each ground state with a circuit and measure the
overlap of two such states directly, with a compute-uncompute circuit: run U(h), then U(h+dh) in
reverse, and count how often all qubits return to the start. A classical computer has to store 2^N
amplitudes to do the same.
""")

code(r"""
import time
import numpy as np
import matplotlib.pyplot as plt
from qiskit import transpile
from qiskit_aer.noise import NoiseModel, depolarizing_error
import tfim_vqe as M
""")

md(r"""
## 1. The circuit

**Ansatz: Hamiltonian Variational Ansatz** (Ho & Hsieh, *SciPost Phys.* 6, 029, 2019; Wiersema *et al.*,
*PRX Quantum* 1, 020319, 2020). Start in |+>^N, the exact ground state at very large h, then apply L
layers of exp(-i gamma sum ZZ) and exp(-i beta sum X): the two parts of H itself. Every gate commutes with
the spin-flip symmetry prod X, so the state stays in the symmetry sector of the true ground state.

**Classical optimizer:** L-BFGS-B with exact gradients. The optimizer needs thousands of energy
evaluations, so it uses a fast exact simulation of this circuit (each layer is a diagonal phase, or a
diagonal phase between Walsh-Hadamard transforms) with adjoint gradients. We check it against Qiskit's
simulation of the real circuit. All **measured** quantities below come from circuits run on Aer.
""")

code(r"""
for n in (4, 6, 8):
    print(f"N = {n}: fast simulator vs Qiskit Statevector, largest amplitude difference "
          f"{M.TFIMVQE(n).check_simulator():.1e}")
v = M.TFIMVQE(6)
theta = np.random.default_rng(3).uniform(-1, 1, 2 * v.layers)
e, g = v.energy_and_grad(theta, 0.7)
fd = [(v.energy(theta + 1e-6 * np.eye(len(theta))[k], 0.7) - v.energy(theta - 1e-6 * np.eye(len(theta))[k], 0.7)) / 2e-6
      for k in range(len(theta))]
print(f"adjoint gradient vs finite differences: largest difference {np.max(np.abs(g - fd)):.1e}")
print("One layer of the ansatz on 4 spins:")
print(M.hva_circuit(4, 1)[0].draw(fold=120))
""")

md(r"""
## 2. A trap: right energy, wrong state

How many layers L do we need? We check against **exact diagonalization** in the same symmetry sector.
The table shows that the energy can look fine while the state is wrong. With L = N layers, the energy
error at h = 0.3 is 3%, but the state infidelity is 7%. The fidelity probe divides (1 - F) by
dh^2 = 0.0025, so a state error of about 0.1% can blur or shift the peak. With **L = 1.5 N** the N = 6 states are exact to about
1e-9 at every field. For N = 8 the worst state error is still 7e-4 (Section 3); more layers or restarts
would lower it.
""")

code(r"""
from scipy.optimize import minimize
n = 6
print(f"{'layers':>6} | {'h':>4} | {'energy error':>12} | {'state infidelity':>16}")
for L in (3, 6, 9):
    v = M.TFIMVQE(n, layers=L)
    rng = np.random.default_rng(0)
    for h in (0.3, 1.0):
        e0, psi = M.exact_ground(n, h)
        best = min((minimize(v.energy_and_grad, rng.normal(0, 0.3, 2 * L), args=(h,), jac=True,
                             method="L-BFGS-B", options={"gtol": 1e-10, "ftol": 1e-14, "maxiter": 5000})
                    for _ in range(6)), key=lambda r: r.fun)
        inf = 1 - abs(np.vdot(psi, v.state(best.x))) ** 2
        print(f"{L:>6} | {h:>4} | {abs(best.fun - e0) / abs(e0):12.1e} | {inf:16.1e}")
""")

md(r"""
## 3. Ground states across the transition

For N = 6 and 8 spins we sweep h from 0.2 to 1.6 in steps of 0.05 with L = 1.5 N layers. Each field
starts from its neighbour's angles (the state changes smoothly), plus random restarts. We sweep down and
up and keep the lower energy. Every point is checked against exact diagonalization.
""")

code(r"""
FIELDS = np.round(np.arange(0.2, 1.61, 0.05), 3)
SIZES = (6, 8)
runs = {}
for n in SIZES:
    t0 = time.time()
    v = M.TFIMVQE(n)
    res = v.sweep(FIELDS)
    exact = [M.exact_ground(n, h) for h in FIELDS]
    e_err = [abs(res[h][1] - e0) / abs(e0) for h, (e0, _) in zip(FIELDS, exact)]
    infid = [1 - abs(np.vdot(psi, v.state(res[h][0]))) ** 2 for h, (_, psi) in zip(FIELDS, exact)]
    exact_F = [abs(np.vdot(a[1], b[1])) ** 2 for a, b in zip(exact[:-1], exact[1:])]
    runs[n] = dict(vqe=v, thetas=[res[h][0] for h in FIELDS], exact_F=exact_F)
    print(f"N = {n}: {v.layers} layers, {2 * v.layers} angles; largest energy error {max(e_err):.1e}, "
          f"largest state infidelity {max(infid):.1e}  ({time.time() - t0:.0f}s)")
""")

md(r"""
## 4. The probe, measured on a quantum circuit

For each pair of neighbouring fields we run the compute-uncompute circuit on Aer with 200,000 shots and
count the all-zero outcomes. That count is the fidelity. Shot noise on 1 - F is about 1.4e-4, against a
signal of about 4e-3.
""")

code(r"""
mids = (FIELDS[:-1] + FIELDS[1:]) / 2
for n in SIZES:
    r = runs[n]
    t0 = time.time()
    r["F"] = M.measured_fidelities(r["vqe"], r["thetas"], shots=200_000)
    _, r["chi"] = M.susceptibility(FIELDS, r["F"])
    _, r["chi_exact"] = M.susceptibility(FIELDS, r["exact_F"])
    print(f"N = {n}: peak measured at h = {mids[np.argmax(r['chi'])]:.3f} (chi_F = {r['chi'].max():.2f}); "
          f"exact peak at h = {mids[np.argmax(r['chi_exact'])]:.3f} (chi_F = {r['chi_exact'].max():.2f})"
          f"  ({time.time() - t0:.0f}s)")

oc = M.overlap_circuit(runs[8]["vqe"], runs[8]["thetas"][10], runs[8]["thetas"][11])
c = transpile(oc, basis_gates=["rz", "sx", "x", "cx"], optimization_level=1)
print(f"one N = 8 overlap circuit: {oc.num_qubits} qubits, {c.count_ops().get('cx', 0)} CX, depth {c.depth()}")
""")

md(r"""
## 5. Finite size: the peak moves toward h = 1

Small chains have a rounded, shifted transition. Exact diagonalization (classical, for reference) gives
the peak for N = 4 to 14. It moves toward the infinite-chain value h = 1 as N grows. Our measured N = 6
and 8 peaks land within one field step (0.05) of the exact ones. Near its top the curve is flat, so
shot noise (and, for N = 8, the 7e-4 state error) can move the highest point by one step. The one clear outlier, N = 8 at h = 0.225, is at the low-field end, where Section 2 shows the
state error is largest (likely because the small-h ground state is close to a cat state, which a shallow
circuit starting from |+>^N reaches last).
""")

code(r"""
def exact_peak(n, fields=np.round(np.arange(0.3, 1.31, 0.01), 3)):
    states = [M.exact_ground(n, h)[1] for h in fields]
    F = [abs(np.vdot(a, b)) ** 2 for a, b in zip(states[:-1], states[1:])]
    m, chi = M.susceptibility(fields, F)
    return m[np.argmax(chi)], chi.max()

peaks = {}
for n in (4, 6, 8, 10, 12, 14):
    peaks[n] = exact_peak(n)
    print(f"N = {n:2d}: exact chi_F peak at h = {peaks[n][0]:.3f}, height {peaks[n][1]:.2f}")
ns = np.array(sorted(peaks)); hp = np.array([peaks[n][0] for n in ns])
slope, intercept = np.polyfit(1 / ns[-3:], hp[-3:], 1)
print(f"linear fit in 1/N (N = 10 to 14) extrapolates to h_c = {intercept:.3f} as N -> infinity (exact: 1)")
""")

code(r"""
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4))
colors = {6: "#86b6ef", 8: "#2a78d6"}
for n in SIZES:
    ax1.plot(mids, runs[n]["chi_exact"], color=colors[n], lw=1.5, label=f"N = {n}, exact")
    ax1.plot(mids, runs[n]["chi"], "o", color=colors[n], ms=4, label=f"N = {n}, measured on circuit")
ax1.axvline(1.0, color="#eb6834", ls="--", lw=1)
ax1.text(1.02, ax1.get_ylim()[1] * 0.9, "infinite chain\nh_c = 1", color="#eb6834", fontsize=8)
ax1.set_xlabel("transverse field h / J"); ax1.set_ylabel("fidelity susceptibility chi_F")
ax1.set_title("The probe peaks at the transition"); ax1.legend(frameon=False, fontsize=8)

ax2.plot(1 / ns, hp, "s-", color="#888", label="exact diagonalization")
for n in SIZES:
    ax2.plot(1 / n, mids[np.argmax(runs[n]["chi"])], "o", color=colors[n], ms=8, label=f"measured, N = {n}")
xx = np.linspace(0, 1 / ns[-3], 20)
ax2.plot(xx, intercept + slope * xx, ":", color="#888")
ax2.axhline(1.0, color="#eb6834", ls="--", lw=1)
ax2.set_xlabel("1 / N"); ax2.set_ylabel("peak position h*"); ax2.set_xlim(0, 0.27)
ax2.set_title("Peak drifts to h_c = 1 as the chain grows"); ax2.legend(frameon=False, fontsize=8)
plt.tight_layout()
plt.savefig("tfim_fidelity_probe.png", dpi=150)
plt.show()
""")

md(r"""
## 6. Hardware noise

We repeat N = 6 with a depolarizing noise model: 1e-4 per one-qubit gate and 1e-3 per CX, about the
level of good current hardware. As a simple mitigation, we also run each "self-overlap" circuit,
U(h) followed by U(h) in reverse, whose ideal answer is exactly 1, and divide by it. Both circuits are
compiled without gate cancellation, so the noise matches.
""")

code(r"""
noise = NoiseModel()
noise.add_all_qubit_quantum_error(depolarizing_error(1e-4, 1), ["rz", "sx", "x"])
noise.add_all_qubit_quantum_error(depolarizing_error(1e-3, 2), ["cx"])
r = runs[6]
t0 = time.time()
Fn, self_overlap = M.measured_fidelities(r["vqe"], r["thetas"], shots=50_000, noise_model=noise,
                                         normalize=True, method="density_matrix")
raw = Fn * self_overlap
_, chi_raw = M.susceptibility(FIELDS, raw)
_, chi_norm = M.susceptibility(FIELDS, Fn)
signal = 1 - np.array(r["exact_F"])
print(f"self-overlap (ideal 1): {self_overlap.min():.3f} to {self_overlap.max():.3f}")
print(f"signal 1 - F (exact): {signal.min():.1e} to {signal.max():.1e}")
print(f"residual error after normalizing: {np.max(np.abs((1 - Fn) - signal)):.1e}")
print(f"peak: raw h = {mids[np.argmax(chi_raw)]:.3f}, normalized h = {mids[np.argmax(chi_norm)]:.3f}, "
      f"exact h = {mids[np.argmax(r['chi_exact'])]:.3f}  ({time.time() - t0:.0f}s)")
""")

md(r"""
**What this shows.** Noise removes about 18% of each overlap, while the signal 1 - F is under 0.5%.
Dividing by the self-overlap removes the bias: over 8 repeated runs (`noise_seed_check.py`), the mean
error in 1 - F stays at most about 1.1e-3. What is left is **shot noise**, made larger because the raw counts
drop. The single run above found the right peak, but repeats show that this was partly luck:

| CX error | Peak position over 4 shot seeds (exact 0.625) | Correlation with exact chi_F | rms error in 1 - F |
|---|---|---|---|
| 1e-3 (good current hardware) | 0.625, 0.575, 0.375, 0.525 | 0.17 to 0.53 | 3.3e-3 |
| 1e-4 | 0.625, 0.725, 0.575, 0.625 | 0.77 to 0.89 | 1.0e-3 |

To resolve a signal of about 4e-3 we need an error of about 4e-4, so at a CX error of 1e-3 the shots
must rise by (3.3e-3 / 4e-4)^2, about 70 times, to roughly 3.5 million per circuit. Larger field steps
(the signal grows as dh^2) or lower gate error reduce that cost. This is the practical near-term limit:
the mitigation works, and the shot budget is the bottleneck.

## 7. If this worked at scale

| | This notebook | Useful scale |
|---|---|---|
| Spins | 6 to 8 (exact diagonalization is easy) | 50+ in 2D, where exact methods fail and tensor networks struggle |
| Model | TFIM, order parameter known | Frustrated or topological models, order parameter unknown |
| Circuit | 336 CX per overlap (N = 8) | Thousands of CX: needs error rates near 1e-4 or error correction |
| Output | Critical field to one grid step (0.05) | Phase diagrams of candidate materials |

**What scientists would do with it:** scan a model's parameters, find where the ground state changes
fastest, and so map the phase diagram of a material **without first guessing the order parameter**.
That is the step that is hard for frustrated quantum magnets, where classical methods hit the sign
problem or entanglement limits.

**Limits we found:** (1) the ansatz must be deep enough that the state, not just the energy, is right;
(2) the preparation still needs a classical optimizer, whose cost grows with system size; (3) noise multiplies the shots needed, as Section 6 shows.

References: Coldea *et al.*, *Science* 327, 177 (2010); Zanardi & Paunkovic, *PRE* 74, 031123 (2006);
Gu, *IJMPB* 24, 4371 (2010); Ho & Hsieh, *SciPost Phys.* 6, 029 (2019); Wiersema *et al.*,
*PRX Quantum* 1, 020319 (2020); Pfeuty, *Ann. Phys.* 57, 79 (1970).
""")

nb = {"cells": cells, "metadata": {"kernelspec": {"display_name": "Python 3.14 (.venv-open)", "language": "python",
                                                  "name": "qff-open"}, "language_info": {"name": "python"}},
      "nbformat": 4, "nbformat_minor": 5}
for i, c in enumerate(nb["cells"]):
    c["id"] = f"cell-{i}"
Path(__file__).with_name("tfim_flos_cousin.ipynb").write_text(json.dumps(nb, indent=1) + "\n", encoding="utf-8")
print("wrote tfim_flos_cousin.ipynb")
