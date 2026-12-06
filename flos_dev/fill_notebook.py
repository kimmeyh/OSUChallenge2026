"""Copy a confirmed solution.py into its tier's starter.ipynb.

Usage: python fill_notebook.py <repo_root> <tier> [team]

Keeps the notebook's title and setup cells, then adds: the solution's
explanation, its code, a circuit cell (diagram plus scored-style metrics), and
a run-and-check cell. Run the notebook afterwards to store outputs.
"""
import ast
import json
import sys
from pathlib import Path

root, tier = Path(sys.argv[1]), int(sys.argv[2])
team = sys.argv[3] if len(sys.argv) > 3 else "Flos_Cousin"
sol_path = root / "submissions" / team / f"tier{tier:02d}" / "solution.py"
nb_path = root / f"tier{tier:02d}" / "starter.ipynb"

source = sol_path.read_text(encoding="utf-8")
tree = ast.parse(source)
doc = ast.get_docstring(tree) or ""
doc = doc.split("The checker runs this file")[0].strip()
lines = source.splitlines()
start = tree.body[1].lineno - 1 if doc else 0          # skip the module docstring
end = len(lines)
for node in tree.body:                                  # drop the __main__ block
    if isinstance(node, ast.If) and "__name__" in ast.unparse(node.test):
        end = node.lineno - 1
code = "\n".join(lines[start:end]).strip() + "\n"


def cell(kind, text, cell_id):
    c = {"cell_type": kind, "id": cell_id, "metadata": {}, "source": text.splitlines(keepends=True)}
    if kind == "code":
        c["execution_count"] = None
        c["outputs"] = []
    return c


nb = json.loads(nb_path.read_text(encoding="utf-8"))
head = nb["cells"][:2]                                  # title and setup cells
rel = f"submissions/{team}/tier{tier:02d}/solution.py"
nb["cells"] = head + [
    cell("markdown", f"## Solution\n\nThis mirrors [`{rel}`](../{rel}). "
                     "The checker scores the `.py` file; this notebook is for study.\n\n" + doc,
         "sol-md"),
    cell("code", code, "sol-code"),
    cell("markdown", "## Circuit\n\nThe diagram shows the main circuit. The metrics use the "
                     "official scoring settings in `tools/scoring_config.yaml` "
                     "(basis `rz, sx, x, cx`, optimization level 1).", "circ-md"),
    cell("code",
         "import yaml\n"
         "cfg = yaml.safe_load(open('../tools/scoring_config.yaml'))\n"
         "qc = build_circuit()\n"
         "compiled = transpile(qc, basis_gates=cfg['basis_gates'], optimization_level=cfg['optimization_level'],\n"
         "                     seed_transpiler=cfg['seed_transpiler'])\n"
         "ops = {k: v for k, v in compiled.count_ops().items() if k not in ('measure', 'barrier', 'reset')}\n"
         "print('qubits:', qc.num_qubits, '| transpiled ops:', ops)\n"
         "print('two-qubit gates:', ops.get('cx', 0), '| depth:', compiled.depth(), '| total gates:', sum(ops.values()))\n"
         "qc.draw('mpl', fold=40) if len(qc.data) < 400 else print('circuit too large to draw')",
         "circ-code"),
    cell("markdown", "## Run and check\n\n`solve()` runs the circuit on Aer, recovers the key, "
                     "decrypts, and the last line compares the hash with `hashes.txt`.", "check-md"),
    cell("code", f"plaintext = solve()\nprint(plaintext)\ncheck({tier}, plaintext)", "check-code"),
]
if "transpile" not in code:                 # metrics cell needs transpile
    nb["cells"][3]["source"].insert(0, "from qiskit import transpile\n")
nb_path.write_text(json.dumps(nb, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
print(f"wrote {nb_path}")
