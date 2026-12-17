self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (e) => e.waitUntil(self.clients.claim()));

self.addEventListener('fetch', (event) => {
  const url = new URL(event.request.url);
  if (event.request.method === 'POST' && url.pathname === '/share-target') {
    event.respondWith(
      (async () => {
        const formData = await event.request.formData();
        const file = formData.get('file');
        if (file) {
          const cache = await caches.open('openin-share');
          await cache.put('/shared-file', new Response(file, { headers: { 'x-name': encodeURIComponent(file.name), 'content-type': file.type } }));
        }
        return Response.redirect('/?shared=1', 303);
      })()
    );
  }
});
