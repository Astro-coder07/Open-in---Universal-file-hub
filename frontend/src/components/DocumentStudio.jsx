import { useState } from 'react';
import PageEditor from './PageEditor';
import MediaTools from './MediaTools';
import SmartActions from './SmartActions';
import DocumentRecipes from './DocumentRecipes';

export default function DocumentStudio({ initialTab = 'pages', ...props }) {
  const [tab, setTab] = useState(initialTab);
  return <div className="space-y-5">
    <div><p className="eyebrow">Document workspace</p><h1 className="text-3xl font-semibold">Document studio</h1></div>
    <div className="flex flex-wrap gap-2">{[['pages', 'PDF pages'], ['media', 'Clip editor'], ['smart', 'Smart actions'], ['recipes', 'Document recipes']].map(([id, label]) => <button type="button" key={id} className={'glass-action ' + (tab === id ? 'glass-active' : '')} onClick={() => setTab(id)}>{label}</button>)}</div>
    {tab === 'pages' ? <PageEditor /> : tab === 'media' ? <MediaTools /> : tab === 'smart' ? <SmartActions {...props} /> : <DocumentRecipes {...props} />}
  </div>;
}
