# Open-In Universal File Hub

Open-In is a file workspace for converting, compressing, viewing, editing and sharing files. It combines a React and Vite frontend with a FastAPI backend. The web app can be installed as a PWA on supported browsers.

## Features

- **File workspace** — Identify files, explore supported conversions, compress files and share results.
- **Quick actions** — Open the command palette with Ctrl+K or Cmd+K, or drag files onto the workspace to choose an action.
- **Image studio** — Crop, rotate, annotate and export images as PNG, JPEG or WebP. Background removal uses the server.
- **PDF tools** — View PDFs, merge files, arrange pages, split or extract pages, rotate, add watermarks and page numbers, and convert images to PDF.
- **Privacy redaction** — Find common sensitive text in PDFs and remove metadata. Review the output before sharing.
- **Document studio** — Work with document text, compare documents and use OCR to extract text from images or PDFs.
- **Recipes and presets** — Use reusable workflows and presets for Discord, WhatsApp, email PDFs and web images. Size targets depend on the source file.
- **Batch rename** — Preview names with the `{name}`, `{n}` and `{date}` fields.
- **AI actions** — Use a configured Gemini or Groq key for supported writing, summary and filename suggestions.
- **Sharing** — Download results, share through the device where supported, or create a link and QR code for a server-hosted file.
- **Windows action wheel** — After a one-time local setup, press Ctrl+Alt+O from any Windows application to open the dark radial wheel. Selected Explorer files can be used directly.

## Live deployment

The Render service is available at [open-in.onrender.com](https://open-in.onrender.com/).

## Deploy on Render

1. Push the contents of this directory to the root of your Git repository.
2. In Render, create a Blueprint from the repository and select the branch containing `render.yaml`.
3. Deploy the Blueprint. The root `Dockerfile` builds the frontend and serves it alongside the API.
4. Open the service URL. The `/health` endpoint reports API availability.

For subsequent pushes, enable **Settings → Auto-Deploy → On Commit** on the linked service and confirm its branch matches your GitHub branch.

The Docker image includes Tesseract, FFmpeg and the bundled U2NETP model. OCR, background removal and media processing use server resources. Free services can sleep and have limited memory.

## Run locally on Windows

Install Python 3.12, Node.js 20 or newer, and npm. Open PowerShell in the project root, then run

```powershell
python -m venv .venv
& ".\.venv\Scripts\python.exe" -m pip install -r backend/requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
& ".\.venv\Scripts\python.exe" -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). Press Ctrl+C to stop the server. After editing the frontend, rebuild with `npm --prefix frontend run build`.

For development with hot reload, run the API and Vite in separate terminals

```powershell
& ".\.venv\Scripts\python.exe" -m uvicorn app.main:app --app-dir backend --reload --port 8000
```

```powershell
npm --prefix frontend run dev
```

Open the URL printed by Vite. OCR and media clipping locally require Tesseract and FFmpeg on your PATH.

## Install the Windows action wheel

After creating the Python environment and installing the backend dependencies, run from the project root

```powershell
& ".\.venv\Scripts\python.exe" desktop/install.py
```

Press **Ctrl+Alt+O** from any Windows app. Choose an action and select a file when prompted. If a file is selected in Explorer, the wheel uses it directly. You can also right-click a file and choose **Open-In action wheel**. On Windows 11, it may appear under **Show more options**.

The shortcut starts at Windows sign-in for the current user. Keep the project folder and `.venv` in place. The wheel works without the web server. If another application uses the shortcut, Windows may reject it.

To remove the Windows integration

```powershell
& ".\.venv\Scripts\python.exe" desktop/install.py --remove
```

## Run with Docker

```powershell
docker build -t open-in .
docker run --rm -p 8000:8000 open-in
```

Open [http://localhost:8000](http://localhost:8000).

## Sharing and privacy

File links use the service's temporary storage. Anyone with the link can download the file while it is available. Restarts or cleanup can remove files and invalidate links. Device sharing and PWA installation depend on browser and operating system support.

Some image edits run in the browser. Conversions and other server-backed operations upload files to the running Open-In service. AI features send the relevant text to the selected provider. The browser stores the configured key locally.

## Tests

From the project root, run the backend tests

```powershell
Set-Location backend
& "..\.venv\Scripts\python.exe" -m pytest tests -q
```

## Credits

The interface takes inspiration from Filee. See [docs/FILEE-LICENSE.txt](docs/FILEE-LICENSE.txt). The bundled U2NETP model comes from the [rembg model release](https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2netp.onnx). See [U-2-Net](https://github.com/xuebinqin/U-2-Net) for the model project.
