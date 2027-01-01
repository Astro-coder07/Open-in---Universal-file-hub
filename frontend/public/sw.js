const SHELL = 'openin-shell-v5';

self.addEventListener('install', (event) => {
  event.waitUntil((async () => {
    const cache = await caches.open(SHELL);
    const response = await fetch('/', { cache: 'reload' });
    if (!response.ok) throw new Error('Could not cache the app.');
    const html = await response.clone().text();
    await cache.put('/', response);
    const assets = [...html.matchAll(/(?:src|href)="(\/[^"]+)"/g)].map((match) => match[1]);
    await Promise.all([...new Set([...assets, '/manifest.webmanifest', '/icon.svg', '/icon-192.png', '/icon-512.png'])]
      .map((url) => cache.add(url).catch(() => {})));
    await self.skipWaiting();
  })());
});

self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    for (const key of await caches.keys()) {
      if (key.startsWith('openin-shell-') && key !== SHELL) await caches.delete(key);
    }
    await self.clients.claim();
  })());
});

self.addEventListener('fetch', (event) => {
  const url = new URL(event.request.url);
  if (event.request.method === 'POST' && url.origin === self.location.origin && url.pathname === '/share-target') {
    event.respondWith((async () => {
      const form = await event.request.formData();
      const file = form.get('file');
      if (file) {
        const cache = await caches.open('openin-share');
        await cache.put('/shared-file', new Response(file, { headers: {
          'x-name': encodeURIComponent(file.name), 'content-type': file.type || 'application/octet-stream',
        } }));
      }
      return Response.redirect(new URL('/?shared=1', self.location.origin).href, 303);
    })());
    return;
  }
  if (event.request.method !== 'GET' || url.origin !== self.location.origin) return;
  if (event.request.mode === 'navigate' && url.pathname === '/') {
    event.respondWith((async () => {
      const cache = await caches.open(SHELL);
      try {
        const response = await fetch(event.request);
        if (response.ok) await cache.put('/', response.clone());
        return response;
      } catch {
        return (await cache.match('/')) || Response.error();
      }
    })());
  } else if (url.pathname.startsWith('/assets/') || ['/icon.svg', '/manifest.webmanifest', '/icon-192.png', '/icon-512.png'].includes(url.pathname)) {
    event.respondWith((async () => {
      const cache = await caches.open(SHELL);
      const saved = await cache.match(event.request, { ignoreVary: true });
      if (saved) return saved;
      const response = await fetch(event.request);
      if (response.ok) await cache.put(event.request, response.clone());
      return response;
    })());
  }
});
