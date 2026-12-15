// Solo guarda la cáscara de la página; los datos del bot siempre se piden en vivo.
const CASCARA = "automovil-1";
self.addEventListener("install", e => e.waitUntil(caches.open(CASCARA).then(c => c.addAll(["/", "/icono.png", "/manifest.webmanifest"]))));
self.addEventListener("fetch", e => {
  if (new URL(e.request.url).pathname.startsWith("/api/")) return;
  e.respondWith(fetch(e.request).catch(() => caches.match(e.request)));
});
