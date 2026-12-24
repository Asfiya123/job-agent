import os
from contextvars import ContextVar

# Each visitor session sets its own folder (see app.py). Default is the local data folder.
_dir = ContextVar("workspace_dir", default="data")


def set_dir(path: str) -> None:
    os.makedirs(path, exist_ok=True)
    _dir.set(path)


def p(name: str) -> str:
    """Path of a file inside the current visitor's workspace."""
    return os.path.join(_dir.get(), name)