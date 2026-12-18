# Run Open-In locally on Windows

Install Python 3.12 and Node.js 20 or newer. Open PowerShell in the extracted
open-in folder.

For a fresh extraction, run

```powershell
python -m venv .venv
& ".\.venv\Scripts\python.exe" -m pip install -r backend/requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
& ".\.venv\Scripts\python.exe" -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000 in your browser. Press Ctrl+C in PowerShell to stop
the server. To restart after editing frontend files, run the build and uvicorn
commands again.

OCR needs Tesseract and audio/video trimming needs FFmpeg. The included Docker
image installs both for hosted deployment. Local features that use them need
those programs available on your PATH.

Run backend tests from the backend directory

```powershell
Set-Location backend
& "..\.venv\Scripts\python.exe" -m pytest tests -q
```
