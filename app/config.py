"""Where things live."""
import os
import tempfile
from pathlib import Path

# your details, results, the password vault and the sign-in: one folder that only Incognito's own user can open
STATE = Path(os.environ.get("INCOGNITO_DATA", "/var/lib/incognito"))


def atomic_write(path: Path, text: str, mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
