"""Run one team solution from the repo root and check its hash.

Usage: python run_tier.py <repo_root> <tier_number> [team]
"""
import importlib.util
import os
import sys
import time

root, tier = sys.argv[1], int(sys.argv[2])
team = sys.argv[3] if len(sys.argv) > 3 else "Flos_Cousin"
os.chdir(root)
sys.path.insert(0, root)
from common import check  # noqa: E402

path = os.path.join(root, "submissions", team, f"tier{tier:02d}", "solution.py")
spec = importlib.util.spec_from_file_location("sol", path)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
t = time.perf_counter()
answer = mod.solve()
print(f"solve() took {time.perf_counter() - t:.1f}s")
print(repr(answer))
check(tier, answer)
