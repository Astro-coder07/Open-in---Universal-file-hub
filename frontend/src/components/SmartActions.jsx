import { useState } from 'react';
import { FileText, Sparkles } from 'lucide-react';
import { analyzeFile, callAI, getFileText, pollJob, startCompress } from '../api';

import { postForm, fileForm, Output } from './DocumentParts';

export default function SmartActions({ provider, apiKey, onOpenSettings, initialFile }) {
  const [file, setFile] = useState(initialFile || null);
  const [intent, setIntent] = useState('Summarize this document');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [output, setOutput] = useState(null);
  const [result, setResult] = useState(null);
  const [markdown, setMarkdown] = useState('');
  const [ocrFormat, setOcrFormat] = useState('md');
  async function run() {
    if (!file) return setError('Choose a file first.');
    const instruction = intent.toLowerCase();
    if (/redact|black.?out|scrub|password|burn.after/.test(instruction)) return setError('This action is not available in Smart actions. Choose one of the supported actions below.');
    const summarize = /summari[sz]e|summary/.test(instruction);
    const rename = /rename|name this/.test(instruction);
    const ocr = /ocr|markdown|scan/.test(instruction);
    const compress = /compress|shrink|under/.test(instruction);
    if (!summarize && !rename && !ocr && !compress) return setError('Try summarize, rename, OCR to Markdown, or compress under a size.');
    if ((summarize || rename) && !apiKey) { onOpenSettings(); return; }
    setBusy(true); setError(''); setOutput(null); setResult(null); setMarkdown('');
    try {
      let current = file;
      let text = '';
      if (compress) {
        const match = instruction.match(/(\d+(?:\.\d+)?)\s*(mb|kb)/);
        const target = match ? Math.round(Number(match[1]) * (match[2] === 'mb' ? 1024 : 1)) : undefined;
        const info = await analyzeFile(current);
        const job = await startCompress(info.file_id, 'medium', target);
        const completed = (await pollJob(job.job_id)).result;
        const response = await fetch(completed.download_url);
        if (!response.ok) throw new Error('Could not retrieve the compressed file.');
        const blob = await response.blob();
        current = new File([blob], completed.name, { type: blob.type });
        setResult(completed);
      }
      if (ocr) {
        const data = await postForm('/media/ocr', fileForm(current));
        text = data.markdown;
        if (!text) throw new Error('No text was found in this file.');
        if (apiKey && !summarize) text = (await callAI({ provider, apiKey, action: 'markdown', text })).result;
      } else if (summarize || rename) {
        const info = await analyzeFile(current);
        text = (await getFileText(info.file_id)).text;
      }
      if (summarize) {
        text = (await callAI({ provider, apiKey, action: 'summarize', text })).result;
        setMarkdown(text);
      } else if (ocr) setMarkdown(text);
      if (rename) {
        const response = await callAI({ provider, apiKey, action: 'filename', text });
        const base = response.result.trim().replace(/[^a-zA-Z0-9 _-]/g, '').slice(0, 80) || 'document';
        const ext = current.name.includes('.') ? current.name.slice(current.name.lastIndexOf('.')) : '';
        current = new File([current], base + ext, { type: current.type });
        setOutput(current);
        } else if (summarize || ocr) {
          const csv = ocr && ocrFormat === 'csv';
          const content = csv ? text.split(/\r?\n/).filter((line) => line.trim() && !/^[\s|:-]+$/.test(line))
            .map((line) => line.trim().replace(/^\||\|$/g, '').split(/\s*\|\s*|\t+|\s{2,}/)
              .map((cell) => '"' + cell.replaceAll('"', '""') + '"').join(',')).join('\n') : text;
          const extension = ocr ? ocrFormat : 'md';
          const type = csv ? 'text/csv' : extension === 'txt' ? 'text/plain' : 'text/markdown';
          setOutput(new File([content], current.name.replace(/\.[^.]+$/, '') + '.' + extension, { type }));
      } else if (!compress) setOutput(current);
      if (rename || summarize || ocr) setResult(null);
    } catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }
  return <section className="glass-panel space-y-5 p-5 sm:p-7">
    <div><h2 className="text-xl font-semibold">Smart intent actions</h2><p className="text-sm opacity-70">Describe a supported action. Summaries and suggested names use your configured AI provider.</p></div>
    <label className="glass-action cursor-pointer"><FileText size={16} /> {file?.name || 'Choose document or image'}<input type="file" hidden onChange={(e) => { setFile(e.target.files?.[0] || null); setResult(null); setOutput(null); }} /></label>
    <textarea className="glass-input w-full" rows={3} value={intent} onChange={(e) => setIntent(e.target.value)} aria-label="Describe your action" />
    <div className="flex flex-wrap gap-2">{['Summarize this document', 'OCR to Markdown', 'Rename from content', 'Compress under 2 MB'].map((text) => <button type="button" className="glass-action" key={text} onClick={() => setIntent(text)}>{text}</button>)}</div>
    {/ocr|scan|markdown/i.test(intent) && <label className="flex items-center gap-2 text-sm">OCR output
      <select className="glass-input" value={ocrFormat} onChange={(event) => setOcrFormat(event.target.value)}>
        <option value="md">Markdown</option><option value="txt">Text</option><option value="csv">CSV</option>
      </select></label>}
    <button type="button" className="glass-primary" onClick={run} disabled={busy}><Sparkles size={16} /> {busy ? 'Working' : 'Run action'}</button>
    <Output result={result} file={output} />
    {markdown && <textarea className="glass-input w-full" rows={8} value={markdown} aria-label="Editable text output"
      onChange={(event) => {
        const value = event.target.value; setMarkdown(value);
        if (output && !output.name.endsWith('.csv')) setOutput(new File([value], output.name, { type: output.type }));
      }} />}
    {error && <p role="alert" className="text-sm text-rose-400">{error}</p>}
  </section>;
}

