import { useState } from 'react';
import { Download, FileImage, Play } from 'lucide-react';
import { analyzeFile, formatBytes, pollJob, startCompress } from '../api';
import { canvasFile, imageCanvas, removeImageBackground } from '../imageWorkflows';
import ComparePreview from './ComparePreview';

const presets = [
  { id: 'discord', name: 'Discord', detail: 'Image under 8 MB', max: 8 * 1024 * 1024, edge: 2560 },
  { id: 'whatsapp', name: 'WhatsApp Ready', detail: 'JPEG, up to 1600 px', edge: 1600 },
  { id: 'passport', name: 'Passport / Visa Photo', detail: 'White background, 35 × 45 mm at 300 DPI equivalent', edge: 531 },
  { id: 'email', name: 'Email-Safe PDF', detail: 'Target 2 MB', pdf: true },
  { id: 'webp', name: 'WebP Blog Pack', detail: 'WebP, up to 1600 px', edge: 1600 },
];

function resizeForPreset(canvas, preset) {
  let x = 0, y = 0, w = canvas.width, h = canvas.height;
  if (preset.id === 'passport') {
    const ratio = 35 / 45;
    if (w / h > ratio) { const next = h * ratio; x = (w - next) / 2; w = next; }
    else { const next = w / ratio; y = (h - next) / 2; h = next; }
  }
  const scale = preset.id === 'passport' ? 531 / h : Math.min(1, preset.edge / Math.max(w, h));
  const result = document.createElement('canvas');
  result.width = Math.round(w * scale); result.height = Math.round(h * scale);
  const ctx = result.getContext('2d');
  if (preset.id !== 'webp') { ctx.fillStyle = 'white'; ctx.fillRect(0, 0, result.width, result.height); }
  ctx.drawImage(canvas, x, y, w, h, 0, 0, result.width, result.height);
  return result;
}

export default function PlatformPresets() {
  const [id, setId] = useState('discord');
  const [file, setFile] = useState(null);
  const [output, setOutput] = useState(null);
  const [url, setUrl] = useState('');
  const [size, setSize] = useState(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const preset = presets.find((item) => item.id === id);
  async function run() {
    if (!file) return setMessage('Choose a file first.');
    setBusy(true); setMessage(''); setOutput(null); setUrl(''); setSize(null);
    try {
      if (preset.pdf) {
        const info = await analyzeFile(file);
        const job = await startCompress(info.file_id, 'medium', 2048);
        const result = (await pollJob(job.job_id)).result;
        setUrl(result.download_url); setSize(result.size_bytes);
        if (result.size_bytes > 2048 * 1024) setMessage('The output exceeds 2 MB. Try a lower quality or another source file.');
      } else {
        const input = preset.id === 'passport' ? await removeImageBackground(file) : file;
        const canvas = resizeForPreset(await imageCanvas(input), preset);
        const format = preset.id === 'webp' ? 'webp' : 'jpg';
        let quality = .9;
        let result = await canvasFile(canvas, file.name, format, quality);
        while (preset.max && result.size > preset.max && quality > .35) {
          quality -= .1;
          result = await canvasFile(canvas, file.name, format, quality);
        }
        setOutput(result); setSize(result.size);
        if (preset.max && result.size > preset.max) setMessage('The output still exceeds the size target.');
      }
    } catch (error) { setMessage(error.message || 'Could not run this preset.'); }
    finally { setBusy(false); }
  }
  function download() {
    const local = output ? URL.createObjectURL(output) : url;
    const link = document.createElement('a'); link.href = local;
    link.download = output?.name || 'email-safe.pdf'; link.click();
    if (output) setTimeout(() => URL.revokeObjectURL(local), 1000);
  }
  return <section className="glass-panel space-y-5 p-5 sm:p-7">
    <div><h2 className="text-xl font-semibold">Platform presets</h2><p className="text-sm opacity-70">Choose a destination and prepare your file.</p></div>
    <div className="grid gap-2 sm:grid-cols-2">{presets.map((item) =>
      <button type="button" key={item.id} aria-pressed={id === item.id} className={'glass-row text-left ' + (id === item.id ? 'preset-selected' : '')}
        onClick={() => { setId(item.id); setFile(null); setOutput(null); setUrl(''); setSize(null); setMessage(''); }}>
        <FileImage size={18} /><span><strong className="block text-sm">{item.name}</strong><span className="text-xs opacity-70">{item.detail}</span></span>
      </button>)}</div>
    <label className="glass-action cursor-pointer">{file?.name || 'Choose file'}
      <input type="file" hidden accept={preset.pdf ? '.pdf,application/pdf' : 'image/*'} onChange={(event) => {
        setFile(event.target.files?.[0] || null); setOutput(null); setUrl(''); setSize(null); setMessage('');
      }} /></label>
    {preset.id === 'passport' && <p className="text-sm opacity-70">Check the issuing authority’s crop and background requirements. The preset produces 413 × 531 pixels.</p>}
    <ComparePreview original={file} output={output} />
    <div className="sticky-action-bar">
      <button type="button" className="glass-primary" disabled={busy || !file} onClick={run}><Play size={16} /> {busy ? 'Preparing' : 'Run preset'}</button>
      {(output || url) && <button type="button" className="glass-action" onClick={download}><Download size={16} /> Download {formatBytes(size)}</button>}
    </div>
    {message && <p role="status" className="text-sm">{message}</p>}
  </section>;
}
