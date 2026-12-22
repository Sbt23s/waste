@echo off
setlocal
cd /d %~dp0
set PY=python
where python >nul 2>nul || set PY=py -3
%PY% --version >nul 2>nul || ( echo Install Python 3.10-3.12 from python.org first & pause & exit /b 1 )
if not exist .venv ( %PY% -m venv .venv )
if not exist .venv\.ready2 ( .venv\Scripts\python -m pip install -r requirements.txt && echo ok> .venv\.ready2 )
where npm >nul 2>nul
if not exist frontend\dist\index.html (
  where npm >nul 2>nul || ( echo Install Node.js LTS from nodejs.org first & pause & exit /b 1 )
  cd frontend & call npm install & call npm run build & cd ..
)
rem Port busy (another app on 8000)?  set PORT=8010 before running this file.
rem Optional MySQL: set DATABASE_URL=mysql+pymysql://root:PASSWORD@localhost:3306/waste_ai   (falls back to SQLite if unreachable)
if "%PORT%"=="" set PORT=8000
start "" http://localhost:%PORT%
cd backend
..\.venv\Scripts\python -m uvicorn app:app --host 0.0.0.0 --port %PORT%
