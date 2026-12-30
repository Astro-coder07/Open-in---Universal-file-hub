import { useEffect, useState } from 'react';
import { WifiOff } from 'lucide-react';

export default function OfflineNotice() {
  const [offline, setOffline] = useState(() => !navigator.onLine);
  useEffect(() => {
    const update = () => setOffline(!navigator.onLine);
    window.addEventListener('online', update);
    window.addEventListener('offline', update);
    return () => {
      window.removeEventListener('online', update);
      window.removeEventListener('offline', update);
    };
  }, []);
  if (!offline) return null;
  return (
    <div role="status" className="fixed bottom-5 left-5 z-50 flex max-w-[70vw] items-center gap-2 rounded-full border border-neutral-600 bg-neutral-900 px-4 py-2 text-sm text-white shadow-lg">
      <WifiOff className="h-4 w-4 shrink-0" /> Offline. Server tools need internet.
    </div>
  );
}
