# Smart Waste AI

Full module-by-module guide and role table: see [USER_GUIDE.md](USER_GUIDE.md).

Detects Biodegradable vs Non-Biodegradable (Dry) waste from images, videos, webcam and camera links.
React + FastAPI + YOLO + MySQL.

## Run on ANY laptop (pick one)
**A. Docker (easiest, identical everywhere):** install Docker Desktop, then
`docker compose up --build` -> open http://localhost:8000

**B. Without Docker:** install Python 3.10-3.12 and Node.js LTS, then
Windows: double-click `run.bat`  |  Mac/Linux: `./run.sh`
(first run installs everything automatically; needs internet once and ~3 GB disk)

Copy the whole folder (including `models/`) to move to another laptop. Do not copy `.venv`.

First login: admin@waste.ai / Admin@123 (change it; set JWT_SECRET).

## Notes
- Browser webcam only works on http://localhost or HTTPS. From another device on the LAN, put it behind HTTPS.
- Database: MySQL via `DATABASE_URL`; without it the app falls back to local SQLite.
- Train: set KAGGLE_API_TOKEN, then `python training/train.py --epochs 10` -> saves `models/waste_cls.pt`.

## Modules (see ROADMAP.md)
Settings & categories, datasets (Kaggle/upload/label/split/duplicates), training jobs from the UI, model versions (activate/rollback),
rich classification, tracking & counting, history & exports (CSV/Excel/PDF), waste operations (bins, collections, schedules, alerts),
IoT device API with safety stop, audit log, health page and backups (`backend/restore_backup.py` restores one).
- Docker: `docker compose up --build` -> http://localhost:8000 (direct) or http://localhost (Nginx, see nginx.conf).
- Optional env vars: `DATABASE_URL`, `JWT_SECRET`, `DATA_DIR`, `MODELS_DIR`, `RUNS_DIR`, `MIN_FREE_RAM_GB` (training start guard, default 0.8).
- If you pulled an update with new Python packages, `run.bat`/`run.sh` re-run `pip install` once automatically.
