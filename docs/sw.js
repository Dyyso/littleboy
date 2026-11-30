// Cache minimal : l'appli s'ouvre même hors connexion (dernières données connues)
const C = "littleboy-v11";
self.addEventListener("install", (e) => e.waitUntil(caches.open(C).then((c) => c.addAll(["./", "index.html", "app.js", "manifest.json", "themes.css", "anim.js"]))));
self.addEventListener("activate", (e) => e.waitUntil(self.clients.claim()));
self.addEventListener("fetch", (e) => {
  if (!e.request.url.startsWith(self.location.origin)) return;   // ESPN : pas de cache
  e.respondWith(fetch(e.request, { cache: "no-store" }).then((r) => { const cp = r.clone(); caches.open(C).then((c) => c.put(e.request, cp)); return r; })
    .catch(() => caches.match(e.request, { ignoreSearch: true })));
});
