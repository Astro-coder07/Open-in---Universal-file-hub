@echo off
cd /d "%~dp0"
py -3.12 -m venv .venv || goto fail
.venv\Scripts\python -m pip install -r backend\requirements.txt || goto fail
.venv\Scripts\python desktop\install.py || goto fail
echo Done. Double right-click any PDF or image.
pause
exit /b
:fail
echo Setup failed. Check that Python 3.12 is installed.
pause
