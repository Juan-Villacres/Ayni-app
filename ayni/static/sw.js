// Service worker: la "cáscara" de la app funciona sin conexión; la API siempre va a la red.
const SHELL = "ayni-v34";
const FILES = ["/", "/static/styles.css", "/static/terminos.js", "/static/app.js", "/static/icon.svg", "/static/logo.svg", "/static/icon-192.png", "/static/manifest.webmanifest", "/static/fonts/heros-cn-bold.woff", "/static/fonts/heros-cn-bolditalic.woff"];
self.addEventListener("install", e => e.waitUntil(caches.open(SHELL).then(c => c.addAll(FILES)).then(() => self.skipWaiting())));
self.addEventListener("activate", e => e.waitUntil(
  caches.keys().then(ks => Promise.all(ks.filter(k => k !== SHELL).map(k => caches.delete(k)))).then(() => self.clients.claim())));
self.addEventListener("fetch", e => {
  const url = new URL(e.request.url);
  if (url.pathname.startsWith("/api/") || e.request.method !== "GET") return;
  e.respondWith(fetch(e.request).then(r => {
    const copy = r.clone(); caches.open(SHELL).then(c => c.put(e.request, copy)); return r;
  }).catch(() => caches.match(e.request)));
});

// Avisos push.  v0.12.14: cada aviso de Ayni llega por separado (así el celular cuenta
// cuántos hay sin leer y lo muestra sobre el ícono, como WhatsApp).  Solo suenan y vibran
// los importantes (posible lazo, lazo acordado, delivery); los demás llegan en silencio.
// Si Ayni está abierta y a la vista, los silenciosos no se muestran en la barra.
const VIB = { posible: [180, 90, 180], acordado: [90, 60, 90, 60, 90, 60, 420], delivery: [120, 80, 120, 80, 300] };
self.addEventListener("push", e => {
  let d = {};
  try { d = e.data ? e.data.json() : {}; } catch { d = { body: e.data ? e.data.text() : "" }; }
  const kind = ["acordado", "delivery", "posible"].includes(d.kind) ? d.kind : "aviso";
  const loud = kind !== "aviso";
  // el número sobre el ícono (Windows, Mac, iPhone/iPad con Ayni instalada); en Android lo pone el celular
  try { if (typeof d.badge === "number" && self.navigator.setAppBadge)
    (d.badge > 0 ? self.navigator.setAppBadge(d.badge) : self.navigator.clearAppBadge()).catch(() => {}); } catch {}
  e.waitUntil(self.clients.matchAll({ type: "window", includeUncontrolled: true }).then(cs => {
    if (!loud && cs.some(c => c.visibilityState === "visible" && c.focused)) return;
    return self.registration.showNotification(d.title || "Ayni", {
      body: d.body || "", icon: "/static/icon-192.png", badge: "/static/icon-192.png",
      tag: d.tag || "ayni-" + kind, renotify: loud, silent: !loud, vibrate: loud ? VIB[kind] : undefined,
      requireInteraction: kind === "posible",
      data: { url: d.url || "/#/lazos", kind },
    });
  }));
});
self.addEventListener("notificationclick", e => {
  e.notification.close();
  const url = (e.notification.data && e.notification.data.url) || "/#/lazos";
  e.waitUntil(self.clients.matchAll({ type: "window", includeUncontrolled: true }).then(cs => {
    for (const c of cs) { if ("focus" in c) { c.navigate(url).catch(() => {}); return c.focus(); } }
    return self.clients.openWindow(url);
  }));
});
