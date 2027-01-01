import { useCallback, useEffect, useRef, useState } from 'react';
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion';
import {
  analyzeFile,
  EXPIRED_FILE_MESSAGE,
  getFileText,
  mergePdfs,
  pollJob,
  startCompress,
  startConvert,
} from './api';
import ActionMenu from './components/ActionMenu';
import CompressScreen from './components/CompressScreen';
import ResultScreen from './components/ResultScreen';
import SettingsAIScreen from './components/SettingsAIScreen';
import EditorAIPanel from './components/EditorAIPanel';
import MergeScreen from './components/MergeScreen';
import ToolsScreen from './components/ToolsScreen';
import Home from './components/Home';
import BatchScreen from './components/BatchScreen';
import WorkflowStudio from './components/WorkflowStudio';
import DocumentStudio from './components/DocumentStudio';
import GlobalActions from './components/GlobalActions';
import { compressImage } from './imageWorkflows';
import PdfViewer from './components/PdfViewer';
import WheelSetup from './components/WheelSetup';
import OrbitField from './components/OrbitField';

export default function App() {
  const reducedMotion = useReducedMotion();
  const [batch, setBatch] = useState([]);
  const picker = useRef(null);
  const commandPicker = useRef(null);
  const pendingCommand = useRef('convert');
  const pendingQuery = useRef('');
  const localUrls = useRef([]);
  const [commandFiles, setCommandFiles] = useState([]);
  const [commandTarget, setCommandTarget] = useState('');
  const [workspaceKey, setWorkspaceKey] = useState(0);
  const [documentStart, setDocumentStart] = useState('pages');
  const [source, setSource] = useState(null);
  const [tab, setTab] = useState('home'); // home | share | radial | compress | merge | tools | result | editor | settings
  const [studioStart, setStudioStart] = useState('image');
  const [studioAutoBackground, setStudioAutoBackground] = useState(false);
  const [toolsPreset, setToolsPreset] = useState('redact');
  const [fileInfo, setFileInfo] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [result, setResult] = useState(null);
  const [resultStats, setResultStats] = useState(null);
  const [resultOrigSize, setResultOrigSize] = useState(null);
  const [history, setHistory] = useState([]);
  const [editorText, setEditorText] = useState('');
  const [quickTarget, setQuickTarget] = useState(''); // '' = show options | 'docx' | 'md' | etc.
  const handleExpiredFile = useCallback(() => setError(EXPIRED_FILE_MESSAGE), []);

  const [aiProvider, setAiProvider] = useState(() => localStorage.getItem('openin_ai_provider') || 'gemini');
  const [aiKeys, setAiKeys] = useState(() => {
    try {
      const saved = JSON.parse(localStorage.getItem('openin_ai_keys') || '{}');
      const legacy = localStorage.getItem('openin_ai_key');
      if (legacy && !saved[localStorage.getItem('openin_ai_provider') || 'gemini']) {
        saved[localStorage.getItem('openin_ai_provider') || 'gemini'] = legacy;
      }
      return saved;
    } catch {
      return {};
    }
  });
  const aiKey = aiKeys[aiProvider] || '';

  useEffect(() => () => { localUrls.current.forEach((url) => URL.revokeObjectURL(url)); }, []);

  // The interface is designed dark-only.
  useEffect(() => { document.documentElement.classList.add('dark'); }, []);

  // Handle Windows "Open with" (launchQueue) and Android Share Sheet (Service Worker)
  useEffect(() => {
    if ('launchQueue' in window) {
      window.launchQueue.setConsumer(async (launchParams) => {
        if (launchParams.files?.length > 0) {
          const file = await launchParams.files[0].getFile();
          openIncomingFile(file);
        }
      });
    }
    // File shared from the Android share sheet, saved by the service worker
    if (new URLSearchParams(location.search).has('shared')) {
      window.history.replaceState(null, '', '/');
      caches.open('openin-share').then(async (cache) => {
        const res = await cache.match('/shared-file');
        if (!res) return;
        await cache.delete('/shared-file');
        const blob = await res.blob();
        openIncomingFile(new File([blob], decodeURIComponent(res.headers.get('x-name') || 'shared-file'), { type: blob.type }));
      }).catch(() => setError('The shared file could not be opened. Choose it from your device instead.'));
    }
    const onMsg = (e) => {
      if (e.data?.type === 'SHARED_FILE' && e.data.file) {
        openIncomingFile(e.data.file);
      }
    };
    navigator.serviceWorker?.addEventListener('message', onMsg);
    return () => navigator.serviceWorker?.removeEventListener('message', onMsg);
  }, []);

  // Paste screenshot or text anywhere on Home (Ctrl+V)
  useEffect(() => {
    function onPaste(e) {
      if (tab !== 'home' && tab !== 'share') return;
      const items = e.clipboardData?.items;
      if (!items) return;
      for (const item of items) {
        if (item.kind === 'file') {
          const f = item.getAsFile();
          if (f) {
            handleFilePick(f, quickTarget || null);
            return;
          }
        }
      }
      const pastedText = e.clipboardData?.getData('text');
      if (pastedText && pastedText.trim() && document.activeElement?.tagName !== 'INPUT' && document.activeElement?.tagName !== 'TEXTAREA') {
        const blob = new Blob([pastedText], { type: 'text/plain' });
        const f = new File([blob], 'pasted_note.txt', { type: 'text/plain' });
        handleFilePick(f, quickTarget || null);
      }
    }
    window.addEventListener('paste', onPaste);
    return () => window.removeEventListener('paste', onPaste);
  }, [tab, quickTarget]);

  useEffect(() => {
    const onKey = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'o') {
        e.preventDefault();
        picker.current?.click();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  function pickFiles(list) {
    const files = Array.from(list || []);
    if (files.length > 1) {
      setBatch(files);
      setTab('batch');
    } else if (files[0]) handleFilePick(files[0]);
  }

  function openIncomingFile(file) {
    if (file.type === 'application/pdf' || /\.pdf$/i.test(file.name)) {
      setCommandFiles([file]); setWorkspaceKey((n) => n + 1); setTab('viewer');
    } else handleFilePick(file, '', 'convert');
  }

  function finishWithResult(origSize, resObj, statsObj = null) {
    setResultOrigSize(origSize);
    setResult(resObj);
    setResultStats(statsObj);
    setHistory((prev) => [{ ...resObj, origSize }, ...prev].slice(0, 5));
    setTab('result');
  }

  async function handleFilePick(file, autoConvertTo = null, intent = '') {
    // Keep the selected file in the app-level workspace while users switch tools/tabs.
    setSource(file);
    setCommandFiles([file]);
    setLoading(true);
    setError(null);
    setResult(null);
    setResultStats(null);
    try {
      if (intent === 'compress' && file.type.startsWith('image/')) {
        setSource(file);
        setFileInfo({ name: file.name, size_bytes: file.size });
        setTab('compress');
        return;
      }
      const info = await analyzeFile(file);
      setFileInfo(info);
      setSource(file);
      if (intent === 'compress') {
        setTab('compress');
        return;
      }
      const target = intent === 'convert' ? null : autoConvertTo || quickTarget || null;
      if (target === 'compress-200') {
        const { job_id } = await startCompress(info.file_id, 'medium', 200);
        const job = await pollJob(job_id);
        finishWithResult(info.size_bytes, job.result);
      } else if (target) {
        const { job_id } = await startConvert(info.file_id, target);
        const job = await pollJob(job_id);
        finishWithResult(info.size_bytes, job.result);
      } else {
        setTab('share');
      }
    } catch (err) {
      setError(navigator.onLine ? err.message : 'You are offline. This action needs the server.');
    } finally {
      setLoading(false);
    }
  }

  function runGlobalCommand(id, files, query = '') {
    if (id === 'wheel') { setTab('wheel'); return; }
    if (!files?.length) {
      if (id === 'merge') { setCommandFiles([]); setWorkspaceKey((n) => n + 1); setTab('merge'); return; }
      if (id === 'smart') { setCommandFiles([]); setDocumentStart('smart'); setWorkspaceKey((n) => n + 1); setTab('documents'); return; }
      pendingCommand.current = id;
      pendingQuery.current = query;
      if (commandPicker.current) {
        commandPicker.current.accept = id === 'background' ? 'image/*' : id === 'viewer' ? '.pdf,application/pdf' : '';
        commandPicker.current.multiple = id === 'merge';
        commandPicker.current.click();
      }
      return;
    }
    setError(null);
    setCommandFiles(files);
    setWorkspaceKey((n) => n + 1);
    if (id === 'merge') { setTab('merge'); return; }
    if (id === 'viewer') { setTab('viewer'); return; }
    if (id === 'background') { setStudioAutoBackground(true); setStudioStart('image'); setTab('studio'); return; }
    if (id === 'smart') { setDocumentStart('smart'); setTab('documents'); return; }
    if (id === 'compress') {
      const match = query.match(/(\d+(?:\.\d+)?)\s*(mb|kb)/i);
      setCommandTarget(match ? String(Math.round(Number(match[1]) * (match[2].toLowerCase() === 'mb' ? 1024 : 1))) : '');
      handleFilePick(files[0], null, 'compress');
      return;
    }
    if (files.length > 1) { setBatch(files); setTab('batch'); }
    else handleFilePick(files[0], '', 'convert');
  }

  async function handleSelectOption(opt) {
    if (opt.id === 'compress') {
      setCommandTarget('');
      setTab('compress');
      return;
    }
    if (opt.id === 'edit') {
      setLoading(true);
      setError(null);
      try {
        const data = await getFileText(fileInfo.file_id);
        setEditorText(data.text || '');
        setTab('editor');
      } catch (err) {
        setError(err.message);
      } finally {
        setLoading(false);
      }
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const { job_id } = await startConvert(fileInfo.file_id, opt.id);
      const job = await pollJob(job_id);
      finishWithResult(fileInfo.size_bytes, job.result);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function handleCompress(level, targetKb) {
    setLoading(true);
    setError(null);
    try {
      if (source?.type.startsWith('image/')) {
        const file = await compressImage(source, level, targetKb);
        const url = URL.createObjectURL(file);
        localUrls.current.push(url);
        finishWithResult(source.size, { name: file.name, size_bytes: file.size, download_url: url, localFile: file });
        return;
      }
      const { job_id } = await startCompress(fileInfo.file_id, level, targetKb);
      const job = await pollJob(job_id);
      finishWithResult(fileInfo.size_bytes, job.result);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function handleMerge(files) {
    setLoading(true);
    setError(null);
    try {
      const data = await mergePdfs(files);
      finishWithResult(files[0]?.size || null, data.result);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  function openTool(toolId) {
    setToolsPreset(toolId);
    setTab('tools');
  }

  function handleReset() {
    setFileInfo(null);
    setSource(null);
    setCommandFiles([]);
    setBatch([]);
    setResult(null);
    setResultStats(null);
    setError(null);
    setTab('home');
  }

  return (
    <div className="app-shell min-h-screen text-[#1C1C1C] transition-colors dark:text-neutral-100">
      <input ref={picker} type="file" multiple hidden onChange={(e) => { pickFiles(e.target.files); e.target.value = ''; }} />
      <input ref={commandPicker} type="file" hidden onChange={(event) => {
        const files = Array.from(event.target.files || []);
        event.target.value = '';
        if (files.length) runGlobalCommand(pendingCommand.current, files, pendingQuery.current);
      }} />
      <OrbitField />
      <header className="workspace-header border-b border-neutral-200 dark:border-neutral-800">
        <div className="workspace-header-inner">
          <button type="button" onClick={() => setTab('home')} className="brand flex items-center gap-2 text-xl font-bold">
            <img src="/icon.svg" alt="" className="h-8 w-8" />
            <span>Open in<span className="text-[var(--brand-ink)]">…</span></span>
          </button>
          <div className="header-search">
            <GlobalActions onCommand={runGlobalCommand} />
          </div>
          <nav className="workspace-nav" aria-label="Workspace navigation">
            {[['home', 'Files'], ['studio', 'Workflow studio'], ['documents', 'Document studio'], ['tools', 'PDF tools'], ['viewer', 'PDF viewer'], ['merge', 'Merge'], ['editor', 'Editor'], ['settings', 'AI settings']].map(([id, label]) => (
              <button key={id} type="button" onClick={() => {
                  // Navigation must not discard the currently uploaded file or reset its workspace.
                  setTab(id);
              }}
                aria-current={tab === id ? 'page' : undefined} className="nav-item">
                {tab === id && <motion.span className="nav-active-indicator" layoutId="navigation-pill"
                  transition={{ type: 'spring', stiffness: 420, damping: 34 }} />}
                {label}
              </button>
            ))}
          </nav>
        </div>
      </header>

      {fileInfo && tab !== 'share' && tab !== 'radial' && tab !== 'result' && (
        <div className="persistent-file-strip" role="status" aria-live="polite">
          <span className="persistent-file-icon" aria-hidden="true">□</span>
          <span className="persistent-file-name" title={fileInfo.name}>Current file: <strong>{fileInfo.name}</strong></span>
          <button type="button" className="persistent-file-return" onClick={() => setTab('share')}>Return to file actions</button>
        </div>
      )}
      <main className="workspace-main">
        <AnimatePresence mode="wait" initial={false}>
          <motion.div key={`${tab}-${toolsPreset}`} initial={reducedMotion ? false : { opacity: 0, y: 9 }}
            animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: reducedMotion ? 0 : -5 }}
            transition={{ duration: reducedMotion ? 0 : .18, ease: 'easeOut' }}>
            {error && (
              <div className="mb-6 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 dark:border-red-900/50 dark:bg-red-950/30 dark:text-red-400">
                <span>{error}</span>
                {error === EXPIRED_FILE_MESSAGE && (
                  <button type="button" className="ml-3 underline" onClick={() => picker.current?.click()}>
                    Upload again
                  </button>
                )}
              </div>
            )}

            {tab === 'home' && (
              <Home loading={loading} picker={picker} pickFiles={pickFiles} quickTarget={quickTarget}
                setQuickTarget={setQuickTarget} onPreset={handleFilePick} openTool={openTool} history={history}
                onWheelSetup={() => setTab('wheel')}
                onStudio={(view) => { setStudioAutoBackground(false); setStudioStart(view); setTab('studio'); }}
                onDocuments={() => { setDocumentStart('pages'); setTab('documents'); }} />
            )}

            {tab === 'batch' && <BatchScreen files={batch} onBack={() => setTab('home')} />}
            {tab === 'studio' && <WorkflowStudio key={workspaceKey} initialTab={studioStart} initialFile={commandFiles[0]} autoBackground={studioAutoBackground} />}
            {tab === 'documents' && <DocumentStudio key={workspaceKey} initialTab={documentStart} initialFile={commandFiles[0]} provider={aiProvider} apiKey={aiKey} onOpenSettings={() => setTab('settings')} />}
            {tab === 'viewer' && <PdfViewer key={workspaceKey} initialFile={commandFiles[0]}
              onActions={(file) => handleFilePick(file, '', 'convert')} />}
            {tab === 'wheel' && <WheelSetup />}

            {(tab === 'share' || tab === 'radial') && (fileInfo ? (
              <ActionMenu info={fileInfo} file={source} loading={loading} onSelect={handleSelectOption}
                onCompress={handleCompress} onRedact={() => openTool('redact')} onClose={handleReset} onDropFiles={pickFiles} />
            ) : (
              <button type="button" onClick={() => picker.current.click()} className="mx-auto block rounded-lg bg-[var(--brand)] px-5 py-3 text-white">
                {loading ? 'Reading file' : 'Choose a file'}
              </button>
            ))}

            {tab === 'tools' && (
              <ToolsScreen
                initialTool={toolsPreset}
                onComplete={(origSize, resObj, statsObj) =>
                  finishWithResult(origSize, resObj, statsObj)
                }
              />
            )}

            {tab === 'compress' && fileInfo && (
              <CompressScreen
                fileInfo={fileInfo}
                originalFile={source}
                initialTargetKb={commandTarget}
                loading={loading}
                onCompress={handleCompress}
                onBack={() => setTab('share')}
              />
            )}

            {tab === 'merge' && (
              <MergeScreen
                key={workspaceKey}
                initialFiles={commandFiles.filter((file) => file.type === 'application/pdf' || /\.pdf$/i.test(file.name))}
                loading={loading}
                onMerge={handleMerge}
                onBack={() => setTab('home')}
              />
            )}

            {tab === 'result' && result && (
              <ResultScreen
                originalFile={source}
                originalSize={resultOrigSize ?? fileInfo?.size_bytes}
                result={result}
                stats={resultStats}
                onReset={handleReset}
                onExpired={handleExpiredFile}
                onDownloadError={setError}
              />
            )}

            {tab === 'editor' && (
              <EditorAIPanel
                provider={aiProvider}
                apiKey={aiKey}
                allKeys={aiKeys}
                initialContent={editorText}
                fileName={fileInfo?.name}
                onOpenSettings={() => setTab('settings')}
              />
            )}

            {tab === 'settings' && (
              <SettingsAIScreen
                provider={aiProvider}
                allKeys={aiKeys}
                onSave={(p, k) => {
                  const next = { ...aiKeys, [p]: k };
                  setAiProvider(p);
                  setAiKeys(next);
                  localStorage.setItem('openin_ai_provider', p);
                  localStorage.setItem('openin_ai_keys', JSON.stringify(next));
                  localStorage.setItem('openin_ai_key', k);
                }}
                onRemove={(p) => {
                  const target = p || aiProvider;
                  const next = { ...aiKeys };
                  delete next[target];
                  setAiKeys(next);
                  localStorage.setItem('openin_ai_keys', JSON.stringify(next));
                  localStorage.removeItem('openin_ai_key');
                }}
              />
            )}
          </motion.div>
        </AnimatePresence>
      </main>
    </div>
  );
}
