@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Set up Python using docs\StudySync.md first.
  pause
  exit /b 1
)
if not exist "frontend\dist\index.html" (
  echo Build the StudySync homepage using docs\StudySync.md first.
  pause
  exit /b 1
)
echo Once the server starts, open http://127.0.0.1:8000/
echo Keep this window open. Press Ctrl+C to stop StudySync.
".venv\Scripts\python.exe" -m uvicorn server:app --app-dir backend --host 127.0.0.1 --port 8000 --no-proxy-headers
if errorlevel 1 pause
