import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ["INCOGNITO_DATA"] = tempfile.mkdtemp()  # never your own data
from app import maigretlog  # noqa: E402

maigretlog.online = lambda seconds=8: True  # the tests never ask the internet
# nor the real helpers. Nothing can be at this address, and that is known at once: at a closed port of 127.0.0.1 Windows tries for 2 seconds
os.environ["INCOGNITO_CHECK"] = os.environ["INCOGNITO_LAN"] = "http://255.255.255.255:9"


def pytest_terminal_summary(terminalreporter):
    """On GitHub: what failed, on the page of the run. The log itself is only for those who are signed in."""
    if os.environ.get("GITHUB_ACTIONS") != "true":
        return
    terminalreporter.write_line("")
    for r in (terminalreporter.stats.get("failed", []) + terminalreporter.stats.get("error", []))[:10]:
        text = str(r.longrepr)[-1500:].replace("%", "%25").replace("\r", "").replace("\n", "%0A")
        terminalreporter.write_line(f"::error title={r.nodeid.split('::', 1)[-1].replace('::', ' ').replace(',', ' ')}::{text}")
