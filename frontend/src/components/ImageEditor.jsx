import { useEffect, useRef, useState } from 'react';
import { Download, Image as ImageIcon, MousePointer2, RotateCcw } from 'lucide-react';
import { canvasFile, imageCanvas, removeImageBackground, runImageRecipe } from '../imageWorkflows';
import ShareButton from './ShareButton';
import QualityControl from './QualityControl';
import ComparePreview from './ComparePreview';

import { STEP_LABELS, downloadFile } from './WorkflowParts';

export default function ImageEditor({ initialFile, autoBackground = false }) {
  const [file, setFile] = useState(initialFile || null);
  const [original, setOriginal] = useState(initialFile || null);
  const [revision, setRevision] = useState(0);
  const [preview, setPreview] = useState(null);
  const [steps, setSteps] = useState([]);
  const [mode, setMode] = useState('crop');
  const [format, setFormat] = useState('webp');
  const [quality, setQuality] = useState(85);
  const [callout, setCallout] = useState('Note');
  const [tolerance, setTolerance] = useState(45);
  const [output, setOutput] = useState(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const canvasRef = useRef(null);
  const start = useRef(null);
  const autoStarted = useRef(false);

  useEffect(() => {
    if (!file) return;
    let active = true;
    imageCanvas(file, steps).then((canvas) => {
      if (!active || !canvasRef.current) return;
      const preview = canvasRef.current;
      preview.width = canvas.width;
      preview.height = canvas.height;
      preview.getContext('2d').drawImage(canvas, 0, 0);
      setRevision((n) => n + 1);
    }).catch((err) => { if (active) setError(err.message); });
    return () => { active = false; };
  }, [file, steps]);

  useEffect(() => {
    if (!revision || !canvasRef.current) return;
    let active = true;
    const timer = setTimeout(() => {
      const mime = format === 'jpg' ? 'image/jpeg' : 'image/' + format;
      canvasRef.current?.toBlob((blob) => { if (active && blob) setPreview(blob); }, mime, quality / 100);
    }, 180);
    return () => { active = false; clearTimeout(timer); };
  }, [revision, format, quality]);

  function point(event) {
    const rect = event.currentTarget.getBoundingClientRect();
    return { x: Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width)), y: Math.max(0, Math.min(1, (event.clientY - rect.top) / rect.height)) };
  }

  function finish(event) {
    if (!start.current) return;
    const a = start.current;
    const b = point(event);
    start.current = null;
    let step;
    if (mode === 'crop' || mode === 'highlight') {
      const x = Math.min(a.x, b.x), y = Math.min(a.y, b.y);
      const w = Math.abs(a.x - b.x), h = Math.abs(a.y - b.y);
      if (w < 0.01 || h < 0.01) return;
      step = { type: mode, x, y, w, h, endX: x + w, endY: y + h };
    } else if (mode === 'arrow') {
      step = { type: mode, x: a.x, y: a.y, endX: b.x, endY: b.y };
    } else if (mode === 'background') {
      step = { type: mode, x: b.x, y: b.y, tolerance };
    } else if (mode === 'callout') {
      step = { type: mode, x: b.x, y: b.y, text: callout };
    }
    if (step) { setSteps((prev) => [...prev, step]); setOutput(null); }
  }

  async function exportImage() {
    setError('');
    try {
      const result = await runImageRecipe(file, steps, format, quality / 100);
      setOutput(result);
      downloadFile(result);
    } catch (err) { setError(err.message); }
  }

  async function cutout() {
    setBusy(true); setError('');
    try {
      const prepared = await canvasFile(await imageCanvas(file, steps), file.name, 'png', 1);
      const cutoutFile = await removeImageBackground(prepared);
      setFile(cutoutFile); setSteps([]); setFormat('png'); setOutput(null);
    } catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }

  useEffect(() => {
    if (autoBackground && initialFile && !autoStarted.current) {
      autoStarted.current = true;
      cutout();
    }
  }, [autoBackground, initialFile]);

  return (
    <section className="glass-panel space-y-5 p-5 sm:p-7">
      <div><h2 className="text-xl font-semibold">Image studio</h2><p className="text-sm opacity-70">Edit images on this device and export when ready.</p></div>
      <label className="glass-action cursor-pointer"><ImageIcon size={16} /> {file ? 'Choose another image' : 'Choose image'}
        <input type="file" accept="image/*" hidden onChange={(e) => {
          const next = e.target.files?.[0] || null;
          setFile(next); setOriginal(next); setPreview(null); setSteps([]); setOutput(null); setError(''); e.target.value = '';
        }} />
      </label>
      {file && <>
        <div className="flex flex-wrap gap-2">
          {Object.entries(STEP_LABELS).filter(([id]) => id !== 'ai-background').map(([id, label]) => <button type="button" key={id} className={'glass-action ' + (mode === id ? 'glass-active' : '')} onClick={() => {
            if (id === 'rotate') { setSteps((prev) => [...prev, { type: 'rotate' }]); setOutput(null); }
            else setMode(id);
          }}>{label}</button>)}
          <button type="button" className="glass-action" onClick={cutout} disabled={busy}><ImageIcon size={15} /> {busy ? 'Removing background' : 'AI background removal'}</button>
          <button type="button" className="glass-action" onClick={() => { setSteps((prev) => prev.slice(0, -1)); setOutput(null); }} disabled={!steps.length}><RotateCcw size={15} /> Undo</button>
        </div>
        <p className="text-sm opacity-70"><MousePointer2 size={15} className="inline" /> {mode === 'background' ? 'Click a background color to remove matching pixels.' : mode === 'callout' ? 'Click where the label should appear.' : 'Drag on the preview to apply the selected tool.'}</p>
        {mode === 'background' && <label className="text-sm">Color tolerance <input type="range" min="10" max="150" value={tolerance} onChange={(e) => setTolerance(Number(e.target.value))} /></label>}
        {mode === 'callout' && <input className="glass-input" value={callout} onChange={(e) => setCallout(e.target.value)} maxLength={100} aria-label="Callout text" />}
        <div className="image-preview">
          <canvas ref={canvasRef} onPointerDown={(e) => { start.current = point(e); e.currentTarget.setPointerCapture(e.pointerId); }} onPointerUp={finish} onPointerCancel={() => { start.current = null; }} />
        </div>
        <ComparePreview original={original} output={preview} />
        <div className="sticky-action-bar">
          <select className="glass-input" value={format} onChange={(e) => setFormat(e.target.value)} aria-label="Image format">
            <option value="webp">WebP</option><option value="png">PNG</option><option value="jpg">JPEG</option>
          </select>
          <QualityControl value={quality} onChange={setQuality} />
          <button type="button" className="glass-primary" onClick={exportImage}><Download size={16} /> Export</button>
          {output && <ShareButton file={output} className="glass-action" />}
        </div>
      </>}
      {error && <p role="alert" className="text-sm text-rose-400">{error}</p>}
    </section>
  );
}

