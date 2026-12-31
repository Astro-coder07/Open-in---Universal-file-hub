import { useState } from 'react';
import { ArrowUpRight, Download, FileStack, Image, Layers3, Loader2, MousePointer2, UploadCloud, Sparkles } from 'lucide-react';
import { formatBytes } from '../api';

const TARGETS = [['', 'Original'], ['pdf', 'PDF'], ['docx', 'DOCX'], ['md', 'MD'], ['txt', 'TXT'], ['html', 'HTML'], ['zip', 'ZIP']];
const PRESETS = [
  ['Shrink under 200 KB', 'For job and exam portals', 'compress-200'],
  ['PDF to Markdown', 'For study notes', 'md', '.pdf'],
  ['PDF pages to images', 'One ZIP of PNGs', 'zip', '.pdf'],
];
const TOOLS = [['redact', 'Redact personal details'], ['compare', 'Compare two documents'], ['split', 'All PDF tools']];
const row = 'flex w-full cursor-pointer items-center justify-between gap-4 border-b border-white/10 py-3 text-left text-sm text-white/70 transition hover:text-white';

export default function Home({ loading, picker, pickFiles, quickTarget, setQuickTarget, onPreset, openTool, history, onStudio, onDocuments, onWheelSetup }) {
  const [over, setOver] = useState(false);
  return (
    <div className="home-experience">
      <section className="home-hero">
        <div className="home-kicker"><Sparkles size={14} /> UNIVERSAL FILE HUB</div>
        <h1 className="home-title">One file.<br/><span>Many possibilities.</span></h1>
        <p className="home-subtitle">A private workspace to convert, edit and organise your files.</p>
        <div
          onDragOver={(e) => { e.preventDefault(); setOver(true); }}
          onDragLeave={() => setOver(false)}
          onDrop={(e) => { e.preventDefault(); setOver(false); pickFiles(e.dataTransfer.files); }}
          className={`home-dropzone ${over ? 'home-dropzone-active' : ''}`}
        >
          <div className="home-drop-copy">
            <div className="home-upload-icon"><UploadCloud size={25}/></div>
            <h2>{over ? 'Drop your files here' : 'Share a file to Open in,'}<br/>{over ? 'and let’s get started.' : 'or choose a file below.'}</h2>
            <p>Drag and drop, paste with Ctrl+V, or browse your device.</p>
            <button type="button" disabled={loading} onClick={() => picker.current.click()} className="home-primary">
              {loading ? <Loader2 className="animate-spin" size={18}/> : <UploadCloud size={18}/>}
              {loading ? 'Working…' : 'Choose files'}
            </button>
            <span className="home-file-note">Up to 100 MB per file</span>
          </div>
        </div>
        <div className="home-format-row">
          <span>QUICK EXPORT</span>
          {TARGETS.map(([v, label]) => <button key={v} type="button" aria-pressed={quickTarget === v} onClick={() => setQuickTarget(v)} className={quickTarget === v ? 'format-chip active' : 'format-chip'}>{label}</button>)}
        </div>
      </section>

      <section className="home-tool-grid">
        <button type="button" className="home-tool-card" onClick={() => onStudio('image')}><span className="home-tool-icon"><Image size={21}/></span><b>Image studio</b><small>Crop, annotate and export locally</small><ArrowUpRight size={17} className="home-card-arrow"/></button>
        <button type="button" className="home-tool-card" onClick={onDocuments}><span className="home-tool-icon"><FileStack size={21}/></span><b>Document studio</b><small>Arrange pages, scan text and edit</small><ArrowUpRight size={17} className="home-card-arrow"/></button>
        <button type="button" className="home-tool-card" onClick={() => onStudio('recipes')}><span className="home-tool-icon"><Layers3 size={21}/></span><b>Workflow recipes</b><small>Save repeatable file workflows</small><ArrowUpRight size={17} className="home-card-arrow"/></button>
      </section>

      <button type="button" className="home-wheel-link" onClick={onWheelSetup}><MousePointer2 size={18}/><span><b>Desktop action wheel</b><small>Set up Ctrl + Alt + O from any app</small></span><ArrowUpRight size={17}/></button>

      <section className="home-lower-grid">
        <div><div className="home-section-label">QUICK SHORTCUTS</div>{PRESETS.map(([name, hint, target, accept]) => <label key={name} className={row}>{<span>{name}<small className="block text-xs text-white/40">{hint}</small></span>}<input type="file" hidden accept={accept} onChange={(e) => e.target.files[0] && onPreset(e.target.files[0], target)}/><ArrowUpRight size={15}/></label>)}</div>
        <div><div className="home-section-label">DOCUMENT TOOLS</div>{TOOLS.map(([id, name]) => <button key={id} type="button" className={row} onClick={() => openTool(id)}>{name}<ArrowUpRight size={15}/></button>)}</div>
      </section>
      {history.length > 0 && <section className="home-history"><div className="home-section-label">RECENT FILES</div>{history.map((f, i) => <a key={i} href={f.download_url} download={f.name} className={row}><span className="truncate">{f.name}</span><span className="flex items-center gap-3 text-white/45">{formatBytes(f.size_bytes)}<Download size={15}/></span></a>)}</section>}
    </div>
  );
}
