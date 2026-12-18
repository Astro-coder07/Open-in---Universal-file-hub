import { useState } from 'react';
import { analyzeFile, formatBytes, pollJob, startCompress, startConvert } from '../api';

export default function BatchScreen({ files, onBack }) {
  const [target, setTarget] = useState('pdf');
  const [state, setState] = useState({});
  const [busy, setBusy] = useState(false);
  const set = (i, v) => setState((s) => ({ ...s, [i]: v }));

  async function run() {
    setBusy(true);
    setState({});
    for (const [i, file] of files.entries()) {
      set(i, { note: 'Working' });
      try {
        const info = await analyzeFile(file);
        const { job_id } = target === 'compress'
          ? await startCompress(info.file_id, 'medium')
          : await startConvert(info.file_id, target);
        set(i, { result: (await pollJob(job_id)).result });
      } catch (err) {
        set(i, { note: err.message });
      }
    }
    setBusy(false);
  }

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-medium">{files.length} files</h1>
      <div className="flex flex-wrap gap-3 text-sm">
        <select value={target} disabled={busy} onChange={(e) => setTarget(e.target.value)}
          className="rounded-lg border border-neutral-300 bg-white px-3 py-2 dark:border-neutral-700 dark:bg-[var(--surface)]">
          {['pdf', 'docx', 'md', 'txt', 'html'].map((t) => <option key={t} value={t}>Convert to .{t}</option>)}
          <option value="compress">Compress</option>
        </select>
        <button type="button" disabled={busy} onClick={run} className="rounded-lg bg-[var(--brand)] px-5 py-2 text-white disabled:opacity-50">
          {busy ? 'Working' : 'Start'}
        </button>
        <button type="button" disabled={busy} onClick={onBack}>Back</button>
      </div>
      <ul>
        {files.map((f, i) => (
          <li key={i} className="flex justify-between gap-4 border-b border-neutral-200 py-3 text-sm dark:border-neutral-800">
            <span className="truncate">{f.name} <span className="text-neutral-500">{formatBytes(f.size)}</span></span>
            {state[i]?.result
              ? <a className="text-[var(--brand-ink)] underline" href={state[i].result.download_url} download={state[i].result.name}>Download {formatBytes(state[i].result.size_bytes)}</a>
              : <span className="text-neutral-500">{state[i]?.note || 'Waiting'}</span>}
          </li>
        ))}
      </ul>
    </div>
  );
}
