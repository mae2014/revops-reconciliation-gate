"""The committed datasets must be exactly what the generators produce.

This guards two things: the generators are deterministic, and nobody edited a CSV or a label by
hand. A refactoring of a generator that changes even one byte of output fails here.
"""

from __future__ import annotations

import filecmp
import subprocess
import sys
from pathlib import Path

import pytest

from .conftest import ROOT


@pytest.mark.parametrize(
    ("script", "committed"),
    [("tools/generate_sample_data.py", "sample_data"), ("tools/generate_blind_test.py", "blind_test_data")],
)
def test_generator_reproduces_committed_dataset_byte_for_byte(tmp_path: Path, script: str, committed: str) -> None:
    out = tmp_path / committed
    subprocess.run([sys.executable, str(ROOT / script), str(out)], check=True, capture_output=True)  # noqa: S603
    names = sorted(p.name for p in (ROOT / committed).iterdir() if p.is_file())
    assert names == sorted(p.name for p in out.iterdir())
    _, mismatch, errors = filecmp.cmpfiles(ROOT / committed, out, names, shallow=False)
    assert mismatch == []
    assert errors == []
