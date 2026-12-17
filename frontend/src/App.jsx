import { useEffect, useRef, useState } from 'react';
import { Moon, Sun } from 'lucide-react';
import { analyzeFile, getFileText, mergePdfs, pollJob, startCompress, startConvert } from './api';
import ActionMenu from './components/ActionMenu';
import CompressScreen from './components/CompressScreen';
import ResultScreen from './components/ResultScreen';
import SettingsAIScreen from './components/SettingsAIScreen';
import EditorAIPanel from './components/EditorAIPanel';
import MergeScreen from './components/MergeScreen';
import ToolsScreen from './components/ToolsScreen';
import Home from './components/Home';
import BatchScreen from './components/BatchScreen';

export default function App() {
  const [dark, setDark] = useState(() => {
    const t = localStorage.getItem('openin_theme');
    return t ? t === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches;
  });
  const [batch, setBatch] = useState([]);
  const picker = useRef(null);
  const [source, setSource] = useState(null);
  const [tab, setTab] = useState('home'); // home | share | radial | compress | merge | tools | result | editor | settings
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

  useEffect(() => {
    document.documentElement.classList.toggle('dark', dark);
    localStorage.setItem('openin_theme', dark ? 'dark' : 'light');
  }, [dark]);

  // Handle Windows "Open with" (launchQueue) and Android Share Sheet (Service Worker)
  useEffect(() => {
    if ('launchQueue' in window) {
      window.launchQueue.setConsumer(async (launchParams) => {
        if (launchParams.files?.length > 0) {
          const file = await launchParams.files[0].getFile();
          handleFilePick(file);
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
        handleFilePick(new File([await res.blob()], decodeURIComponent(res.headers.get('x-name'))));
      });
    }
    const onMsg = (e) => {
      if (e.data?.type === 'SHARED_FILE' && e.data.file) {
        handleFilePick(e.data.file);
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

  function finishWithResult(origSize, resObj, statsObj = null) {
    setResultOrigSize(origSize);
    setResult(resObj);
    setResultStats(statsObj);
    setHistory((prev) => [{ ...resObj, origSize }, ...prev].slice(0, 5));
    setTab('result');
  }

  async function handleFilePick(file, autoConvertTo = null) {
    setLoading(true);
    setError(null);
    setResult(null);
    setResultStats(null);
    try {
      const info = await analyzeFile(file);
      setFileInfo(info);
      setSource(file);
      const target = autoConvertTo || quickTarget || null;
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
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function handleSelectOption(opt) {
    if (opt.id === 'compress') {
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
    setResult(null);
    setResultStats(null);
    setError(null);
    setTab('home');
  }

  return (
    <div className="min-h-screen bg-[#F7F7F7] text-[#1C1C1C] transition-colors dark:bg-[#141414] dark:text-neutral-100">
      <input ref={picker} type="file" multiple hidden onChange={(e) => { pickFiles(e.target.files); e.target.value = ''; }} />
      <header className="border-b border-neutral-200 dark:border-neutral-800">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-2 px-4 py-3">
          <button type="button" onClick={() => setTab('home')} className="brand flex items-center gap-2 text-xl font-bold">
            <img src="/icon.svg" alt="" className="h-8 w-8" />
            <span>Open in<span className="text-[#0F7B5F]">…</span></span>
          </button>
          <nav className="flex flex-wrap items-center gap-1 text-sm">
            {[['home', 'Files'], ['tools', 'PDF tools'], ['merge', 'Merge'], ['editor', 'Editor'], ['settings', 'AI settings']].map(([id, label]) => (
              <button key={id} type="button" onClick={() => setTab(id)}
                className={`rounded-md px-3 py-1.5 ${tab === id ? 'bg-neutral-200 dark:bg-neutral-800' : 'text-neutral-500 dark:text-neutral-400'}`}>
                {label}
              </button>
            ))}
            <button type="button" onClick={() => setDark((d) => !d)} aria-label="Toggle theme" className="rounded-md p-2">
              {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
          </nav>
        </div>
      </header>

      <main className="mx-auto max-w-5xl px-4 py-10">
          <div key={`${tab}-${toolsPreset}`}>
            {error && (
              <div className="mb-6 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 dark:border-red-900/50 dark:bg-red-950/30 dark:text-red-400">
                {error}
              </div>
            )}

            {tab === 'home' && (
              <Home loading={loading} picker={picker} pickFiles={pickFiles} quickTarget={quickTarget}
                setQuickTarget={setQuickTarget} onPreset={handleFilePick} openTool={openTool} history={history} />
            )}

            {tab === 'batch' && <BatchScreen files={batch} onBack={() => setTab('home')} />}

            {(tab === 'share' || tab === 'radial') && (fileInfo ? (
              <ActionMenu info={fileInfo} file={source} loading={loading} onSelect={handleSelectOption}
                onCompress={handleCompress} onRedact={() => openTool('redact')} onClose={handleReset} />
            ) : (
              <button type="button" onClick={() => picker.current.click()} className="mx-auto block rounded-lg bg-[#0F7B5F] px-5 py-3 text-white">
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
                loading={loading}
                onCompress={handleCompress}
                onBack={() => setTab('share')}
              />
            )}

            {tab === 'merge' && (
              <MergeScreen
                loading={loading}
                onMerge={handleMerge}
                onBack={() => setTab('home')}
              />
            )}

            {tab === 'result' && result && (
              <ResultScreen
                originalSize={resultOrigSize ?? fileInfo?.size_bytes}
                result={result}
                stats={resultStats}
                onReset={handleReset}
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
          </div>
      </main>
    </div>
  );
}
