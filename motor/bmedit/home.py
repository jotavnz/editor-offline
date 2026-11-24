"""Local per-user data folder of the engine (settings, speed log, library, workspaces). Never inside git.
`BMEDIT_HOME` overrides it (tests, portable installs); default is %LOCALAPPDATA%/bmedit."""
from __future__ import annotations

import os
from pathlib import Path


def home_dir() -> Path:
    h = os.environ.get("BMEDIT_HOME")
    if h:
        p = Path(h)
    else:
        base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".local", "share")
        p = Path(base) / "bmedit"
    if not p.is_absolute():
        raise ValueError("BMEDIT_HOME debe ser una ruta absoluta")
    return p
