# flos_dev: development scripts

Scratch and development scripts used while working the ten tiers, kept for reference. They are not part of the solutions, and they may contain dead ends.

> [!NOTE]
> Unofficial hobbyist work, not judged. See the notice at the top of the [repository README](../README.md).

| File | Purpose |
|---|---|
| `run_tier.py` | Run one tier's `solve()` and print the result (pass the repo root as the first argument) |
| `fill_notebook.py` | Copy a tier's `solution.py` into its `starter.ipynb` (pass the repo root as the first argument) |
| `collect_evidence.py` | Re-run each tier and save the measured outcomes to `evidence.json` |
| `dev_tier05.py`, `compile_test.py` | Grover oracle and compiler experiments |
| `dev_shor.py`, `revsynth.py`, `revsynth2.py` | Modular multiplier synthesis experiments |
| `dev_tsp.py` | Early TSP experiments |
| `checker_reports/` | Reports from running `tools/check_submission.py` locally (not official scores) |
