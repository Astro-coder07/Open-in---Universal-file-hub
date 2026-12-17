# Open in... — API Contract

Share this document with the UI/Frontend teammate so they can build all 6 screens against fake data in **exact** API shape.

Base URL (local): `http://localhost:8000`
Base URL (production): `https://<your-cloud-run-url>`

---

## 1. `POST /analyze`
Upload or share a file. The backend detects the real file type from magic bytes and returns all compatible conversion/action options.

- **Request**: `multipart/form-data` with field `file`
- **Response (`200 OK`)**:
```json
{
  "file_id": "abc123",
  "name": "Resume.pdf",
  "type": "pdf",
  "size_bytes": 1258291,
  "options": [
    { "id": "docx", "label": "Word", "kind": "convert" },
    { "id": "md", "label": "Markdown", "kind": "convert" },
    { "id": "txt", "label": "Text", "kind": "convert" },
    { "id": "html", "label": "HTML", "kind": "convert" },
    { "id": "compress", "label": "Compress", "kind": "action" },
    { "id": "edit", "label": "Edit", "kind": "action" }
  ]
}
```

---

## 2. `POST /convert`
Start a background conversion job (supports 1-step and 2-step conversions automatically).

- **Request (`application/json`)**:
```json
{
  "file_id": "abc123",
  "to": "docx"
}
```
- **Response (`200 OK`)**:
```json
{
  "job_id": "job789",
  "status": "queued"
}
```

---

## 3. `POST /compress`
Compress a file by quality level (`low`, `medium`, `high`) or to a target size in KB (`target_kb`).

- **Request (`application/json`)**:
```json
{
  "file_id": "abc123",
  "level": "medium",
  "target_kb": 200
}
```
*(Note: `level` is optional if `target_kb` is provided, and `target_kb` is optional if `level` is provided.)*
- **Response (`200 OK`)**:
```json
{
  "job_id": "job790",
  "status": "queued"
}
```

---

## 4. `GET /jobs/{job_id}`
Poll job progress and get the download URL when done.

- **Response (`200 OK`)**:
```json
{
  "job_id": "job789",
  "status": "done",
  "progress": 100,
  "result": {
    "download_url": "/download/job789",
    "name": "Resume.docx",
    "size_bytes": 412000
  },
  "error": null
}
```
- **Status values**: `"queued"`, `"running"`, `"done"`, `"failed"` (with `"error"` message).

---

## 5. `GET /download/{job_id}`
Download the converted or compressed file. Files are auto-deleted after ~1 hour.

---

## 6. `POST /ai`
AI Assist endpoint (Bring Your Own Key).

- **Headers**:
  - `X-AI-Key`: User's Gemini or Groq API key (never stored or logged)
- **Request (`application/json`)**:
```json
{
  "provider": "gemini",
  "action": "rewrite",
  "text": "selected text",
  "options": { "tone": "formal" }
}
```
- **Actions**: `rewrite`, `summarize`, `translate`, `explain`, `ask`, `extract`
- **Response (`200 OK`)**:
```json
{
  "result": "rewritten text"
}
```
- **Error responses**:
  - `401`: Invalid or expired API key
  - `429`: Rate limit reached (`"Your free limit is used up, try again in a minute"`)
  - `413`: Text too long for the chosen model
  - `502`: AI provider unavailable

---

## 7. PDF & Document Power Suite Endpoints
- `POST /merge` (`multipart/form-data`: `files[]`) — Merge 2+ PDFs in order.
- `POST /images-to-pdf` (`multipart/form-data`: `files[]`) — Combine PNG/JPG/WebP/GIF images into one PDF.
- `POST /pdf/split` (`file`, `pages`: `"1-3, 5"` or `"all"` → ZIP) — Extract pages or burst into individual PDFs.
- `POST /pdf/rotate` (`file`, `angle`: `90|180|270`, `pages`) — Rotate pages.
- `POST /pdf/watermark` (`file`, `text`, `opacity`) — Stamp diagonal text watermark.
- `POST /pdf/page-numbers` (`file`, `start_from`) — Add footer page numbers (`1 / N`).
- `POST /pdf/protect` / `POST /pdf/unlock` (`file`, `password`) — AES-256 PDF encryption / decryption.
- `POST /pdf/redact-pii` (`file`, `strip_metadata`, `custom_terms`) — Destructively black out emails, phones, card/ID numbers, custom terms, and scrub hidden metadata.
- `POST /pdf/compare` (`file_a`, `file_b`) — Compare two PDF/DOCX/MD/TXT/HTML files and return `similarity_pct`, `added_lines`, `removed_lines`, and unified diff lines.
- `POST /export` (`{ name, content, format }`) — Export editor text directly to `pdf`, `docx`, `md`, `txt`, or `html`.
- `GET /files/{file_id}/text` — Extract readable text from an uploaded file for the Editor.
