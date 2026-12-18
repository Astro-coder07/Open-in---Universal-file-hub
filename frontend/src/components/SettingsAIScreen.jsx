import { useState } from 'react';
import { Eye, EyeOff, CheckCircle2, AlertCircle, Loader2, HelpCircle, X } from 'lucide-react';
import { callAI } from '../api';

export default function SettingsAIScreen({ provider, allKeys = {}, onSave, onRemove }) {
  const [selectedProvider, setSelectedProvider] = useState(provider || 'gemini');
  const [keyInput, setKeyInput] = useState(allKeys[provider || 'gemini'] || '');
  const [showKey, setShowKey] = useState(false);
  const [testing, setTesting] = useState(false);
  const [testStatus, setTestStatus] = useState(null); // { ok: boolean, message: string }
  const [showHelp, setShowHelp] = useState(false);

  function switchProvider(p) {
    setSelectedProvider(p);
    setKeyInput(allKeys[p] || '');
    setTestStatus(null);
  }

  async function handleTest() {
    setTesting(true);
    setTestStatus(null);
    try {
      await callAI({
        provider: selectedProvider,
        apiKey: keyInput,
        action: 'rewrite',
        text: 'Hello',
        options: { tone: 'clear' },
      });
      onSave(selectedProvider, keyInput);
      setTestStatus({ ok: true, message: 'Key works' });
    } catch (err) {
      setTestStatus({ ok: false, message: err.message });
    } finally {
      setTesting(false);
    }
  }

  return (
    <div className="mx-auto max-w-md space-y-5 rounded-xl border border-neutral-200 bg-white p-6 dark:border-neutral-800 dark:bg-[var(--surface)]">
      <div>
        <h2 className="text-base font-semibold">AI Settings (BYOK)</h2>
        <p className="mt-1 text-xs text-neutral-500 dark:text-neutral-400">
          Your key stays on this device and is never stored on our servers.
        </p>
      </div>

      <div className="grid grid-cols-2 gap-3">
        {['gemini', 'groq'].map((p) => (
          <button
            key={p}
            type="button"
            onClick={() => switchProvider(p)}
            className={`rounded-xl border p-3 text-left transition-colors ${
              selectedProvider === p
                ? 'border-[var(--brand)] bg-[var(--brand-soft)]/60 dark:border-[var(--brand)] dark:bg-[var(--brand-soft)]'
                : 'border-neutral-200 hover:border-neutral-300 dark:border-neutral-800'
            }`}
          >
            <div className="flex items-center justify-between">
              <p className="text-sm font-semibold capitalize">{p}</p>
              {allKeys[p] && (
                <span className="rounded-full bg-emerald-500/15 px-2 py-0.5 text-[10px] font-medium text-emerald-500">
                  Saved
                </span>
              )}
            </div>
            <p className="mt-0.5 text-xs text-neutral-500 dark:text-neutral-400">
              {p === 'gemini' ? 'Long docs & translation' : 'Fast rewrites & summaries'}
            </p>
          </button>
        ))}
      </div>

      <div className="space-y-1.5">
        <div className="flex items-center justify-between">
          <label className="text-sm font-medium">API Key</label>
          <button
            type="button"
            onClick={() => setShowHelp(true)}
            className="inline-flex items-center gap-1 text-xs text-[var(--brand-ink)] hover:underline"
          >
            <HelpCircle className="h-3.5 w-3.5" />
            How do I get a free key?
          </button>
        </div>
        <div className="relative">
          <input
            type={showKey ? 'text' : 'password'}
            value={keyInput}
            onChange={(e) => setKeyInput(e.target.value)}
            placeholder={selectedProvider === 'gemini' ? 'AIza…' : 'gsk_…'}
            className="w-full rounded-xl border border-neutral-200 bg-neutral-50 py-2 pl-3 pr-10 font-mono text-sm outline-none focus:border-[var(--brand)] dark:border-neutral-700 dark:bg-[var(--raised)]"
          />
          <button
            type="button"
            onClick={() => setShowKey((v) => !v)}
            className="absolute right-2.5 top-2.5 text-neutral-400 hover:text-neutral-600"
          >
            {showKey ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
          </button>
        </div>
      </div>

      {testStatus && (
        <div
          className={`flex items-center gap-2 rounded-xl px-3 py-2 text-sm ${
            testStatus.ok
              ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-400'
              : 'bg-red-50 text-red-700 dark:bg-red-950/40 dark:text-red-400'
          }`}
        >
          {testStatus.ok ? (
            <CheckCircle2 className="h-4 w-4 shrink-0" />
          ) : (
            <AlertCircle className="h-4 w-4 shrink-0" />
          )}
          <span>{testStatus.message}</span>
        </div>
      )}

      <div className="flex gap-3">
        <button
          type="button"
          onClick={() => {
            setKeyInput('');
            setTestStatus(null);
            onRemove(selectedProvider);
          }}
          className="rounded-xl border border-neutral-200 px-4 py-2 text-sm font-medium text-neutral-600 hover:bg-neutral-100 dark:border-neutral-800 dark:text-neutral-400 dark:hover:bg-neutral-800/50"
        >
          Remove key
        </button>
        <button
          type="button"
          disabled={testing || !keyInput.trim()}
          onClick={handleTest}
          className="flex flex-1 items-center justify-center gap-2 rounded-xl bg-[var(--brand)] py-2 text-sm font-medium text-white hover:bg-[var(--brand-hover)] disabled:opacity-60"
        >
          {testing && <Loader2 className="h-4 w-4 animate-spin" />}
          {testing ? 'Testing…' : 'Test & Save'}
        </button>
      </div>

      {showHelp && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="w-full max-w-sm rounded-xl bg-white p-5 shadow-lg dark:bg-[var(--surface)]">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold">Get a free API key</h3>
              <button type="button" onClick={() => setShowHelp(false)}>
                <X className="h-4 w-4 text-neutral-500" />
              </button>
            </div>
            <ul className="mt-3 space-y-2 text-xs text-neutral-600 dark:text-neutral-300">
              <li>
                <strong>Gemini:</strong> Visit Google AI Studio (aistudio.google.com) and create a
                free API key.
              </li>
              <li>
                <strong>Groq:</strong> Visit console.groq.com and generate a free API key.
              </li>
            </ul>
          </div>
        </div>
      )}
    </div>
  );
}
