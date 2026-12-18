import { useState } from 'react';

import { postForm, fileForm, Output } from './DocumentParts';

export default function MediaTools() {
  const [file, setFile] = useState(null);
  const [start, setStart] = useState(0);
  const [end, setEnd] = useState(10);
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function trim() {
    setBusy(true); setError(''); setResult(null);
    try {
      const form = fileForm(file);
      form.append('start', String(start)); form.append('end', String(end));
      setResult((await postForm('/media/trim', form)).result);
    } catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }
  return <section className="glass-panel space-y-5 p-5 sm:p-7">
    <div><h2 className="text-xl font-semibold">Audio and video clip</h2><p className="text-sm opacity-70">Choose a time range and export an MP3 or MP4 clip.</p></div>
    <label className="glass-action cursor-pointer">{file?.name || 'Choose audio or video'}<input type="file" accept="audio/*,video/*" hidden onChange={(e) => { setFile(e.target.files?.[0] || null); setResult(null); }} /></label>
    {file && <><div className="flex flex-wrap gap-3">
      <label className="text-sm">Start seconds <input className="glass-input w-24" type="number" min="0" step="0.1" value={start} onChange={(e) => setStart(Number(e.target.value))} /></label>
      <label className="text-sm">End seconds <input className="glass-input w-24" type="number" min="0" step="0.1" value={end} onChange={(e) => setEnd(Number(e.target.value))} /></label>
    </div><button type="button" className="glass-primary" disabled={busy} onClick={trim}>{busy ? 'Processing' : 'Export clip'}</button></>}
    <Output result={result} />{error && <p role="alert" className="text-sm text-rose-400">{error}</p>}
  </section>;
}

