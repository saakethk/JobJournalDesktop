"""Entry point for running and packaging Job Journal."""

# from __future__ import annotations

# from pathlib import Path
# import sys

# # Ensure repo root is importable when invoked as `python src/main.py`.
# if __package__ in (None, ""):
#     sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from .application.app import run


if __name__ == "__main__":
    run()
