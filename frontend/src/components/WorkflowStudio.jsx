import { useState } from 'react';
import { Image, Layers3, Sparkles, WandSparkles } from 'lucide-react';
import ImageEditor from './ImageEditor';
import RecipeEditor from './RecipeEditor';
import BatchRename from './BatchRename';
import PlatformPresets from './PlatformPresets';

export default function WorkflowStudio({ initialTab = 'image', initialFile, autoBackground }) {
  const [tab, setTab] = useState(initialTab);
  return <div className="space-y-5 studio-workspace">
    <div className="studio-page-heading">
      <p className="eyebrow">Creative workspace / OPEN IN</p>
      <h1 className="text-3xl font-semibold">Workflow studio</h1>
      <p className="studio-page-description">Prepare images, build repeatable workflows and organise batches in one focused workspace. Your image edits stay in your browser until you export.</p>
    </div>
    <div className="studio-tabs flex flex-wrap gap-2">{[['image', 'Image studio'], ['recipes', 'Recipes'], ['presets', 'Platform presets'], ['rename', 'Batch rename']].map(([id, label]) =>
      <button type="button" key={id} aria-pressed={tab === id} className={'glass-action ' + (tab === id ? 'glass-active' : '')} onClick={() => setTab(id)}>{label}</button>)}</div>
    <div className="studio-active-workspace">
      {tab === 'image' ? <ImageEditor initialFile={initialFile} autoBackground={autoBackground} /> : tab === 'recipes' ? <RecipeEditor /> : tab === 'presets' ? <PlatformPresets /> : <BatchRename />}
    </div>
    <section className="studio-guide-grid" aria-label="Workflow studio guide">
      <article><span><Image size={20}/></span><div><b>Image workspace</b><p>Crop, mark up, rotate and export images with a live preview.</p></div></article>
      <article><span><Layers3 size={20}/></span><div><b>Repeatable workflows</b><p>Save common sequences so routine file preparation takes fewer steps.</p></div></article>
      <article><span><WandSparkles size={20}/></span><div><b>Quality and control</b><p>Choose output format and quality, review changes, then export.</p></div></article>
    </section>
    <div className="studio-privacy-note"><Sparkles size={16}/><span><b>Designed around your files.</b> Preview and image editing run locally in your browser. Server-powered actions are clearly triggered when you choose them.</span></div>
  </div>;
}
