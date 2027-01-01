import { Download } from 'lucide-react';
import ShareButton from './ShareButton';

export async function postForm(path, form) {
  const response = await fetch(path, { method: 'POST', body: form });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.detail || 'The operation could not be completed.');
  }
  return response.json();
}

export function fileForm(file) {
  const form = new FormData();
  form.append('file', file);
  return form;
}

export function Output({ result, file }) {
  if (!result && !file) return null;
  function download() {
    const url = URL.createObjectURL(file);
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = file.name;
    anchor.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  return <div className="space-y-2">
    <div className="glass-row flex-wrap">
      <span className="min-w-0 flex-1 truncate text-sm">{result?.name || file?.name}</span>
      {result && <a className="glass-action" href={result.download_url} download={result.name}><Download size={16} /> Download</a>}
      {file && <button type="button" className="glass-action" onClick={download}><Download size={16} /> Download</button>}
      <ShareButton {...(result ? { url: result.download_url, name: result.name } : { file })} className="glass-action" />
    </div>
    {result?.warning && <p role="status" className="text-sm text-amber-800 dark:text-amber-300">{result.warning}</p>}
  </div>;
}

