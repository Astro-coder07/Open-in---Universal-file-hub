import { useState } from 'react';
import { Download, Loader2 } from 'lucide-react';
import { formatBytes } from '../api';

const TARGETS = [['', 'Ask me'], ['pdf', '.pdf'], ['docx', '.docx'], ['md', '.md'], ['txt', '.txt'], ['html', '.html'], ['zip', '.zip pages']];
const PRESETS = [
  ['Shrink under 200 KB', 'For job and exam portals', 'compress-200'],
  ['PDF to Markdown', 'For study notes', 'md', '.pdf'],
  ['PDF pages to images', 'One ZIP of PNGs', 'zip', '.pdf'],
];
const TOOLS = [['redact', 'Redact personal details'], ['compare', 'Compare two documents'], ['split', 'All PDF tools']];
const row = 'flex w-full cursor-pointer items-center justify-between gap-4 border-b border-neutral-200 py-3 text-left text-sm hover:text-[#0F7B5F] dark:border-neutral-800';

export default function Home({ loading, picker, pickFiles, quickTarget, setQuickTarget, onPreset, openTool, history }) {
  const [over, setOver] = useState(false);
  return (
    <div className="space-y-12">
      <section className="space-y-4">
        <h1 className="text-3xl font-medium">Convert or shrink a file</h1>
        <div
          onDragOver={(e) => { e.preventDefault(); setOver(true); }}
          onDragLeave={() => setOver(false)}
          onDrop={(e) => { e.preventDefault(); setOver(false); pickFiles(e.dataTransfer.files); }}
          className={`rounded-xl border p-8 sm:p-12 ${over ? 'border-[#0F7B5F] bg-[#E6F2EE] dark:bg-neutral-900' : 'border-neutral-300 bg-white dark:border-neutral-700 dark:bg-[#1D1D1D]'}`}
        >
          <p className="text-lg">Drop one file, or several to convert them together</p>
          <p className="mt-1 text-sm text-neutral-500">Paste with Ctrl+V, or browse with Ctrl+O. Up to 100 MB each</p>
          <button type="button" disabled={loading} onClick={() => picker.current.click()}
            className="mt-6 flex items-center gap-2 rounded-lg bg-[#0F7B5F] px-5 py-2.5 text-sm font-medium text-white">
            {loading && <Loader2 className="h-4 w-4 animate-spin" />}
            {loading ? 'Working' : 'Choose files'}
          </button>
          <div className="mt-8 flex flex-wrap items-center gap-2 text-sm">
            <span className="mr-2 text-neutral-500">Save single files as</span>
            {TARGETS.map(([v, label]) => (
              <button key={v} type="button" aria-pressed={quickTarget === v} onClick={() => setQuickTarget(v)}
                className={`rounded-md border px-2.5 py-1 font-mono text-xs ${quickTarget === v ? 'border-[#0F7B5F] bg-[#0F7B5F] text-white' : 'border-neutral-300 dark:border-neutral-700'}`}>
                {label}
              </button>
            ))}
          </div>
        </div>
      </section>

      <div className="grid gap-10 sm:grid-cols-2">
        <section>
          <h2 className="mb-2 font-medium">Shortcuts</h2>
          {PRESETS.map(([name, hint, target, accept]) => (
            <label key={name} className={row}>
              {name}<span className="text-neutral-500">{hint}</span>
              <input type="file" hidden accept={accept} onChange={(e) => e.target.files[0] && onPreset(e.target.files[0], target)} />
            </label>
          ))}
        </section>
        <section>
          <h2 className="mb-2 font-medium">Documents</h2>
          {TOOLS.map(([id, name]) => (
            <button key={id} type="button" className={row} onClick={() => openTool(id)}>{name}</button>
          ))}
        </section>
      </div>

      {history.length > 0 && (
        <section>
          <h2 className="mb-2 font-medium">Recent files</h2>
          {history.map((f, i) => (
            <a key={i} href={f.download_url} download={f.name} className={row}>
              <span className="truncate">{f.name}</span>
              <span className="flex items-center gap-3 text-neutral-500">{formatBytes(f.size_bytes)}<Download className="h-4 w-4" /></span>
            </a>
          ))}
        </section>
      )}
    </div>
  );
}
