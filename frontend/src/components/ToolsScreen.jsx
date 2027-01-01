import { useState } from 'react';
import { motion } from 'framer-motion';
import {
  ShieldAlert,
  GitCompare,
  Scissors,
  RotateCw,
  Stamp,
  Hash,
  Lock,
  Unlock,
  Images,
  Loader2,
  FileUp,
  CheckCircle2,
} from 'lucide-react';
import { compareDocuments, formatBytes, runPdfTool } from '../api';

const TOOLS = [
  { id: 'redact', label: 'Privacy Redactor', desc: 'Auto-blackout emails, phones, IDs & scrub metadata', icon: ShieldAlert },
  { id: 'compare', label: 'Smart Doc Diff', desc: 'Compare two PDFs, Word docs, or texts line-by-line', icon: GitCompare },
  { id: 'split', label: 'Split / Extract', desc: 'Extract pages (e.g. 1-3, 5) or burst all pages to ZIP', icon: Scissors },
  { id: 'rotate', label: 'Rotate PDF', desc: 'Rotate all or selected pages by 90°, 180°, or 270°', icon: RotateCw },
  { id: 'watermark', label: 'Watermark', desc: 'Stamp diagonal custom watermark across pages', icon: Stamp },
  { id: 'numbers', label: 'Page Numbers', desc: 'Add clean footer page numbers (1 / N)', icon: Hash },
  { id: 'protect', label: 'Protect / Unlock', desc: 'AES-256 encrypt or remove PDF password', icon: Lock },
  { id: 'img2pdf', label: 'Images → PDF', desc: 'Combine multiple PNG/JPG/WebP images into one PDF', icon: Images },
];

export default function ToolsScreen({ initialTool = 'redact', onComplete }) {
  const [activeTool, setActiveTool] = useState(initialTool);
  const [file, setFile] = useState(null);
  const [multiFiles, setMultiFiles] = useState([]);
  const [fileB, setFileB] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  // Tool-specific options
  const [stripMeta, setStripMeta] = useState(true);
  const [customTerms, setCustomTerms] = useState('');
  const [allowUncheckedImages, setAllowUncheckedImages] = useState(false);
  const [pagesSpec, setPagesSpec] = useState('all');
  const [rotateAngle, setRotateAngle] = useState(90);
  const [watermarkText, setWatermarkText] = useState('CONFIDENTIAL');
  const [watermarkOpacity, setWatermarkOpacity] = useState(0.22);
  const [startPageNum, setStartPageNum] = useState(1);
  const [pdfPassword, setPdfPassword] = useState('');
  const [protectMode, setProtectMode] = useState('protect'); // protect | unlock
  const [diffResult, setDiffResult] = useState(null);

  function selectTool(id) {
    setActiveTool(id);
    setError(null);
    setDiffResult(null);
    if (id !== 'redact') setAllowUncheckedImages(false);
  }

  async function handleRun() {
    setLoading(true);
    setError(null);
    setDiffResult(null);

    try {
      if (activeTool === 'compare') {
        if (!file || !fileB) throw new Error('Select both Original and Updated files.');
        const res = await compareDocuments(file, fileB);
        setDiffResult(res);
        return;
      }

      if (activeTool === 'img2pdf') {
        if (multiFiles.length === 0) throw new Error('Select at least 1 image.');
        const fd = new FormData();
        multiFiles.forEach((f) => fd.append('files', f));
        const res = await runPdfTool('/images-to-pdf', fd);
        onComplete(multiFiles[0].size, res.result, res.stats);
        return;
      }

      if (!file) throw new Error('Please choose a PDF file first.');
      const fd = new FormData();
      fd.append('file', file);

      let endpoint = '';
      if (activeTool === 'redact') {
        endpoint = '/pdf/redact-pii';
        fd.append('strip_metadata', String(stripMeta));
        fd.append('custom_terms', customTerms);
        fd.append('allow_unchecked_images', String(allowUncheckedImages));
      } else if (activeTool === 'split') {
        endpoint = '/pdf/split';
        fd.append('pages', pagesSpec || 'all');
      } else if (activeTool === 'rotate') {
        endpoint = '/pdf/rotate';
        fd.append('angle', String(rotateAngle));
        fd.append('pages', pagesSpec || 'all');
      } else if (activeTool === 'watermark') {
        endpoint = '/pdf/watermark';
        fd.append('text', watermarkText || 'CONFIDENTIAL');
        fd.append('opacity', String(watermarkOpacity));
      } else if (activeTool === 'numbers') {
        endpoint = '/pdf/page-numbers';
        fd.append('start_from', String(startPageNum));
      } else if (activeTool === 'protect') {
        if (!pdfPassword) throw new Error('Enter a password.');
        endpoint = protectMode === 'protect' ? '/pdf/protect' : '/pdf/unlock';
        fd.append('password', pdfPassword);
      }

      const res = await runPdfTool(endpoint, fd);
      onComplete(file.size, res.result, res.stats);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="tools-layout">
      <div className="tool-sidebar space-y-3">
        <h2 className="tool-sidebar-heading">PDF & Document Suite</h2>
        <div className="tool-list">
          {TOOLS.map((t) => {
            const Icon = t.icon;
            const active = activeTool === t.id;
            return (
              <motion.button
                key={t.id}
                whileTap={{ scale: 0.98 }}
                type="button"
                onClick={() => selectTool(t.id)}
                className={`tool-item flex items-center gap-4 rounded-xl border text-left transition-colors ${
                  active
                    ? 'border-[var(--brand)] bg-[var(--brand-soft)]/70 dark:border-[var(--brand)] dark:bg-[var(--brand-soft)]'
                    : 'border-neutral-200 bg-white hover:border-neutral-300 dark:border-neutral-800 dark:bg-[var(--surface)] dark:hover:border-neutral-700'
                }`}
              >
                <div
                  className={`mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg ${
                    active
                      ? 'bg-[var(--brand)] text-white'
                      : 'bg-[var(--brand-soft)] text-[var(--brand-ink)] dark:bg-neutral-800'
                  }`}
                >
                  <Icon className="h-4 w-4" />
                </div>
                <div className="min-w-0">
                  <p className="tool-item-title">{t.label}</p>
                  <p className="tool-item-description">
                    {t.desc}
                  </p>
                </div>
              </motion.button>
            );
          })}
        </div>
      </div>

      <div className="tool-workspace space-y-6 rounded-xl border border-neutral-200 bg-white dark:border-neutral-800 dark:bg-[var(--surface)]">
        <div>
          <h3 className="tool-workspace-title">
            {TOOLS.find((t) => t.id === activeTool)?.label}
          </h3>
          <p className="tool-workspace-description">
            {TOOLS.find((t) => t.id === activeTool)?.desc}
          </p>
        </div>

        {/* File input area */}
        {activeTool === 'img2pdf' ? (
          <label className="flex cursor-pointer flex-col items-center justify-center rounded-xl border border-dashed border-neutral-300 p-6 text-center hover:border-[var(--brand)] dark:border-neutral-700">
            <FileUp className="h-6 w-6 text-[var(--brand-ink)]" />
            <span className="mt-2 text-xs font-medium">
              {multiFiles.length > 0
                ? `${multiFiles.length} image(s) selected`
                : 'Select multiple PNG, JPG, or WebP images'}
            </span>
            <input
              type="file"
              accept="image/*"
              multiple
              className="hidden"
              onChange={(e) => setMultiFiles(Array.from(e.target.files || []))}
            />
          </label>
        ) : activeTool === 'compare' ? (
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="flex cursor-pointer flex-col items-center justify-center rounded-xl border border-dashed border-neutral-300 p-4 text-center hover:border-[var(--brand)] dark:border-neutral-700">
              <FileUp className="h-5 w-5 text-[var(--brand-ink)]" />
              <span className="mt-1.5 text-xs font-medium truncate max-w-full">
                {file ? file.name : 'Original file (A)'}
              </span>
              <input
                type="file"
                accept=".pdf,.docx,.md,.txt,.html"
                className="hidden"
                onChange={(e) => setFile(e.target.files?.[0] || null)}
              />
            </label>
            <label className="flex cursor-pointer flex-col items-center justify-center rounded-xl border border-dashed border-neutral-300 p-4 text-center hover:border-[var(--brand)] dark:border-neutral-700">
              <FileUp className="h-5 w-5 text-[var(--brand-ink)]" />
              <span className="mt-1.5 text-xs font-medium truncate max-w-full">
                {fileB ? fileB.name : 'Updated file (B)'}
              </span>
              <input
                type="file"
                accept=".pdf,.docx,.md,.txt,.html"
                className="hidden"
                onChange={(e) => setFileB(e.target.files?.[0] || null)}
              />
            </label>
          </div>
        ) : (
          <label className="flex cursor-pointer items-center justify-between rounded-xl border border-dashed border-neutral-300 px-4 py-4 hover:border-[var(--brand)] dark:border-neutral-700">
            <div className="flex items-center gap-3 min-w-0">
              <FileUp className="h-5 w-5 shrink-0 text-[var(--brand-ink)]" />
              <span className="truncate text-xs font-medium">
                {file ? `${file.name} (${formatBytes(file.size)})` : 'Choose PDF file (up to 100 MB)'}
              </span>
            </div>
            <span className="shrink-0 rounded-lg bg-[var(--brand-soft)] px-3 py-1 text-xs font-medium text-[var(--brand-ink)] dark:bg-neutral-800 dark:text-[var(--brand-ink)]">
              Browse
            </span>
            <input
              type="file"
              accept=".pdf,application/pdf"
              className="hidden"
              onChange={(e) => {
                setFile(e.target.files?.[0] || null);
                setAllowUncheckedImages(false);
              }}
            />
          </label>
        )}

        {/* Tool-specific controls */}
        {activeTool === 'redact' && (
          <div className="space-y-3 rounded-xl bg-neutral-50 p-4 text-xs dark:bg-[var(--raised)]">
            <label className="flex items-center gap-2 font-medium">
              <input
                type="checkbox"
                checked={stripMeta}
                onChange={(e) => setStripMeta(e.target.checked)}
                className="accent-[var(--brand)]"
              />
              Strip hidden author, device & XMP metadata
            </label>
            <p className="text-amber-700 dark:text-amber-300">
              Images are OCR-checked when possible. If OCR is unavailable or finds no text, the tool stops unless you explicitly allow image text to remain unredacted.
            </p>
            <label className="flex items-start gap-2 font-medium">
              <input
                type="checkbox"
                checked={allowUncheckedImages}
                onChange={(e) => setAllowUncheckedImages(e.target.checked)}
                className="mt-0.5 accent-[var(--brand)]"
              />
              Continue if images cannot be checked; I understand image PII may remain visible.
            </label>
            <div className="space-y-1">
              <label className="block text-neutral-500 dark:text-neutral-400">
                Extra words/names to redact (comma-separated, optional)
              </label>
              <input
                type="text"
                value={customTerms}
                onChange={(e) => setCustomTerms(e.target.value)}
                placeholder="e.g. John Doe, Secret Project, 12345"
                className="w-full rounded-lg border border-neutral-200 bg-white px-3 py-2 text-xs outline-none focus:border-[var(--brand)] dark:border-neutral-800 dark:bg-[var(--surface)]"
              />
            </div>
          </div>
        )}

        {(activeTool === 'split' || activeTool === 'rotate') && (
          <div className="grid gap-3 rounded-xl bg-neutral-50 p-4 text-xs dark:bg-[var(--raised)] sm:grid-cols-2">
            <div className="space-y-1">
              <label className="block text-neutral-500 dark:text-neutral-400">
                Pages (e.g. &quot;1-3, 5&quot; or &quot;all&quot;)
              </label>
              <input
                type="text"
                value={pagesSpec}
                onChange={(e) => setPagesSpec(e.target.value)}
                placeholder="all"
                className="w-full rounded-lg border border-neutral-200 bg-white px-3 py-2 text-xs outline-none focus:border-[var(--brand)] dark:border-neutral-800 dark:bg-[var(--surface)]"
              />
            </div>
            {activeTool === 'rotate' && (
              <div className="space-y-1">
                <label className="block text-neutral-500 dark:text-neutral-400">Angle</label>
                <select
                  value={rotateAngle}
                  onChange={(e) => setRotateAngle(Number(e.target.value))}
                  className="w-full rounded-lg border border-neutral-200 bg-white px-3 py-2 text-xs outline-none dark:border-neutral-800 dark:bg-[var(--surface)]"
                >
                  <option value={90}>90° Clockwise</option>
                  <option value={180}>180° Flip</option>
                  <option value={270}>270° (90° Counter-clockwise)</option>
                </select>
              </div>
            )}
          </div>
        )}

        {activeTool === 'watermark' && (
          <div className="grid gap-3 rounded-xl bg-neutral-50 p-4 text-xs dark:bg-[var(--raised)] sm:grid-cols-2">
            <div className="space-y-1">
              <label className="block text-neutral-500 dark:text-neutral-400">Watermark text</label>
              <input
                type="text"
                value={watermarkText}
                onChange={(e) => setWatermarkText(e.target.value)}
                className="w-full rounded-lg border border-neutral-200 bg-white px-3 py-2 text-xs outline-none focus:border-[var(--brand)] dark:border-neutral-800 dark:bg-[var(--surface)]"
              />
            </div>
            <div className="space-y-1">
              <label className="block text-neutral-500 dark:text-neutral-400">
                Opacity ({Math.round(watermarkOpacity * 100)}%)
              </label>
              <input
                type="range"
                min={0.1}
                max={0.7}
                step={0.05}
                value={watermarkOpacity}
                onChange={(e) => setWatermarkOpacity(Number(e.target.value))}
                className="mt-2 w-full accent-[var(--brand)]"
              />
            </div>
          </div>
        )}

        {activeTool === 'numbers' && (
          <div className="rounded-xl bg-neutral-50 p-4 text-xs dark:bg-[var(--raised)]">
            <label className="block text-neutral-500 dark:text-neutral-400">Start numbering at</label>
            <input
              type="number"
              min={1}
              value={startPageNum}
              onChange={(e) => setStartPageNum(Number(e.target.value))}
              className="mt-1 w-32 rounded-lg border border-neutral-200 bg-white px-3 py-2 text-xs outline-none focus:border-[var(--brand)] dark:border-neutral-800 dark:bg-[var(--surface)]"
            />
          </div>
        )}

        {activeTool === 'protect' && (
          <div className="space-y-3 rounded-xl bg-neutral-50 p-4 text-xs dark:bg-[var(--raised)]">
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => setProtectMode('protect')}
                className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 font-medium ${
                  protectMode === 'protect'
                    ? 'bg-[var(--brand)] text-white'
                    : 'border border-neutral-200 dark:border-neutral-800'
                }`}
              >
                <Lock className="h-3.5 w-3.5" />
                Lock (AES-256)
              </button>
              <button
                type="button"
                onClick={() => setProtectMode('unlock')}
                className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 font-medium ${
                  protectMode === 'unlock'
                    ? 'bg-[var(--brand)] text-white'
                    : 'border border-neutral-200 dark:border-neutral-800'
                }`}
              >
                <Unlock className="h-3.5 w-3.5" />
                Unlock PDF
              </button>
            </div>
            <input
              type="password"
              value={pdfPassword}
              onChange={(e) => setPdfPassword(e.target.value)}
              placeholder={protectMode === 'protect' ? 'Set new PDF password…' : 'Enter current PDF password…'}
              className="w-full rounded-lg border border-neutral-200 bg-white px-3 py-2 text-xs outline-none focus:border-[var(--brand)] dark:border-neutral-800 dark:bg-[var(--surface)]"
            />
          </div>
        )}

        {error && (
          <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700 dark:border-red-900/50 dark:bg-red-950/30 dark:text-red-400">
            {error}
          </div>
        )}

        <motion.button
          whileHover={{ y: -1 }}
          whileTap={{ scale: 0.98 }}
          type="button"
          disabled={loading}
          onClick={handleRun}
          className="flex w-full items-center justify-center gap-2 rounded-xl bg-[var(--brand)] py-2.5 text-sm font-medium text-white transition-colors hover:bg-[var(--brand-hover)] disabled:opacity-60"
        >
          {loading && <Loader2 className="h-4 w-4 animate-spin" />}
          {loading ? 'Processing…' : `Run ${TOOLS.find((t) => t.id === activeTool)?.label}`}
        </motion.button>

        {diffResult && (
          <div className="space-y-3 rounded-xl border border-neutral-200 bg-neutral-50 p-4 dark:border-neutral-800 dark:bg-[var(--raised)]">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <div className="flex items-center gap-2 font-semibold">
                <CheckCircle2 className="h-4 w-4 text-emerald-500" />
                Similarity: {diffResult.similarity_pct}%
              </div>
              <div className="flex gap-3 font-mono">
                <span className="text-emerald-500">+{diffResult.added_lines} added</span>
                <span className="text-red-400">-{diffResult.removed_lines} removed</span>
              </div>
            </div>
            <div className="max-h-64 overflow-y-auto rounded-lg border border-neutral-200 bg-white p-2 font-mono text-[11px] dark:border-neutral-800 dark:bg-[var(--surface)]">
              {diffResult.diff.length === 0 ? (
                <p className="p-2 text-neutral-500">No text differences found.</p>
              ) : (
                diffResult.diff.map((line, i) => (
                  <div
                    key={i}
                    className={`whitespace-pre-wrap px-2 py-0.5 ${
                      line.kind === 'add'
                        ? 'bg-emerald-500/15 text-emerald-400'
                        : line.kind === 'del'
                        ? 'bg-red-500/15 text-red-400'
                        : line.kind === 'hunk'
                        ? 'text-[var(--brand-ink)]'
                        : 'text-neutral-500'
                    }`}
                  >
                    {line.kind === 'add' ? '+ ' : line.kind === 'del' ? '- ' : '  '}
                    {line.text}
                  </div>
                ))
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
