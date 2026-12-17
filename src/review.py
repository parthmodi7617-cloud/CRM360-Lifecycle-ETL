"""Run the assignment acceptance checks in one command."""

import subprocess
import sys
from src.pipeline import ROOT

if __name__ == "__main__":
    for args in (
        ["-m", "pytest", "-q"],
        ["-m", "src.pipeline", "--reference-date", "2026-11-16"],
        ["-m", "src.verify"],
    ):
        subprocess.run([sys.executable, *args], cwd=ROOT, check=True)
