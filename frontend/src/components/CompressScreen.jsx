import { useEffect, useState } from 'react';
import { Loader2, Minimize2 } from 'lucide-react';
import { formatBytes } from '../api';
import { compressImage } from '../imageWorkflows';
import ComparePreview from './ComparePreview';

const LEVELS = ['low', 'medium', 'high'];

export default function CompressScreen({ fileInfo, originalFile, initialTargetKb = '', loading, onCompress, onBack }) {
  const [levelIdx, setLevelIdx] = useState(1);
  const [targetKb, setTargetKb] = useState(initialTargetKb);
  const [preview, setPreview] = useState(null);
  const [previewError, setPreviewError] = useState('');

  const level = LEVELS[levelIdx];
  useEffect(() => {
    if (!originalFile?.type.startsWith('image/')) return;
    let active = true;
    const timer = setTimeout(() => {
      compressImage(originalFile, level, targetKb).then((file) => {
        if (active) { setPreview(file); setPreviewError(''); }
      }).catch((error) => { if (active) setPreviewError(error.message); });
    }, 250);
    return () => { active = false; clearTimeout(timer); };
  }, [originalFile, level, targetKb]);

  return (
    <div className="mx-auto max-w-md space-y-6 rounded-xl border border-neutral-200 bg-white p-6 dark:border-neutral-800 dark:bg-[var(--surface)]">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-base font-semibold">Compress file</h2>
          <p className="text-sm text-neutral-500 dark:text-neutral-400">
            {fileInfo.name} ·{' '}
            <span className="font-mono">{formatBytes(fileInfo.size_bytes)}</span>
          </p>
        </div>
        <Minimize2 className="h-5 w-5 text-[var(--brand-ink)]" />
      </div>

      <div className="space-y-2">
        <div className="flex justify-between text-sm">
          <span className="font-medium">Compression level</span>
          <span className="capitalize text-[var(--brand-ink)]">{level}</span>
        </div>
        <input
          type="range"
          min={0}
          max={2}
          step={1}
          value={levelIdx}
          onChange={(e) => setLevelIdx(Number(e.target.value))}
          className="w-full accent-[var(--brand)]"
        />
        <div className="flex justify-between text-xs text-neutral-500 dark:text-neutral-400">
          <span>Low</span>
          <span>Medium</span>
          <span>High</span>
        </div>
      </div>

      <div className="space-y-1.5">
        <label className="block text-sm font-medium">Make it under (optional)</label>
        <div className="flex items-center gap-2">
          <input
            type="number"
            min={1}
            placeholder="e.g. 200"
            value={targetKb}
            onChange={(e) => setTargetKb(e.target.value)}
            className="w-full rounded-xl border border-neutral-200 bg-neutral-50 px-3 py-2 text-sm outline-none focus:border-[var(--brand)] dark:border-neutral-700 dark:bg-[var(--raised)]"
          />
          <span className="font-mono text-sm text-neutral-500">KB</span>
        </div>
      </div>

      <ComparePreview original={originalFile} output={preview} />
      {previewError && <p role="status" className="text-sm">{previewError}</p>}
      <div className="sticky-action-bar">
        <button
          type="button"
          onClick={onBack}
          className="flex-1 rounded-xl border border-neutral-200 py-2.5 text-sm font-medium text-neutral-600 hover:bg-neutral-100 dark:border-neutral-800 dark:text-neutral-400 dark:hover:bg-neutral-800/50"
        >
          Back
        </button>
        <button
          type="button"
          disabled={loading}
          onClick={() => onCompress(level, targetKb)}
          className="flex flex-[2] items-center justify-center gap-2 rounded-xl bg-[var(--brand)] py-2.5 text-sm font-medium text-white transition-colors hover:bg-[var(--brand-hover)] disabled:opacity-60"
        >
          {loading && <Loader2 className="h-4 w-4 animate-spin" />}
          {loading ? 'Compressing…' : 'Compress'}
        </button>
      </div>
    </div>
  );
}
