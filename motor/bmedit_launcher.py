"""Entry point that works with `python -I` (isolated mode ignores PYTHONPATH and the current directory)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bmedit.launcher import main  # noqa: E402

sys.exit(main())
