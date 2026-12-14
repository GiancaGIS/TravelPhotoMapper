"""Fast offline check for source launchers after a dependency upgrade."""
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
import re
import subprocess
import sys


def ready():
    if sys.version_info < (3, 11):
        return False
    try:
        for line in (Path(__file__).resolve().parents[1] / "requirements.txt").read_text().splitlines():
            if not line.strip() or line.startswith("#"):
                continue
            spec = re.fullmatch(r"([\w.-]+)>=([\d.]+),<([\d.]+)", line)
            if not spec:
                return False
            name, minimum, upper = spec.groups()
            current = version(name)
            if not re.fullmatch(r"\d+(?:\.\d+)*", current):
                return False
            lower, installed, limit = (tuple(map(int, v.split("."))) for v in (minimum, current, upper))
            if not lower <= installed < limit:
                return False
        import travel_photo_mapper.app_info
        from PySide6 import QtWebEngineWidgets
        return True
    except (PackageNotFoundError, ImportError):
        return False


if __name__ == "__main__":
    if sys.argv[1:] == ["--repair-qt"] and not ready():
        # PySide6 releases before 6.12 shared files across multiple wheels.
        # Removing the old meta package can delete the new __init__.py.
        subprocess.run([sys.executable, "-m", "pip", "install", "--no-deps", "--force-reinstall",
                        "PySide6-Essentials==" + version("PySide6")], check=True)
    sys.exit(0 if ready() else 1)
