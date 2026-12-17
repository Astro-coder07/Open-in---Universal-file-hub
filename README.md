# Open in… — Universal File Hub

A web app for opening, converting, compressing, and working with files. The frontend uses React and Vite; the API uses FastAPI and Python.

## Features

- Analyze uploaded files and show available actions
- Convert and compress supported files
- Merge PDFs and use PDF tools
- Extract text and use the AI editor

Uploads are limited to 100 MB each. Files are stored temporarily by the API and cleaned up after their configured retention period.

## Run locally

Requirements: Python 3.12+, Node.js 20+, and npm.

From the project root, install the backend dependencies:

```powershell
python -m pip install -r backend/requirements.txt
```

In one terminal, start the API:

```powershell
python -m uvicorn app.main:app --app-dir backend --reload --port 8000
```

In a second terminal, start the frontend:

```powershell
cd frontend
npm ci
npm run dev
```

Open the local Vite URL shown in the terminal. The development server proxies API requests to `http://localhost:8000`.

## Deploy with Docker on Render

This project includes a root `Dockerfile` that builds and serves both the frontend and API together, plus a `render.yaml` Blueprint.

1. Push the project to a GitHub repository.
2. In Render, choose **New → Blueprint** and connect the repository.
3. Render will read `render.yaml` and build the Docker service.
4. When deployment finishes, open the service URL and check `/health`. A successful response is `{"status":"ok"}`.

Netlify can host the static frontend, but it does not run this app’s Python API. Deploy the full project on a Docker-capable host such as Render for file analysis and conversion to work.

## AI settings

Add an API key in the app’s **AI settings** screen to use AI features. The app stores the key in that browser’s local storage; it is not included in the source code or deployment files.
