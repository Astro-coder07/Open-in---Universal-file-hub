import { useState } from 'react';
import { ArrowRightLeft, Download, LayoutList, Minimize2, Pencil, ShieldAlert, X } from 'lucide-react';
import { formatBytes } from '../api';
import ShareButton from './ShareButton';
import RadialActions, { wheelActions } from './RadialActions';

const row = 'flex w-full items-center gap-3 rounded-lg px-3 py-3 text-left text-sm hover:bg-neutral-100 disabled:opacity-40 dark:hover:bg-neutral-800';

export default function ActionMenu({ info, file, loading, onSelect, onCompress, onRedact, onClose, onDropFiles }) {
  const [radial, setRadial] = useState(true);
  const convert = info.options.filter((o) => o.id !== 'compress' && o.id !== 'edit');
  const onWheel = radial ? wheelActions(info.options).map((o) => o.id) : [];
  const listed = convert.filter((o) => !onWheel.includes(o.id));
  const has = (id) => info.options.some((o) => o.id === id);
  return (
    <div className="glass-panel mx-auto max-w-lg rounded-xl border border-neutral-200 bg-white p-3 dark:border-neutral-700 dark:bg-[var(--surface)]">
      <div className="flex items-center gap-3 border-b border-neutral-200 px-3 py-2 dark:border-neutral-700">
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-medium">{info.name}</p>
          <p className="text-xs text-neutral-500">{loading ? 'Working' : formatBytes(info.size_bytes)}</p>
        </div>
        <button type="button" aria-label="Toggle action view" title={radial ? 'Show as list' : 'Show as wheel'} aria-pressed={!radial} onClick={() => setRadial((v) => !v)} className="p-2"><LayoutList size={17} /></button>
        <button type="button" aria-label="Close" onClick={onClose} className="p-2"><X className="h-4 w-4" /></button>
      </div>

      {radial && <RadialActions info={info} loading={loading} onSelect={onSelect} onDropFiles={onDropFiles} />}

      <div className="flex flex-wrap py-1">
        {file && <ShareButton file={file} url={'/files/' + info.file_id + '/download'} name={file.name} className={row} />}
        {file && (
          <button type="button" className={row} onClick={() => {
            const a = document.createElement('a');
            a.href = URL.createObjectURL(file); a.download = file.name; a.click();
          }}><Download className="h-4 w-4" /> Save a copy</button>
        )}
      </div>

      {listed.length > 0 && <div className="border-t border-neutral-200 py-1 dark:border-neutral-700">
        {listed.map((o) => (
          <button key={o.id} type="button" disabled={loading} className={row} onClick={() => onSelect(o)}>
            <ArrowRightLeft className="h-4 w-4" /> Convert to {o.label}
          </button>
        ))}
      </div>}

      <div className="border-t border-neutral-200 py-1 dark:border-neutral-700">
        {has('compress') && [['Compress', 0], ['Compress under 200 KB', 200], ['Compress under 100 KB', 100]].filter(([, kb]) => kb || !onWheel.includes('compress')).map(([label, kb]) => (
          <button key={label} type="button" disabled={loading} className={row} onClick={() => onCompress('medium', kb || undefined)}>
            <Minimize2 className="h-4 w-4" /> {label}
          </button>
        ))}
        {has('edit') && !onWheel.includes('edit') && <button type="button" disabled={loading} className={row} onClick={() => onSelect({ id: 'edit' })}><Pencil className="h-4 w-4" /> Edit</button>}
        {info.type === 'pdf' && <button type="button" className={row} onClick={onRedact}><ShieldAlert className="h-4 w-4" /> Redact personal details</button>}
      </div>
    </div>
  );
}
