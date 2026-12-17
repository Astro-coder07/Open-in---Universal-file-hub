import { useState } from 'react';
import { Loader2, Minimize2 } from 'lucide-react';
import { formatBytes } from '../api';

const LEVELS = ['low', 'medium', 'high'];

export default function CompressScreen({ fileInfo, loading, onCompress, onBack }) {
  const [levelIdx, setLevelIdx] = useState(1);
  const [targetKb, setTargetKb] = useState('');

  const level = LEVELS[levelIdx];

  return (
    <div className="mx-auto max-w-md space-y-6 rounded-xl border border-neutral-200 bg-white p-6 dark:border-neutral-800 dark:bg-[#1D1D1D]">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-base font-semibold">Compress file</h2>
          <p className="text-sm text-neutral-500 dark:text-neutral-400">
            {fileInfo.name} ·{' '}
            <span className="font-mono">{formatBytes(fileInfo.size_bytes)}</span>
          </p>
        </div>
        <Minimize2 className="h-5 w-5 text-[#0F7B5F]" />
      </div>

      <div className="space-y-2">
        <div className="flex justify-between text-sm">
          <span className="font-medium">Compression level</span>
          <span className="capitalize text-[#0F7B5F]">{level}</span>
        </div>
        <input
          type="range"
          min={0}
          max={2}
          step={1}
          value={levelIdx}
          onChange={(e) => setLevelIdx(Number(e.target.value))}
          className="w-full accent-[#0F7B5F]"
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
            className="w-full rounded-xl border border-neutral-200 bg-neutral-50 px-3 py-2 text-sm outline-none focus:border-[#0F7B5F] dark:border-neutral-700 dark:bg-[#141414]"
          />
          <span className="font-mono text-sm text-neutral-500">KB</span>
        </div>
      </div>

      <div className="flex gap-3">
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
          className="flex flex-[2] items-center justify-center gap-2 rounded-xl bg-[#0F7B5F] py-2.5 text-sm font-medium text-white transition-colors hover:bg-[#0B5E49] disabled:opacity-60"
        >
          {loading && <Loader2 className="h-4 w-4 animate-spin" />}
          {loading ? 'Compressing…' : 'Compress'}
        </button>
      </div>
    </div>
  );
}
