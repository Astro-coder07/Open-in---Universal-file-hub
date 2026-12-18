import { useState } from 'react';
import { ArrowDown, ArrowUp, Trash2 } from 'lucide-react';
import { analyzeFile, callAI, getFileText, pollJob, startCompress, startConvert } from '../api';

import { postForm, fileForm, Output } from './DocumentParts';

const DOCUMENT_STEPS = {
  compress: 'Compress to 2 MB',
  markdown: 'Convert to Markdown',
  ocr: 'OCR to Markdown',
  summary: 'AI summary',
  rename: 'AI filename',
  share: 'Create share link',
};

export default function DocumentRecipes({ provider, apiKey, onOpenSettings }) {
  const [file, setFile] = useState(null);
  const [steps, setSteps] = useState(['compress', 'share']);
  const [saved, setSaved] = useState(() => {
    try { return JSON.parse(localStorage.getItem('openin_document_recipes') || '[]'); } catch { return []; }
  });
  const [name, setName] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [output, setOutput] = useState(null);
  const [link, setLink] = useState(null);

  function move(index, delta) {
    setSteps((prev) => {
      const next = [...prev];
      [next[index], next[index + delta]] = [next[index + delta], next[index]];
      return next;
    });
  }
  function save() {
    if (!name.trim()) return setError('Enter a preset name.');
    const next = [...saved.filter((item) => item.name !== name.trim()), { name: name.trim(), steps }];
    setSaved(next);
    localStorage.setItem('openin_document_recipes', JSON.stringify(next));
    setError('');
  }
  async function fetchResult(result) {
    const response = await fetch(result.download_url);
    if (!response.ok) throw new Error('Could not retrieve the processed file.');
    const blob = await response.blob();
    return new File([blob], result.name, { type: blob.type });
  }
  async function run() {
    if (!file || !steps.length) return setError('Choose a file and at least one step.');
    if (steps.includes('share') && steps.indexOf('share') !== steps.length - 1) return setError('Place the share link step last.');
    if (steps.some((step) => step === 'summary' || step === 'rename') && !apiKey) { onOpenSettings(); return; }
    setBusy(true); setError(''); setOutput(null); setLink(null);
    try {
      let current = file;
      let shared = null;
      for (const step of steps) {
        shared = null;
        if (step === 'compress' || step === 'markdown') {
          const info = await analyzeFile(current);
          const job = step === 'compress' ? await startCompress(info.file_id, 'medium', 2048) : await startConvert(info.file_id, 'md');
          current = await fetchResult((await pollJob(job.job_id)).result);
        } else if (step === 'ocr') {
          const text = (await postForm('/media/ocr', fileForm(current))).markdown;
          if (!text) throw new Error('No text was found in this file.');
          current = new File([text], current.name.replace(/\.[^.]+$/, '') + '.md', { type: 'text/markdown' });
        } else if (step === 'summary' || step === 'rename') {
          const info = await analyzeFile(current);
          const text = (await getFileText(info.file_id)).text;
          const response = await callAI({ provider, apiKey, action: step === 'summary' ? 'summarize' : 'filename', text });
          if (step === 'summary') {
            current = new File([response.result], current.name.replace(/\.[^.]+$/, '') + '_summary.md', { type: 'text/markdown' });
          } else {
            const base = response.result.trim().replace(/[^a-zA-Z0-9 _-]/g, '').slice(0, 80) || 'document';
            const extension = current.name.includes('.') ? current.name.slice(current.name.lastIndexOf('.')) : '';
            current = new File([current], base + extension, { type: current.type });
          }
        } else if (step === 'share') {
          const info = await analyzeFile(current);
          shared = { name: current.name, download_url: '/files/' + info.file_id + '/download' };
        }
      }
      setOutput(current); setLink(shared);
    } catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }
  return <section className="glass-panel space-y-5 p-5 sm:p-7">
    <div><h2 className="text-xl font-semibold">Document recipes</h2><p className="text-sm opacity-70">Arrange steps, save a preset and run them in order.</p></div>
    <label className="glass-action cursor-pointer">{file?.name || 'Choose file'}<input type="file" hidden onChange={(e) => { setFile(e.target.files?.[0] || null); setOutput(null); setLink(null); }} /></label>
    <div className="flex flex-wrap gap-2">{saved.map((item, i) => <button type="button" key={i} className="glass-action" onClick={() => setSteps(item.steps)}>{item.name}</button>)}</div>
    <div className="space-y-2">{steps.map((step, i) => <div className="glass-row" key={i}>
      <span className="flex-1">{i + 1}. {DOCUMENT_STEPS[step]}</span>
      <button type="button" aria-label="Move step up" disabled={i === 0} onClick={() => move(i, -1)}><ArrowUp size={16} /></button>
      <button type="button" aria-label="Move step down" disabled={i === steps.length - 1} onClick={() => move(i, 1)}><ArrowDown size={16} /></button>
      <button type="button" aria-label="Remove step" onClick={() => setSteps((p) => p.filter((_, n) => n !== i))}><Trash2 size={16} /></button>
    </div>)}</div>
    <div className="flex flex-wrap gap-2">{Object.entries(DOCUMENT_STEPS).map(([id, label]) => <button type="button" key={id} className="glass-action" onClick={() => setSteps((p) => [...p, id])}>+ {label}</button>)}</div>
    <div className="flex flex-wrap gap-2"><input className="glass-input" placeholder="Preset name" value={name} onChange={(e) => setName(e.target.value)} /><button type="button" className="glass-action" onClick={save}>Save preset</button></div>
    <button type="button" className="glass-primary" disabled={busy} onClick={run}>{busy ? 'Running' : 'Run recipe'}</button>
    {link ? <Output result={link} /> : <Output file={output} />}
    {error && <p role="alert" className="text-sm text-rose-400">{error}</p>}
  </section>;
}

