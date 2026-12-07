"""Scan a project tree for export hygiene.

A public checkout has a real .git directory. NUL bytes there are normal.
A NUL byte in a project file is still a failure.
"""

from pathlib import Path
from typing import Optional


def tree_problem(root: Path) -> Optional[str]:
    for path in root.rglob("*"):
        if ".git" in path.parts:
            continue
        if path.is_symlink() or path.name == "__pycache__":
            return "Unexpected link or cache"
        if path.is_file():
            raw = path.read_bytes()
            if b"\0" in raw:
                return "Unexpected NUL"
            try:
                raw.decode("utf-8")
            except UnicodeError:
                return "Invalid UTF-8"
    return None
