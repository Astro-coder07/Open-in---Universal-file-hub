import { useEffect, useRef, useState } from 'react';
import { Command, FileStack, FileText, FolderOpen, Image, Minimize2, MousePointer2, Search, Sparkles, X } from 'lucide-react';

const commands = [
  { id: 'convert', label: 'Convert a file', terms: 'convert format open', icon: FolderOpen },
  { id: 'compress', label: 'Compress a file', terms: 'compress shrink under 2mb size', icon: Minimize2 },
  { id: 'background', label: 'Remove image background', terms: 'remove bg background image', icon: Image },
  { id: 'merge', label: 'Merge PDFs', terms: 'merge combine pdf', icon: FileStack },
  { id: 'smart', label: 'Open Smart Actions', terms: 'ai studio ocr text document', icon: Sparkles },
  { id: 'viewer', label: 'View a PDF', terms: 'read open pdf viewer document', icon: FileText },
  { id: 'wheel', label: 'Set up Windows action wheel', terms: 'install desktop explorer shortcut ctrl alt o', icon: MousePointer2 },
];

export default function GlobalActions({ onCommand }) {
  const [palette, setPalette] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [query, setQuery] = useState('');
  const [active, setActive] = useState(0);
  const depth = useRef(0);
  const input = useRef(null);
  const previous = useRef(null);
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  const matches = commands.filter((item) => words.every((word) => (item.label + ' ' + item.terms).toLowerCase().includes(word)));
  useEffect(() => {
    const key = (event) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault(); setPalette((value) => !value); setQuery(''); setActive(0);
      } else if (event.key === 'Escape') { setPalette(false); setDragging(false); depth.current = 0; }
    };
    const hasFiles = (event) => Array.from(event.dataTransfer?.types || []).includes('Files');
    const enter = (event) => { if (hasFiles(event)) { event.preventDefault(); depth.current++; setDragging(true); } };
    const leave = (event) => { if (hasFiles(event)) { depth.current = Math.max(0, depth.current - 1); if (!depth.current) setDragging(false); } };
    const over = (event) => { if (hasFiles(event)) event.preventDefault(); };
    const drop = (event) => {
      if (!hasFiles(event)) return;
      event.preventDefault(); depth.current = 0; setDragging(false);
      if (event.dataTransfer.files.length) onCommand('convert', Array.from(event.dataTransfer.files));
    };
    window.addEventListener('keydown', key);
    window.addEventListener('dragenter', enter); window.addEventListener('dragleave', leave);
    window.addEventListener('dragover', over); window.addEventListener('drop', drop);
    return () => {
      window.removeEventListener('keydown', key);
      window.removeEventListener('dragenter', enter); window.removeEventListener('dragleave', leave);
      window.removeEventListener('dragover', over); window.removeEventListener('drop', drop);
    };
  }, [onCommand]);
  useEffect(() => {
    if (palette) { previous.current = document.activeElement; input.current?.focus(); }
    else if (previous.current) { previous.current.focus?.(); previous.current = null; }
  }, [palette]);
  function run(id, files) { setPalette(false); setDragging(false); depth.current = 0; onCommand(id, files, query); }
  return <>
    <button type="button" className="command-trigger" onClick={() => { setQuery(''); setActive(0); setPalette(true); }}>
      <Search size={16} /><span>Search actions</span><kbd><Command size={11} /> K</kbd>
    </button>
    {palette && <div className="global-overlay" onMouseDown={() => setPalette(false)}>
      <section className="command-dialog" role="dialog" aria-modal="true" aria-label="Search actions" onMouseDown={(event) => event.stopPropagation()}>
        <div className="command-input"><Search size={18} /><input ref={input} value={query} placeholder="Type an action, e.g. compress under 2mb"
          onChange={(event) => { setQuery(event.target.value); setActive(0); }}
          onKeyDown={(event) => {
            if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
              event.preventDefault(); if (matches.length) setActive((n) => (n + (event.key === 'ArrowDown' ? 1 : -1) + matches.length) % matches.length);
            } else if (event.key === 'Enter' && matches[active]) run(matches[active].id);
          }} /><button aria-label="Close" onClick={() => setPalette(false)}><X size={18} /></button></div>
        <div className="command-list">{matches.length ? matches.map(({ id, label, icon: Icon }, index) =>
          <button key={id} type="button" className={index === active ? 'command-selected' : ''} onMouseEnter={() => setActive(index)} onClick={() => run(id)}>
            <Icon size={17} /> {label}
          </button>) : <p className="p-3 text-sm">No matching actions.</p>}</div>
      </section>
    </div>}
    {dragging && <div className="global-drop" onDragOver={(event) => event.preventDefault()}
      onDrop={(event) => { event.preventDefault(); event.stopPropagation(); run('convert', Array.from(event.dataTransfer.files)); }}>
      <div className="drop-sheet"><h2>Drop files to open</h2><p>Choose a workspace</p>
        <div className="drop-zones">{commands.slice(0, 3).concat(commands[4]).map(({ id, label, icon: Icon }) =>
          <div key={id} onDragOver={(event) => event.preventDefault()}
            onDrop={(event) => { event.preventDefault(); event.stopPropagation(); run(id, Array.from(event.dataTransfer.files)); }}>
            <Icon size={25} /><span>{label}</span>
          </div>)}</div>
      </div>
    </div>}
  </>;
}
