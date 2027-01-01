import { useEffect, useState } from 'react';
import { Copy, Download, QrCode, Share2, X } from 'lucide-react';
import QRCode from 'qrcode';
import { analyzeFile, friendlyErrorMessage } from '../api';

export default function ShareButton({ file, url, name, className = '', onExpired }) {
  const [ready, setReady] = useState(file || null);
  const [open, setOpen] = useState(false);
  const [note, setNote] = useState('');
  const [qr, setQr] = useState('');
  const [createdUrl, setCreatedUrl] = useState('');
  const [creating, setCreating] = useState(false);
  const link = (url || createdUrl) ? new URL(url || createdUrl, window.location.origin).href : '';

  useEffect(() => { setCreatedUrl(''); }, [file]);

  useEffect(() => {
    const controller = new AbortController();
    setReady(file || null);
    setNote('');
    setQr('');
    if (!file && link) {
      fetch(link, { signal: controller.signal })
        .then((response) => {
          if (response.status === 404) onExpired?.();
          if (!response.ok) {
            throw new Error(
              friendlyErrorMessage(
                response.status === 404 ? 'File is no longer available.' : '',
                'Could not prepare the file.',
              ),
            );
          }
          return response.blob();
        })
        .then((blob) => setReady(new File([blob], name || 'open-in-file', { type: blob.type || 'application/octet-stream' })))
        .catch((error) => {
          if (error.name !== 'AbortError') setNote(error.message || 'Could not prepare the file.');
        });
    }
    return () => controller.abort();
  }, [file, link, name, onExpired]);

  useEffect(() => {
    let current = true;
    if (open && link) {
      QRCode.toDataURL(link, { width: 240, margin: 2 })
        .then((value) => { if (current) setQr(value); })
        .catch(() => { if (current) setNote('Could not create a QR code for this link.'); });
    }
    return () => { current = false; };
  }, [open, link]);

  async function shareFile() {
    if (ready && navigator.share && navigator.canShare?.({ files: [ready] })) {
      try {
        await navigator.share({ files: [ready], title: ready.name });
        setOpen(false);
        return;
      } catch (error) {
        if (error.name === 'AbortError') return;
        setNote('Device sharing is unavailable. Choose another option below.');
      }
    }
    setOpen(true);
  }

  async function copyLink() {
    try {
      await navigator.clipboard.writeText(link);
      setNote('Link copied.');
    } catch {
      setNote('Select and copy the link from the field below.');
    }
  }

  async function createLink() {
    if (!ready) return;
    setCreating(true); setNote('');
    try {
      const info = await analyzeFile(ready);
      setCreatedUrl('/files/' + info.file_id + '/download');
    } catch (error) { setNote(error.message || 'Could not create a link.'); }
    finally { setCreating(false); }
  }

  function download() {
    if (link) {
      const anchor = document.createElement('a');
      anchor.href = link;
      anchor.download = name || 'open-in-file';
      anchor.click();
    } else if (ready) {
      const objectUrl = URL.createObjectURL(ready);
      const anchor = document.createElement('a');
      anchor.href = objectUrl;
      anchor.download = ready.name;
      anchor.click();
      setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
    }
  }

  return (
    <>
      <button type="button" onClick={() => setOpen(true)} className={className}>
        <Share2 className="h-4 w-4" /> Share
      </button>
      {open && (
        <div className="share-overlay" onClick={() => setOpen(false)}>
          <section role="dialog" aria-modal="true" aria-label="Share file" className="glass-panel share-dialog" onClick={(event) => event.stopPropagation()}>
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <h2 className="text-xl font-semibold">Share file</h2>
                <p className="truncate text-sm opacity-70">{name || ready?.name || 'File'}</p>
              </div>
              <button type="button" aria-label="Close" onClick={() => setOpen(false)}><X size={20} /></button>
            </div>
            <div className="mt-4 flex flex-wrap gap-2">
              <button type="button" className="glass-action" onClick={shareFile} disabled={!ready}>
                <Share2 size={16} /> Share to device
              </button>
              <button type="button" className="glass-action" onClick={download} disabled={!ready && !link}>
                <Download size={16} /> Download
              </button>
            </div>
            {link && (
              <div className="mt-4 space-y-3">
                <p className="text-sm">Anyone with this link can download the file while it is available.</p>
                <input aria-label="File link" readOnly value={link} onFocus={(event) => event.target.select()} className="glass-input w-full" />
                <button type="button" className="glass-action" onClick={copyLink}><Copy size={16} /> Copy link</button>
                {qr && <div className="flex items-center gap-3"><img src={qr} alt="QR code for file link" width="144" height="144" className="rounded-xl" /><span className="text-sm"><QrCode size={18} /> Scan to open</span></div>}
              </div>
            )}
            {!link && <div className="mt-4 space-y-2">
              <button type="button" className="glass-action" disabled={!ready || creating} onClick={createLink}>
                <QrCode size={16} /> {creating ? 'Creating link' : 'Create link and QR'}
              </button>
              <p className="text-sm opacity-70">This uploads the file to the server so other devices can open it.</p>
            </div>}
            {note && <p role="status" className="mt-3 text-sm">{note}</p>}
          </section>
        </div>
      )}
    </>
  );
}
