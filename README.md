# Open-In Universal File Hub

Open-In is a browser based file workspace with a React frontend and a FastAPI backend. The app can be installed as a PWA on supported browsers.

## Workspaces

- Files provides conversion, compression, a radial action menu and sharing.
- Workflow studio edits images locally, supports crop, rotation and annotations, exports WebP, PNG or JPEG, and saves reusable image recipes.
- Image studio can send an image to the server for AI background removal.
- Document studio offers PDF page previews, reorder, rotation, extraction, audio and video clips, OCR to Markdown, and document recipes.
- Smart actions support summaries and suggested filenames with a configured AI provider.
- Batch rename previews names using the `{name}`, `{n}` and `{date}` fields.
- Sharing offers device sharing where supported, a download, and a link and QR code for files available on the server.

File links depend on the running service and its temporary storage. Anyone with a link can download the file while it remains available. A restart can remove files and links.

## Deploy on Render

Push the contents of this directory to the root of a Git repository. In Render, create a Blueprint from the repository and select the branch containing `render.yaml`. The blueprint builds the root `Dockerfile` and serves the frontend and API from one web service. Open the service URL after deployment. The `/health` endpoint reports whether the API is responding.

The Docker image includes Tesseract for OCR, FFmpeg for clips, and the U2NETP model for background removal. AI image processing and media conversion use server resources. The free Render plan may sleep and has limited memory.

## Run locally with Docker

```powershell
docker build -t open-in .
docker run --rm -p 8000:8000 open-in
```

Open `http://localhost:8000`.

## Run for development

Install Python 3.12, Node.js 20 and npm. From the project root, install the Python requirements and start the API.

```powershell
python -m pip install -r backend/requirements.txt
python -m uvicorn app.main:app --app-dir backend --reload --port 8000
```

In a second terminal, start the frontend.

```powershell
cd frontend
npm ci
npm run dev
```

The Vite development server forwards API requests to port 8000. OCR and media clips also require Tesseract and FFmpeg on the server.

## AI settings

Use the AI settings screen to configure a supported provider. Summaries, suggested filenames and optional OCR formatting send text to that provider. The browser stores the configured key locally.

## Credits

The interface takes inspiration from Filee. Its license is included in `docs/FILEE-LICENSE.txt`. The bundled U2NETP model was obtained from the [rembg model release](https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2netp.onnx). See [U-2-Net](https://github.com/xuebinqin/U-2-Net) for the model project.
