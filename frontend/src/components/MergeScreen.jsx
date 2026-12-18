import { useState } from 'react';
import { motion } from 'framer-motion';
import { FilePlus2, Loader2, Trash2, GitMerge } from 'lucide-react';
import { formatBytes } from '../api';

export default function MergeScreen({ loading, onMerge, onBack, initialFiles = [] }) {
  const [files, setFiles] = useState(initialFiles);

  function handleAdd(e) {
    const picked = Array.from(e.target.files || []);
    if (picked.length) setFiles((prev) => [...prev, ...picked]);
  }

  return (
    <div className="mx-auto max-w-md space-y-5 rounded-xl border border-[#E2E2E2] bg-white p-6 shadow-sm dark:border-neutral-800 dark:bg-[var(--surface)]">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-base font-semibold">Merge PDFs</h2>
          <p className="text-xs text-neutral-500 dark:text-neutral-400">
            Combine 2 or more PDF files in order
          </p>
        </div>
        <GitMerge className="h-5 w-5 text-[var(--brand-ink)]" />
      </div>

      <label className="flex cursor-pointer items-center justify-center gap-2 rounded-xl border border-dashed border-[var(--brand)]/60 bg-[var(--brand-soft)]/60 py-4 text-sm font-medium text-[var(--brand-ink)] transition-colors hover:bg-[var(--brand-soft)] dark:border-neutral-700 dark:bg-[var(--raised)] dark:text-[var(--brand-ink)]">
        <FilePlus2 className="h-4 w-4" />
        Add PDF files
        <input type="file" accept=".pdf,application/pdf" multiple className="hidden" onChange={handleAdd} />
      </label>

      {files.length > 0 && (
        <ul className="space-y-2">
          {files.map((f, idx) => (
            <li
              key={`${f.name}-${idx}`}
              className="flex items-center justify-between rounded-xl border border-neutral-200 px-3 py-2 text-xs dark:border-neutral-800"
            >
              <span className="truncate font-medium">{idx + 1}. {f.name}</span>
              <div className="flex items-center gap-2 shrink-0">
                <span className="font-mono text-neutral-400">{formatBytes(f.size)}</span>
                <button
                  type="button"
                  onClick={() => setFiles((prev) => prev.filter((_, i) => i !== idx))}
                  className="text-neutral-400 hover:text-red-500"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}

      <div className="flex gap-3">
        <button
          type="button"
          onClick={onBack}
          className="flex-1 rounded-xl border border-neutral-200 py-2.5 text-sm font-medium text-neutral-600 hover:bg-neutral-100 dark:border-neutral-800 dark:text-neutral-400"
        >
          Back
        </button>
        <motion.button
          whileHover={{ y: -1 }}
          whileTap={{ scale: 0.97 }}
          type="button"
          disabled={loading || files.length < 2}
          onClick={() => onMerge(files)}
          className="flex flex-[2] items-center justify-center gap-2 rounded-xl bg-[var(--brand)] py-2.5 text-sm font-medium text-white transition-colors hover:bg-[var(--brand-hover)] disabled:opacity-50"
        >
          {loading && <Loader2 className="h-4 w-4 animate-spin" />}
          {loading ? 'Merging…' : `Merge ${files.length} PDFs`}
        </motion.button>
      </div>
    </div>
  );
}
