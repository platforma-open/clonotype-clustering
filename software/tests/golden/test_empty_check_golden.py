"""Golden tests for emptyCheck.py, run through its CLI as empty-check.tpl.tengo runs it.

Deselected by default. Run by hand from `software/`:
    uv run --with pandas==2.2.3 python -m pytest -m golden tests/golden

`empty_check/expected.json` holds the stdout, exit code, error line and isFileEmpty.txt content
recorded from the full-table read (commit 92a4590). Re-record with:
    uv run --with pandas==2.2.3 python tests/golden/test_empty_check_golden.py --record
"""

from __future__ import annotations

import json
import random
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

HERE = Path(__file__).parent
CASES_DIR = HERE / "empty_check"
EXPECTED = CASES_DIR / "expected.json"
SCRIPT = HERE.parent.parent / "src" / "emptyCheck.py"

LARGE_ROWS = 100_000
LARGE_SEQ_LEN = 300

# A malformed row after the first one failed the full-table read; a one-row read never reaches it.
# The table builder never writes such a row.
DIVERGES = {
    "malformed_second_row": {
        "exit_code": 0,
        "stdout": "Input table is not empty.\n",
        "error": None,
        "output": "notEmpty",
    },
}


def write_large(path: Path) -> None:
    rng = random.Random(0)
    with path.open("w") as f:
        f.write("clonotypeKey\tsequence_0\n")
        for i in range(LARGE_ROWS):
            f.write(f"k{i}\t{''.join(rng.choices('ACGT', k=LARGE_SEQ_LEN))}\n")


def case_names() -> list[str]:
    return sorted(p.stem for p in CASES_DIR.glob("*.tsv")) + ["large"]


def run_case(name: str, work: Path) -> dict:
    if name == "large":
        input_path = work / "sequences.tsv"
        write_large(input_path)
    else:
        input_path = CASES_DIR / f"{name}.tsv"
    out_dir = work / "out"
    out_dir.mkdir()
    proc = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--output-dir",
            str(out_dir),
            "--input",
            str(input_path),
            "--input-separator",
            "\t",
        ],
        capture_output=True,
        text=True,
    )
    out_file = out_dir / "isFileEmpty.txt"
    stderr_lines = proc.stderr.strip().splitlines()
    return {
        "exit_code": proc.returncode,
        "stdout": proc.stdout,
        "error": stderr_lines[-1] if proc.returncode != 0 and stderr_lines else None,
        "output": out_file.read_text() if out_file.exists() else None,
    }


@pytest.mark.golden
@pytest.mark.parametrize("name", case_names())
def test_empty_check_matches_recording(name: str, tmp_path: Path) -> None:
    expected = json.loads(EXPECTED.read_text())[name]
    assert run_case(name, tmp_path) == DIVERGES.get(name, expected)


def record() -> None:
    results = {}
    for name in case_names():
        with tempfile.TemporaryDirectory() as work:
            results[name] = run_case(name, Path(work))
    EXPECTED.write_text(json.dumps(results, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    if sys.argv[1:] == ["--record"]:
        record()
    else:
        sys.exit("usage: test_empty_check_golden.py --record")
