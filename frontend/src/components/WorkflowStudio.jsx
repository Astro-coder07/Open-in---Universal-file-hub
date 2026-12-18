import { useState } from 'react';
import ImageEditor from './ImageEditor';
import RecipeEditor from './RecipeEditor';
import BatchRename from './BatchRename';
import PlatformPresets from './PlatformPresets';

export default function WorkflowStudio({ initialTab = 'image', initialFile, autoBackground }) {
  const [tab, setTab] = useState(initialTab);
  return <div className="space-y-5">
    <div><p className="eyebrow">Creative workspace</p><h1 className="text-3xl font-semibold">Workflow studio</h1></div>
    <div className="flex flex-wrap gap-2">{[['image', 'Image studio'], ['recipes', 'Recipes'], ['presets', 'Platform presets'], ['rename', 'Batch rename']].map(([id, label]) =>
      <button type="button" key={id} className={'glass-action ' + (tab === id ? 'glass-active' : '')} onClick={() => setTab(id)}>{label}</button>)}</div>
    {tab === 'image' ? <ImageEditor initialFile={initialFile} autoBackground={autoBackground} /> : tab === 'recipes' ? <RecipeEditor /> : tab === 'presets' ? <PlatformPresets /> : <BatchRename />}
  </div>;
}
