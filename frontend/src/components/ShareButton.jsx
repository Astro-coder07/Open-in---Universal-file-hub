import { useEffect, useState } from 'react';
import { Share2 } from 'lucide-react';

export default function ShareButton({ file, url, name, className }) {
  const [ready, setReady] = useState(file || null);
  const [note, setNote] = useState('');
  useEffect(() => {
    setNote('');
    setReady(file || null);
    if (!file && url) fetch(url).then((r) => r.blob()).then((b) => setReady(new File([b], name, { type: b.type })));
  }, [file, url, name]);

  async function share() {
    if (!navigator.canShare?.({ files: [ready] })) return setNote("This browser can't share this file type. Download it instead");
    try { await navigator.share({ files: [ready] }); } catch (e) { if (e.name !== 'AbortError') setNote('Sharing failed. Download the file instead'); }
  }

  return (
    <>
      <button type="button" disabled={!ready} onClick={share} className={className}>
        <Share2 className="h-4 w-4" /> Share
      </button>
      {note && <p className="w-full px-4 py-2 text-xs text-amber-600">{note}</p>}
    </>
  );
}
