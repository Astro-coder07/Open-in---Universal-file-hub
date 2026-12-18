import { useEffect, useState } from 'react';
import { ChevronLeft, ChevronRight, ExternalLink, FileText, Minus, Plus, Upload } from 'lucide-react';
import { analyzeFile, formatBytes } from '../api';

export default function PdfViewer({ initialFile, onActions }) {
  const [file, setFile] = useState(initialFile || null);
  const [localUrl, setLocalUrl] = useState('');
  const [mode, setMode] = useState('native');
  const [fileId, setFileId] = useState('');
  const [page, setPage] = useState(1);
  const [count, setCount] = useState(0);
  const [zoom, setZoom] = useState(1);
  const [imageUrl, setImageUrl] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  useEffect(() => {
    if (!file) { setLocalUrl(''); return; }
    const url = URL.createObjectURL(file);
    setLocalUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);
  useEffect(() => {
    if (mode !== 'pages' || !fileId) return;
    const controller = new AbortController();
    let url = '';
    setBusy(true); setError('');
    fetch(`/files/${fileId}/pdf-page/${page}?zoom=${zoom}`, { signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) throw new Error('Could not render this page.');
        setCount(Number(response.headers.get('X-Page-Count')) || 1);
        return response.blob();
      }).then((blob) => {
        if (controller.signal.aborted) return;
        url = URL.createObjectURL(blob); setImageUrl(url);
      }).catch((err) => { if (err.name !== 'AbortError') setError(err.message); })
      .finally(() => { if (!controller.signal.aborted) setBusy(false); });
    return () => { controller.abort(); if (url) URL.revokeObjectURL(url); setImageUrl(''); };
  }, [mode, fileId, page, zoom]);
  function choose(next) {
    if (!next) return;
    if (!/\.pdf$/i.test(next.name) && next.type !== 'application/pdf') { setError('Choose a PDF file.'); return; }
    setFile(next); setFileId(''); setMode('native'); setPage(1); setCount(0); setZoom(1); setError('');
  }
  async function pageView() {
    if (!file) return;
    setError('');
    if (fileId) { setMode('pages'); return; }
    setBusy(true);
    try {
      const info = await analyzeFile(file);
      setFileId(info.file_id); setMode('pages'); setPage(1); setZoom(1);
    } catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }
  return <section className="pdf-viewer">
    <div className="viewer-heading">
      <div><p className="eyebrow">Reading workspace</p><h1>PDF viewer</h1>
        <p>Read a PDF here, or use page view on devices without an embedded reader.</p></div>
      <label className="glass-primary cursor-pointer"><Upload size={17} /> {file ? 'Change PDF' : 'Choose PDF'}
        <input type="file" accept=".pdf,application/pdf" hidden onChange={(event) => {
          choose(event.target.files?.[0]); event.target.value = '';
        }} /></label>
    </div>
    {!file && <div className="viewer-empty"><FileText size={38} /><strong>No PDF selected</strong><span>Choose a document to start reading.</span></div>}
    {file && <div className="viewer-frame">
      <div className="viewer-toolbar">
        <div className="viewer-filename"><FileText size={18} /><span>{file.name}</span><small>{formatBytes(file.size)}</small></div>
        <div className="viewer-modes">
          <button type="button" aria-pressed={mode === 'native'} onClick={() => { setMode('native'); setError(''); }}>Device viewer</button>
          <button type="button" aria-pressed={mode === 'pages'} disabled={busy} onClick={pageView}>Page view</button>
        </div>
        <button type="button" className="glass-action" onClick={() => onActions?.(file)}>File actions</button>
        {localUrl && <a className="glass-action" href={localUrl} target="_blank" rel="noreferrer"><ExternalLink size={16} /> Open separately</a>}
      </div>
      {mode === 'pages' && <>
        <div className="viewer-controls">
          <button type="button" aria-label="Previous page" disabled={page <= 1} onClick={() => setPage((n) => n - 1)}><ChevronLeft size={18} /></button>
          <label>Page <input type="number" min="1" max={count || 1} value={page} onChange={(event) => {
            const n = Number(event.target.value); if (n >= 1 && n <= count) setPage(n);
          }} /> / {count || '…'}</label>
          <button type="button" aria-label="Next page" disabled={!count || page >= count} onClick={() => setPage((n) => n + 1)}><ChevronRight size={18} /></button>
          <span className="viewer-spacer" />
          <button type="button" aria-label="Zoom out" disabled={zoom <= .75} onClick={() => setZoom((n) => Math.max(.75, n - .25))}><Minus size={16} /></button>
          <span>{Math.round(zoom * 100)}%</span>
          <button type="button" aria-label="Zoom in" disabled={zoom >= 2} onClick={() => setZoom((n) => Math.min(2, n + .25))}><Plus size={16} /></button>
        </div>
        <p className="viewer-note">Page view uploads this PDF to the Open-In server for rendering.</p>
      </>}
      {error && <p role="alert" className="viewer-note">{error}</p>}
      {mode === 'native' && localUrl && <iframe className="pdf-native" title="PDF document" src={localUrl} />}
      {mode === 'pages' && <div className="pdf-page-stage">
        {busy ? <p>Rendering page…</p> : imageUrl && <img src={imageUrl} alt={`PDF page ${page}`} style={{ width: `${Math.min(100, zoom * 72)}%` }} />}
      </div>}
    </div>}
  </section>;
}
