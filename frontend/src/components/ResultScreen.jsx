import { CheckCircle2, Download, RotateCcw, ShieldCheck } from 'lucide-react';
import { formatBytes } from '../api';
import ShareButton from './ShareButton';
import ComparePreview from './ComparePreview';

export default function ResultScreen({
  originalSize,
  originalFile,
  result,
  stats,
  onReset,
  onExpired,
  onDownloadError,
}) {
  const savedPct =
    originalSize && result?.size_bytes && originalSize > result.size_bytes
      ? Math.round(((originalSize - result.size_bytes) / originalSize) * 100)
      : null;

  async function downloadResult(event) {
    if (result.localFile) return;
    event.preventDefault();
    try {
      const response = await fetch(result.download_url);
      if (response.status === 404) {
        onExpired?.();
        return;
      }
      if (!response.ok) throw new Error(`Download failed (HTTP ${response.status}).`);
      const objectUrl = URL.createObjectURL(await response.blob());
      const anchor = document.createElement('a');
      anchor.href = objectUrl;
      anchor.download = result.name;
      anchor.click();
      setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
    } catch (error) {
      onDownloadError?.(error.message || 'Download failed.');
    }
  }

  return (
    <div className="mx-auto max-w-2xl space-y-6 rounded-xl border border-neutral-200 bg-white p-6 dark:border-neutral-800 dark:bg-[var(--surface)]">
      <div className="flex items-start justify-between">
        <div className="flex items-center gap-3 min-w-0">
          <CheckCircle2 className="h-6 w-6 shrink-0 text-emerald-600 dark:text-emerald-400" />
          <div className="min-w-0">
            <h2 className="text-base font-semibold">Ready</h2>
            <p className="truncate text-sm text-neutral-500 dark:text-neutral-400">
              {result.name}
            </p>
          </div>
        </div>
        {savedPct !== null && (
          <span className="shrink-0 rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-700 dark:bg-emerald-950/50 dark:text-emerald-400">
            Saved {savedPct}%
          </span>
        )}
      </div>

      {result.warning && (
        <p role="status" className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-3 text-sm text-amber-800 dark:text-amber-300">
          {result.warning}
        </p>
      )}

      <ComparePreview original={originalFile?.size === originalSize ? originalFile : null} output={result.localFile} outputUrl={result.download_url} outputSize={result.size_bytes} />
      <div className="grid grid-cols-2 gap-3 rounded-xl bg-neutral-50 p-3.5 text-sm dark:bg-[var(--raised)]">
        <div>
          <p className="text-xs text-neutral-500 dark:text-neutral-400">Original</p>
          <p className="mt-0.5 font-mono font-medium">
            {originalSize ? formatBytes(originalSize) : '—'}
          </p>
        </div>
        <div>
          <p className="text-xs text-neutral-500 dark:text-neutral-400">Output</p>
          <p className="mt-0.5 font-mono font-medium">{formatBytes(result.size_bytes)}</p>
        </div>
      </div>

      {stats && (
        <div className="flex items-start gap-2 rounded-xl border border-emerald-500/20 bg-emerald-500/10 p-3 text-xs text-emerald-400">
          <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0" />
          <div>
            Automated findings redacted: {stats.emails || 0} email(s), {stats.phones || 0} phone(s),{' '}
            {stats.cards_or_ids || 0} ID/card(s), {stats.custom || 0} custom term(s). Metadata
            fields scrubbed: {stats.metadata_stripped || 0}. Review the PDF before sharing;
            automated detection may miss content.
          </div>
        </div>
      )}

      <div className="flex flex-wrap gap-3">
        <ShareButton {...(result.localFile ? { file: result.localFile } : { url: result.download_url, name: result.name })} onExpired={onExpired} className="flex w-full items-center justify-center gap-2 rounded-xl border border-[var(--brand)] py-2.5 text-sm font-medium" />
        <button
          type="button"
          onClick={onReset}
          className="flex flex-1 items-center justify-center gap-2 rounded-xl border border-neutral-200 py-2.5 text-sm font-medium text-neutral-600 hover:bg-neutral-100 dark:border-neutral-800 dark:text-neutral-400 dark:hover:bg-neutral-800/50"
        >
          <RotateCcw className="h-4 w-4" />
          New file
        </button>
        <a
          href={result.download_url}
          download={result.name}
          onClick={downloadResult}
          className="result-download-button flex flex-[2] items-center justify-center gap-2 rounded-xl py-2.5 text-sm font-medium text-white transition-colors"
        >
          <Download className="h-4 w-4" />
          Download
        </a>
      </div>
    </div>
  );
}
