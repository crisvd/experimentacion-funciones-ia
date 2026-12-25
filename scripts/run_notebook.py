"""Execute notebooks/walkthrough.ipynb headless (nbclient).

    python scripts/run_notebook.py --write   execute and store the outputs in the notebook
    python scripts/run_notebook.py --check   execute and compare every text output with the stored ones

Fails on any error in any cell. Outputs are compared as text; execution counts and timing
metadata are ignored.
"""
import sys
from pathlib import Path

import nbformat
from nbclient import NotebookClient

ROOT = Path(__file__).resolve().parent.parent
NB = ROOT / "notebooks" / "walkthrough.ipynb"


def text_outputs(nb):
    res = []
    for c in nb.cells:
        if c.cell_type == "code":
            res.append("".join(o.get("text", "") for o in c.get("outputs", []) if o.output_type == "stream"))
    return res


def execute(path):
    nb = nbformat.read(path, as_version=4)
    NotebookClient(nb, timeout=600, kernel_name="python3",
                   resources={"metadata": {"path": str(ROOT)}}).execute()
    return nb


def main(argv):
    mode = argv[0] if argv else "--check"
    fresh = execute(NB)
    for c in fresh.cells:                                   # no cell may show an error
        for o in c.get("outputs", []):
            assert o.output_type != "error", o
    if mode == "--write":
        nbformat.write(fresh, NB)
        print("executed and stored", NB.relative_to(ROOT))
        return 0
    stored = text_outputs(nbformat.read(NB, as_version=4))
    now = text_outputs(fresh)
    if stored != now:
        for i, (a, b) in enumerate(zip(stored, now)):
            if a != b:
                print(f"cell {i} differs:\n--- stored\n{a}\n--- fresh\n{b}")
        return 1
    print(f"notebook reproduces ({len(now)} code cells, all outputs identical)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
