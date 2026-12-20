@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  python -m venv .venv || goto end
  .venv\Scripts\python -m pip install -r requirements.txt || goto end
)
.venv\Scripts\python manage.py start
:end
pause
