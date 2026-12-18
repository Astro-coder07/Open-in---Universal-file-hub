import { useState } from 'react';
import { ArrowDown, ArrowUp, Download, Image as ImageIcon, Layers3, Play, Plus, Save, X } from 'lucide-react';
import { runImageRecipe } from '../imageWorkflows';
import { analyzeFile } from '../api';
import ShareButton from './ShareButton';
import QualityControl from './QualityControl';

import { STEP_LABELS, RECIPES, downloadFile } from './WorkflowParts';

export default function RecipeEditor() {
  const [file, setFile] = useState(null);
  const [recipe, setRecipe] = useState(RECIPES[0]);
  const [saved, setSaved] = useState(() => {
    try { return JSON.parse(localStorage.getItem('openin_recipes') || '[]'); } catch { return []; }
  });
  const [name, setName] = useState('');
  const [output, setOutput] = useState(null);
  const [shareLink, setShareLink] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  function chooseRecipe(value) { setRecipe(value); setOutput(null); setShareLink(''); }
  function addStep(type) {
    const step = type === 'crop' ? { type, x: 0.1, y: 0.1, w: 0.8, h: 0.8 } : { type };
    setRecipe((prev) => ({ ...prev, steps: [...prev.steps, step] }));
  }
  function move(index, delta) {
    setRecipe((prev) => {
      const steps = [...prev.steps];
      [steps[index], steps[index + delta]] = [steps[index + delta], steps[index]];
      return { ...prev, steps };
    });
  }
  function save() {
    if (!name.trim()) return setError('Enter a name for the recipe.');
    const next = [...saved.filter((r) => r.name !== name.trim()), { ...recipe, name: name.trim() }];
    setSaved(next);
    localStorage.setItem('openin_recipes', JSON.stringify(next));
    setError('');
  }
  async function run() {
    if (!file) return setError('Choose an image first.');
    setBusy(true); setError(''); setOutput(null); setShareLink('');
    try {
      const result = await runImageRecipe(file, recipe.steps, recipe.format, recipe.quality);
      setOutput(result);
      if (recipe.share) {
        const info = await analyzeFile(result);
        setShareLink('/files/' + info.file_id + '/download');
      }
    }
    catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }
  return <section className="glass-panel space-y-5 p-5 sm:p-7">
    <div><h2 className="text-xl font-semibold">Image recipes</h2><p className="text-sm opacity-70">Run reusable steps in order on your device.</p></div>
    <div className="flex flex-wrap gap-2">{[...RECIPES, ...saved].map((item, i) => <button type="button" className="glass-action" key={i} onClick={() => chooseRecipe(item)}><Layers3 size={15} /> {item.name}</button>)}</div>
    <label className="glass-action cursor-pointer"><ImageIcon size={16} /> {file?.name || 'Choose image'}<input type="file" accept="image/*" hidden onChange={(e) => { setFile(e.target.files?.[0] || null); setOutput(null); }} /></label>
    <div className="space-y-2">{recipe.steps.map((step, i) => <div key={i} className="glass-row">
      <span className="flex-1">{i + 1}. {STEP_LABELS[step.type]}</span>
      <button type="button" aria-label="Move up" disabled={i === 0} onClick={() => move(i, -1)}><ArrowUp size={16} /></button>
      <button type="button" aria-label="Move down" disabled={i === recipe.steps.length - 1} onClick={() => move(i, 1)}><ArrowDown size={16} /></button>
      <button type="button" aria-label="Remove step" onClick={() => setRecipe((p) => ({ ...p, steps: p.steps.filter((_, n) => n !== i) }))}><X size={16} /></button>
    </div>)}</div>
    <div className="flex flex-wrap gap-2">
      <button type="button" className="glass-action" onClick={() => addStep('rotate')}><Plus size={15} /> Rotate</button>
      <button type="button" className="glass-action" onClick={() => addStep('crop')}><Plus size={15} /> Center crop</button>
      <button type="button" className="glass-action" onClick={() => addStep('ai-background')}><Plus size={15} /> AI background</button>
      <select className="glass-input" value={recipe.format} onChange={(e) => setRecipe((p) => ({ ...p, format: e.target.value }))} aria-label="Output format">
        <option value="webp">WebP</option><option value="png">PNG</option><option value="jpg">JPEG</option>
      </select>
      <QualityControl value={Math.round(recipe.quality * 100)} onChange={(value) => setRecipe((p) => ({ ...p, quality: value / 100 }))} />
    </div>
    <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={Boolean(recipe.share)} onChange={(e) => setRecipe((p) => ({ ...p, share: e.target.checked }))} /> Create a share link after export</label>
    <div className="flex flex-wrap gap-2"><input className="glass-input" placeholder="Recipe name" value={name} onChange={(e) => setName(e.target.value)} /><button type="button" className="glass-action" onClick={save}><Save size={15} /> Save preset</button></div>
    <div className="flex flex-wrap gap-2"><button type="button" className="glass-primary" disabled={busy} onClick={run}><Play size={16} /> {busy ? 'Running' : 'Run recipe'}</button>
      {output && <><button type="button" className="glass-action" onClick={() => downloadFile(output)}><Download size={16} /> Download</button><ShareButton file={output} url={shareLink || undefined} name={output.name} className="glass-action" /></>}
    </div>
    {error && <p role="alert" className="text-sm text-rose-400">{error}</p>}
  </section>;
}

