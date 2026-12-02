"""Install missing packages on first run (same approach as ucd-core-financials)."""
import importlib
import subprocess
import sys

IMPORT_NAME = {"PyYAML": "yaml", "scikit-learn": "sklearn", "python-pptx": "pptx"}


def ensure(packages):
    missing = []
    for spec in packages:
        name = spec.split(">=")[0].split("==")[0].strip()
        try:
            importlib.import_module(IMPORT_NAME.get(name, name))
        except ImportError:
            missing.append(spec)
    if not missing:
        return
    for extra in (["--user"], ["--break-system-packages"], []):
        if subprocess.call([sys.executable, "-m", "pip", "install", "-q", *extra, *missing]) == 0:
            return
    raise SystemExit("Could not install: " + ", ".join(missing))
