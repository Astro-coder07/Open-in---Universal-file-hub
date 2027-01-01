export const EXPIRED_FILE_MESSAGE = 'File expired, please upload again.';

export function friendlyErrorMessage(detail, fallback) {
  if (typeof detail === 'string' && /expired|no longer available/i.test(detail)) {
    return EXPIRED_FILE_MESSAGE;
  }
  return detail || fallback;
}

export function formatBytes(bytes) {
  if (!bytes || bytes === 0) return '0 B';
  const k = 1024;
  const sizes = ['B', 'KB', 'MB', 'GB'];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  return `${parseFloat((bytes / Math.pow(k, i)).toFixed(1))} ${sizes[i]}`;
}

export async function analyzeFile(file) {
  const formData = new FormData();
  formData.append('file', file);
  const res = await fetch('/analyze', { method: 'POST', body: formData });
  if (!res.ok) {
    const contentType = res.headers.get('content-type') || '';
    const err = contentType.includes('application/json')
      ? await res.json().catch(() => ({}))
      : {};
    const detail = err.detail || `API returned HTTP ${res.status}${contentType ? ` (${contentType})` : ''}. Check that the Vercel project root is the open-in folder and that the FastAPI deployment completed.`;
    throw new Error(friendlyErrorMessage(detail, 'The file could not be uploaded.'));
  }
  return res.json();
}

export async function startConvert(fileId, to) {
  const res = await fetch('/convert', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ file_id: fileId, to }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(friendlyErrorMessage(err.detail, 'Failed to start conversion'));
  }
  return res.json();
}

export async function startCompress(fileId, level, targetKb) {
  const payload = { file_id: fileId, level };
  if (targetKb && Number(targetKb) > 0) {
    payload.target_kb = Number(targetKb);
  }
  const res = await fetch('/compress', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(friendlyErrorMessage(err.detail, 'Failed to start compression'));
  }
  return res.json();
}

export async function pollJob(jobId) {
  for (let i = 0; i < 120; i++) {
    const res = await fetch(`/jobs/${jobId}`);
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(friendlyErrorMessage(err.detail, 'Failed to check job status'));
    }
    const data = await res.json();
    if (data.status === 'done') return data;
    if (data.status === 'failed') throw new Error(friendlyErrorMessage(data.error, 'Job failed'));
    await new Promise((r) => setTimeout(r, 250));
  }
  throw new Error('Job timed out');
}

export async function mergePdfs(files) {
  const formData = new FormData();
  for (const f of files) {
    formData.append('files', f);
  }
  const res = await fetch('/merge', { method: 'POST', body: formData });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(friendlyErrorMessage(err.detail, 'Failed to merge PDFs'));
  }
  return res.json();
}

export async function getFileText(fileId) {
  const res = await fetch(`/files/${fileId}/text`);
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(friendlyErrorMessage(err.detail, 'Could not extract text from this file'));
  }
  return res.json();
}

export async function exportDocument({ name, content, format }) {
  const res = await fetch('/export', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name, content, format }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(friendlyErrorMessage(err.detail, 'Export failed'));
  }
  return res.json();
}

export async function runPdfTool(endpoint, formData) {
  const res = await fetch(endpoint, { method: 'POST', body: formData });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(friendlyErrorMessage(err.detail, 'Operation failed'));
  }
  return res.json();
}

export async function compareDocuments(fileA, fileB) {
  const formData = new FormData();
  formData.append('file_a', fileA);
  formData.append('file_b', fileB);
  const res = await fetch('/pdf/compare', { method: 'POST', body: formData });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(friendlyErrorMessage(err.detail, 'Comparison failed'));
  }
  return res.json();
}

export async function callAI({ provider, apiKey, action, text, options }) {
  const res = await fetch('/ai', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'X-AI-Key': apiKey,
    },
    body: JSON.stringify({ provider, action, text, options }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `AI request failed (${res.status})`);
  }
  return res.json();
}
