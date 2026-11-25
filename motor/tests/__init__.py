"""Test package setup. Runs once, before any test module is imported (unittest discover -s tests -t .).

The speed log ("Medido en esta PC") must only hold real runs. Every test, and every engine subprocess a test starts
(they inherit os.environ), writes to a throwaway log instead of %LOCALAPPDATA%/bmedit/speed-log.jsonl.
`REAL_SPEED_LOG_FINGERPRINT` lets test_zz_speed_log_isolation prove the real file was not touched by the run."""
import hashlib
import os
import tempfile
from pathlib import Path


def _fingerprint(p: Path):
    try:
        st = p.stat()
    except OSError:
        return None
    return (st.st_size, st.st_mtime_ns, hashlib.sha256(p.read_bytes()).hexdigest())


REAL_SPEED_LOG = Path(os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".local", "share")) / "bmedit" / "speed-log.jsonl"
REAL_SPEED_LOG_FINGERPRINT = _fingerprint(REAL_SPEED_LOG)
TEST_SPEED_LOG = Path(tempfile.mkdtemp(prefix="bmedit-speedlog-")) / "speed-log.jsonl"
os.environ["BMEDIT_SPEED_LOG"] = str(TEST_SPEED_LOG)
