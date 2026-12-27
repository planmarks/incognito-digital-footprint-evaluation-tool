import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ["INCOGNITO_DATA"] = tempfile.mkdtemp()  # never your own data
from app import maigretlog  # noqa: E402

maigretlog.online = lambda seconds=8: True  # the tests never ask the internet
os.environ["INCOGNITO_CHECK"] = os.environ["INCOGNITO_LAN"] = "http://127.0.0.1:9"  # nor the real helpers
