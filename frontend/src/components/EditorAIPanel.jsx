import { useEffect, useState } from 'react';
import { Loader2, Check, X, Send, Volume2, Square, FileUp, Download, RefreshCw, Copy } from 'lucide-react';
import { analyzeFile, callAI, exportDocument, getFileText } from '../api';

export default function EditorAIPanel({ provider, apiKey, allKeys = {}, initialContent, fileName, onOpenSettings }) {
  const [content, setContent] = useState(
    initialContent ||
      'Open in… is a share-first file hub. Instead of opening a website and uploading a file, you share or click any file and immediately see everything it can become.'
  );
  const [activeFileName, setActiveFileName] = useState(fileName || 'document');
  const [uploadingFile, setUploadingFile] = useState(false);
  const [exporting, setExporting] = useState('');
  const [selectedText, setSelectedText] = useState('');
  const [question, setQuestion] = useState('');
  const [loading, setLoading] = useState(false);
  const [suggestion, setSuggestion] = useState(null);
  const [error, setError] = useState(null);
  const [lastAction, setLastAction] = useState(null);
  const [statusNote, setStatusNote] = useState('');
  const [copied, setCopied] = useState(false);
  const [speaking, setSpeaking] = useState(false);

  useEffect(() => {
    if (initialContent) {
      setContent(initialContent);
    }
    if (fileName) {
      setActiveFileName(fileName);
    }
  }, [initialContent, fileName]);

  async function handleUploadToAI(e) {
    const f = e.target.files?.[0];
    if (!f) return;
    setUploadingFile(true);
    setError(null);
    try {
      const info = await analyzeFile(f);
      const data = await getFileText(info.file_id);
      setContent(data.text || '');
      setActiveFileName(info.name);
    } catch (err) {
      setError(err.message);
    } finally {
      setUploadingFile(false);
    }
  }

  async function handleExport(fmt) {
    if (!content.trim()) return;
    setExporting(fmt);
    setError(null);
    try {
      const res = await exportDocument({
        name: activeFileName || 'document',
        content,
        format: fmt,
      });
      const a = document.createElement('a');
      a.href = res.download_url;
      a.download = res.name;
      document.body.appendChild(a);
      a.click();
      a.remove();
    } catch (err) {
      setError(err.message);
    } finally {
      setExporting('');
    }
  }

  function toggleReadAloud() {
    if (!('speechSynthesis' in window)) return;
    if (speaking) {
      window.speechSynthesis.cancel();
      setSpeaking(false);
      return;
    }
    const textToRead = selectedText || content;
    if (!textToRead.trim()) return;
    const utter = new SpeechSynthesisUtterance(textToRead);
    utter.onend = () => setSpeaking(false);
    utter.onerror = () => setSpeaking(false);
    setSpeaking(true);
    window.speechSynthesis.speak(utter);
  }

  function handleSelect(e) {
    const el = e.target;
    const sel = el.value.substring(el.selectionStart, el.selectionEnd).trim();
    setSelectedText(sel);
  }

  async function runAction(action, customQuestion) {
    if (!apiKey) {
      onOpenSettings();
      return;
    }
    const targetText = selectedText || content;
    setLastAction({ action, customQuestion });
    setLoading(true);
    setError(null);
    setStatusNote('');
    setSuggestion(null);
    try {
      const res = await callAI({
        provider,
        apiKey,
        action,
        text: targetText,
        options: customQuestion ? { question: customQuestion } : undefined,
      });
      setSuggestion({ original: targetText, result: res.result });
    } catch (err) {
      const backupProvider = provider === 'gemini' ? 'groq' : 'gemini';
      const backupKey = allKeys[backupProvider];
      if (backupKey && err.message.toLowerCase().includes('quota')) {
        try {
          const fallbackRes = await callAI({
            provider: backupProvider,
            apiKey: backupKey,
            action,
            text: targetText,
            options: customQuestion ? { question: customQuestion } : undefined,
          });
          setStatusNote(`Switched to ${backupProvider} automatically (${provider} quota reached).`);
          setSuggestion({ original: targetText, result: fallbackRes.result });
          return;
        } catch (fallbackErr) {
          setError(fallbackErr.message);
          return;
        }
      }
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  function acceptSuggestion() {
    if (!suggestion) return;
    if (selectedText && content.includes(selectedText)) {
      setContent(content.replace(selectedText, suggestion.result));
    } else {
      setContent(suggestion.result);
    }
    setSuggestion(null);
    setSelectedText('');
  }

  return (
    <div className="editor-workspace">
      <div className="editor-document">
        <div className="editor-toolbar">
          <div className="flex items-center gap-2">
            <h2 className="editor-title">
              {activeFileName && activeFileName !== 'document'
                ? `Editing: ${activeFileName}`
                : 'Document Editor'}
            </h2>
            <label className="inline-flex cursor-pointer items-center gap-1 rounded-lg bg-[var(--brand-soft)] px-2.5 py-1 text-xs font-medium text-[var(--brand-ink)] transition-transform active:scale-95 hover:bg-[var(--brand-soft)] dark:bg-neutral-800 dark:text-[var(--brand-ink)]">
              {uploadingFile ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <FileUp className="h-3.5 w-3.5" />
              )}
              {uploadingFile ? 'Loading…' : 'Load File'}
              <input
                type="file"
                accept=".pdf,.docx,.md,.txt,.html"
                className="hidden"
                disabled={uploadingFile}
                onChange={handleUploadToAI}
              />
            </label>
          </div>

          <div className="editor-actions">
            {['rewrite', 'summarize', 'translate', 'explain'].map((act) => (
              <button
                key={act}
                type="button"
                disabled={loading}
                onClick={() => runAction(act)}
                className="rounded-lg border border-neutral-200 bg-white px-2.5 py-1 text-xs font-medium capitalize transition-transform active:scale-95 hover:border-[var(--brand)] hover:text-[var(--brand-ink)] dark:border-neutral-800 dark:bg-[var(--surface)] dark:hover:border-[var(--brand)]"
              >
                {act}
              </button>
            ))}
            <button
              type="button"
              onClick={toggleReadAloud}
              className="inline-flex items-center gap-1 rounded-lg border border-neutral-200 bg-white px-2.5 py-1 text-xs font-medium transition-transform active:scale-95 hover:border-[var(--brand)] hover:text-[var(--brand-ink)] dark:border-neutral-800 dark:bg-[var(--surface)]"
            >
              {speaking ? <Square className="h-3 w-3" /> : <Volume2 className="h-3.5 w-3.5" />}
              {speaking ? 'Stop' : 'Read Aloud'}
            </button>
          </div>
        </div>

        <textarea
          rows={18}
          value={content}
          onSelect={handleSelect}
          onChange={(e) => setContent(e.target.value)}
          aria-label="Document content"
          className="editor-canvas rounded-xl border border-neutral-200 bg-white outline-none focus:border-[var(--brand)] dark:border-neutral-800 dark:bg-[var(--surface)]"
        />

        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3 text-xs text-neutral-500 dark:text-neutral-400">
            <span>
              {content.trim() ? content.trim().split(/\s+/).length : 0} words · {content.length} chars
            </span>
            {selectedText && (
              <span className="text-[var(--brand-ink)]">
                ({selectedText.length} selected)
              </span>
            )}
            <button
              type="button"
              onClick={() => {
                navigator.clipboard?.writeText(content);
                setCopied(true);
                setTimeout(() => setCopied(false), 1500);
              }}
              className="inline-flex items-center gap-1 rounded-md border border-neutral-200 px-2 py-0.5 hover:border-[var(--brand)] dark:border-neutral-800"
            >
              <Copy className="h-3 w-3" />
              {copied ? 'Copied' : 'Copy'}
            </button>
          </div>

          <div className="flex items-center gap-1.5">
            <span className="text-xs text-neutral-500 dark:text-neutral-400">Export:</span>
            {[
              { id: 'pdf', label: 'PDF' },
              { id: 'docx', label: 'Word' },
              { id: 'md', label: 'MD' },
              { id: 'txt', label: 'TXT' },
            ].map((fmt) => (
              <button
                key={fmt.id}
                type="button"
                disabled={Boolean(exporting)}
                onClick={() => handleExport(fmt.id)}
                className="inline-flex items-center gap-1 rounded-lg border border-neutral-200 bg-white px-2.5 py-1 text-xs font-medium transition-transform active:scale-95 hover:border-[var(--brand)] hover:text-[var(--brand-ink)] disabled:opacity-50 dark:border-neutral-800 dark:bg-[var(--surface)]"
              >
                {exporting === fmt.id ? (
                  <Loader2 className="h-3 w-3 animate-spin" />
                ) : (
                  <Download className="h-3 w-3" />
                )}
                {fmt.label}
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="editor-assist rounded-xl border border-neutral-200 bg-white dark:border-neutral-800 dark:bg-[var(--surface)]">
        <div className="flex min-h-0 flex-1 flex-col gap-3">
          <h3 className="editor-title shrink-0">AI Assist</h3>

          {!apiKey && (
            <button
              type="button"
              onClick={onOpenSettings}
              className="w-full shrink-0 rounded-xl border border-dashed border-neutral-300 p-3 text-left text-xs text-neutral-600 hover:border-[var(--brand)] dark:border-neutral-700 dark:text-neutral-400"
            >
              Add your AI key in AI Settings to enable suggestions.
            </button>
          )}

          {loading && (
            <div className="flex shrink-0 items-center gap-2 text-sm text-neutral-500">
              <Loader2 className="h-4 w-4 animate-spin" />
              Thinking…
            </div>
          )}

          {error && (
            <div className="shrink-0 space-y-2 rounded-xl bg-red-50 p-3 text-xs text-red-700 dark:bg-red-950/40 dark:text-red-400">
              <p>{error}</p>
              <div className="flex gap-2">
                {lastAction && (
                  <button
                    type="button"
                    onClick={() => runAction(lastAction.action, lastAction.customQuestion)}
                    className="inline-flex items-center gap-1 rounded-lg bg-red-600/20 px-2.5 py-1 font-medium hover:bg-red-600/30"
                  >
                    <RefreshCw className="h-3 w-3" />
                    Retry
                  </button>
                )}
                <button
                  type="button"
                  onClick={onOpenSettings}
                  className="rounded-lg border border-red-500/30 px-2.5 py-1 font-medium hover:bg-red-600/10"
                >
                  Switch / Add Backup Key
                </button>
              </div>
            </div>
          )}

          {statusNote && (
            <p className="shrink-0 text-[11px] text-emerald-500">{statusNote}</p>
          )}

          {suggestion && (
            <div className="flex min-h-0 flex-1 flex-col justify-between gap-3 rounded-xl border border-emerald-200 bg-emerald-50/40 p-3 dark:border-emerald-900/50 dark:bg-emerald-950/20">
              <p className="shrink-0 text-xs font-medium text-emerald-700 dark:text-emerald-400">
                Suggestion
              </p>
              <div className="min-h-0 flex-1 overflow-y-auto pr-1">
                <p className="whitespace-pre-wrap text-xs leading-relaxed">{suggestion.result}</p>
              </div>
              <div className="flex shrink-0 gap-2 pt-1">
                <button
                  type="button"
                  onClick={acceptSuggestion}
                  className="inline-flex flex-1 items-center justify-center gap-1 rounded-lg bg-[var(--brand)] py-1.5 text-xs font-medium text-white hover:bg-[var(--brand-hover)]"
                >
                  <Check className="h-3.5 w-3.5" />
                  Accept
                </button>
                <button
                  type="button"
                  onClick={() => setSuggestion(null)}
                  className="inline-flex flex-1 items-center justify-center gap-1 rounded-lg border border-neutral-200 py-1.5 text-xs font-medium hover:bg-neutral-100 dark:border-neutral-700 dark:hover:bg-neutral-800"
                >
                  <X className="h-3.5 w-3.5" />
                  Reject
                </button>
              </div>
            </div>
          )}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (question.trim()) {
              runAction('ask', question);
              setQuestion('');
            }
          }}
          className="flex shrink-0 gap-2"
        >
          <input
            type="text"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Ask or draft with AI…"
            className="flex-1 rounded-xl border border-neutral-200 bg-neutral-50 px-3 py-2 text-xs outline-none focus:border-[var(--brand)] dark:border-neutral-700 dark:bg-[var(--raised)]"
          />
          <button
            type="submit"
            disabled={loading || !question.trim()}
            className="rounded-xl bg-[var(--brand)] p-2 text-white hover:bg-[var(--brand-hover)] disabled:opacity-50"
          >
            <Send className="h-4 w-4" />
          </button>
        </form>
      </div>
    </div>
  );
}
