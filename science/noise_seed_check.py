"""Repeat the Section 6 noisy measurement with 4 shot seeds and 2 noise levels (N = 6).

Run with .venv-open from this folder; takes about 25 minutes (mostly the VQE sweep).
Result (2026-11-19), 50,000 shots, self-overlap normalized:
  CX error 1e-3: peaks 0.625, 0.575, 0.375, 0.525; corr with exact chi_F 0.17 to 0.53; rms error in 1-F 3.3e-3
  CX error 1e-4: peaks 0.625, 0.725, 0.575, 0.625; corr with exact chi_F 0.77 to 0.89; rms error in 1-F 1.0e-3
  Mean error in 1-F is at most about 1.1e-3 in every run: normalizing removes the bias, and shot noise is what is left.
"""
import numpy as np
import tfim_vqe as M
from qiskit_aer.noise import NoiseModel, depolarizing_error

F = np.round(np.arange(0.2, 1.61, 0.05), 3)
mids = (F[:-1] + F[1:]) / 2
v = M.TFIMVQE(6)
res = v.sweep(F)
th = [res[h][0] for h in F]
ex = [M.exact_ground(6, h)[1] for h in F]
exF = np.array([abs(np.vdot(a, b)) ** 2 for a, b in zip(ex[:-1], ex[1:])])
_, cex = M.susceptibility(F, exF)
for p2 in (1e-3, 1e-4):
    nm = NoiseModel()
    nm.add_all_qubit_quantum_error(depolarizing_error(p2 / 10, 1), ["rz", "sx", "x"])
    nm.add_all_qubit_quantum_error(depolarizing_error(p2, 2), ["cx"])
    for seed in range(4):
        Fn, _ = M.measured_fidelities(v, th, shots=50_000, noise_model=nm, normalize=True,
                                      method="density_matrix", seed=seed)
        _, c = M.susceptibility(F, Fn)
        err = (1 - Fn) - (1 - exF)
        print(f"CX error {p2}: seed {seed}: peak {mids[np.argmax(c)]:.3f}, corr {np.corrcoef(c, cex)[0, 1]:.2f}, "
              f"mean error {err.mean():.1e}, rms {np.sqrt(np.mean(err ** 2)):.1e}")
