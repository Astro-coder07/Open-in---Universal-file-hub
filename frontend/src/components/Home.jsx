import { useState } from 'react';
import { ArrowUpRight, Download, FileStack, Image, Layers3, Loader2, MousePointer2 } from 'lucide-react';
import { formatBytes } from '../api';

const TARGETS = [['', 'Ask me'], ['pdf', '.pdf'], ['docx', '.docx'], ['md', '.md'], ['txt', '.txt'], ['html', '.html'], ['zip', '.zip pages']];
const PRESETS = [
  ['Shrink under 200 KB', 'For job and exam portals', 'compress-200'],
  ['PDF to Markdown', 'For study notes', 'md', '.pdf'],
  ['PDF pages to images', 'One ZIP of PNGs', 'zip', '.pdf'],
];
const TOOLS = [['redact', 'Redact personal details'], ['compare', 'Compare two documents'], ['split', 'All PDF tools']];
const row = 'flex w-full cursor-pointer items-center justify-between gap-4 border-b border-neutral-200 py-3 text-left text-sm hover:text-[var(--brand-ink)] dark:border-neutral-800';

function FileIllustration() {
  return (
    <svg className="file-illustration" viewBox="0 0 240 170" aria-hidden="true">
      <g transform="rotate(-10 105 85)">
        <rect x="36" y="22" width="123" height="132" rx="7" fill="var(--raised)" stroke="var(--line)" />
        <path d="M51 48h70M51 58h84M51 68h62" stroke="var(--muted)" strokeWidth="2" opacity=".5" />
      </g>
      <g transform="rotate(8 145 90)">
        <path d="M86 17h82l27 27v104a7 7 0 0 1-7 7H86a7 7 0 0 1-7-7V24a7 7 0 0 1 7-7Z" fill="var(--surface)" stroke="var(--muted)" />
        <path d="M168 17v21a6 6 0 0 0 6 6h21" fill="var(--brand-soft)" stroke="var(--muted)" />
        <rect x="94" y="65" width="40" height="21" rx="4" fill="var(--brand)" />
        <text x="114" y="79" fill="white" fontSize="10" fontWeight="700" textAnchor="middle" fontFamily="system-ui">PDF</text>
        <path d="M94 103h81M94 113h68M94 123h76" stroke="var(--line)" strokeWidth="3" strokeLinecap="round" />
      </g>
    </svg>
  );
}

export default function Home({ loading, picker, pickFiles, quickTarget, setQuickTarget, onPreset, openTool, history, onStudio, onDocuments, onWheelSetup }) {
  const [over, setOver] = useState(false);
  return (
    <div className="space-y-12">
      <section className="space-y-4">
        <div className="space-y-2">
          <h1 className="hero-title">File workspace</h1>
          <p className="max-w-2xl text-sm opacity-75">Convert, edit and share files from your browser.</p>
        </div>
        <div
          onDragOver={(e) => { e.preventDefault(); setOver(true); }}
          onDragLeave={() => setOver(false)}
          onDrop={(e) => { e.preventDefault(); setOver(false); pickFiles(e.dataTransfer.files); }}
          className={`glass-panel drop-panel border p-6 sm:p-8 ${over ? 'drop-active' : ''}`}
        >
          <div className="drop-intro">
            <div>
          <p className="text-lg font-semibold">Drop files here</p>
          <p className="mt-1 text-sm opacity-70">Paste with Ctrl+V, or browse with Ctrl+O. Up to 100 MB each</p>
          <button type="button" disabled={loading} onClick={() => picker.current.click()}
            className="mt-6 flex items-center gap-2 rounded-lg bg-[var(--brand)] px-5 py-2.5 text-sm font-medium text-white">
            {loading && <Loader2 className="h-4 w-4 animate-spin" />}
            {loading ? 'Working' : 'Choose files'}
          </button>
            </div>
            <FileIllustration />
          </div>
          <div className="mt-8 flex flex-wrap items-center gap-2 text-sm">
            <span className="mr-2 text-neutral-500">Save single files as</span>
            {TARGETS.map(([v, label]) => (
              <button key={v} type="button" aria-pressed={quickTarget === v} onClick={() => setQuickTarget(v)}
                className={`rounded-md border px-2.5 py-1 font-mono text-xs ${quickTarget === v ? 'border-[var(--brand)] bg-[var(--brand)] text-white' : 'border-neutral-300 dark:border-neutral-700'}`}>
                {label}
              </button>
            ))}
          </div>
        </div>
      </section>

      <button type="button" className="wheel-setup-link" onClick={onWheelSetup}>
        <span className="feature-icon"><MousePointer2 size={20} /></span>
          <span><strong>Windows action wheel</strong><small>Set up Ctrl+Alt+O from any app</small></span>
        <ArrowUpRight size={18} />
      </button>

      <section className="grid gap-3 md:grid-cols-3">
        {[
          [Image, 'Image studio', 'Crop, annotate and export locally.', () => onStudio('image')],
          [FileStack, 'Document studio', 'Arrange PDF pages, scan text and trim media.', onDocuments],
          [Layers3, 'Recipes', 'Save and run repeatable file workflows.', () => onStudio('recipes')],
        ].map(([Icon, title, description, action]) => <button type="button" key={title} className="glass-panel feature-card text-left" onClick={action}>
          <span className="feature-icon"><Icon size={21} /></span>
          <span className="flex items-center justify-between gap-2 font-semibold">{title}<ArrowUpRight size={16} /></span>
          <span className="text-sm opacity-70">{description}</span>
        </button>)}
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
