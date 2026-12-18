import { useState } from 'react';
import { ArrowDown, ArrowUp, FileText, RotateCw, Trash2 } from 'lucide-react';

import { postForm, fileForm, Output } from './DocumentParts';

export default function PageEditor() {
  const [file, setFile] = useState(null);
  const [pages, setPages] = useState([]);
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [drag, setDrag] = useState(null);
  async function choose(selected) {
    if (!selected) return;
    setFile(selected); setPages([]); setResult(null); setError(''); setBusy(true);
    try {
      const data = await postForm('/pdf/pages/preview', fileForm(selected));
      setPages(data.pages.map((page) => ({ ...page, rotation: 0 })));
    } catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }
  function move(from, to) {
    if (to < 0 || to >= pages.length || from === to) return;
    setPages((prev) => {
      const next = [...prev];
      const [page] = next.splice(from, 1);
      next.splice(to, 0, page);
      return next;
    });
    setResult(null);
  }
  async function exportPages() {
    setBusy(true); setError('');
    try {
      const form = fileForm(file);
      form.append('order', JSON.stringify(pages.map(({ index, rotation }) => ({ index, rotation }))));
      setResult((await postForm('/pdf/pages/arrange', form)).result);
    } catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }
  return <section className="glass-panel space-y-5 p-5 sm:p-7">
    <div><h2 className="text-xl font-semibold">PDF page editor</h2><p className="text-sm opacity-70">Arrange, rotate, remove or extract pages. Drag thumbnails or use the arrow buttons.</p></div>
    <label className="glass-action cursor-pointer"><FileText size={16} /> {file?.name || 'Choose PDF'}<input type="file" accept=".pdf,application/pdf" hidden disabled={busy} onChange={(e) => { choose(e.target.files?.[0]); e.target.value = ''; }} /></label>
    {busy && <p className="text-sm">Processing pages…</p>}
    <div className="page-grid">{pages.map((page, i) => <div className="page-tile" key={page.index} draggable onDragStart={() => setDrag(i)} onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); if (drag !== null) move(drag, i); setDrag(null); }}>
      <div className="page-image"><img src={page.image} alt={'Page ' + (page.index + 1)} style={{ transform: 'rotate(' + page.rotation + 'deg)' }} /></div>
      <span className="text-xs">Page {page.index + 1}</span>
      <div className="flex justify-between gap-1">
        <button type="button" aria-label="Move left" disabled={i === 0} onClick={() => move(i, i - 1)}><ArrowUp size={15} /></button>
        <button type="button" aria-label="Move right" disabled={i === pages.length - 1} onClick={() => move(i, i + 1)}><ArrowDown size={15} /></button>
        <button type="button" aria-label="Rotate page" onClick={() => { setPages((p) => p.map((v, n) => n === i ? { ...v, rotation: (v.rotation + 90) % 360 } : v)); setResult(null); }}><RotateCw size={15} /></button>
        <button type="button" aria-label="Remove page" disabled={pages.length === 1} onClick={() => { setPages((p) => p.filter((_, n) => n !== i)); setResult(null); }}><Trash2 size={15} /></button>
      </div>
    </div>)}</div>
    {pages.length > 0 && <button type="button" className="glass-primary" disabled={busy} onClick={exportPages}>Export selected pages</button>}
    <Output result={result} />
    {error && <p role="alert" className="text-sm text-rose-400">{error}</p>}
  </section>;
}

