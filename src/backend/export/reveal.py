"""Cross-platform helper for revealing exported files in the OS file browser."""

from __future__ import annotations

from pathlib import Path
import subprocess
import sys


def reveal_in_finder(path: Path) -> None:
    target = Path(path).resolve()
    if sys.platform == "darwin":
        subprocess.Popen(["open", "-R", str(target)])
    elif sys.platform.startswith("win"):
        subprocess.Popen(["explorer", "/select,", str(target)])
    else:
        subprocess.Popen(["xdg-open", str(target.parent)])
