"""Re-run each tier's circuit with the submission's own seeds and record the
measurement evidence for the write-up (keys, top outcomes, shots).

Usage (repo root): .venv/Scripts/python.exe flos_dev/collect_evidence.py
Writes flos_dev/evidence.json. Tier 2 is skipped (its Channel log is the
evidence and it is printed by solve()).
"""
import importlib.util
import json
import math
import os
import sys
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))
from qiskit_aer import AerSimulator  # noqa: E402


def load(tier):
    spec = importlib.util.spec_from_file_location(
        f"t{tier}", ROOT / "submissions" / "Flos_Cousin" / f"tier{tier:02d}" / "solution.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run(mod, qc, shots):
    sim = AerSimulator()
    return sim.run(mod.compile_circuit(qc) if hasattr(mod, "compile_circuit") else qc,
                   shots=shots, seed_simulator=mod.SEED).result().get_counts()


def top(counts, k=5):
    return sorted(counts.items(), key=lambda kv: -kv[1])[:k]


ev = {}
m = load(1)
c = run(m, m.build_circuit(), m.SHOTS)
ev[1] = {"shots": m.SHOTS, "outcomes": c, "s": int(next(iter(c)), 2)}

m = load(3)
from qiskit import transpile  # noqa: E402
sim = AerSimulator()
res = sim.run(transpile([m.dj_circuit(i) for i in range(24)], sim), shots=m.SHOTS,
              seed_simulator=m.SEED).result()
bits = "".join(str(m.key_bit(res.get_counts(i))) for i in range(24))
ev[3] = {"shots_per_oracle": m.SHOTS, "key_bits": bits,
         "all_zero_counts": [res.get_counts(i).get("000000", 0) for i in range(24)]}

m = load(4)
c = run(m, m.build_circuit(), m.SHOTS)
ys = [int(b, 2) for b in c]
ev[4] = {"shots": m.SHOTS, "distinct_y": len(ys), "rank": len(m.gf2_rref(ys, 10)),
         "s": m.nullspace_vector(ys, 10), "ys": sorted(ys)}

m = load(5)
c = run(m, m.build_circuit(), m.SHOTS)
ev[5] = {"shots": m.SHOTS, "iterations": m.grover_iterations(),
         "top": [(int(b, 2), n) for b, n in top(c, 3)]}

m = load(6)
c = run(m, m.build_circuit(), m.SHOTS)
ev[6] = {"shots": m.SHOTS, "iterations": m.grover_iterations(), "distinct": len(c),
         "top": [(int(b, 2), n) for b, n in top(c, 3)]}

m = load(7)
c = run(m, m.build_circuit(), m.SHOTS)
k = int(next(iter(c)), 2)
ev[7] = {"shots": m.SHOTS, "outcomes": c, "k": k, "phi": k / 2 ** 14}

for tier in (8, 9):
    m = load(tier)
    N = m.load_locked(tier)["public_parameters"]["N"]
    t = m.counting_bits(N)
    c = run(m, m.order_finding_circuit(2, N, t), m.SHOTS)
    fr = {b: str(Fraction(int(b, 2), 2 ** t).limit_denominator(N)) for b in c}
    r = m.find_order(2, N, c, t)
    ev[tier] = {"shots": m.SHOTS, "t": t, "distinct": len(c), "r": r,
                "factors": m.factor_from_order(2, r, N),
                "top": [(int(b, 2), n, fr[b]) for b, n in top(c, 6)]}

m = load(10)
_, P = m.public()
t = m.counting_bits(P["order"])
c = run(m, m.build_circuit(), m.SHOTS)
votes = m.candidates(c, P["order"], t)
ev[10] = {"shots": m.SHOTS, "t": t, "distinct": len(c), "votes": votes.most_common(5),
          "a": votes.most_common(1)[0][0]}

out = ROOT / "flos_dev" / "evidence.json"
out.write_text(json.dumps(ev, indent=1, default=str), encoding="utf-8")
print(json.dumps(ev, default=str)[:3000])
