import { useEffect, useState } from 'react';
import { Download } from 'lucide-react';

export default function InstallButton() {
  const [prompt, setPrompt] = useState(null);
  useEffect(() => {
    const save = (e) => { e.preventDefault(); setPrompt(e); };
    const done = () => setPrompt(null);
    window.addEventListener('beforeinstallprompt', save);
    window.addEventListener('appinstalled', done);
    return () => {
      window.removeEventListener('beforeinstallprompt', save);
      window.removeEventListener('appinstalled', done);
    };
  }, []);
  if (!prompt) return null;
  return (
    <button type="button" onClick={async () => { await prompt.prompt(); setPrompt(null); }}
      className="fixed bottom-5 right-5 z-50 flex items-center gap-2 rounded-full bg-[var(--brand)] px-5 py-3 text-sm font-semibold text-white shadow-lg">
      <Download className="h-4 w-4" /> Install app
    </button>
  );
}
