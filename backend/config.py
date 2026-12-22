"""Central paths. All relative to the project folder (portable); override with env vars if needed."""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Optional <project>/.env file (KEY=VALUE per line). Real environment variables win over the file.
_env = os.path.join(ROOT, ".env")
if os.path.isfile(_env):
    for _line in open(_env, encoding="utf-8-sig"):
        _line = _line.strip()
        if _line and not _line.startswith("#") and "=" in _line:
            _k, _v = _line.split("=", 1)
            os.environ.setdefault(_k.strip(), _v.strip().strip('"').strip("'"))
ON_VERCEL = bool(os.getenv("VERCEL"))  # serverless: only /tmp is writable
DATA_DIR = os.getenv("DATA_DIR", "/tmp/waste_data" if ON_VERCEL else os.path.join(ROOT, "data"))
MODELS_DIR = os.getenv("MODELS_DIR", os.path.join(ROOT, "models"))
RUNS_DIR = os.getenv("RUNS_DIR", os.path.join(ROOT, "runs"))
TRAIN_SCRIPT = os.getenv("TRAIN_SCRIPT", os.path.join(ROOT, "training", "train.py"))
for _d in (DATA_DIR,):
    os.makedirs(_d, exist_ok=True)
