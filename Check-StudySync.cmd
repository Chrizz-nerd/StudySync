@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Set up Python using docs\StudySync.md first.
  pause
  exit /b 1
)
echo This check sends one sample slide about counting to the configured AI model.
echo In OpenRouter personal mode, a busy provider may trigger one extra free request.
".venv\Scripts\python.exe" -u backend\scripts\check_ai.py
set "result=%errorlevel%"
pause
exit /b %result%
