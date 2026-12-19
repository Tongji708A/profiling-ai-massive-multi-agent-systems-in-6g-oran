# SPDX-License-Identifier: Apache-2.0
"""Source-tree command. Installed users can run python -m afs_split instead."""
import os
from pathlib import Path
import sys

src = str(Path(__file__).resolve().parent / "src")
sys.path.insert(0, src)
os.environ["PYTHONPATH"] = src
from afs_split.__main__ import main

if __name__ == "__main__":
    raise SystemExit(main())
