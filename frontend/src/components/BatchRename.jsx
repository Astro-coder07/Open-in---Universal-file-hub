import { useState } from 'react';
import { ArrowRight, Download, Type } from 'lucide-react';

import { downloadFile } from './WorkflowParts';

export default function BatchRename() {
  const [files, setFiles] = useState([]);
  const [pattern, setPattern] = useState('{n}-{name}');
  const [start, setStart] = useState(1);
  const names = files.map((file, i) => {
    const dot = file.name.lastIndexOf('.');
    const base = dot > 0 ? file.name.slice(0, dot) : file.name;
    const ext = dot > 0 ? file.name.slice(dot) : '';
    const value = pattern.replaceAll('{name}', base).replaceAll('{n}', String(start + i)).replaceAll('{date}', new Date().toISOString().slice(0, 10));
    return (value.trim().replace(/[\\/:*?"<>|]/g, '_') || base) + ext;
  });
  return <section className="glass-panel space-y-5 p-5 sm:p-7">
    <div><h2 className="text-xl font-semibold">Batch rename</h2><p className="text-sm opacity-70">Preview names before downloading each file.</p></div>
    <label className="glass-action cursor-pointer"><Type size={16} /> Choose files<input type="file" multiple hidden onChange={(e) => setFiles(Array.from(e.target.files || []))} /></label>
    <div className="flex flex-wrap gap-3"><input className="glass-input" value={pattern} onChange={(e) => setPattern(e.target.value)} aria-label="Name pattern" /><input type="number" min="1" className="glass-input w-24" value={start} onChange={(e) => setStart(Number(e.target.value) || 1)} aria-label="Starting number" /></div>
    <p className="text-sm opacity-70">Use {'{name}'}, {'{n}'} and {'{date}'}. The extension is preserved.</p>
    <div className="space-y-2">{files.map((file, i) => <div className="glass-row text-sm" key={i}><span className="min-w-0 truncate">{file.name}</span><ArrowRight size={15} /><span className="min-w-0 flex-1 truncate">{names[i]}</span><button type="button" aria-label="Download renamed file" onClick={() => downloadFile(new File([file], names[i], { type: file.type }))}><Download size={16} /></button></div>)}</div>
  </section>;
}

