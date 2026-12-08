> [!IMPORTANT]
> **About this copy: an unofficial hobbyist reference**
>
> - **Not an official entry.** I was not part of the Qiskit Fall Fest 2026 @ Ohio State competition. I worked the problems as a hobbyist, with AI assistance from Claude Code (Anthropic), after the November 13, 2026 deadline. Claude Code helped design, write, test, and document the code, notebooks, and slides; I directed and reviewed the work. I am not affiliated with The Quantum Club at Ohio State, The Ohio State University, or IBM. I did attend the final day presentations.
> - **Reference only.** I share it as an example for others who are learning quantum computing.
> - **No guarantee.** The code, write-ups, and slides may contain errors, including errors introduced with AI assistance. Check anything before you rely on it.
> - **Not judged.** No one reviewed, judged, or scored these solutions. The "checker" results in this repository come from running the challenge's own `tools/check_submission.py` locally.
> - **Spoilers.** This repository contains full solutions, keys, and the decrypted messages for all ten tiers.
> - **Credit.** The cryptography challenge (everything outside the folders listed below) was written by The Quantum Club at Ohio State for Qiskit Fall Fest 2026. I removed most of their original README because its instructions were for event participants. Their full rules are still in [CHALLENGE.md](CHALLENGE.md). The optimization and science challenges were also set by the Fall Fest organizers; their starter notebooks are not included here.
> - **License.** My code is under the [MIT License](LICENSE). My write-up, slides, figures, and notebook text are under [CC BY 4.0](LICENSE-DOCS). The organizers' challenge files are not covered by either license; they remain theirs.
>
> **My work:**
>
> | What | Where |
> |---|---|
> | Ten cryptography solutions and write-up | [`submissions/Flos_Cousin/`](submissions/Flos_Cousin/) ([WRITEUP.md](submissions/Flos_Cousin/WRITEUP.md)) |
> | Traveling salesman (QAOA) notebook | [`optimization/tsp_flos_cousin.ipynb`](optimization/tsp_flos_cousin.ipynb) |
> | Quantum phase transition notebook | [`science/tfim_flos_cousin.ipynb`](science/tfim_flos_cousin.ipynb) |
> | Development scripts and local checker reports | [`flos_dev/`](flos_dev/) |
> | Filled-in tier notebooks | `tier01/starter.ipynb` to `tier10/starter.ipynb` |
>
> **Presentations (PDF):**
> [1. Quantum cryptography, tiers 1 to 10](submissions/Flos_Cousin/slides/01_quantum_cryptography.pdf) |
> [2. Traveling salesman with QAOA](submissions/Flos_Cousin/slides/02_tsp_qaoa.pdf) |
> [3. Finding a quantum phase transition](submissions/Flos_Cousin/slides/03_quantum_phase_transition.pdf)

---

# Qiskit Fall Fest 2026 @ Ohio State: Quantum Cryptography Challenge -- original instructions removed as not applicable to anyone using this repository for learning

## How to clone and run this repository

I used Python 3.14. The pinned packages in `requirements.txt` set the Qiskit version that the tiers expect.

**1. Clone and create a virtual environment.**

```bash
git clone https://github.com/kimmeyh/OSUChallenge2026.git
cd OSUChallenge2026
python -m venv .venv
```

Activate it: `.venv\Scripts\activate` on Windows, or `source .venv/bin/activate` on macOS and Linux.

**2. Install the packages.**

```bash
python -m pip install -r requirements.txt
python -m pip install -r requirements-notebooks.txt
```

The second file is needed only for the TSP and science notebooks. With [uv](https://docs.astral.sh/uv/), use `uv venv` and `uv pip install -r <file>` instead.

**3. Check the setup.**

```bash
python tools/check_setup.py
```

**4. Run the work.** Run all commands from the repository root.

| To do this | Run |
|---|---|
| Solve one tier and check its answer | `python flos_dev/run_tier.py . 1` (the last number is the tier) |
| Check all ten tiers locally | `python tools/check_submission.py submissions/Flos_Cousin` |
| Show only the gate metrics | `python tools/check_submission.py submissions/Flos_Cousin --metrics-only` |
| Open the notebooks | `jupyter notebook`, then open a `tier*/starter.ipynb`, `optimization/tsp_flos_cousin.ipynb`, or `science/tfim_flos_cousin.ipynb` |

The tier notebooks expect to run from their own tier folder; Jupyter does this when you open them from the file list. The notebooks are saved with their outputs, so you can read the results without running them. A full run of the science notebook took about 80 minutes on my PC.

## Original rules as FYI

The full rules are in [CHALLENGE.md](CHALLENGE.md).

## Original list of Resources

- [references/](references/README.md): papers and notes.
- [Qiskit documentation](https://docs.quantum.ibm.com/)
