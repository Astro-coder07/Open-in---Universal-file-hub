# Open-In — Universal File Hub

**One file. Endless possibilities.**

Open-In is a universal file workspace designed to make file operations simple. Convert, compress, edit, organise and share files from one place.

Open-In is available as a **native Android application with offline file-processing capabilities**, alongside a React + Vite web application powered by a FastAPI backend. The web application can also be installed as a Progressive Web App (PWA) on supported browsers.

## Platforms

| Platform | Availability | Processing |
|---|---|---|
| Android | Native Android app | Offline, on-device tools |
| Web | Live deployment | Browser and server-backed tools |
| Windows | Desktop action wheel | Local integration |

## Features

### Android — Offline File Hub

Open-In Android integrates with the Android Share menu. Share a file from another application and choose an available action in Open-In.

- **Native share integration** — Open files directly through Android's sharing system.
- **Image studio** — Compress, resize, rotate, crop, flip, grayscale and convert images between supported formats.
- **PDF tools** — Merge, split, rotate and extract text from PDF files.
- **Document processing** — Work with DOCX, TXT, Markdown, HTML and PDF conversions where supported.
- **OCR** — Extract text from images and scanned PDFs using on-device recognition.
- **ZIP archives** — Create and extract ZIP archives.
- **Audio and video** — Inspect media, extract audio and perform supported trimming operations.
- **Privacy tools** — Remove supported metadata and detect or redact sensitive text in supported document outputs.
- **Smart workflows** — Use predefined workflows for common file operations.
- **Filename preservation** — Converted files retain the original filename wherever possible, changing only the file extension.
- **Local processing** — Supported operations run directly on the device without requiring a cloud upload.

Android functionality depends on the file format, device capabilities and the specific operation. Some conversions may not preserve the original document's exact layout, images or formatting.

### Web Application

- **File workspace** — Identify files, explore supported conversions, compress files and share results.
- **Quick actions** — Open the command palette with Ctrl+K or Cmd+K, or drag files onto the workspace.
- **Image studio** — Crop, rotate, annotate and export images as PNG, JPEG or WebP. Background removal uses the server.
- **PDF tools** — View PDFs, merge files, arrange pages, split or extract pages, rotate, add watermarks and page numbers, and convert images to PDF.
- **Privacy redaction** — Find common sensitive text in PDFs and remove metadata. Review the output before sharing.
- **Document studio** — Work with document text, compare documents and use OCR to extract text from images or PDFs.
- **Recipes and presets** — Use reusable workflows and presets for Discord, WhatsApp, email PDFs and web images.
- **Batch rename** — Preview filenames using the `{name}`, `{n}` and `{date}` fields.
- **AI actions** — Use a configured Gemini or Groq API key for supported writing, summary and filename suggestions.
- **Sharing** — Download results, share through the device where supported, or create a link and QR code for a server-hosted file.

### Windows Desktop Integration

- **Windows action wheel** — After a one-time local setup, press Ctrl+Alt+O from any Windows application to open the dark radial action wheel.
- Selected Explorer files can be used directly.
- Right-click a file and choose **Open-In action wheel**.

## Download Open-In Android

**Latest release: v1.0**

Get the Android application from the official GitHub Releases page.

**[Download Open-In Android v1.0](https://github.com/Astro-coder07/Open-in---Universal-file-hub/releases/tag/v1.0)**

[View all releases](https://github.com/Astro-coder07/Open-in---Universal-file-hub/releases)

### Installation

1. Open the GitHub release page.
2. Download the Android APK from the release assets.
3. Open the downloaded APK on your Android device.
4. Allow installation from the source if Android asks for permission.
5. Install and start using Open-In.

Open-In supports Android 10 and above (API 29+).

## Live Deployment

The web application is available at:

**[https://open-in.onrender.com/](https://open-in.onrender.com/)**

The `/health` endpoint reports API availability.

## Technology Stack

### Android
- Java
- Native Android SDK
- Gradle
- Apache PDFBox Android
- Google ML Kit Text Recognition
- Android MediaExtractor and MediaMuxer
- Android MediaMetadataRetriever

### Web
- React
- Vite
- FastAPI
- Python
- Tesseract OCR
- FFmpeg
- U2NETP background-removal model

## Deploy the Web Application on Render

1. Push the contents of this directory to the root of your Git repository.
2. In Render, create a Blueprint from the repository and select the branch containing `render.yaml`.
3. Deploy the Blueprint.
4. Open the service URL.

The root `Dockerfile` builds the frontend and serves it alongside the API.

For subsequent pushes, enable **Settings → Auto-Deploy → On Commit** on the linked service and confirm its branch matches your GitHub branch.

The Docker image includes LibreOffice Writer and compatibility fonts for DOCX-to-PDF conversion, plus Tesseract, FFmpeg and the bundled U2NETP model. OCR, document conversion, background removal and media processing use server resources. Free services can sleep and have limited memory.

## Run Locally on Windows

Install Python 3.12, Node.js 20 or newer, and npm.

Open PowerShell in the project root:

```powershell
python -m venv .venv
& ".\.venv\Scripts\python.exe" -m pip install -r backend/requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
& ".\.venv\Scripts\python.exe" -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000).

Press Ctrl+C to stop the server.

For development with hot reload, run the API and Vite in separate terminals:

**Terminal 1 — API**

```powershell
& ".\.venv\Scripts\python.exe" -m uvicorn app.main:app --app-dir backend --reload --port 8000
```

**Terminal 2 — Frontend**

```powershell
npm --prefix frontend run dev
```

Open the URL printed by Vite.

OCR and media clipping locally require Tesseract and FFmpeg on your PATH.

## Install the Windows Action Wheel

After creating the Python environment and installing the backend dependencies, run from the project root:

```powershell
& ".\.venv\Scripts\python.exe" desktop/install.py
```

Press **Ctrl+Alt+O** from any Windows application. Choose an action and select a file when prompted.

If a file is selected in Explorer, the wheel uses it directly. You can also right-click a file and choose **Open-In action wheel**. On Windows 11, it may appear under **Show more options**.

The shortcut starts at Windows sign-in for the current user. Keep the project folder and `.venv` in place. The wheel works without the web server.

To remove the Windows integration:

```powershell
& ".\.venv\Scripts\python.exe" desktop/install.py --remove
```

## Run with Docker

```powershell
docker build -t open-in .
docker run --rm -p 8000:8000 open-in
```

Open [http://localhost:8000](http://localhost:8000).

## Privacy and File Processing

Open-In Android is designed to process supported files locally on the device. These operations do not require uploading files to the web backend.

The web application uses a combination of browser-side and server-side processing. Server-backed operations upload files to the running Open-In service. AI features send relevant text to the selected provider.

File links use the service's temporary storage. Anyone with the link can download the file while it is available. Restarts or cleanup can remove files and invalidate links.

The browser stores configured AI keys locally.

## Tests

From the project root, run the backend tests:

```powershell
Set-Location backend
& "..\.venv\Scripts\python.exe" -m pytest tests -q
```

## Repository

**GitHub:** [Astro-coder07/Open-in---Universal-file-hub](https://github.com/Astro-coder07/Open-in---Universal-file-hub)

**Releases:** [Open-In Releases](https://github.com/Astro-coder07/Open-in---Universal-file-hub/releases)

## Credits

The interface takes inspiration from Filee. See `docs/FILEE-LICENSE.txt`.

The bundled U2NETP model comes from the [rembg model release](https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2netp.onnx).

See [U-2-Net](https://github.com/xuebinqin/U-2-Net) for the model project.

---

**Open-In — One file. Endless possibilities.**
