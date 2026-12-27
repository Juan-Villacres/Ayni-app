/* Ayni · interfaz (JavaScript sin dependencias)
   Arquitectura: SPA con rutas en el hash (#/feria, #/lazo/12 ...).
   Cada vista es una función async que devuelve HTML; todo texto de usuario
   pasa por esc() para evitar inyección de código (XSS). */
"use strict";

const S = { me: null, meta: null, cats: {}, pubKind: "offer", lastTodo: -1, tick: null };
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

async function api(path, opts = {}) {
  const init = { method: opts.method || "GET", headers: { "X-Requested-With": "ayni" }, credentials: "same-origin" };
  if (opts.body !== undefined) { init.headers["Content-Type"] = "application/json"; init.body = JSON.stringify(opts.body); }
  const r = await fetch(path, init);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) {
    const e = new Error(data.error || "Algo salió mal."); e.status = r.status; e.data = data;
    if (data.blocked) setTimeout(() => blockedSheet(data.error), 0);      // v0.12: requisito mínimo
    throw e;
  }
  return data;
}
const post = (p, body = {}) => api(p, { method: "POST", body });

/* v0.12: requisito mínimo.  Con dos pares abiertos sin ninguna oferta cumplida (o con
   una penalización de Moderación) no se puede proponer otro par por ningún camino. */
const canPropose = () => !S.me || !S.me.can_propose || S.me.can_propose.ok;
function blockedSheet(msg) {
  sheet(`<h3 style="margin-top:0">Por ahora no puedes proponer un par nuevo</h3>
    <p>${esc(msg || (S.me && S.me.can_propose && S.me.can_propose.reason) || "")}</p>
    <p class="small muted">Mientras tanto puedes mirar lo que la comunidad ofrece y pide, cumplir lo que ya ofreciste y elegir tus deseos guardados.</p>
    <div class="btns"><button class="btn ghost" id="cx">Entendido</button><a class="btn" id="go" href="#/perfil">Ver mis publicaciones</a></div>`, (root, close) => {
    $("#cx", root).onclick = close; $("#go", root).addEventListener("click", close);
  });
}
function guardPropose() { if (canPropose()) return true; blockedSheet(); return false; }

function toast(msg) {
  const t = $("#toast"); t.textContent = msg; t.classList.add("on");
  clearTimeout(toast._t); toast._t = setTimeout(() => t.classList.remove("on"), Math.max(4500, String(msg).length * 70));
}

// --------------------------------------------------------------- utilidades
const PALETTE = ["#D3261C", "#1E3A8A", "#1F7A55", "#B7791F", "#15110E", "#E2367F", "#6B3FA0", "#9A3412"];
const color = id => PALETTE[id % PALETTE.length];
const initials = n => esc((n || "?").trim().split(/\s+/).map(w => w[0]).slice(0, 2).join("").toUpperCase());
const av = (id, name) => `<div class="av" style="background:${color(id)}">${initials(name)}</div>`;
const cat = k => S.cats[k] || { label: k, icon: "✨" };
const ago = ts => {
  const s = Math.max(1, Date.now() / 1000 - ts);
  if (s < 60) return "hace un momento"; if (s < 3600) return `hace ${Math.floor(s / 60)} min`;
  if (s < 86400) return `hace ${Math.floor(s / 3600)} h`; return `hace ${Math.floor(s / 86400)} d`;
};
const left = ts => { const s = ts - Date.now() / 1000; return s <= 0 ? "expiró" : s < 3600 ? `${Math.ceil(s / 60)} min` : `${Math.round(s / 3600)} h`; };
const MODE = { presencial: "📍 Presencial", virtual: "🖥️ Virtual", envio: "📦 Envío" };
const STATUS = {
  propuesto: ["Esperando respuestas", "tag"], acordado: ["Acordado · coordinar entrega", "tag green"],
  completado: ["Completado", "tag green"], rechazado: ["No se ha concretado", "tag grey"], expirado: ["Expiró", "tag grey"],
  disuelto: ["Se disolvió (alguien no entró al chat)", "tag grey"],
};
const ICON = {
  moto: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="5.5" cy="17" r="3"/><circle cx="18.5" cy="17" r="3"/><path d="M8.5 17h5l3-6h-4l-2-4H7"/><path d="M15 6h3l1.5 5"/></svg>',
  hist: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5"/><path d="M12 7v5l3 2"/></svg>',
  chat: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 5h16v11H9l-5 4z"/><path d="M8 9h8M8 12h5"/></svg>',
  feria: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 9l2-5h14l2 5"/><path d="M3 9c0 1.7 1.3 3 3 3s3-1.3 3-3c0 1.7 1.3 3 3 3s3-1.3 3-3c0 1.7 1.3 3 3 3s3-1.3 3-3"/><path d="M5 12v8h14v-8"/><path d="M10 20v-5h4v5"/></svg>',
  hand: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M7 11V6.5a1.5 1.5 0 0 1 3 0V11"/><path d="M10 10V4.5a1.5 1.5 0 0 1 3 0V10"/><path d="M13 10V5.5a1.5 1.5 0 0 1 3 0V12"/><path d="M16 9.5a1.5 1.5 0 0 1 3 0V14a7 7 0 0 1-7 7h-1a7 7 0 0 1-5.6-2.8L3 14.5a1.6 1.6 0 0 1 2.4-2L7 14"/></svg>',
  /* Rebis: la figura alquímica de dos cabezas sobre un solo cuerpo (sol y luna,
     rojo y negro).  Dos que se vuelven uno sin dejar de ser dos: eso es un vínculo. */
  /* Vínculo: un sol y una luna que se encuentran (bermellón y azul de Matisse). */
  /* v0.11: la luna a la izquierda abraza al sol, que encaja en su curva; los rayos salen a la derecha. */
  bond: '<svg class="bond" viewBox="0 0 26 22" width="30" height="22" aria-label="personas a quienes cumplió"><path d="M16.5 3.4A10 10 0 1 0 16.5 18.6A8 8 0 1 1 16.5 3.4Z" fill="#1F3F98"/><g stroke="#D9472B" stroke-width="1.5" stroke-linecap="round"><path d="M18.3 5.3L19.5 3.2M20.7 7.7L22.8 6.5M21.6 11.0L24.0 11.0M20.7 14.3L22.8 15.5M18.3 16.7L19.5 18.8"/></g><circle cx="15" cy="11" r="4.6" fill="#F4C430" stroke="#D9472B" stroke-width="1.5"/></svg>',
  menu: '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><path d="M4 6h16M4 12h16M4 18h16"/></svg>',
  play: '<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="18" height="18" rx="3"/><path d="M10 8l6 4-6 4z" fill="currentColor"/></svg>',
  out: '<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M15 4h4v16h-4M10 8l-4 4 4 4M6 12h10"/></svg>',
  // gato negro: pequeño ícono de la red (y guiño al gato salvaje del sindicalismo libertario)
  cat: '<svg class="gato" viewBox="0 0 24 24" width="22" height="22" aria-hidden="true"><path d="M4.4 6.4L4.9 1.6L7.9 4.2zM10.9 6.4L10.4 1.6L7.4 4.2z" fill="currentColor"/><circle cx="7.65" cy="7.6" r="3.9" fill="currentColor"/><path d="M5.2 21.5Q3.8 12 9.6 11.2Q16.8 10.6 17.6 21.5z" fill="currentColor"/><path d="M17 21.2Q22.6 21 21.6 15.6Q21 13 22.6 11.8" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/><ellipse cx="6.2" cy="7.4" rx=".7" ry="1.1" fill="var(--rojo)"/><ellipse cx="9.1" cy="7.4" rx=".7" ry="1.1" fill="var(--rojo)"/></svg>',
  /* v0.11: hoz y pala cruzadas, como la hoz y el martillo: la pala (en lugar del martillo)
     va en diagonal con la hoja arriba a la izquierda; la hoz la cruza con su mango abajo a la izquierda. */
  minga: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><g transform="rotate(-45 12 12)"><path d="M12 9.5V22.5"/><path d="M9.2 22.5h5.6"/><path d="M8.6 9.5V4.8Q12 0 15.4 4.8V9.5Z" fill="currentColor"/></g><path d="M5.5 15.5A8 8 0 1 0 12 3.3"/><path d="M12 3.3a5.6 5.6 0 0 1 2.6 9"/><path d="M8.4 15.6L3 21"/></svg>',
  home: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/></svg>',
  loop: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M12 4a8 8 0 0 1 7 4"/><path d="M20 14a8 8 0 0 1-7 6"/><path d="M6 18a8 8 0 0 1-2-10"/><path d="M19 4v4h-4M13 23l-2-3 3-1.5M3 6l3 2 0-3.5"/></svg>',
  plus: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"><path d="M12 5v14M5 12h14"/></svg>',
  people: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0"/><circle cx="17" cy="9" r="2.5"/><path d="M16 14.2A5 5 0 0 1 21.5 19"/></svg>',
  me: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/></svg>',
  bell: '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M6 8a6 6 0 1 1 12 0c0 7 3 8 3 8H3s3-1 3-8"/><path d="M10 20a2 2 0 0 0 4 0"/></svg>',
};

// ------------------------------------------------------------------- marco
function frame(title, body, active) {
  const me = S.me;
  const tab = (h, key, label, extra = "") =>
    `<a href="#/${h}" class="${active === key ? "on" : ""} ${extra}" aria-label="${label}">${ICON[key]}<span>${label}</span>${
      key === "loop" && me.todo ? `<i class="badge">${me.todo}</i>` : key === "me" && me.mod_pending ? `<i class="badge">${me.mod_pending}</i>`
      : key === "moto" && me.delivery_badge ? `<i class="badge" id="motobadge">${me.delivery_badge}</i>` : ""}</a>`;
  return `
  <header class="top">
    <img class="logo" src="/static/logo.svg" alt="">
    <h1>${esc(title)}</h1>
    <button class="iconbtn" id="bell" aria-label="Avisos">${ICON.bell}${me.unread ? `<i class="badge">${me.unread}</i>` : ""}</button>
    <button class="iconbtn" id="menu" aria-label="Menú">${ICON.menu}</button>
  </header>
  <main class="wrap">${installBanner()}${body}</main>
  <nav class="nav"><div class="in">
    ${tab("feria", "feria", "Feria")}${tab("pedidos", "hand", "Se busca")}${tab("minga", "minga", "Minga")}
    ${tab("publicar", "plus", "Dar y recibir", "plus")}
    ${tab("lazos", "loop", "Lazos")}${tab("delivery", "moto", "Delivery")}${tab("perfil", "me", "Yo")}
  </div></nav>`;
}

/* v0.12: instalar Ayni como app (ícono en la pantalla de inicio, sin barra del navegador).
   Android/Chrome: el navegador da un aviso propio que se abre con un toque (beforeinstallprompt).
   iPhone/Safari: no existe ese aviso; se explica «Compartir → Agregar a inicio». */
const INSTALL = { evt: null };
const isStandalone = () => matchMedia("(display-mode: standalone)").matches || navigator.standalone === true;
const isIOS = () => /iphone|ipad|ipod/i.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
const isMobile = () => isIOS() || /android|mobile/i.test(navigator.userAgent);
window.addEventListener("beforeinstallprompt", e => { e.preventDefault(); INSTALL.evt = e; $$(".installbtn").forEach(b => b.hidden = false); });
window.addEventListener("appinstalled", () => {
  INSTALL.evt = null;
  try { localStorage.setItem("ayni.installed", "1"); } catch {}
  $$(".installban").forEach(b => b.remove());
  toast("✓ Ayni se está instalando; puede tardar hasta un minuto. Si no ves el ícono en tu pantalla de inicio, búscala en la lista de apps de tu celular.");
});
const installDismissed = () => { try { return +localStorage.getItem("ayni.noinstall") > Date.now() || localStorage.getItem("ayni.installed") === "1"; } catch { return false; } };
function installBanner() {
  if (isStandalone() || installDismissed() || !(isMobile() || INSTALL.evt)) return "";
  return `<div class="installban" role="region" aria-label="Instalar Ayni">
    <img src="/static/icon-192.png" alt="" width="44" height="44">
    <div class="grow"><b>Instala Ayni en tu celular</b><div class="small">Con su ícono en la pantalla de inicio, como una app.</div></div>
    <button type="button" class="btn small-btn" data-install>Instalar</button>
    <button type="button" class="iconbtn" data-noinstall aria-label="Ahora no">×</button></div>`;
}
document.addEventListener("click", ev => {
  if (ev.target.closest("[data-install]")) { ev.preventDefault(); installAyni(); }
  else if (ev.target.closest("[data-noinstall]")) {
    try { localStorage.setItem("ayni.noinstall", String(Date.now() + 7 * 864e5)); } catch {}
    ev.target.closest(".installban").remove();
  }
});
async function installAyni() {
  if (isStandalone()) return toast("Ya estás usando Ayni como app.");
  if (INSTALL.evt) {
    const e = INSTALL.evt; INSTALL.evt = null;
    e.prompt();
    const r = await e.userChoice.catch(() => ({}));
    if (r.outcome !== "accepted") toast("Puedes instalarla cuando quieras desde ☰ → Instalar Ayni en el celular.");
    return;
  }
  installSheet();
}
function installSheet() {
  const ua = navigator.userAgent, ios = isIOS(), safari = ios && !/crios|fxios|edgios|opios/i.test(ua);
  // v0.13.2: dentro de WhatsApp, Instagram, Facebook o TikTok no se puede instalar: hay que abrir el enlace en el navegador
  const inapp = /FBAN|FBAV|FB_IAB|Instagram|WhatsApp|Messenger|TikTok|musical_ly|Line\/|; wv\)/i.test(ua);
  const steps = inapp
    ? `<ol><li>Estás viendo Ayni dentro de otra app (WhatsApp, Instagram, Facebook…), y desde ahí no se puede instalar.</li>
         <li>Toca los <b>tres puntos ⋮</b> (o <b>…</b>) arriba y elige <b>«Abrir en ${ios ? "Safari" : "Chrome"}»</b> (o «Abrir en el navegador»).
           Si no aparece, copia la dirección <b>ayniapp.org</b> y pégala en ${ios ? "Safari" : "Chrome"}.</li>
         <li>Ahí vuelve a tocar <b>«Instalar Ayni en el celular»</b>.</li></ol>`
    : ios && !safari
    ? `<ol><li>En iPhone, Ayni se instala desde <b>Safari</b>. Copia la dirección <b>ayniapp.org</b> y ábrela en Safari.</li>
         <li>Luego sigue los pasos para Safari que aparecerán ahí.</li></ol>`
    : ios ? `<ol><li>Toca el botón <b>Compartir</b> <span class="ishare" aria-hidden="true">⬆︎</span> (el cuadrado con una flecha hacia arriba, abajo o arriba de la pantalla).</li>
         <li>Baja en la lista y toca <b>«Agregar a inicio»</b> (o «Agregar a pantalla de inicio»).</li>
         <li>Toca <b>Agregar</b>. El ícono de Ayni aparece en tu pantalla de inicio: ábrela desde ahí.</li></ol>`
    : /samsungbrowser/i.test(ua) ? `<ol><li>Toca el menú <b>☰</b> abajo a la derecha.</li>
         <li>Toca <b>«Agregar página a»</b> → <b>«Pantalla de inicio»</b> (o «Instalar»).</li>
         <li>Confirma. El ícono de Ayni aparece en tu pantalla de inicio.</li></ol>`
    : isMobile() ? "ANIM"
    : `<ol><li>En la computadora, busca el ícono de instalar <b>⊕</b> o <b>🖥️</b> a la derecha de la barra de direcciones de Chrome o Edge.</li>
         <li>Toca <b>Instalar</b>. Ayni se abre en su propia ventana.</li></ol>
         <p class="small muted">En el celular es más fácil: escanea el QR de Ayni o abre ayniapp.org.</p>`;
  if (steps === "ANIM" && !INSTALL.evt) return installAnimated();
  sheet(`<div class="installsheet"><img src="/static/icon-192.png" alt="" width="64" height="64">
    <h3>Instala Ayni en tu celular</h3>
    <p class="small">Ayni no se baja de una tienda: se instala desde aquí, gratis y en segundos. Queda con su ícono en tu pantalla de inicio,
      se abre a pantalla completa como cualquier app y te puede avisar de tus lazos y deliveries.</p>
    ${INSTALL.evt ? `<button class="btn big block" id="doinst">📲 Instalar Ayni</button>` : steps}
    <div class="btns"><button class="btn ghost" id="cx">Cerrar</button></div></div>`, (root, close) => {
    $("#cx", root).onclick = close;
    const d = $("#doinst", root); if (d) d.onclick = () => { close(); installAyni(); };
  });
}

/* v0.13.1: en Android con Chrome, la tarjeta para instalar es animada: primero los pasos, y luego
   el puntero muestra dónde tocar (⋮ → deslizar el menú → «Instalar aplicación y crear acceso
   directo» → «Instalar»).  Pasa sola, con ◀ ❚❚ ▶ y «Cerrar». */
function installAnimated() {
  const bar = `<div class="ia-bar"><span class="ia-home"></span><span class="ia-url"><i>🔒</i>ayniapp.org</span><span class="ia-tabs">1</span><span class="ia-dots" data-t="dots">⋮</span></div><div class="ia-page"></div>`;
  const bg = sheet(`<div class="installsheet ia">
    <div class="ia-slides">
      <section class="ia-slide">
        <img src="/static/icon-192.png" alt="" width="56" height="56">
        <h3>Instala Ayni en tu celular</h3>
        <p class="small" style="margin:0">Ayni no se baja de una tienda: se instala desde aquí, gratis y en segundos. Queda con su ícono en tu pantalla de inicio,
          se abre a pantalla completa como cualquier app y te puede avisar de tus lazos y deliveries.</p>
        <ol><li>Toca el menú <b>⋮</b> (tres puntos, arriba a la derecha de Chrome).</li>
          <li>Desliza y toca <b>«Instalar aplicación y crear acceso directo»</b>.
            <span class="small muted" style="display:block">En algunos celulares dice «Agregar a la pantalla principal».</span></li>
          <li>Confirma con <b>Instalar</b>. El ícono de Ayni aparece entre tus apps y en tu pantalla de inicio.</li></ol>
        <p class="small muted" style="margin:0">¿No sale la opción? Abre ayniapp.org en <b>Chrome</b> y espera unos segundos: Chrome la muestra cuando termina de cargar Ayni.</p>
      </section>
      <section class="ia-slide"><p class="ia-cap"><b>1.</b> Toca el menú <b>⋮</b>, arriba a la derecha de Chrome.</p><div class="ia-mini">${bar}</div></section>
      <section class="ia-slide"><p class="ia-cap"><b>2.</b> Desliza y toca <b>«Instalar aplicación y crear acceso directo»</b>.</p>
        <div class="ia-mini">${bar}<div class="ia-menu"><div class="ia-mtop"><span>→</span><span>☆</span><span>⬇</span><span>ⓘ</span><span>↻</span></div>
          <div class="ia-mscroll"><div class="ia-mlist"><div>Nueva pestaña</div><div>Nueva pestaña de incógnito</div><div>Historial</div><div>Borrar datos de navegación</div>
          <div>Descargas</div><div>Favoritos</div><div>Pestañas recientes</div><div>Compartir…</div><div>Buscar en la página</div><div>Traducir…</div>
          <div class="ia-hit" data-t="hit">📲 Instalar aplicación y crear acceso directo</div><div>Sitio de escritorio</div><div>Configuración</div><div>Ayuda y comentarios</div></div></div></div></div></section>
      <section class="ia-slide"><p class="ia-cap"><b>3.</b> Confirma con <b>Instalar</b>. Listo: Ayni queda en tu pantalla de inicio.</p>
        <div class="ia-mini">${bar}<div class="ia-shade"></div>
          <div class="ia-dlg"><b>¿Instalar aplicación?</b><div class="ia-app"><img src="/static/icon-192.png" alt=""><span>Ayni<small>ayniapp.org</small></span></div>
            <div class="ia-bt"><span>Cancelar</span><span class="ia-inst" data-t="inst">Instalar</span></div></div>
          <div class="ia-done"><div><img src="/static/icon-192.png" alt="">Ayni</div></div></div></section>
    </div>
    <div class="ia-ctrl"><button type="button" data-ia="prev" aria-label="Anterior">◀</button><button type="button" data-ia="play" class="main" aria-label="Pausar">❚❚</button><button type="button" data-ia="next" aria-label="Siguiente">▶</button><span class="ia-pips"></span></div>
    <div class="btns"><button class="btn ghost" id="cx">Cerrar</button></div>
    <div class="ia-ring"></div><div class="ia-rip"></div>
    <div class="ia-cur"><svg viewBox="0 0 24 24"><path d="M3 2l15 11.5-6.6.9 3.9 7.4-3 1.6-3.9-7.5L3 20.5z" fill="#fff" stroke="#15110E" stroke-width="1.6" stroke-linejoin="round"/></svg></div>
  </div>`);
  const W = $(".ia", bg), slides = $$(".ia-slide", W), cur = $(".ia-cur", W), ring = $(".ia-ring", W), rip = $(".ia-rip", W);
  let i = 0, playing = true, T = [];
  const later = (f, ms) => T.push(setTimeout(f, ms));
  const stop = () => { T.forEach(clearTimeout); T = []; };
  const box = el => { const a = el.getBoundingClientRect(), s = W.getBoundingClientRect(); return { x: a.left - s.left, y: a.top - s.top, w: a.width, h: a.height }; };
  const away = () => Object.assign(cur.style, { left: "110%", top: "110%" });
  const point = (el, ms) => later(() => {
    const b = box(el), cx = b.x + b.w / 2, cy = b.y + b.h / 2;
    Object.assign(cur.style, { left: cx - 5 + "px", top: cy - 3 + "px" });
    later(() => { Object.assign(ring.style, { left: b.x - 4 + "px", top: b.y - 4 + "px", width: b.w + 8 + "px", height: b.h + 8 + "px" }); ring.classList.add("on"); }, 900);
    later(() => { cur.classList.add("press"); Object.assign(rip.style, { left: cx + "px", top: cy + "px" });
      rip.classList.remove("go"); void rip.offsetWidth; rip.classList.add("go"); }, 1500);
    later(() => cur.classList.remove("press"), 1700);
  }, ms);
  const DUR = [8000, 4200, 6200, 5600];
  const show = k => {
    stop();
    if (!document.body.contains(bg)) return;
    i = (k + slides.length) % slides.length;
    slides.forEach((s, n) => s.classList.toggle("on", n === i));
    $(".ia-pips", W).innerHTML = slides.map((_, n) => `<i class="${n === i ? "now" : ""}"></i>`).join("");
    ring.classList.remove("on");
    const s = slides[i];
    if (i === 0) away();
    if (i === 1) point($("[data-t=dots]", s), 300);
    if (i === 2) {
      const m = $(".ia-menu", s), list = $(".ia-mlist", s), hit = $("[data-t=hit]", s);
      m.classList.remove("on"); list.style.transition = "none"; list.style.transform = ""; hit.classList.remove("lit");
      void list.offsetWidth; list.style.transition = "";
      later(() => m.classList.add("on"), 150);
      later(() => { const b = box(m); Object.assign(cur.style, { left: b.x + b.w * .55 + "px", top: b.y + b.h * .8 + "px" }); }, 500);
      later(() => { list.style.transform = "translateY(-200px)"; cur.style.top = parseFloat(cur.style.top) - 120 + "px"; }, 1500);
      later(() => hit.classList.add("lit"), 3000);
      point(hit, 3000);
    }
    if (i === 3) {
      const d = $(".ia-dlg", s), done = $(".ia-done", s);
      d.classList.remove("on"); done.classList.remove("on");
      later(() => d.classList.add("on"), 200);
      point($("[data-t=inst]", s), 600);
      later(() => { done.classList.add("on"); ring.classList.remove("on"); away(); }, 3000);
    }
    if (playing) later(() => show(i + 1), DUR[i]);
  };
  const close = () => { stop(); bg.remove(); };
  $("#cx", W).onclick = close;
  bg.addEventListener("click", e => { if (e.target === bg) stop(); });
  $("[data-ia=prev]", W).onclick = () => show(i - 1);
  $("[data-ia=next]", W).onclick = () => show(i + 1);
  $("[data-ia=play]", W).onclick = e => { playing = !playing; e.currentTarget.textContent = playing ? "❚❚" : "▶"; show(i); };
  show(0);
}

function sheet(html, mount) {
  const bg = document.createElement("div");
  bg.className = "sheet-bg";
  bg.innerHTML = `<div class="sheet" role="dialog" aria-modal="true">${html}</div>`;
  bg.addEventListener("click", e => { if (e.target === bg) bg.remove(); });
  document.body.appendChild(bg);
  mount && mount(bg, () => bg.remove());
  return bg;
}

// ----------------------------------------------------------- anillo (SVG)
/* Dibuja el lazo como un círculo de personas con flechas.  La forma circular
   es semiótica deliberada: nadie está arriba ni abajo, nadie es "cliente". */
function ring(loop, meId) {
  const ids = loop.members.map(m => m.id);
  const byId = Object.fromEntries(loop.members.map(m => [m.id, m]));
  const n = ids.length, W = 300, H = n === 2 ? 130 : 270, cx = W / 2, cy = n === 2 ? 70 : 125, R = n === 2 ? 0 : 92;
  const pos = {};
  // ordenar siguiendo la dirección de las entregas
  let order = [loop.edges[0].giver];
  while (order.length < n) {
    const nx = loop.edges.find(e => e.giver === order[order.length - 1]);
    if (!nx || order.includes(nx.receiver)) break; order.push(nx.receiver);
  }
  ids.forEach(i => { if (!order.includes(i)) order.push(i); });
  order.forEach((id, k) => {
    if (n === 2) pos[id] = [k ? W - 50 : 50, cy];
    else { const a = -Math.PI / 2 + 2 * Math.PI * k / n; pos[id] = [cx + R * Math.cos(a), cy + R * Math.sin(a)]; }
  });
  let s = `<svg class="ring" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img" aria-label="Lazo de ${n} personas">
    <defs><marker id="ah" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
    <path d="M0 0L10 5L0 10z" fill="var(--rojo)"/></marker></defs>`;
  if (n > 2) s += `<circle cx="${cx}" cy="${cy}" r="${R}" fill="none" stroke="var(--line)" stroke-dasharray="3 5"/>`;
  loop.edges.forEach(e => {
    const [x1, y1] = pos[e.giver], [x2, y2] = pos[e.receiver];
    const dx = x2 - x1, dy = y2 - y1, L = Math.hypot(dx, dy) || 1, ux = dx / L, uy = dy / L, off = 25;
    const done = e.received ? "var(--verde-hi)" : "var(--rojo)";
    // arco que se abre hacia afuera del círculo (normal exterior = (uy, -ux) en sentido horario)
    const bend = n > 2 ? 20 : 26;
    const mx = (x1 + x2) / 2 + (n > 2 ? uy * bend : 0), my = (y1 + y2) / 2 + (n > 2 ? -ux * bend : -bend);
    s += `<path d="M${x1 + ux * off} ${y1 + uy * off} Q${mx} ${my} ${x2 - ux * off} ${y2 - uy * off}" fill="none" stroke="${done}" stroke-width="2.2" marker-end="url(#ah)"/>`;
    // el bien o servicio viaja como un ícono sobre el arco (el detalle va en la lista de abajo)
    const bx = (x1 + x2) / 4 + mx / 2, by = (y1 + y2) / 4 + my / 2;
    s += `<g><title>${esc(e.offer.title)}</title><circle cx="${bx}" cy="${by}" r="15" fill="var(--card)" stroke="var(--line)"/>
      <text x="${bx}" y="${by + 5}" text-anchor="middle" style="font-size:15px">${cat(e.offer.category).icon}</text></g>`;
  });
  order.forEach(id => {
    const [x, y] = pos[id], m = byId[id], me = id === meId;
    s += `<circle cx="${x}" cy="${y}" r="21" fill="${color(id)}" ${me ? 'stroke="var(--maiz)" stroke-width="4"' : ""}/>
      <text x="${x}" y="${y + 4.5}" text-anchor="middle" style="fill:#fff">${initials(m.name)}</text>
      <text x="${x}" y="${y + 38}" text-anchor="middle">${me ? "Tú" : esc(m.name.split(" ")[0])}</text>`;
  });
  return s + "</svg>";
}

function loopCard(l, compact = false) {
  const me = S.me.id;
  const give = l.edges.filter(e => e.mine === "give"), recv = l.edges.filter(e => e.mine === "receive");
  const accepted = l.members.filter(m => m.accepted === 1).length;
  const [stTxt, stCls] = STATUS[l.status];
  const ask = l.status === "propuesto" && l.my_accept === null;
  // v0.9: sin «Entrega directa» (no aporta nada); el estado va arriba a la izquierda
  return `<div class="card ${ask ? "attn" : ""}">
    <div class="row between"><span class="${stCls}">${stTxt}</span>${l.kind === "lazo" ? `<span class="small muted">Lazo de ${l.members.length} personas</span>` : ""}</div>
    ${compact ? "" : ring(l, me)}
    ${give.map(e => `<div class="small">🫴 Das <b>${esc(e.offer.title)}</b> a ${esc(nameOf(l, e.receiver))}</div>`).join("")}
    ${recv.map(e => `<div class="small">🤲 Recibes <b>${esc(e.offer.title)}</b> de ${esc(nameOf(l, e.giver))}</div>`).join("")}
    ${l.status === "propuesto" ? `<div class="status-line">${l.members.map((m, i) => `<i class="${i < accepted ? "on" : ""}"></i>`).join("")}</div>
      <div class="small muted">${accepted} de ${l.members.length} aceptaron · quedan ${left(l.expires)}</div>` : ""}
    ${ask ? `<div class="btns"><button class="btn ghost" data-respond="${l.id}" data-v="0">No puedo</button>
      <button class="btn" data-respond="${l.id}" data-v="1">Acepto</button></div>` : ""}
    <div class="btns"><a class="btn soft block" style="text-align:center;text-decoration:none" href="#/lazo/${l.id}">${l.status === "acordado" ? "Coordinar y registrar entregas" : "Ver detalle"}</a></div>
  </div>`;
}
const nameOf = (l, id) => (id === S.me.id ? "ti" : (l.members.find(m => m.id === id) || {}).name || "?");

// ------------------------------------------------------------------ fotos
const thumbs = (photos, cls = "") => photos && photos.length ? `<div class="thumbs ${cls}">${photos.map(p =>
  `<button type="button" class="thumb" data-photo="${esc(p.url)}" aria-label="Ver foto"><img src="${esc(p.thumb)}" alt="" loading="lazy">${
    p.status !== "aprobada" ? `<i>en revisión</i>` : ""}</button>`).join("")}</div>` : "";

function bindPhotos(root) {
  $$("[data-photo]", root).forEach(b => b.onclick = () =>
    sheet(`<img src="${esc(b.dataset.photo)}" alt="" style="width:100%;border-radius:14px;display:block">`));
}

/* Reduce la foto en el propio celular antes de subirla: ahorra datos móviles
   y convierte formatos raros (p. ej. HEIC del iPhone) a JPEG. */
async function compressImage(file, max = 1600) {
  try {
    const bmp = await createImageBitmap(file, { imageOrientation: "from-image" });
    const k = Math.min(1, max / Math.max(bmp.width, bmp.height));
    const c = document.createElement("canvas");
    c.width = Math.round(bmp.width * k); c.height = Math.round(bmp.height * k);
    c.getContext("2d").drawImage(bmp, 0, 0, c.width, c.height);
    return await new Promise(res => c.toBlob(b => res(b || file), "image/jpeg", 0.85));
  } catch { return file; }
}

async function uploadPhoto(listingId, file) {
  const fd = new FormData();
  fd.append("photo", await compressImage(file), "foto.jpg");
  const r = await fetch(`/api/listings/${listingId}/photos`, { method: "POST", body: fd, credentials: "same-origin", headers: { "X-Requested-With": "ayni" } });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || "No se pudo subir la foto.");
  return data;
}

// --------------------------------------------------------------- reportes
const REASONS = [["ilegal", "Algo ilegal (drogas, armas, trata…)"], ["sexual", "Contenido sexual o desnudos"],
  ["ofensivo", "Racismo, fascismo, insultos u odio"], ["fraude", "Estafa o engaño"], ["acoso", "Acoso o amenazas"], ["otro", "Otro motivo"]];

function reportSheet(kind, targetId) {
  let reason = null;
  sheet(`<h3 style="margin-top:0">Reportar</h3>
    <p class="small muted">El equipo de moderación lo revisará. La otra persona no sabrá quién reportó.</p>
    <div class="reasons">${REASONS.map(([k, t]) => `<button type="button" class="chip" data-r="${k}">${t}</button>`).join("")}</div>
    <label>Detalles <span class="muted">(opcional)</span></label><textarea id="rd" maxlength="500"></textarea>
    <div class="btns"><button class="btn ghost" id="cx">Cancelar</button><button class="btn" id="ok" disabled>Enviar reporte</button></div>`,
    (root, close) => {
      $$("[data-r]", root).forEach(b => b.onclick = () => {
        reason = b.dataset.r; $$("[data-r]", root).forEach(x => x.classList.toggle("sel", x === b)); $("#ok", root).disabled = false;
      });
      $("#cx", root).onclick = close;
      $("#ok", root).onclick = async () => {
        try { await post("/api/reports", { kind, target_id: targetId, reason, detail: $("#rd", root).value }); close(); toast("Gracias. Lo revisaremos pronto."); }
        catch (e) { toast(e.message); }
      };
    });
}

function bindRespond(root, after) {
  $$("[data-respond]", root).forEach(b => b.onclick = async () => {
    b.disabled = true;
    const lid = +b.dataset.respond, yes = b.dataset.v === "1";
    try {
      const r = await post(`/api/loops/${lid}/respond`, { accept: yes });
      toast(r.exception_used
        ? `Aceptaste usando una excepción (${r.exception_used} de ${r.exceptions_max}): tienes entregas sin registrar. Pide los códigos a quienes les entregaste.`
        : yes ? "¡Aceptaste! Te avisamos cuando todas acepten." : "Listo. Tus publicaciones vuelven a la búsqueda.");
      await refreshMe(); after();
    } catch (e) {
      b.disabled = false;
      if (e.data && e.data.needs_proof) proofSheet(lid, after); else toast(e.message);
    }
  });
}

// ------------------------------------------------------------------ vistas
const V = {};

// Intereses sugeridos: el público de las ferias y colectivos de Quito.
const INTERESTS = ["Arte y cultura", "Música", "Libros y fanzines", "Ropa de segunda mano", "Huertos y permacultura",
  "Comida vegana", "Yoga y meditación", "Danza", "Teatro y circo", "Cine", "Fotografía y video", "Ilustración y gráfica",
  "Artesanía y cerámica", "Software libre", "Bicicletas", "Idiomas", "Cuidado de niños", "Plantas y semillas",
  "Saberes ancestrales", "Reparaciones", "Bioconstrucción", "Educación popular"];

V.auth = async () => {
  let mode = "login", step = 1;
  const reg = { interests: [], city: "Quito" };
  const year = new Date().getFullYear();
  if (S.mailFrom === undefined) api("/api/correo").then(r => { S.mailFrom = r.from || ""; const el = $("#mailfrom"); if (el && S.mailFrom) el.innerHTML = `Si lo das, te llegará un correo de <b>${esc(S.mailFrom)}</b> para confirmarlo. Revisa también la carpeta de <b>spam</b> o correo no deseado: a veces llega ahí.`; }).catch(() => {});
  if (!S.barrios) api("/api/barrios").then(b => { S.barrios = b; const dl = $("#barrios"); if (dl) dl.innerHTML = b.map(x => `<option value="${esc(x)}">`).join(""); }).catch(() => {});
  const draw = () => {
    let form;
    if (mode === "login") form = `<form id="f">
      <label>Usuario</label><input name="username" required autocomplete="username" autocapitalize="none">
      <label>Contraseña</label><input name="password" type="password" required minlength="6" autocomplete="current-password">
      <button class="btn block" style="margin-top:20px">Entrar</button>
      <button type="button" class="linkbtn" id="forgot" style="margin-top:12px">¿Olvidaste tu clave o usuario?</button></form>`;
    else if (step === 1) form = `<div class="authsteps" aria-label="Paso 1 de 2"><i class="on"></i><i></i></div><form id="f">
      <label>¿Cómo te llamas?</label><input name="display_name" required maxlength="40" value="${esc(reg.display_name || "")}" autocomplete="name">
      <label for="ru">Usuario</label><input id="ru" name="username" required autocapitalize="none" value="${esc(reg.username || "")}" autocomplete="username" aria-describedby="ruh ruerr">
      <div class="hint" id="ruh">Sin espacios. Letras, números, punto o guion bajo; de 3 a 30 caracteres. Es para entrar a Ayni: tu nombre con espacios va arriba, en «¿Cómo te llamas?».</div>
      <div class="fielderr" id="ruerr" role="alert" hidden></div>
      <label for="rp">Contraseña</label><input id="rp" name="password" type="password" required minlength="6" autocomplete="new-password">
      <div class="hint">Al menos 6 caracteres. Toca 👁 para ver lo que escribiste.</div>
      <div class="row"><div class="grow"><label>Ciudad</label><input name="city" required value="${esc(reg.city || "")}" maxlength="60"></div>
        <div class="grow"><label>Barrio o sector</label><input name="barrio" required list="barrios" value="${esc(reg.barrio || "")}" maxlength="60" placeholder="La Floresta"></div></div>
      <datalist id="barrios">${(S.barrios || []).map(b => `<option value="${esc(b)}">`).join("")}</datalist>
      <div class="hint">Con tu barrio se calcula tu capacidad inicial de trueque según su plusvalía: así la red prioriza a quien menos acceso tiene. No se muestra a nadie más que a ti.</div>
      <label>Año de nacimiento</label><input name="birth_year" type="number" inputmode="numeric" required min="1920" max="${year}" value="${esc(reg.birth_year || "")}">
      <div class="hint">Ayni es solo para personas mayores de edad (18 años o más). Solo guardamos el año.</div>
      <button class="btn block" style="margin-top:20px">Seguir</button></form>`;
    else form = `<div class="authsteps" aria-label="Paso 2 de 2"><i class="on"></i><i class="on"></i></div><form id="f">
      <label>¿Qué te interesa?</label>
      <div class="pickchips">${INTERESTS.map(t => `<button type="button" data-i="${esc(t)}" class="${reg.interests.includes(t) ? "on" : ""}">${esc(t)}</button>`).join("")}</div>
      <input name="more" placeholder="Otros intereses, separados por comas" style="margin-top:8px" value="${esc(reg.more || "")}">
      <label>¿Qué sabes hacer o podrías ofrecer?</label>
      <textarea name="skills" maxlength="400" placeholder="Serigrafía, clases de guitarra, cocina vegana, arreglo de bicis…">${esc(reg.skills || "")}</textarea>
      <div class="hint">Tu oficio, tu profesión o aquello para lo que eres buena o bueno. La feria te mostrará primero lo que te puede servir, y Pedidos te mostrará quién necesita lo que sabes hacer.</div>
      <label for="remail">Tu correo <span class="muted">(opcional)</span></label>
      <input id="remail" name="email" type="email" inputmode="email" autocomplete="email" maxlength="120" value="${esc(reg.email || "")}" placeholder="nombre@correo.com">
      <div class="hint mailhint">Puedes registrarte <b>sin correo</b>, pero entonces <b>no podrás recuperar tu clave si la pierdes</b>.
        Ayni usa tu correo solo para eso: no te enviará avisos ni publicidad.
        <span id="mailfrom">${S.mailFrom ? `Si lo das, te llegará un correo de <b>${esc(S.mailFrom)}</b> para confirmarlo.` : "Si lo das, te llegará un correo de Ayni para confirmarlo."}
        Revisa también la carpeta de <b>spam</b> o correo no deseado: a veces llega ahí.</span></div>
      <label class="check terms"><input type="checkbox" name="accept_terms" value="1" required ${reg.accept_terms ? "checked" : ""}>
        <span>Tengo 18 años o más y acepto la <a href="#" data-terms>política de privacidad y los términos de uso</a> de Ayni.</span></label>
      <div class="btns"><button type="button" class="btn ghost" id="back">Atrás</button><button class="btn">Entrar a la feria</button></div></form>`;
    $("#app").innerHTML = `<div class="auth">
      <img class="logo" src="/static/logo.svg" alt="">
      <h1>Ayni</h1>
      <p class="manifesto">Lo que sabes hacer vale. Ofrécelo, recibe lo que necesitas y deja que la red cierre el círculo, sin dinero.</p>
      ${isStandalone() ? "" : `<button type="button" class="btn soft block installbtn" data-install ${isMobile() || INSTALL.evt ? "" : "hidden"}>📲 Instalar Ayni en tu celular</button>`}
      <div class="panel">
        ${step === 1 ? `<div class="seg"><button data-m="login" class="${mode === "login" ? "on" : ""}">Entrar</button>
          <button data-m="register" class="${mode === "register" ? "on" : ""}">Crear cuenta</button></div>` : ""}
        ${form}</div></div>`;
    $$("[data-m]").forEach(b => b.onclick = () => { mode = b.dataset.m; step = 1; draw(); });
    $$("[data-i]").forEach(b => b.onclick = () => {
      const t = b.dataset.i;
      reg.interests = reg.interests.includes(t) ? reg.interests.filter(x => x !== t) : [...reg.interests, t];
      b.classList.toggle("on");
    });
    const back = $("#back");
    if (back) back.onclick = () => { Object.assign(reg, Object.fromEntries(new FormData($("#f")))); step = 1; draw(); };
    $$("[data-terms]").forEach(a => a.onclick = ev => { ev.preventDefault(); termsSheet(); });
    eyes($("#app"));
    const ru = $("#ru");
    if (ru) {
      const check = () => { const m = usernameProblem(ru.value); $("#ruerr").textContent = m; $("#ruerr").hidden = !m; ru.classList.toggle("bad", !!m); ru.setAttribute("aria-invalid", m ? "true" : "false"); return m; };
      ru.addEventListener("input", () => { if (ru.value) check(); else { $("#ruerr").hidden = true; ru.classList.remove("bad"); } });
      ru.addEventListener("blur", () => { if (ru.value) check(); });
      ru.form.addEventListener("submit", ev => { if (check()) { ev.preventDefault(); ev.stopImmediatePropagation(); ru.focus(); } }, true);
    }
    const fg = $("#forgot"); if (fg) fg.onclick = forgotSheet;
    $("#f").onsubmit = async ev => {
      ev.preventDefault();
      const data = Object.fromEntries(new FormData(ev.target));
      if (mode === "login") {
        try { S.me = await post("/api/login", data); location.hash = "#/feria"; route(); } catch (e) { toast(e.message); }
        return;
      }
      Object.assign(reg, data);
      if (step === 1) { step = 2; draw(); return; }
      const interests = [...reg.interests, ...(reg.more || "").split(",").map(x => x.trim()).filter(Boolean)];
      try {
        S.me = await post("/api/register", { ...reg, interests, accept_terms: !!reg.accept_terms });
        S.firstRun = true; location.hash = "#/feria"; await route();
        if (S.me.email) toast(`Te enviamos un correo a ${S.me.email} para confirmarlo. Si no lo ves, revisa la carpeta de spam.`);
        // la primera vez: la Presentación (historias); al terminar o al salir, la Guía de uso de la Feria,
        // y después la pregunta por los avisos
        S.askedNotif = true; S.firstRunGuide = true;
        presentation(() => { S.firstRunGuide = false; openGuia("Feria", () => notifSettings(true)); });
      }
      catch (e) { toast(e.message); if (/año|usuario|contraseña|existe|mayores/i.test(e.message)) { step = 1; draw(); } }
    };
  };
  draw();
};

// ------------------------------------------------------------- la feria
const posterClass = () => "";

/* Afiche suprematista para las ofertas sin foto: figuras puras (círculo, barra,
   cuadrado, cuña) sobre papel o sobre la noche, con un campo de puntos a lo
   Signac.  La composición sale de un número (el id), así que cada oferta
   tiene la suya y siempre la misma. */
/* Afiche suprematista para las tarjetas sin foto, a la manera de las
   composiciones «Supremus» de Malévich: sobre fondo claro, barras y planos de
   color puro que flotan en una misma diagonal, un círculo, una cruz.  Sin
   puntos.  La composición sale del id: cada oferta tiene la suya. */
function supremat(seed) {
  let x = (seed * 2654435761 + 12345) >>> 0;
  const rnd = () => { x ^= x << 13; x ^= x >>> 17; x ^= x << 5; return ((x >>> 0) % 10000) / 10000; };
  const C = ["#15110E", "#D3261C", "#F4C430", "#1F3F98", "#2F8F4E", "#E2367F", "#6D3F8F", "#EE7F2D"];
  const pick = () => C[Math.floor(rnd() * C.length)];
  const ang = -38 + rnd() * 20;                  // la diagonal común
  const cx = 150 + rnd() * 30, cy = 120;
  let out = `<rect width="320" height="240" fill="#F3EEE3"/>`;
  const bar = (dx, dy, w, h, c, a = ang) =>
    `<rect x="${cx + dx - w / 2}" y="${cy + dy - h / 2}" width="${w}" height="${h}" fill="${c}" transform="rotate(${a} ${cx + dx} ${cy + dy})"/>`;
  out += bar(-10 + rnd() * 20, -10 + rnd() * 20, 170 + rnd() * 60, 46 + rnd() * 20, pick());          // plano grande
  out += bar(-60 + rnd() * 40, 40 + rnd() * 20, 120 + rnd() * 60, 12 + rnd() * 6, "#15110E");        // barra negra
  for (let k = 0; k < 5; k++)
    out += bar(-120 + rnd() * 240, -90 + rnd() * 180, 24 + rnd() * 90, 6 + rnd() * 18, pick(), ang + (rnd() < 0.25 ? 90 : 0));
  out += `<circle cx="${40 + rnd() * 240}" cy="${30 + rnd() * 50}" r="${8 + rnd() * 16}" fill="${pick()}"/>`;
  const qx = 30 + rnd() * 260, qy = 150 + rnd() * 70;                                                // cruz pequeña
  out += `<rect x="${qx - 14}" y="${qy - 3}" width="28" height="6" fill="#15110E" transform="rotate(${ang} ${qx} ${qy})"/>
    <rect x="${qx - 3}" y="${qy - 14}" width="6" height="28" fill="#15110E" transform="rotate(${ang} ${qx} ${qy})"/>`;
  return `<svg viewBox="0 0 320 240" preserveAspectRatio="xMidYMid slice" aria-hidden="true">${out}</svg>`;
}

/* En la feria cada oferta se muestra con su afiche suprematista; las fotos
   reales del producto o servicio aparecen al abrirla. */
function fcard(o) {
  const n = (o.photos || []).length;
  return `<button type="button" class="fcard ${o.mine ? "minecard" : ""}" data-offer="${o.id}">
    <div class="fimg">${o.show_photo && n ? `<img src="${esc(o.photos[0].thumb || o.photos[0].url)}" alt="" loading="lazy">` : supremat(o.id)}<span class="cap">${cat(o.category).icon} ${esc(cat(o.category).label)}</span>
      ${n && !o.show_photo ? `<span class="nph" aria-label="${n} foto${n > 1 ? "s" : ""}">📷 ${n}</span>` : ""}
      <div class="mtags">${o.mine ? `<span class="mtag">Tuya</span>` : ""}${!o.mine && o.permanent && o.permanent.vigente ? `<span class="mtag perm">🔁 Permanente</span>` : ""}${o.lazo || o.busy ? `<span class="mtag grey">🔗 En un lazo</span>` : ""}</div></div>
    <div class="fbody">${o.hueca ? `<h4>🍢 ${esc(o.hueca.name)}</h4><div class="small htitle">${esc(o.title)}</div>` : `<h4>${esc(o.title)}</h4>`}
      <div class="who">${esc(o.user.name)}, ${esc(o.user.barrio || o.user.city)}${o.mode === "virtual" ? " · virtual" : ""}</div>
      ${o.rating ? `<div class="small ostars">${stars(o.rating.avg)} <span class="muted">${o.rating.avg} (${o.rating.n})</span></div>` : ""}
      ${o.why ? `<span class="why">${esc(o.why)}</span>` : ""}${lazoNote(o.lazo)}</div></button>`;
}

/* v0.13: una oferta o un deseo en un lazo vivo: cuánto le queda al lazo para aceptarse o para el chat */
function lazoLeft(until) {
  const s = until - Date.now() / 1000;
  if (s <= 0) return "menos de 1 h";
  const h = Math.ceil(s / 3600);
  return h < 24 ? `${h} h` : `${Math.floor(h / 24)} d ${h % 24} h`;
}
function lazoNote(lz) {
  if (!lz) return "";
  const t = lz.status === "propuesto" ? (lz.until ? `Esperan aceptar: quedan ${lazoLeft(lz.until)}` : "Esperan aceptar")
    : lz.until ? `Aceptado; deben entrar al chat: quedan ${lazoLeft(lz.until)}` : "Aceptado: coordinan la entrega";
  return `<div class="lazonote">🔗 ${t}</div>`;
}
/* v0.13: quien toca una oferta o un deseo que está en un lazo: está inactivo mientras tanto */
function inLazoSheet(x, kind) {
  const lz = x.lazo || {};
  const occasional = kind === "offer" && !(x.permanent && x.permanent.vigente);
  const hrs = lz.until ? lazoLeft(lz.until) : "";
  sheet(`<h3 style="margin-top:0">🔗 En un lazo</h3>
    <p><b>«${esc(x.title)}»</b> está ${kind === "offer" ? "inactiva" : "inactivo"} mientras esté en un lazo: ahora mismo nadie más puede ${kind === "offer" ? "pedirla" : "ofrecérselo"}.</p>
    ${lz.until ? `<p class="small muted">${lz.status === "propuesto" ? "Las dos personas tienen" : "Las dos personas aceptaron y tienen"} ${hrs} para ${lz.status === "propuesto" ? "aceptar el lazo" : "entrar al chat"}; si no, el lazo se disuelve.</p>` : ""}
    ${occasional ? `<p>${lz.until ? `Es posible que puedas solicitar esta oferta en ${hrs}.` : "Es posible que esta oferta vuelva a estar libre."} ¿Deseas que te notifiquemos si esta oferta en particular vuelve a estar disponible?</p>` : ""}
    <div class="btns"><button class="btn ghost" id="cx">Cerrar</button>${occasional ? `<button class="btn" id="wt">${x.watching ? "Ya no avisarme" : "Sí, avísame"}</button>` : ""}</div>`, (root, close) => {
    $("#cx", root).onclick = close;
    const b = $("#wt", root);
    if (b) b.onclick = async () => {
      try {
        const r = await post(`/api/listings/${x.id}/watch`, { on: !x.watching });
        x.watching = r.watching; close();
        toast(r.watching ? "Listo: te avisaremos si vuelve a estar disponible." : "Ya no te avisaremos de esta oferta.");
      } catch (e) { toast(e.message); }
    };
  });
}

/* v0.13: en la Feria se insiste (con amabilidad) en activar los avisos del celular, para que los
   lazos no se disuelvan por no enterarse.  «Ahora no» lo esconde por un día. */
function notifNudgeCard() {
  if (!("Notification" in window) || Notification.permission === "granted") return "";
  let snooze = 0; try { snooze = +localStorage.getItem("ayni_notif_snooze") || 0; } catch {}
  if (Date.now() < snooze) return "";
  return `<div class="card attn row between" id="nnudge"><span><b>🔔 Activa los avisos</b><br>
    <span class="small muted">Así te enteras a tiempo cuando hay un posible lazo por aceptar: si no se acepta en el plazo, se disuelve.</span></span>
    <span class="col"><button class="btn" id="nnon">Activar</button><button class="linkbtn small" id="nnoff">Ahora no</button></span></div>`;
}
document.addEventListener("click", ev => {
  if (ev.target.closest("#nnon")) { notifSettings(false); }
  if (ev.target.closest("#nnoff")) { try { localStorage.setItem("ayni_notif_snooze", String(Date.now() + 86400000)); } catch {} const c = $("#nnudge"); if (c) c.remove(); }
});

/* v0.13: dos lazos seguidos disueltos por no responder: inactiva 15 días; la segunda vez, hasta «Regresar a Ayni» */
function inactiveCard() {
  const st = S.me && S.me.can_propose && S.me.can_propose.inactive;
  if (!st) return "";
  return `<div class="card attn" id="inact"><b>⏸️ ${st.hold ? "Tus ofertas y deseos dejaron de participar en Ayni" : "Estás inactiva por un tiempo"}</b>
    <div class="small" style="margin-top:4px">${esc(st.reason)}</div>
    ${st.hold ? `<div class="btns"><button class="btn" id="comeback">Regresar a Ayni</button></div>` : ""}</div>`;
}
document.addEventListener("click", async ev => {
  if (!ev.target.closest("#comeback")) return;
  try { S.me = await post("/api/me/regresar", {}); toast("¡Bienvenida de vuelta! Ya puedes proponer pares nuevos."); route(); }
  catch (e) { toast(e.message); }
});

function onboardingCard() {
  if (!S.me.unpaired && S.me.has_pair !== false) return "";
  return S.me.unpaired ? `<a class="card attn row between modlink" href="#/publicar"><span><b>Te falta completar un par</b><br>
      <span class="small muted">Tienes ${S.me.unpaired} publicación${S.me.unpaired > 1 ? "es" : ""} sin su pareja. En Ayni se participa ofreciendo y pidiendo a la vez: sin par, no entra a la feria ni a los lazos.</span></span><span class="btn">Completar</span></a>` : "";
}

/* Paginación de la feria y de los pedidos: carga de 20 en 20 mientras bajas.
   La lista tiene fin: cuando se acaba, lo decimos y proponemos publicar. */
function feed(root, url, st, render, onFirst) {
  const more = $("#more", root);
  const load = async () => {
    if (st.loading || st.done) return;
    st.loading = true;
    more.innerHTML = `<span class="small">Cargando…</span>`;
    const qs = new URLSearchParams({ offset: st.offset, limit: 20, q: st.q, category: st.category });
    try {
      const r = await api(`${url}?${qs}`);
      if (st.offset === 0) onFirst(r);
      r.items.forEach(it => st.map[it.id] = it);
      render(r.items, st.offset === 0, r);
      st.offset += r.items.length;
      st.done = st.offset >= r.total || !r.items.length;
    } catch (e) { toast(e.message); }
    st.loading = false;
    more.innerHTML = st.done ? st.endHtml() : "";
  };
  const io = new IntersectionObserver(es => { if (es.some(e => e.isIntersecting)) load(); }, { rootMargin: "400px" });
  io.observe(more);
  S.cleanup = () => io.disconnect();
  return () => { st.offset = 0; st.done = false; st.map = {}; load(); };
}

function catRow(selected) {
  return `<div class="catrow" id="cats" role="tablist"><button class="${selected ? "" : "on"}" data-cat="">Todo</button>${
    Object.entries(S.cats).filter(([k]) => k !== "transporte").map(([k, c]) => `<button data-cat="${k}" class="${selected === k ? "on" : ""}">${c.icon} ${esc(c.label)}</button>`).join("")}</div>`;
}

V.feria = async () => {
  const [loops, listings] = await Promise.all([api("/api/loops"), api("/api/listings")]);
  const ask = loops.filter(l => l.status === "propuesto" && l.my_accept === null);
  const agreed = loops.filter(l => l.status === "acordado");
  const nPaired = listings.filter(l => l.kind === "offer" && l.active === 1 && l.pair_id).length;
  const first = S.me.display_name.split(" ")[0];
  const st = { q: "", category: "", offset: 0, done: false, loading: false, map: {},
    endHtml: () => `<b>Llegaste al final de la feria</b>¿Tienes algo que la red no tiene?<div class="btns" style="justify-content:center">
      <a class="btn" href="#/publicar" style="flex:none;text-decoration:none">Ofrecer algo</a></div>` };
  const body = `<section class="poster"><i class="bar" aria-hidden="true"></i>
      <h2>Feria<br><span>de hoy</span></h2>
      <p>Hola, ${esc(first)}. Esto ofrece la gente de la red. Si algo se te antoja, pídelo y la red buscará cómo cerrar el círculo.</p>
      <form class="search" id="sf" role="search"><input name="q" placeholder="Almuerzo, blusa, clases…" aria-label="Buscar en la feria"><button class="btn">Buscar</button></form>
    </section>
    ${ask.length ? `<a class="card attn row between" href="#/lazos" style="text-decoration:none;color:inherit">
        <span><b>${ask.length === 1 ? "Un lazo espera tu respuesta" : ask.length + " lazos esperan tu respuesta"}</b><br>
        <span class="small muted">Acepta para que el intercambio se concrete.</span></span><span class="btn">Ver</span></a>`
      : agreed.length ? `<a class="card row between" href="#/lazos" style="text-decoration:none;color:inherit">
        <span><b>${agreed.length === 1 ? "Tienes un lazo acordado" : "Tienes " + agreed.length + " lazos acordados"}</b><br>
        <span class="small muted">Coordinen lugar y hora en el chat.</span></span><span class="btn soft">Ir</span></a>` : ""}
    ${inactiveCard()}
    ${notifNudgeCard()}
    ${S.me.banned ? `<div class="card attn"><b>${esc(S.me.ban_message)}</b><div class="small muted">Puedes mirar la feria, pero no ofrecer ni pedir.</div></div>`
      : S.me.overdue ? `<a class="card row between modlink" href="#/lazos"><span><b>Tienes ${S.me.overdue} entrega${S.me.overdue > 1 ? "s" : ""} sin registrar</b><br>
        <span class="small muted">Pide el código a quien recibió y regístralo en el lazo.</span></span><span class="btn soft">Ir</span></a>`
      : !nPaired ? `<a class="card attn row between modlink" href="#/publicar"><span><b>Entra a la red con tu par</b><br>
        <span class="small muted">Publica algo que ofreces junto con algo que deseas. Así tu oferta aparece en la feria y tu deseo en «Se busca».</span></span><span class="btn">Publicar</span></a>`
      : onboardingCard()}
    ${catRow("")}
    <div id="pt"></div>
    <h3 class="sec" id="mt">Toda la feria</h3>
    <div class="fgrid" id="grid"></div>
    <div id="more" class="endnote"></div>`;
  return [frame("Ayni", body, "feria"), root => {
    const grid = $("#grid", root), pt = $("#pt", root), mt = $("#mt", root);
    const restart = feed(root, "/api/feria", st, (items, fresh) => {
      let rest = items;
      if (fresh) {
        grid.innerHTML = "";
        // «Para ti»: las más afines van en una fila destacada, como en las apps de comida
        const top = st.q || st.category ? [] : items.filter(i => i.score >= 0.45 && !i.mine).slice(0, 6);
        rest = items.filter(i => !top.includes(i));
        pt.innerHTML = top.length ? `<h3 class="sec">Para ti<small>Según tus intereses y tus últimos pedidos</small></h3>
          <div class="frow">${top.map(fcard).join("")}</div>` : "";
        mt.textContent = st.q ? `Resultados para «${st.q}»` : st.category ? cat(st.category).label : top.length ? "Sigue recorriendo la feria" : "Toda la feria";
        if (!items.length) grid.innerHTML = `<div class="card empty" style="grid-column:1/-1"><div class="big">🧺</div>
          <b>${st.q ? "Nadie ofrece eso todavía" : "La feria está empezando"}</b><div class="small">Publícalo como pedido: la red te avisará cuando alguien lo ofrezca.</div>
          <div class="btns" style="justify-content:center"><a class="btn soft" style="flex:none;text-decoration:none" href="#/publicar">Pedirlo</a></div></div>`;
      }
      grid.insertAdjacentHTML("beforeend", rest.map(fcard).join(""));
    }, () => {});
    root.onclick = ev => {
      const c = ev.target.closest("[data-offer]");
      const o0 = c && st.map[c.dataset.offer];
      if (!o0) return;
      if (o0.mine) return offerSheet(o0);
      if (o0.lazo || o0.busy) return inLazoSheet(o0, "offer");
      // tocar una oferta ya es decir «la deseo»: solo falta lo que yo ofrezco
      if (!guardPropose()) return;
      S.prefill = { mode: "antojo", item: o0 }; location.hash = "#/publicar";
    };
    $$("#cats button", root).forEach(b => b.onclick = () => {
      st.category = b.dataset.cat; $$("#cats button", root).forEach(x => x.classList.toggle("on", x === b)); restart();
    });
    $("#sf", root).onsubmit = ev => { ev.preventDefault(); st.q = ev.target.q.value.trim(); restart(); };
    restart();
  }];
};

/* Galería de fotos que se desliza con el dedo (scroll-snap), con puntos. */
function gallery(photos) {
  return `<div class="gal" tabindex="0" aria-label="Fotos">${photos.map((p, i) =>
    `<button type="button" class="gslide" data-photo="${esc(p.url)}" aria-label="Foto ${i + 1} de ${photos.length}"><img src="${esc(p.url)}" alt="" loading="lazy">${
      p.status !== "aprobada" ? `<i>en revisión</i>` : ""}</button>`).join("")}</div>
    ${photos.length > 1 ? `<div class="gdots">${photos.map((_, i) => `<i class="${i ? "" : "on"}"></i>`).join("")}</div>` : ""}`;
}
function bindGallery(root) {
  const g = $(".gal", root); if (!g) return;
  const dots = $$(".gdots i", root);
  g.addEventListener("scroll", () => { const k = Math.round(g.scrollLeft / g.clientWidth); dots.forEach((d, i) => d.classList.toggle("on", i === k)); }, { passive: true });
}

function offerSheet(o) {
  const photos = o.photos || [];
  sheet(`<div class="ofdetail">
      ${photos.length ? gallery(photos)
        : `<div class="fimg">${supremat(o.id)}<span class="cap">${cat(o.category).icon} ${esc(cat(o.category).label)}</span></div>
           <p class="small muted" style="margin:6px 0 0">Sin fotos todavía.</p>`}
      ${o.hueca ? `<h3>🍢 ${esc(o.hueca.name)}</h3><div><b>${esc(o.title)}</b></div>` : `<h3>${esc(o.title)}</h3>`}
      ${o.why ? `<span class="why">${esc(o.why)}</span>` : ""}
      ${o.description ? `<p>${o.hueca ? "<b>Menú:</b> " : ""}${esc(o.description)}</p>` : ""}
      ${huecaBox(o.hueca)}
      <div class="small muted">${MODE[o.mode] || ""} · ${o.units_left} disponible${o.units_left > 1 ? "s" : ""} · ${cat(o.category).icon} ${esc(cat(o.category).label)}</div>
      ${o.permanent && o.permanent.vigente ? `<div class="small"><span class="tag maizt">🔁 Oferta permanente</span> ${o.permanent.schedule ? esc(o.permanent.schedule) + " · " : ""}hasta el ${dmy(o.permanent.until)}</div>` : ""}
      <a class="card row modlink" id="who" href="#/persona/${o.user.id}" style="margin-top:14px">${av(o.user.id, o.user.name)}<div class="grow"><b>${esc(o.user.name)}</b>
        <div class="small muted">${esc(o.user.barrio ? o.user.barrio + ", " : "")}${esc(o.user.city)}</div>
        <div class="small" id="whostats"></div><div class="small" id="whoskills"></div></div><span class="tag grey">Perfil</span></a>
      <p class="small muted">Aquí no se paga ni se negocia un precio. Para pedirlo, ofreces algo tú a la red; en la próxima ronda se busca un lazo. Si varias personas lo quieren, decide el árbitro de reciprocidad.</p>
      ${o.mine ? `<div class="btns"><button class="btn ghost" id="cx">Cerrar</button><a class="btn" href="#/perfil" style="text-decoration:none">Es tuya: ver en Yo</a></div>`
        : `<div class="btns"><button class="btn ghost" id="cx">Seguir mirando</button><button class="btn" id="want">Se me antoja</button></div>
      <button type="button" class="linkbtn" id="rep">Reportar esta oferta</button>`}</div>`, (root, close) => {
    bindPhotos(root);
    bindGallery(root);
    bindHuecaMaps(root);
    if (o.mine) { $("#cx", root).onclick = close; return; }
    $("#who", root).addEventListener("click", close);
    api(`/api/people/${o.user.id}`).then(p => {
      if (p.skills) $("#whoskills", root).textContent = "Sabe de: " + p.skills;
      $("#whostats", root).innerHTML = (p.reviews_n ? `${stars(p.rating)} ${p.rating} · ${p.reviews_n} reseña${p.reviews_n > 1 ? "s" : ""} · ` : "Sin reseñas aún · ")
        + `${ICON.bond} cumplió a ${p.vinculos} persona${p.vinculos === 1 ? "" : "s"}`;
    }).catch(() => {});
    $("#cx", root).onclick = close;
    $("#rep", root).onclick = () => { close(); reportSheet("listing", o.id); };
    $("#want", root).onclick = async () => {
      if (S.me.banned) return toast(S.me.ban_message);
      if (!guardPropose()) return;
      // v0.4: para pedir hay que ofrecer algo en ese mismo momento
      // solo sirven ofertas propias que aún no estén en par con otro deseo
      const mine = (await api("/api/listings")).filter(x => x.kind === "offer" && x.active === 1 && !x.pair_id);
      const skills = (S.me.skills || "").split(/[,;\n]+/).map(t => t.trim()).filter(t => t.length > 2).slice(0, 6);
      let pick = null;
      $(".sheet", root).innerHTML = `<h3>¿Y tú qué ofreces?</h3>
        <p class="small">En Ayni pedir y ofrecer van en par: para pedir «${esc(o.title)}» ofreces algo nuevo a la red. No tiene que ser para ${esc(o.user.name)}: la red arma el círculo.</p>
        ${mine.length ? `<label>Una de tus ofertas sin par</label><div class="pickchips" id="mine">${mine.map(x => `<button type="button" data-mo="${x.id}">${esc(x.title)}</button>`).join("")}</div>
          <div class="hint">O escribe algo nuevo:</div>` : ""}
        <label for="nt">Ofrezco…</label><input id="nt" maxlength="80" placeholder="Clases de guitarra, pan, arreglo de bicis…">
        ${skills.length ? `<div class="pickchips" style="margin-top:8px">${skills.map(t => `<button type="button" data-sk="${esc(t)}">${esc(t)}</button>`).join("")}</div>` : ""}
        <label for="nc">Categoría</label><select id="nc">${Object.entries(S.cats).filter(([k]) => !["entregas", "transporte", "huecas"].includes(k)).map(([k, c]) => `<option value="${k}">${c.icon} ${esc(c.label)}</option>`).join("")}</select>
        <div class="btns"><button class="btn ghost" id="cx2">Cancelar</button><button class="btn" id="go">Pedirlo</button></div>`;
      $$("[data-mo]", root).forEach(b => b.onclick = () => {
        pick = pick === +b.dataset.mo ? null : +b.dataset.mo;
        $$("[data-mo]", root).forEach(x => x.classList.toggle("on", +x.dataset.mo === pick));
        if (pick) $("#nt", root).value = "";
      });
      $$("[data-sk]", root).forEach(b => b.onclick = () => { $("#nt", root).value = b.dataset.sk; pick = null; $$("[data-mo]", root).forEach(x => x.classList.remove("on")); });
      $("#nt", root).oninput = () => { if ($("#nt", root).value) { pick = null; $$("[data-mo]", root).forEach(x => x.classList.remove("on")); } };
      $("#cx2", root).onclick = close;
      $("#go", root).onclick = async () => {
        const title = $("#nt", root).value.trim();
        if (!pick && title.length < 3) return toast("Elige una de tus ofertas o escribe qué ofreces.");
        try {
          const r = await post(`/api/feria/${o.id}/antojo`, pick ? { offer_id: pick } : { offer: { title, category: $("#nc", root).value } });
          close();
          toast("Listo: tu deseo entró a «Se busca» y tu oferta a la feria. Te avisamos cuando se forme un lazo.");
          await refreshMe();
        } catch (e) { toast(e.message); }
      };
    };
  });
}

/* «Se busca»: el banco de deseos de la comunidad.  Como la feria, pero
   anónimo: se ve QUÉ se necesita, nunca QUIÉN lo pide. */
function wantcard(w) {
  return `<button type="button" class="wantcard ${w.mine ? "minecard" : ""}" data-w="${w.id}">
    <div class="wanthead"><span class="emoji">${cat(w.category).icon}</span><span class="count">${w.mine ? "Lo buscas tú" : esc(cat(w.category).label)}</span></div>
    <h4>${esc(w.title)}</h4>
    <div class="small muted">hace ${esc(ago(w.created).replace(/^hace /, ""))}</div>
    ${w.why ? `<span class="why">${esc(w.why)}</span>` : ""}${w.lazo ? `<span class="mtag grey wl">🔗 En un lazo</span>${lazoNote(w.lazo)}` : ""}</button>`;
}

function wantSheet(w) {
  sheet(`<div class="wanthead"><span class="emoji">${cat(w.category).icon}</span><span class="count">${esc(cat(w.category).label)}</span></div>
    <h3>${esc(w.title)}</h3>
    ${w.keywords ? `<div>${w.keywords.split(/[,;]+/).map(t => t.trim()).filter(Boolean).map(t => `<span class="chip">${esc(t)}</span>`).join("")}</div>` : ""}
    ${w.description ? `<p>${esc(w.description)}</p>` : ""}
    ${w.why ? `<span class="why">${esc(w.why)}</span>` : ""}
    <p class="small muted">${w.mine ? "Este es tu deseo. Nadie más ve que es tuyo." : "Alguien de la red lo busca. No mostramos quién: así nadie se compara ni se mide con nadie."}</p>
    <div class="btns"><button class="btn ghost" id="cx">Cerrar</button>${w.mine ? "" : `<button class="btn maiz" id="can">Puedo ofrecerlo</button>`}</div>`, (root, close) => {
    $("#cx", root).onclick = close;
    const c = $("#can", root);
    if (c) c.onclick = () => { S.prefill = { offer: { category: w.category, title: w.title } }; close(); location.hash = "#/publicar"; };
  });
}

V.pedidos = async () => {
  const st = { q: "", category: "", offset: 0, done: false, loading: false, map: {},
    endHtml: () => `<b>Esos son todos los deseos por ahora</b>Si sabes hacer algo que nadie ha pedido todavía, ofrécelo igual.` };
  const body = `<section class="poster wantposter"><i class="bar" aria-hidden="true"></i>
      <h2>Se<br><span>busca</span></h2>
      <p>Los deseos de la red que todavía esperan su lazo. Es anónimo: ves qué se necesita, no quién lo pide. Primero aparece lo que coincide con lo que sabes hacer.</p>
      <form class="search" id="sf" role="search"><input name="q" placeholder="Reparación, consulta legal, comida…" aria-label="Buscar en lo que la gente busca"><button class="btn">Buscar</button></form>
    </section>
    ${catRow("")}
    <div id="pt"></div>
    <h3 class="sec" id="mt">Todos los deseos</h3>
    <div id="list" class="wantgrid"></div>
    <div id="more" class="endnote"></div>`;
  return [frame("Se busca", body, "hand"), root => {
    const list = $("#list", root), pt = $("#pt", root), mt = $("#mt", root);
    const restart = feed(root, "/api/pedidos", st, (items, fresh) => {
      let rest = items;
      if (fresh) {
        list.innerHTML = "";
        const top = st.q || st.category ? [] : items.filter(i => i.score >= 0.45 && !i.mine).slice(0, 6);
        rest = items.filter(i => !top.includes(i));
        pt.innerHTML = top.length ? `<h3 class="sec">Tú podrías darlo<small>Según lo que sabes hacer y lo que ofreces</small></h3>
          <div class="wantgrid">${top.map(wantcard).join("")}</div>` : "";
        mt.textContent = st.q ? `Resultados para «${st.q}»` : st.category ? cat(st.category).label : top.length ? "Más deseos de la red" : "Todos los deseos";
        if (!items.length) list.innerHTML = `<div class="card empty" style="grid-column:1/-1"><div class="big">🤲</div><b>${st.q ? "Nadie busca eso todavía" : "Aún no hay deseos en espera"}</b></div>`;
      }
      list.insertAdjacentHTML("beforeend", rest.map(wantcard).join(""));
    }, () => {});
    root.onclick = ev => {
      const b = ev.target.closest("[data-w]");
      const w = b && st.map[b.dataset.w];
      if (!w) return;
      if (w.mine) return wantSheet(w);
      if (w.lazo) return inLazoSheet(w, "want");
      if (!guardPropose()) return;
      S.prefill = { mode: "sebusca", item: w }; location.hash = "#/publicar";
    };
    $$("#cats button", root).forEach(b => b.onclick = () => {
      st.category = b.dataset.cat; $$("#cats button", root).forEach(x => x.classList.toggle("on", x === b)); restart();
    });
    $("#sf", root).onsubmit = ev => { ev.preventDefault(); st.q = ev.target.q.value.trim(); restart(); };
    restart();
  }];
};

/* Publicar = el PAR NECESARIO: lo que ofreces y lo que deseas van juntos.
   La oferta entra a la feria y el deseo a «Se busca» en el mismo momento.
   Si ya publicaste un lado sin su pareja, aquí puedes completarlo. */
V.publicar = async () => {
  if (S.me.banned) return [frame("Dar y recibir", `<div class="card attn"><h3>Por ahora no puedes publicar</h3><p>${esc(S.me.ban_message)}</p></div>`, "plus"), () => {}];
  const pf = S.prefill || {};
  S.prefill = null;
  if (!canPropose() && pf.mode !== "reservado")        // v0.12: el «+», «Dar y recibir», Delivery…
    return [frame("Dar y recibir", `<div class="card attn"><h3>Por ahora no puedes proponer un par nuevo</h3>
      <p>${esc(S.me.can_propose.reason)}</p>
      <div class="btns"><a class="btn" href="#/perfil">Ver mis publicaciones</a></div></div>`, "plus"), () => {}];
  // Tres caminos al mismo formulario:
  //   +  o «Dar y recibir» ...... ofreces y deseas (par completo)
  //   una oferta de la Feria ..... tu deseo YA es esa oferta: solo falta lo que ofreces
  //   un deseo de «Se busca» ..... ¿qué ofreces realmente? (eso se registra), y tu deseo
  //   v0.9: «delivery» ......... tu deseo es un delivery (mapa de recogida y entrega) + lo que ofreces
  //   v0.9: «repartir» ......... ofreces entregas (sectores, días y horas) + lo que deseas
  const DELIV = { category: "entregas", title: "Delivery", keywords: "delivery entregas", virtual: true };
  const fixed = pf.mode === "antojo" ? pf.item : pf.mode === "delivery" ? DELIV : null;
  const sought = pf.mode === "sebusca" ? pf.item : null;
  const repartir = pf.mode === "repartir";
  const reservado = pf.mode === "reservado" ? pf.res : null;      // v0.11: deseo guardado de una oferta permanente
  const dEdge = pf.mode === "delivery" ? pf.edge || null : null;
  const prefer = pf.mode === "antojo" && fixed && fixed.category === "entregas" ? fixed.user.id : null;
  const listings = await api("/api/listings");
  const lone = fixed || repartir || reservado ? [] : listings.filter(l => l.active === 1 && !l.pair_id);
  const D0 = fixed && fixed.category === "entregas" || true ? await api("/api/deliveries").catch(() => ({ barrios: [] })) : null;
  const BARRIOS = D0.barrios || [];
  const st = { o: { category: (sought || {}).category || (pf.offer || {}).category || S.prefillCat || null, mode: "presencial", units: 1 },
               w: { category: (pf.want || {}).category || null }, files: [], violation: {}, with: null,
               fixedWant: fixed };
  S.prefillCat = null;
  // v0.10: «Entregas/Delivery» se pide desde el botón Delivery y «Transporte» ya no se ofrece aquí
  const HIDE = new Set(["entregas", "transporte"]);
  const cats = side => `<div class="cats">${Object.entries(S.cats).filter(([k]) => !HIDE.has(k)).map(([k, c]) => `<button type="button" class="cat" data-side="${side}" data-c="${k}"><b>${c.icon}</b>${esc(c.label)}</button>`).join("")}</div>`;
  const permbox = `
        <div class="permbox">
          <label class="check"><input type="checkbox" id="perm"> <b>${repartir ? "Repartir de forma permanente" : "Oferta permanente"}</b></label>
          <div class="small muted">${repartir ? "Tu oferta de reparto se mantiene" : "Se renueva sola cada vez que la cumples"} durante <b>un mes</b> (hasta el ${dmy(Date.now() / 1000 + 30 * 86400)}).
            Cada vez que cumples ganas un deseo, que eliges en ese momento o guardas para después.
            ${repartir ? "Si no la marcas, tu oferta de reparto termina con tu primer delivery cumplido." : "Si no la marcas, es una oferta ocasional: se cumple una vez."}</div>
          <div id="permf" hidden>
            ${repartir ? "" : `<p class="small" style="margin-top:10px">¿Qué <b>días</b> y en qué <b>horas</b> mantienes esta oferta?</p>
            <div class="pickchips" id="pdia">${["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"].map(x => `<button type="button" data-pdia="${x}">${x}</button>`).join("")}</div>
            <div class="row" style="gap:10px"><label style="flex:1">Desde<input id="pdesde" type="time" value="09:00"></label>
              <label style="flex:1">Hasta<input id="phasta" type="time" value="18:00"></label></div>`}
          </div></div>`;
  const body = `
    ${pf.mode === "delivery" ? `<section class="dhero small-hero"><div class="dhero-t"><h2>Pedir delivery</h2>
        <p>${dEdge ? `Llevar «${esc(dEdge.item)}» de ${esc(dEdge.origin.name)} a ${esc(dEdge.dest.name)}.` : "Algo que alguien recoja en un lugar y lo lleve a otro."}
        Como todo en Ayni, va en par: marca el pedido en el mapa y ofrece algo tuyo a la red.</p></div></section>`
    : repartir ? `<section class="dhero small-hero"><div class="dhero-t"><h2>Repartir</h2>
        <p>Ofrecer entregas es una oferta como cualquier otra: indica por dónde y cuándo puedes llevar pedidos, y qué deseas a cambio de la red.</p></div></section>`
    : fixed && !fixed.virtual ? `<section class="wantfix">
        ${(fixed.photos || []).length ? gallery(fixed.photos) : `<div class="fimg">${supremat(fixed.id)}</div>`}
        <div class="wantfix-body"><span class="tag">Lo que deseas</span>
          <h2>${fixed.hueca ? `🍢 ${esc(fixed.hueca.name)}: ` : ""}${esc(fixed.title)}</h2>
          <div class="small">de <a href="#/persona/${fixed.user.id}">${esc(fixed.user.name)}</a>${fixed.rating ? ` · ${stars(fixed.rating.avg)}` : ""}${fixed.user.barrio ? " · " + esc(fixed.user.barrio) : ""}</div>
          ${fixed.description ? `<p class="small">${esc(fixed.description)}</p>` : ""}
          <p class="small muted">Al tocar esta oferta ya dijiste qué deseas. Para entrar al intercambio, ahora ofrece algo tuyo a la red: no tiene que ser para ${esc(fixed.user.name)}.</p></div>
      </section>
      ${fixed.hueca ? huecaBox(fixed.hueca, "Dónde está") : ""}`
    : reservado ? `<section class="card attn"><span class="tag">Deseo guardado</span><h3 style="margin:6px 0 4px">Ya cumpliste «${esc(reservado.title)}»</h3>
        <p class="small muted" style="margin:0">Tu oferta permanente se renovó y sigue en la Feria. Ahora solo falta lo que deseas a cambio.</p></section>`
    : sought ? `<section class="card attn"><span class="tag">Alguien busca</span><h3 style="margin:6px 0 4px">${esc(sought.title)}</h3>
        <p class="small muted" style="margin:0">Escribe abajo lo que tú ofreces de verdad, tal como es (por ejemplo, otro color u otra talla). Eso es lo que se registra; la red se encarga de ver si coincide.</p></section>`
    : `<section class="poster pairposter"><i class="bar" aria-hidden="true"></i>
      <h2>Doy<br><span>y pido</span></h2>
      <p>En Ayni se participa en par: lo que ofreces entra a la feria y lo que deseas entra a «Se busca», los dos a la vez. Sin par no hay lazo.</p></section>`}
    ${lone.length ? `<div class="card attn"><b>Tienes publicaciones esperando su pareja</b>
      <div class="small muted">Elige una para completarla, o publica un par nuevo.</div>
      <div class="pickchips" id="lone">${lone.map(l => `<button type="button" data-lone="${l.id}" data-k="${l.kind}">${l.kind === "offer" ? "Ofreces" : "Deseas"}: ${esc(l.title)}</button>`).join("")}</div></div>` : ""}
    <form id="pf" class="pform">
      <fieldset class="half dbox" id="fd" hidden><legend>🛵 Pedir delivery</legend>
        <p class="small">Marca en el mapa <b>dónde se recoge</b> y <b>dónde se entrega</b>. Es lo que verá la persona que lleve tu pedido.</p>
        <label for="ditem">¿Qué se lleva?</label>
        <input id="ditem" maxlength="120" placeholder="Ej.: un almuerzo, una caja con libros, unos documentos" value="${dEdge ? esc(dEdge.item) : ""}">
        ${dEdge ? "" : `<div class="whobox">
          <p class="small">Si la persona que va a <b>entregar la encomienda</b> al repartidor y/o la persona que va a <b>recoger la entrega</b> están en Ayni,
            escribe sus nombres y Ayni les mostrará el avance del repartidor al igual que a ti.</p>
          <p class="small whowarn">Si alguna de esas dos personas <b>no está en Ayni</b>, es tu responsabilidad coordinar con ella: con quien va a
            <b>dar el paquete</b> al repartidor y con quien va a <b>recoger el paquete</b> que lleva el repartidor, para que las dos estén
            pendientes de su llegada y salgan a entregar o a recibir el pedido.</p>
          ${["s", "r"].map(k => `<div class="acwrap"><label for="who${k}">${k === "s" ? "Quién entrega la encomienda al repartidor" : "Quién recibe la encomienda"} <span class="muted">(opcional)</span></label>
            <div class="whopick"><input id="who${k}" autocomplete="off" maxlength="60" placeholder="Escribe su nombre o «yo»"><button type="button" class="iconbtn" data-whox="${k}" aria-label="Quitar" hidden>×</button></div>
            <div class="acl" id="who${k}l" role="listbox"></div></div>`).join("")}
        </div>`}
        ${["a", "b"].map(k => `<div class="dpt"><h4><i class="dot ${k}"></i> ${k === "a" ? "Dónde se recoge" : "Dónde se entrega"}</h4>
          <label for="${k}bar">Barrio <span class="muted">(opcional; ayuda a encontrar las calles)</span></label>
          <input id="${k}bar" list="dbarrios" maxlength="80" placeholder="Ej.: La Floresta">
          <div class="acwrap"><label for="${k}c1">Calle principal</label>
            <input id="${k}c1" autocomplete="off" maxlength="80" placeholder="Empieza a escribir: Madrid, Av. 6 de Diciembre…">
            <div class="acl" id="${k}c1l" role="listbox"></div></div>
          <div class="acwrap"><label for="${k}c2">Calle que la cruza</label>
            <input id="${k}c2" autocomplete="off" maxlength="80" placeholder="Ej.: Andalucía">
            <div class="acl" id="${k}c2l" role="listbox"></div></div>
          <label for="${k}num">Número de casa <span class="muted">(opcional)</span></label>
          <input id="${k}num" maxlength="20" placeholder="Ej.: E14-120">
          <div class="small dfound" id="${k}found"></div>
          <div class="osm" id="map${k}"></div>
          <div class="small muted">Al elegir las dos calles, el punto va solo a la esquina. Si hace falta, toca el mapa para afinarlo; ＋ y − para acercar, ◎ usa tu ubicación.</div>
          <label for="${k}ref">Referencia <span class="muted">(opcional)</span></label>
          <input id="${k}ref" maxlength="200" placeholder="Ej.: en la esquina del Rey del Menudo"></div>`).join("")}
        <datalist id="dbarrios">${BARRIOS.map(b => `<option value="${esc(b.name)}">`).join("")}</datalist>
        <label for="dnote">Nota para quien lleva <span class="muted">(opcional)</span></label>
        <input id="dnote" maxlength="300" placeholder="Ej.: es frágil; llamar al llegar">
        <label>Tu foto <span class="muted">(opcional; la ve quien reparte, para saber a quién le lleva)</span></label>
        <div class="row" style="gap:14px;align-items:center" id="clface">${S.me.client_photo || S.me.avatar ? `<img class="facepic" src="${esc(S.me.client_photo || S.me.avatar)}" alt="Tu foto">` : `<div class="facepic empty">🙂</div>`}
          ${photoButtons("cl")}</div>
        <div class="hint">${S.me.client_photo ? "Es la foto que ya diste para tus deliveries." : "Si no subes una, quien reparte verá tu foto de perfil."}</div>
        <div class="card destim" id="dest">Marca los dos puntos para ver el tiempo estimado desde que se recoge hasta que se entrega.</div>
      </fieldset>
      <fieldset class="half" id="fo"><legend><span class="num">1</span> Lo que ofreces</legend>
        <div class="paired" hidden></div>
        ${repartir ? `<div class="rfields">
          <p class="small">Indica los <b>sectores</b> o <b>barrios</b> por los que puedes recoger y entregar pedidos.</p>
          <div class="pickchips" id="rsec">${["Norte", "Centro", "Sur", "Valles"].map(x => `<button type="button" data-sec="${x}">${x}</button>`).join("")}</div>
          <label for="rbar">Barrios <span class="muted">(opcional)</span></label>
          <input id="rbar" maxlength="200" placeholder="Ej.: La Floresta, Guápulo, La Mariscal">
          <p class="small" style="margin-top:14px">Indica qué <b>días</b> y en qué <b>horas</b> estás disponible para estas entregas.</p>
          <div class="pickchips" id="rdia">${["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"].map(x => `<button type="button" data-dia="${x}">${x}</button>`).join("")}</div>
          <div class="row" style="gap:10px"><label style="flex:1">Desde<input id="rdesde" type="time" value="09:00"></label>
            <label style="flex:1">Hasta<input id="rhasta" type="time" value="18:00"></label></div>
          <label for="rveh">¿En qué te mueves? <span class="muted">(opcional)</span></label>
          <input id="rveh" maxlength="60" placeholder="Moto, bicicleta, carro, a pie…">
          <label for="rplate">Placa del vehículo <span class="muted">(se guarda; puedes cambiarla luego)</span></label>
          <input id="rplate" maxlength="10" value="${esc(S.me.plate || "")}" placeholder="PBA-1234 · si vas en bici o a pie: BICI o PIE">
          <label>Foto de tu cara <span class="muted">(la ve quien te pide un delivery)</span></label>
          <div class="row" style="gap:14px;align-items:center" id="rface">${S.me.courier_photo ? `<img class="facepic" src="${esc(S.me.courier_photo)}" alt="Tu foto">` : `<div class="facepic empty">🙂</div>`}
            ${photoButtons("rf")}</div>
          ${permbox}</div>` : ""}
        <div class="fields" ${repartir ? "hidden" : ""}>
        ${cats("o")}
        <div id="hfields" class="huecafields" hidden>
          <p class="small"><b>🍢 Hueca:</b> tu negocio de comida, desde el puesto de pinchos de la calle hasta un restaurante. Aparecerá en la Feria con su nombre.</p>
          <label for="hname">Nombre de la hueca</label>
          <input id="hname" maxlength="60" placeholder="Ej.: Los Pinchos de Doña Rosa">
          <label>Dirección de la hueca</label>
          ${placeFields("h")}
          <p class="small hint">📷 Te sugerimos poner fotos de tu comida, del logo o del local, o de tu menú: en esta oferta, y también en tu foto de perfil y tu portada (en Yo).</p>
        </div>
        <label for="ot">${sought ? "¿Qué ofreces realmente?" : "¿Qué ofreces?"}</label><input id="ot" name="ot" minlength="3" maxlength="80" placeholder="${sought ? "Ej.: " + esc(sought.title) : "Ej.: Calzar una muela"}">
        <label for="okw">Palabras clave <span class="muted">(opcional)</span></label>
        <input id="okw" maxlength="120" placeholder="odontología, muela, dentista">
        <div id="opv" class="preview" aria-live="polite"></div>
        <label>Fotos <span class="muted">(hasta 3, opcional)</span></label>
        <div class="photopick" id="pp"></div>
        <div class="hint">Se publican al instante; solo se bloquean las que el filtro detecta con desnudos. Se borra la ubicación GPS de la foto.</div>
        <label class="check small"><input type="checkbox" id="sp" checked> Mostrar la primera foto en la tarjeta de la feria <span class="muted">(si no, se ve el afiche)</span></label>
        <label>Modalidad</label>
        <div class="seg three"><button type="button" data-mo="presencial">📍 Presencial</button><button type="button" data-mo="virtual">🖥️ Virtual</button><button type="button" data-mo="envio">📦 Envío</button></div>
        <label>¿Cuántas unidades u horas puedes dar?</label>
        <div class="stepper"><button type="button" data-u="-1">−</button><output id="u">1</output><button type="button" data-u="1">＋</button></div>
        <div class="unote" id="unote" hidden>Ojo: en Ayni lo que cuenta es la <b>oferta</b>, no las unidades. Aunque marques varias, tu oferta está en un solo lazo a la vez y, cuando se cumple (con el código de quien la recibe), cuenta como <b>una</b> entrega: −1 en tu capacidad de trueque y +1 en la de quien recibe. Las unidades solo informan cuánto puedes dar.</div>
        <label for="od">Detalles <span class="muted">(opcional)</span></label><textarea id="od" maxlength="500" placeholder="Estado, horarios, condiciones…"></textarea>
        ${repartir ? "" : permbox}
        </div></fieldset>
      <fieldset class="half" id="fw"><legend><span class="num">2</span> Lo que deseas</legend>
        <div class="paired" hidden></div>
        <div class="fields">
        ${cats("w")}
        <label for="wt">¿Qué necesitas o deseas?</label><input id="wt" minlength="3" maxlength="80" placeholder="Ej.: Clases de inglés">
        <label for="wkw">Palabras clave <span class="muted">(opcional)</span></label>
        <input id="wkw" maxlength="120" placeholder="Si las dejas vacías, cualquier oferta de la categoría te sirve">
        <div id="wpv" class="preview" aria-live="polite"></div>
        </div></fieldset>
      <button class="btn block" style="margin-top:22px" id="go">Publicar el par</button>
    </form>`;
  return [frame(pf.mode === "delivery" ? "Pedir delivery" : repartir ? "Repartir" : fixed ? "Lo deseo" : "Dar y recibir", body, "plus"), root => {
    const sync = () => {
      $$("[data-c]", root).forEach(b => b.classList.toggle("on", b.dataset.c === st[b.dataset.side].category));
      // v0.12: Huecas: nombre del negocio, su dirección en el mapa y el menú (sin precios) en la descripción
      const isH = st.o.category === "huecas";
      $("#hfields", root).hidden = !isH;
      if (isH && !st.hplace) st.hplace = bindPlace(root, "h");
      $("#od", root).placeholder = isH ? "Tu menú, sin precios (en Ayni nada se compra ni se vende). Ej.: pinchos, empanadas, papi carne, morocho…" : "Estado, horarios, condiciones…";
      $("label[for=od]", root).innerHTML = isH ? `Tu menú <span class="muted">(sugerido; sin precios)</span>` : `Detalles <span class="muted">(opcional)</span>`;
      $("#ot", root).placeholder = isH ? "Ej.: Pinchos de pollo y de carne" : sought ? "Ej.: " + sought.title : "Ej.: Calzar una muela";
      $$("[data-mo]", root).forEach(b => b.classList.toggle("on", b.dataset.mo === st.o.mode));
      $("#u", root).textContent = st.o.units;
      $("#unote", root).hidden = st.o.units < 2;
      $$("[data-lone]", root).forEach(b => b.classList.toggle("on", st.with && +b.dataset.lone === st.with.id));
      for (const [side, kind] of [["o", "offer"], ["w", "want"]]) {
        const fs = $(side === "o" ? "#fo" : "#fw", root);
        if (st.fixedWant && kind === "want") { fs.hidden = true; continue; }
        if (reservado && kind === "offer") { fs.hidden = true; continue; }
        const done = st.with && st.with.kind === kind;
        $(".fields", fs).hidden = !!done || (repartir && kind === "offer");
        const pd = $(".paired", fs);
        pd.hidden = !done;
        if (done) pd.innerHTML = `<div class="list-item"><div class="emoji">${cat(st.with.category).icon}</div><div class="grow"><b>${esc(st.with.title)}</b>
          <div class="small muted">Ya publicado: se une a lo que escribas en el otro lado.</div></div></div>`;
      }
      const needD = isDelivery();
      $("#fd", root).hidden = !needD;
      $("#pf", root).classList.toggle("dfirst", !!(st.fixedWant && needD));
      if (needD && !st.mapsOn) { st.mapsOn = true; setTimeout(initMaps, 30); }
      $("#go", root).textContent = reservado ? "Guardar mi deseo" : needD ? "Pedir delivery y ofrecer" : repartir ? "Ofrecer entregas" : st.fixedWant ? "Pedir y ofrecer" : st.with ? "Completar el par" : "Publicar el par";
    };
    // ---- delivery: dos mapas, dirección obligatoria, tiempo estimado
    function isDelivery() { return st.fixedWant ? st.fixedWant.category === "entregas" : st.w.category === "entregas"; }
    st.pts = { a: null, b: null };
    const maps = {};
    const estimate = async () => {
      const a = st.pts.a, b = st.pts.b;
      if (!a || !b) return;
      const e = await api(`/api/deliveries/estimate?alat=${a[0]}&alon=${a[1]}&blat=${b[0]}&blon=${b[1]}`).catch(() => ({}));
      $("#dest", root).innerHTML = e.minutos ? `<b>~${e.minutos} min</b> desde que recoge hasta que entrega · ${e.km} km
        <div class="small">Este tiempo <b>no incluye</b> lo que tardará quien reparte en llegar al punto de recogida. El tiempo total de la
        entrega se calcula cuando alguien acepte llevar tu pedido.</div>
        <div class="small muted">${esc(e.franja)} · calles de OpenStreetMap. Quien maneje podrá ajustarlo con su experiencia.</div>`
      : "No pudimos estimar el tiempo de recogida a entrega; quien lleve dará su estimado cuando acepte el pedido.";
    };
    function initMaps() {
      for (const k of ["a", "b"]) {
        maps[k] = osmMap($(`#map${k}`, root), { pick: k, points: st.pts, onPick: async (lat, lon) => {
          st.pts[k] = [lat, lon]; estimate();
          const bar = $(`#${k}bar`, root);
          if (!bar.value) { const n = nearestBarrio(lat, lon); if (n) bar.value = n; }
          Object.values(maps).forEach(m => m.redraw());
        } });
        $(`#${k}bar`, root).addEventListener("change", ev => {
          const b = BARRIOS.find(x => x.name.toLowerCase() === ev.target.value.trim().toLowerCase());
          if (b) { maps[k].center(b.lat, b.lon, 16); st.near[k] = [b.lat, b.lon]; }
        });
        streetSearch(k);
      }
      const ob = dEdge && BARRIOS.find(x => x.name === dEdge.origin.barrio), db_ = dEdge && BARRIOS.find(x => x.name === dEdge.dest.barrio);
      if (ob) { maps.a.center(ob.lat, ob.lon, 15); $("#abar", root).value = ob.name; }
      if (db_) { maps.b.center(db_.lat, db_.lon, 15); $("#bbar", root).value = db_.name; }
    }
    // ---- buscador de calles (datos de OpenStreetMap en el servidor; sin servicios externos)
    st.near = { a: null, b: null }; st.street = { a: {}, b: {} };
    function streetSearch(k) {
      const near = () => st.near[k] || st.pts[k] || (k === "b" && st.pts.a) || null;
      const qs = p => p ? `&lat=${p[0]}&lon=${p[1]}` : "";
      for (const f of ["c1", "c2"]) {
        const inp = $(`#${k}${f}`, root), list = $(`#${k}${f}l`, root);
        let timer = 0, seq = 0, items = [], idx = -1;
        const close = () => { list.innerHTML = ""; list.classList.remove("on"); idx = -1; };
        const choose = async it => {
          inp.value = it.name; close();
          st.street[k][f] = it;
          if (f === "c1") { maps[k].center(it.lat, it.lon, 16); if (!st.near[k]) st.near[k] = [it.lat, it.lon]; }
          await corner();
          if (f === "c1") $(`#${k}c2`, root).focus();
        };
        inp.addEventListener("input", () => {
          st.street[k][f] = null;
          clearTimeout(timer);
          const q = inp.value.trim();
          if (q.length < 2) return close();
          timer = setTimeout(async () => {
            const my = ++seq;
            const c1 = f === "c2" ? $(`#${k}c1`, root).value.trim() : "";
            const r = await api(`/api/calles?q=${encodeURIComponent(q)}${qs(near())}${c1 ? "&cruza=" + encodeURIComponent(c1) : ""}`).catch(() => []);
            if (my !== seq) return;
            items = r; idx = -1;
            list.innerHTML = r.length ? r.map((it, i) => `<button type="button" role="option" data-i="${i}"><b>${esc(it.name)}</b>
                <span class="muted">${it.km != null ? `a ${it.km} km` : ""}${nearBarrio(it) ? " · " + esc(nearBarrio(it)) : ""}</span></button>`).join("")
              : `<div class="small muted" style="padding:8px">${f === "c2" ? "No encontramos una calle con ese nombre que cruce la principal." : "No encontramos esa calle; revisa cómo se escribe."}</div>`;
            list.classList.add("on");
          }, 180);
        });
        list.addEventListener("pointerdown", ev => { const b = ev.target.closest("[data-i]"); if (b) { ev.preventDefault(); choose(items[+b.dataset.i]); } });
        inp.addEventListener("keydown", ev => {
          const bs = $$("[data-i]", list);
          if (!bs.length) return;
          if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
            ev.preventDefault(); idx = (idx + (ev.key === "ArrowDown" ? 1 : -1) + bs.length) % bs.length;
            bs.forEach((b, i) => b.classList.toggle("sel", i === idx));
          } else if (ev.key === "Enter" && idx >= 0) { ev.preventDefault(); choose(items[idx]); }
          else if (ev.key === "Escape") close();
        });
        inp.addEventListener("blur", () => setTimeout(close, 150));
      }
      async function corner() {
        const a = $(`#${k}c1`, root).value.trim(), b = $(`#${k}c2`, root).value.trim(), out = $(`#${k}found`, root);
        if (!a || !b) { out.textContent = ""; return; }
        const p = near() || (st.street[k].c1 ? [st.street[k].c1.lat, st.street[k].c1.lon] : null);
        const r = await api(`/api/esquina?a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}${qs(p)}`).catch(() => ({}));
        if (r && r.lat != null) {
          st.pts[k] = [r.lat, r.lon]; maps[k].center(r.lat, r.lon, 17); Object.values(maps).forEach(m => m.redraw());
          out.innerHTML = `📍 Marcamos la esquina <b>${esc(a)} y ${esc(b)}</b>. Si no es exacto, toca el mapa para afinar.`;
          const bar = $(`#${k}bar`, root); if (!bar.value) { const n = nearestBarrio(r.lat, r.lon); if (n) bar.value = n; }
          estimate();
        } else {
          out.innerHTML = `No encontramos dónde se cruzan esas calles${$(`#${k}bar`, root).value ? "" : " (prueba escribir el barrio)"}. Toca el mapa para marcar el punto.`;
        }
      }
      $(`#${k}bar`, root).addEventListener("change", corner);
    }
    const nearBarrio = it => nearestBarrio(it.lat, it.lon);
    const nearestBarrio = (lat, lon) => (BARRIOS.reduce((m, b) => { const d = (b.lat - lat) ** 2 + (b.lon - lon) ** 2; return !m || d < m.d ? { d, b } : m; }, null) || {}).b?.name;
    const deliveryPayload = () => {
      for (const [k, lab] of [["a", "recogida"], ["b", "entrega"]]) {
        if (!st.pts[k]) throw new Error(`Marca en el mapa el lugar de ${lab}.`);
        if (!$(`#${k}c1`, root).value.trim()) throw new Error(`Escribe la calle principal del lugar de ${lab}.`);
      }
      const addr = k => { const c1 = $(`#${k}c1`, root).value.trim(), c2 = $(`#${k}c2`, root).value.trim(), n = $(`#${k}num`, root).value.trim();
        return `${c1}${n ? " " + n : ""}${c2 ? " y " + c2 : ""}`; };
      const P = k => ({ lat: st.pts[k][0], lon: st.pts[k][1], addr: addr(k),
                         barrio: $(`#${k}bar`, root).value.trim(), ref: $(`#${k}ref`, root).value.trim() });
      for (const [k, lab] of [["s", "quien entrega la encomienda"], ["r", "quien recibe la encomienda"]]) {
        const inp = $(`#who${k}`, root);
        if (inp && inp.value.trim() && !st.who[k]) throw new Error(`Elige de la lista a ${lab}, o deja la casilla vacía si no está en Ayni.`);
      }
      return { pickup: P("a"), drop: P("b"), item: $("#ditem", root).value.trim(), note: $("#dnote", root).value.trim(),
               edge_id: dEdge ? dEdge.edge_id : null, prefer_id: prefer,
               sender: st.who && st.who.s ? st.who.s.id : null, receiver: st.who && st.who.r ? st.who.r.id : null };
    };
    // ---- repartir: sectores, días y horas
    st.sec = new Set(); st.dia = new Set();
    $$("[data-sec]", root).forEach(b => b.onclick = () => { st.sec.has(b.dataset.sec) ? st.sec.delete(b.dataset.sec) : st.sec.add(b.dataset.sec); b.classList.toggle("on"); });
    $$("[data-dia]", root).forEach(b => b.onclick = () => { st.dia.has(b.dataset.dia) ? st.dia.delete(b.dataset.dia) : st.dia.add(b.dataset.dia); b.classList.toggle("on"); });
    const repartirOffer = () => {
      const sec = [...st.sec], dias = [...st.dia], bars = $("#rbar", root).value.trim();
      if (!sec.length && !bars) throw new Error("Indica al menos un sector o un barrio por donde puedes repartir.");
      if (!dias.length) throw new Error("Indica qué días estás disponible.");
      const veh = $("#rveh", root).value.trim();
      return { category: "entregas", title: `Entregas/Delivery · ${sec.join(", ") || bars}`.slice(0, 80), mode: "presencial", units: 20,
        keywords: `delivery entregas reparto ${veh} ${sec.join(" ")}`.trim(),
        description: [`Sectores: ${sec.join(", ") || "—"}`, bars && `Barrios: ${bars}`, `Días: ${dias.join(", ")}`,
          `Horas: ${$("#rdesde", root).value}–${$("#rhasta", root).value}`, veh && `Vehículo: ${veh}`].filter(Boolean).join("\n") };
    };
    // ---- oferta permanente (v0.11)
    st.pdia = new Set();
    $$("#perm", root).forEach(cb => cb.onchange = () => { $$("#permf", root).forEach(x => x.hidden = !cb.checked); });
    $$("[data-pdia]", root).forEach(b => b.onclick = () => { st.pdia.has(b.dataset.pdia) ? st.pdia.delete(b.dataset.pdia) : st.pdia.add(b.dataset.pdia); b.classList.toggle("on"); });
    const permData = () => {
      const cb = $("#perm", root);
      if (!cb || !cb.checked || $("#fo", root).hidden) return {};
      const dias = repartir ? [...st.dia] : ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"].filter(x => st.pdia.has(x));
      if (!dias.length) throw new Error("Indica qué días mantienes tu oferta permanente.");
      const g = id => ($(id, root) || {}).value || "";
      return { permanent: true, schedule: { dias, desde: g(repartir ? "#rdesde" : "#pdesde"), hasta: g(repartir ? "#rhasta" : "#phasta") } };
    };
    bindPhotoButtons(root, "rf", b => saveCourierPhoto(b, root, "#rface .facepic"));
    bindPhotoButtons(root, "cl", b => saveCourierPhoto(b, root, "#clface .facepic", "client_photo"));
    // v0.12: quién entrega y quién recibe la encomienda (personas de Ayni, con sugerencias; «Yo» primero)
    st.who = { s: null, r: null };
    for (const k of ["s", "r"]) {
      const inp = $(`#who${k}`, root), list = $(`#who${k}l`, root), x = $(`[data-whox="${k}"]`, root);
      if (!inp) continue;
      let timer = 0, seq = 0, items = [];
      const close = () => { list.innerHTML = ""; list.classList.remove("on"); };
      const pick = it => { st.who[k] = it; inp.value = it.id === "yo" ? "Yo" : it.name; x.hidden = false; close(); };
      const show = async () => {
        const q = inp.value.trim(), my = ++seq;
        const r = q.length >= 2 ? await api(`/api/people/search?q=${encodeURIComponent(q)}`).catch(() => []) : [];
        if (my !== seq) return;
        items = [{ id: "yo", name: `Yo (${S.me.display_name})`, avatar: S.me.avatar }, ...r];
        list.innerHTML = items.map((it, i) => `<button type="button" role="option" data-i="${i}" class="psug">${it.avatar ? `<img class="av" src="${esc(it.avatar)}" alt="">` : it.id === "yo" ? avx(S.me.id, S.me.display_name, null) : avx(it.id, it.name, null)}
          <span><b>${esc(it.name)}</b>${it.username ? `<span class="muted small"> @${esc(it.username)}</span>` : ""}</span></button>`).join("")
          + (q.length >= 2 && !r.length ? `<div class="small muted" style="padding:8px">No encontramos a esa persona en Ayni. Si no está, deja la casilla vacía.</div>` : "");
        list.classList.add("on");
      };
      inp.addEventListener("focus", show);
      inp.addEventListener("input", () => { st.who[k] = null; x.hidden = !inp.value; clearTimeout(timer); timer = setTimeout(show, 180); });
      inp.addEventListener("blur", () => setTimeout(close, 150));
      list.addEventListener("pointerdown", ev => { const b = ev.target.closest("[data-i]"); if (b) { ev.preventDefault(); pick(items[+b.dataset.i]); } });
      x.onclick = () => { st.who[k] = null; inp.value = ""; x.hidden = true; };
    }
    const drawPhotos = () => {
      const pp = $("#pp", root);
      pp.innerHTML = st.files.map((f, i) => `<div class="pick"><img src="${URL.createObjectURL(f)}" alt=""><button type="button" data-rm="${i}" aria-label="Quitar">×</button></div>`).join("") +
        (st.files.length < 3 ? `<label class="addphoto"><span>＋</span>Foto<input type="file" accept="image/*" multiple hidden id="pfile"></label>` : "");
      $$("[data-rm]", pp).forEach(b => b.onclick = () => { st.files.splice(+b.dataset.rm, 1); drawPhotos(); });
      const inp = $("#pfile", pp);
      if (inp) inp.onchange = () => { st.files.push(...[...inp.files].slice(0, 3 - st.files.length)); drawPhotos(); };
    };
    drawPhotos();
    // vista previa: ¿permitido? ¿con qué coincide ya en la red?
    const timers = {};
    const preview = (side) => {
      clearTimeout(timers[side]);
      timers[side] = setTimeout(async () => {
        const kind = side === "o" ? "offer" : "want";
        const pv = $(`#${side}pv`, root);
        const title = $(`#${side}t`, root).value.trim();
        if (title.length < 3) { pv.innerHTML = ""; st.violation[side] = null; return; }
        try {
          const r = await post("/api/preview", { kind, category: st[side].category, mode: st.o.mode, title,
            keywords: $(`#${side}kw`, root).value, description: side === "o" ? $("#od", root).value : "" });
          st.violation[side] = r.violation;
          if (r.violation) { pv.innerHTML = `<div class="warn">⛔ ${esc(r.violation)}</div>`; return; }
          if (!r.matches.length) { pv.innerHTML = `<div class="small muted">Aún no hay ${kind === "offer" ? "deseos" : "ofertas"} parecidos en la red. La red te avisará.</div>`; return; }
          const noun = kind === "offer" ? (r.total === 1 ? "deseo" : "deseos") : (r.total === 1 ? "oferta" : "ofertas");
          pv.innerHTML = `<div class="small"><b>Ya hay ${r.total} ${noun} que ${r.total === 1 ? "coincide" : "coinciden"}:</b></div>` +
            r.matches.map(m => `<div class="match">${cat(m.category).icon} <b>${esc(m.title)}</b>
              ${m.why.length ? `<div class="small muted">${m.why.map(esc).join(" · ")}</div>` : ""}</div>`).join("");
        } catch { /* sin conexión */ }
      }, 500);
    };
    ["#ot", "#okw", "#od"].forEach(x => $(x, root).addEventListener("input", () => preview("o")));
    ["#wt", "#wkw"].forEach(x => $(x, root).addEventListener("input", () => preview("w")));
    if (pf.offer && pf.offer.title) { $("#ot", root).value = pf.offer.title; preview("o"); }
    $$("[data-c]", root).forEach(b => b.onclick = () => {
      st[b.dataset.side].category = b.dataset.c; sync(); preview(b.dataset.side);
      if (b.dataset.c === "profesional" && b.dataset.side === "o") toast("Servicios profesionales: para lo que requiere título de tercer nivel (abogacía, ingeniería, medicina, psicología…). Indica tu título en los detalles.");
      if (b.dataset.c === "huecas" && b.dataset.side === "o") toast("Hueca: escribe el nombre de tu negocio, marca su dirección y cuenta tu menú (sin precios).");
    });
    $$("[data-mo]", root).forEach(b => b.onclick = () => { st.o.mode = b.dataset.mo; sync(); });
    $$("[data-u]", root).forEach(b => b.onclick = () => { st.o.units = Math.max(1, Math.min(50, st.o.units + +b.dataset.u)); sync(); });
    $$("[data-lone]", root).forEach(b => b.onclick = () => {
      const l = lone.find(x => x.id === +b.dataset.lone);
      st.with = st.with && st.with.id === l.id ? null : l; sync();
    });
    const side = s2 => ({ category: st[s2].category, title: $(`#${s2}t`, root).value.trim(), keywords: $(`#${s2}kw`, root).value,
      ...(s2 === "o" ? { description: $("#od", root).value, mode: st.o.mode, units: st.o.units } : {}),
      ...(s2 === "o" && st.o.category === "huecas" ? { hueca: huecaData() } : {}) });
    const huecaData = () => {
      const name = $("#hname", root).value.trim();
      if (name.length < 2) throw new Error("Escribe el nombre de la hueca.");
      return { name, place: st.hplace.get("la hueca") };
    };
    $("#pf", root).onsubmit = async ev => {
      ev.preventDefault();
      const need = reservado ? ["w"] : st.fixedWant ? ["o"] : st.with ? (st.with.kind === "offer" ? ["w"] : ["o"]) : ["o", "w"];
      let dv = null, offerData = null, perm = {};
      try {
        if (isDelivery()) dv = deliveryPayload();
        if (repartir) {
          offerData = repartirOffer();
          if (!$("#rplate", root).value.trim()) throw new Error("Escribe la placa de tu vehículo (o BICI / PIE).");
          if (!S.me.courier_photo) throw new Error("Sube una foto de tu cara: así te reconocen al llegar.");
        }
        perm = permData();
        if (need.includes("o") && st.o.category === "huecas" && !$("#fo", root).hidden) huecaData();
      } catch (e) { return toast(e.message); }
      for (const s2 of need) {
        if (s2 === "o" && repartir) continue;
        const d = side(s2);
        if (d.title.length < 3) return toast(s2 === "o" ? "Escribe qué ofreces." : "Escribe qué deseas.");
        if (st.violation[s2]) return toast(st.violation[s2]);
      }
      const go = $("#go", root); go.disabled = true;
      try {
        if (reservado) {
          await post(`/api/reservations/${reservado.id}/want`, side("w"));
          await refreshMe(); toast("Listo: tu deseo entró a «Se busca». Mira Lazos en unos segundos."); location.hash = "#/lazos"; return;
        }
        if (repartir) S.me = await api("/api/me", { method: "PATCH", body: { plate: $("#rplate", root).value } });
        let offerId;
        const oData = () => ({ ...(offerData || side("o")), ...perm, ...(repartir && !perm.permanent ? { units: 1 } : {}) });
        if (st.fixedWant) {
          const f = st.fixedWant;
          const wantTitle = dv ? `Delivery: ${dv.item || "un encargo"}`.slice(0, 80) : f.title;
          const l = await post("/api/listings", { ...oData(), kind: "offer", show_photo: $("#sp", root).checked && st.files.length > 0,
            pair: { category: f.category, title: wantTitle, keywords: f.keywords || "" }, ...(dv ? { delivery: dv } : {}) });
          offerId = l.id;
        } else if (st.with) {
          const k = need[0] === "o" ? "offer" : "want";
          const l = await post("/api/listings", { ...(k === "offer" ? oData() : side(need[0])), kind: k, pair_with: st.with.id });
          offerId = k === "offer" ? l.id : st.with.id;
        } else {
          const l = await post("/api/listings", { ...oData(), kind: "offer", pair: side("w"), show_photo: $("#sp", root).checked && st.files.length > 0,
            ...(dv ? { delivery: dv } : {}) });
          offerId = l.id;
        }
        let failed = 0;
        if (need.includes("o")) for (const [i, file] of st.files.entries()) {
          go.textContent = `Subiendo foto ${i + 1} de ${st.files.length}…`;
          try { await uploadPhoto(offerId, file); } catch (e) { failed++; toast(e.message); }
        }
        await refreshMe();
        if (dv) { toast("Pedido enviado: avisamos a quienes reparten. Tu oferta entró a la feria."); location.hash = "#/delivery"; return; }
        if (repartir) { toast("Listo: ya ofreces entregas. Aquí verás los pedidos."); location.hash = "#/delivery/repartir"; return; }
        if (!failed) toast(st.fixedWant ? `Listo: pediste «${st.fixedWant.title}» y tu oferta entró a la feria. Mira Lazos en unos segundos.`
          : "Publicado: tu oferta ya está en la feria y tu deseo en «Se busca». Mira Lazos en unos segundos.");
        location.hash = "#/feria";
      } catch (e) { toast(e.message); go.disabled = false; go.textContent = st.with ? "Completar el par" : "Publicar el par"; }
    };
    sync();
    bindGallery(root);
    bindPhotos(root);
    bindHuecaMaps(root);
  }];
};

V.lazos = async () => {
  const { loops } = await api("/api/loops?v=2");
  // primero los acordados (ambas partes aceptaron), luego los que esperan respuesta;
  // los cumplidos ya no están aquí: van al Historial
  const live = [...loops.filter(l => l.status === "acordado"), ...loops.filter(l => l.status === "propuesto")];
  let body = live.length ? live.map(l => loopCard(l)).join("") :
    `<div class="card empty"><div class="big">🌀</div><b>No tienes lazos activos</b><div class="small">Cuando la red encuentre un intercambio que te incluya, aparecerá aquí.</div></div>`;
  body += `<a class="small" href="#/historial">Ver los intercambios cumplidos en el Historial →</a>`;
  return [frame("Tus lazos", body, "loop"), root => bindRespond(root, route)];
};

V.lazo = async (id) => {
  const l = await api(`/api/loops/${id}`);
  const meId = S.me.id;
  const [stTxt, stCls] = STATUS[l.status];
  const nm = uid => (l.members.find(m => m.id === uid) || {}).name || "?";
  const link = uid => uid === meId ? "<b>Tú</b>" : `<a href="#/persona/${uid}">${esc(nm(uid))}</a>`;
  const edges = l.edges.map(e => {
    const other = e.mine === "give" ? e.receiver : e.giver;
    let status = "";
    if (l.status === "acordado" && !e.fulfilled && e.mine === "receive")
      status = `<div class="codebox"><small>Tu código de recepción</small><b>${esc(e.code || "")}</b>
        <span>Díselo a ${esc(nm(e.giver))} solo cuando ya hayas recibido. Con ese código registra que cumplió.</span></div>
        ${reviewBlock("edge", e.id, e.my_review, `Califica lo que te da ${nm(e.giver)}`)}`;
    if (l.status === "acordado" && !e.fulfilled && e.mine === "give")
      status = `<form class="codeform" data-fulfill="${e.id}">
          <input name="code" inputmode="numeric" autocomplete="one-time-code" maxlength="4" pattern="[0-9]{4}" placeholder="0000" aria-label="Código de 4 dígitos" required>
          <button class="btn">Registrar entrega</button></form>
        <div class="hint">Cuando entregues, pídele a ${esc(nm(e.receiver))} su código de 4 dígitos. Te quedan ${e.tries_left} intentos.</div>
        <button type="button" class="linkbtn" data-claim="${e.id}" data-name="${esc(nm(e.receiver))}">¿Entregaste y no te dieron el código?</button>`;
    if (e.fulfilled)
      status = `<span class="tag green">Cumplido ✓</span>${e.can_review ? reviewBlock("edge", e.id, e.my_review, `Califica lo que te dio ${nm(e.giver)}`) : ""}`;
    // v0.13: con el lazo acordado, el botón del chat titila y explica para qué sirve
    const pend = l.status === "acordado" && !e.fulfilled;
    const left = e.chat_deadline ? Math.max(0, e.chat_deadline - Date.now() / 1000) : 0;
    const leftTxt = left > 86400 ? `${Math.ceil(left / 86400)} días` : left > 3600 ? `${Math.ceil(left / 3600)} horas` : "menos de una hora";
    const chat = e.mine && (l.status === "acordado" || l.status === "completado")
      ? `<button type="button" class="btn ${e.messages ? "unreadbtn" : pend ? "" : "ghost"} ${pend ? "blink" : ""} small-btn" data-chat="${e.id}" data-other="${other}">${e.messages
          ? `<i class="mailbadge" aria-label="${e.messages} mensajes sin leer">✉ ${e.messages}</i> ` : ""}${pend
          ? `💬 Usa este chat con ${esc(nm(other))} para acordar cómo concretar ${e.mine === "give" ? "tu ofrecimiento" : "el ofrecimiento"}`
          : `Conversar con ${esc(nm(other))}`}</button>
        ${pend && e.chat_deadline && (!e.chat_opened || !e.other_opened) ? `<div class="hint">Ambas personas deben entrar a este chat${e.chat_opened ? "" : " (tú aún no entras)"}${e.other_opened === false ? ` (${esc(nm(other))} aún no entra)` : ""}. Si en ${leftTxt} alguien no entra, esta entrega se disuelve y la red busca a otras personas.</div>` : ""}
        ${pend && e.nudges_left > 0 && e.other_opened === false ? `<button type="button" class="linkbtn" data-nudge="${e.id}">🔔 Notificar a ${esc(nm(other))} que use el chat (te quedan ${e.nudges_left})</button>` : ""}` : "";
    return `<div class="edge ${e.mine ? "mine" : ""}">${av(e.giver, nm(e.giver))}<div class="grow">
      <div class="who">${link(e.giver)} → ${e.receiver === meId ? "<b>ti</b>" : link(e.receiver)}</div>
      <div class="what">${cat(e.offer.category).icon} ${e.offer.hueca ? `<b>${esc(e.offer.hueca.name)}</b>: ` : ""}${esc(e.offer.title)}</div>
      <div class="small muted">${MODE[e.offer.mode] || ""}${e.offer.description ? " · " + (e.offer.hueca ? "Menú: " : "") + esc(e.offer.description) : ""}</div>
      ${thumbs(e.offer.photos)}
      ${e.offer.hueca && e.mine ? `<details class="hdet" ${e.mine === "receive" ? "open" : ""}><summary class="small"><b>Detalles: dónde está la hueca</b></summary>${huecaBox(e.offer.hueca)}</details>` : ""}
      <div class="edgeacts">${status}</div>
      <div class="edgeacts">${chat}</div>
      ${e.giver !== meId ? `<button type="button" class="linkbtn" data-report="listing" data-target="${e.offer.id}">Reportar esta publicación</button>` : ""}
    </div></div>`;
  }).join("");
  const why = l.why.length ? `<div class="card"><details><summary>¿Por qué me tocó a mí? (transparencia)</summary>
    <p class="small muted">Otras personas también querían esto.</p>
    ${l.why.map(w => `<div class="duel"><div>Tú<br><b>${w.mine_x.toFixed(1)}</b><br><span class="mono">ẋ=${w.mine_dx.toFixed(4)}</span></div>
      <div>${w.won ? "✅" : "—"}</div><div>Otra persona<br><b>${w.other_x.toFixed(1)}</b><br><span class="mono">ẋ=${w.other_dx.toFixed(4)}</span></div></div>`).join("")}
    <p class="small eqlegend"><b>ẋ</b> («x punto», el símbolo a la izquierda del igual) representa el crecimiento de la capacidad de trueque
      según una interacción mutualista, como la que tienen las abejas con las flores. El valor mayor indica a qué persona le toca
      aumentar su capacidad de trueque en un escenario de cooperación.</p>
    </details></div>` : "";
  const ask = l.status === "propuesto" && l.my_accept === null;
  const body = `<a href="#/lazos" class="small">← Lazos</a>
    <div class="card ${ask ? "attn" : ""}"><div class="row between"><span class="${stCls}">${stTxt}</span>${l.kind === "lazo" ? `<span class="small muted">Lazo de ${l.members.length} personas</span>` : ""}</div>
      ${ring(l, meId)}
      ${l.status === "propuesto" ? `<div class="small muted" style="text-align:center">${l.members.map(m => `${esc(m.id === meId ? "Tú" : m.name)} ${m.accepted === 1 ? "✓" : m.accepted === 0 ? "✗" : "…"}`).join(" · ")} · quedan ${left(l.expires)}</div>` : ""}
      ${ask ? `<div class="btns"><button class="btn ghost" data-respond="${l.id}" data-v="0">No puedo</button><button class="btn" data-respond="${l.id}" data-v="1">Acepto</button></div>` : ""}
      ${l.status === "acordado" ? `<p class="small muted" style="margin:10px 0 0">Cada entrega se coordina por separado, entre quien da y quien recibe. Quien recibe tiene un código: se lo dice a quien le entregó y así queda registrado su cumplimiento.</p>` : ""}
    </div>
    ${l.has_minor ? `<div class="minorbanner"><b>En este lazo participa una persona menor de edad.</b> Encuéntrense en un lugar público y de día, y compartan solo lo necesario.</div>` : ""}
    <div class="card">${edges}</div>${why}`;
  return [frame("Lazo", body, "loop"), root => {
    bindRespond(root, route);
    bindPhotos(root);
    bindHuecaMaps(root);
    $$("[data-fulfill]", root).forEach(f => f.onsubmit = async ev => {
      ev.preventDefault();
      try {
        const r = await post(`/api/edges/${f.dataset.fulfill}/fulfill`, { code: f.code.value.trim() });
        toast("¡Entrega registrada! Gracias por cumplir."); await refreshMe();
        if (r.renewed) renewedSheet(r.renewed); else route();
      }
      catch (e) { toast(e.message); route(); }
    });
    root.onclick = ev => {
      const b = ev.target.closest("[data-report],[data-claim],[data-review],[data-chat],[data-nudge]");
      if (!b) return;
      if (b.dataset.nudge) {
        b.disabled = true;
        post(`/api/edges/${b.dataset.nudge}/nudge`)
          .then(r => { toast(r.left ? `Aviso enviado. Te queda ${r.left}.` : "Aviso enviado. Ya usaste tus dos avisos."); route(); })
          .catch(e => { toast(e.message); route(); });
      }
      else if (b.dataset.report) reportSheet(b.dataset.report, +b.dataset.target);
      else if (b.dataset.claim) claimSheet(+b.dataset.claim, b.dataset.name);
      else if (b.dataset.review) reviewSheet(+b.dataset.review, b.dataset.name, b.dataset.item);
      else if (b.dataset.chat) chatSheet(+b.dataset.chat, nm(+b.dataset.other), l.has_minor);
    };
  }];
};

// Conversación privada entre quien da y quien recibe (una por entrega)
function chatSheet(edgeId, otherName, hasMinor) {
  sheet(`<h3>Con ${esc(otherName)}</h3>
    <p class="small muted">Solo ustedes dos ven esta conversación. Acuerden dónde y cuándo; usa 📍 para proponer un lugar.</p>
    <div class="chat" id="chat"></div>
    <form id="mf" class="chatbar"><button type="button" class="btn soft" id="place" title="Proponer lugar de encuentro" aria-label="Proponer lugar de encuentro">📍</button>
      <input name="body" placeholder="Escribe un mensaje…" maxlength="1000" autocomplete="off"><button class="btn">Enviar</button></form>`, (root, close) => {
    const chat = $("#chat", root);
    let sig = "";
    const load = async () => {
      if (!document.body.contains(root)) { clearInterval(timer); return; }
      const ms = await api(`/api/edges/${edgeId}/messages`);
      const now = ms.length + ":" + (ms.length ? ms[ms.length - 1].id : 0);
      if (now === sig) return;          // sin mensajes nuevos: no redibujar (los mapas no parpadean)
      sig = now;
      const flag = m => m.mine ? "" : ` <button type="button" class="flag" data-report="message" data-target="${m.id}" aria-label="Reportar mensaje" title="Reportar">⚑</button>`;
      chat.innerHTML = ms.length ? ms.map(m => m.kind === "place" ? placeCard(m, flag(m)) :
        `<div class="msg ${m.mine ? "me" : ""}"><small>${esc(m.mine ? "Tú" : m.name)} · ${ago(m.created)}${flag(m)}</small>${esc(m.body)}</div>`).join("")
        : `<div class="small muted">Saluda a ${esc(otherName)} y propongan cómo hacer la entrega.</div>`;
      placeMaps(chat);
      chat.scrollTop = chat.scrollHeight;
    };
    const timer = setInterval(load, 4000);
    load();
    chat.onclick = ev => { const b = ev.target.closest("[data-report]"); if (b) reportSheet("message", +b.dataset.target); };
    $("#place", root).onclick = () => placeSheet(edgeId, hasMinor, () => { sig = ""; load(); });
    $("#mf", root).onsubmit = async ev => {
      ev.preventDefault(); const inp = ev.target.body; const body = inp.value.trim(); if (!body) return;
      inp.value = ""; try { await post(`/api/edges/${edgeId}/messages`, { body }); load(); } catch (e) { toast(e.message); }
    };
  });
}

async function postForm(url, fd) {
  const r = await fetch(url, { method: "POST", body: fd, credentials: "same-origin", headers: { "X-Requested-With": "ayni" } });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) {
    const e = new Error(data.error || "Algo salió mal."); e.status = r.status; e.data = data;
    if (data.blocked) setTimeout(() => blockedSheet(data.error), 0);      // v0.12: requisito mínimo
    throw e;
  }
  return data;
}

/* Formulario de pruebas: explicación + hasta 3 fotos (comprimidas en el celular). */
function proofForm(intro) {
  return `${intro}
    <label for="px">¿Qué pasó?</label><textarea id="px" maxlength="1000" placeholder="Entregué el pan el sábado en la feria de La Floresta, pero olvidé pedir el código…"></textarea>
    <label>Fotos de prueba <span class="muted">(hasta 3)</span></label><div class="photopick" id="pp"></div>`;
}
function bindProofPhotos(root, files) {
  const draw = () => {
    const pp = $("#pp", root);
    pp.innerHTML = files.map((f, i) => `<div class="pick"><img src="${URL.createObjectURL(f)}" alt=""><button type="button" data-rm="${i}" aria-label="Quitar">×</button></div>`).join("") +
      (files.length < 3 ? `<label class="addphoto"><span>＋</span>Foto<input type="file" accept="image/*" multiple hidden id="pfile"></label>` : "");
    $$("[data-rm]", pp).forEach(b => b.onclick = () => { files.splice(+b.dataset.rm, 1); draw(); });
    const inp = $("#pfile", pp);
    if (inp) inp.onchange = () => { files.push(...[...inp.files].slice(0, 3 - files.length)); draw(); };
  };
  draw();
}
async function proofData(root, files) {
  const fd = new FormData();
  fd.append("explanation", $("#px", root).value.trim());
  for (const f of files) fd.append("photos", await compressImage(f), "prueba.jpg");
  return fd;
}

function proofSheet(loopId, after) {
  const files = [];
  const next = Math.min(3, (S.me.sanction_level || 0) + 1);
  const penalty = { 1: "no podrás ofrecer ni pedir durante 1 mes", 2: "no podrás participar durante 8 meses", 3: "tu cuenta ya no podrá participar" }[next];
  sheet(proofForm(`<h3>Tienes entregas sin registrar</h3>
    <p class="small">Ya usaste tus dos excepciones. Para aceptar este lazo, cuéntanos qué pasó con lo que prometiste y sube fotos que muestren que entregaste o terminaste el trabajo. El equipo de moderación las revisará.</p>`) +
    `<div class="btns"><button class="btn ghost" id="none">No tengo pruebas</button><button class="btn" id="ok">Enviar y aceptar</button></div>`, (root, close) => {
    bindProofPhotos(root, files);
    $("#ok", root).onclick = async () => {
      try { await postForm(`/api/loops/${loopId}/accept-with-proof`, await proofData(root, files)); close(); toast("Pruebas enviadas. Aceptaste el lazo."); await refreshMe(); after(); }
      catch (e) { toast(e.message); }
    };
    $("#none", root).onclick = async () => {
      if (!confirm(`Sin pruebas, ${penalty} y este lazo se cancela. ¿Continuar?`)) return;
      try { await post(`/api/loops/${loopId}/no-proof`); close(); await refreshMe(); toast(S.me.ban_message || "Sanción aplicada."); after(); }
      catch (e) { toast(e.message); }
    };
  });
}

function claimSheet(edgeId, receiverName) {
  const files = [];
  sheet(proofForm(`<h3>Entregaste y no te dieron el código</h3>
    <p class="small">Cuéntanos cómo fue la entrega a ${esc(receiverName)} y sube fotos. Si moderación lo confirma, tu entrega queda registrada.</p>`) +
    `<div class="btns"><button class="btn ghost" id="cx">Cancelar</button><button class="btn" id="ok">Enviar a moderación</button></div>`, (root, close) => {
    bindProofPhotos(root, files);
    $("#cx", root).onclick = close;
    $("#ok", root).onclick = async () => {
      try { await postForm(`/api/edges/${edgeId}/claim`, await proofData(root, files)); close(); toast("Enviado. Te avisaremos cuando moderación lo revise."); }
      catch (e) { toast(e.message); }
    };
  });
}

function reviewSheet(edgeId, name, item) {
  let rating = 5;
  sheet(`<h3>¿Qué tal «${esc(item || "")}»?</h3>
    <p class="small muted">Reseñas lo que te dio ${esc(name)}. Tu reseña aparece en su perfil: así la red sabe cómo cumple al dar. Sé honesta u honesto y amable.</p>
    <div class="stars" role="radiogroup" aria-label="Puntuación">${[1, 2, 3, 4, 5].map(i => `<button type="button" data-s="${i}" class="on" aria-label="${i} de 5">★</button>`).join("")}</div>
    <label for="rc">Comentario <span class="muted">(opcional)</span></label><textarea id="rc" maxlength="600" placeholder="Puntual, generosa, el pan estaba delicioso…"></textarea>
    <div class="btns"><button class="btn ghost" id="cx">Luego</button><button class="btn" id="ok">Publicar reseña</button></div>`, (root, close) => {
    const sync = () => $$("[data-s]", root).forEach(b => b.classList.toggle("on", +b.dataset.s <= rating));
    $$("[data-s]", root).forEach(b => b.onclick = () => { rating = +b.dataset.s; sync(); });
    $("#cx", root).onclick = close;
    $("#ok", root).onclick = async () => {
      try { await post(`/api/edges/${edgeId}/review`, { rating, comment: $("#rc", root).value }); close(); toast("Reseña publicada."); route(); }
      catch (e) { toast(e.message); }
    };
  });
}

const stars = r => r == null ? "" : `<span class="starline" aria-label="${r} de 5">${"★".repeat(Math.round(r))}${"☆".repeat(5 - Math.round(r))}</span>`;

V.persona = async (pid, modo) => {
  const p = await api(`/api/people/${pid}`);
  const asOthers = p.id === S.me.id && modo === "publico";
  const own = p.id === S.me.id && !asOthers;
  const body = `${asOthers ? `<div class="card attn row between"><span class="small"><b>Así ven tu perfil las demás personas.</b></span>
      <a class="btn soft" href="#/perfil">Volver</a></div>` : ""}${profileHead(p, own)}
    <div class="stats compact"><div class="stat"><b>${ICON.bond}${p.vinculos}</b><span>personas a quienes cumplió</span></div>
      <div class="stat"><b>${p.reviews_n}<small>/${p.times_fulfilled}</small></b><span>${p.times_fulfilled ? `reseñaron (${Math.round(100 * Math.min(1, p.reviews_n / p.times_fulfilled))} %) de las veces que cumplió` : "aún no ha cumplido una entrega"}</span></div></div>
    ${p.bio ? `<div class="card aboutcard"><b>Lo que hace, intercambia u ofrece</b><p class="about-text">${esc(p.bio)}</p></div>` : ""}
    ${p.offers.length ? `<h3 class="sec">Ofrece ahora</h3><div class="card">${p.offers.map(o => `<div class="list-item"><div class="emoji">${cat(o.category).icon}</div>
      <div class="grow"><b>${esc(o.title)}</b><div class="small muted">${MODE[o.mode] || ""}</div></div></div>`).join("")}</div>` : ""}
    <h3 class="sec">Reseñas de quienes recibieron</h3>
    <div class="card">${p.reviews.length ? p.reviews.map(r => `<div class="review"><div class="row between">
        <b><a href="#/persona/${r.author_id}">${esc(r.author)}</a></b><span class="small muted">${ago(r.created)}</span></div>
        ${stars(r.rating)} <span class="small muted">recibió «${esc(r.item)}»</span>
        ${r.comment ? `<p>${esc(r.comment)}</p>` : ""}</div>`).join("")
      : `<div class="empty small">Todavía nadie ha reseñado lo que dio.</div>`}</div>
    ${!own && !asOthers ? `<button type="button" class="linkbtn" id="rep">Reportar este perfil</button>` : ""}`;
  return [frame(own ? "Mi perfil" : asOthers ? "Mi perfil público" : "Persona", body, "me"), root => {
    bindProfileHead(root, p, own);
    const idr = $(".idrow", root);
    if (asOthers) { const f = $("#fol", root); if (f) f.remove(); }
    if (!own && !asOthers && idr) {
      idr.insertAdjacentHTML("afterend", `<div class="btns" style="margin-top:10px">${p.i_blocked ? "" : `<button class="btn soft" id="dm">Enviar mensaje</button>`}
        <button class="btn ghost" id="blk">${p.i_blocked ? "Desbloquear" : "Bloquear"}</button></div>`);
      if ($("#dm", root)) $("#dm", root).onclick = () => dmSheet({ id: p.id, name: p.name });
      $("#blk", root).onclick = () => p.i_blocked
        ? api(`/api/people/${p.id}/block`, { method: "DELETE" }).then(() => { toast("Desbloqueaste a " + p.name + "."); route(); })
        : sheet(`<h3>¿Bloquear a ${esc(p.name)}?</h3>
            <p class="small">No podrá escribirte, ni seguirte, ni ver tu perfil. Si te seguía, deja de hacerlo. No se le avisa.
            Si además atenta contra la dignidad de la comunidad (racismo, fascismo, algo ilegal), repórtalo también.</p>
            <div class="btns"><button class="btn ghost" id="rp">Reportar perfil</button><button class="btn" id="ok">Bloquear</button></div>`, (r2, close) => {
            $("#ok", r2).onclick = async () => { await post(`/api/people/${p.id}/block`); close(); toast("Bloqueaste a " + p.name + "."); route(); };
            $("#rp", r2).onclick = () => { close(); reportSheet("user", p.id); };
          });
    }
    const ed = $("#edit", root);
    if (ed) ed.onclick = () => { location.hash = "#/perfil"; setTimeout(() => $("#edit") && $("#edit").click(), 400); };
    const r = $("#rep", root);
    if (r) r.onclick = () => reportSheet("user", p.id);
  }];
};

// ------------------------------------------------------ punto de encuentro
const PLACES = ["Parque La Floresta", "Casa Palenque", "Apu Wasi", "Parque El Ejido", "Parque La Carolina",
  "Plaza Grande", "Parque Itchimbía", "Bulevar de las Naciones Unidas"];

/* v0.11: solo Google Maps (enlace público y gratuito, sin clave): abre el camino
   desde donde está quien lo toca hasta el punto propuesto. */
function mapLinks(meta) {
  const hasXY = meta.lat != null && meta.lon != null;
  const g = hasXY ? `https://www.google.com/maps/dir/?api=1&destination=${meta.lat},${meta.lon}`
    : `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(meta.label + ", Quito")}`;
  return `<div class="maplinks"><a class="btn soft small-btn" href="${esc(g)}" target="_blank" rel="noopener">🧭 Abrir en Google Maps</a></div>`;
}

function placeCard(m, flag = "") {
  const meta = m.meta || { label: m.body };
  const hasXY = meta.lat != null && meta.lon != null;
  // mapa propio de Ayni (teselas libres de OpenStreetMap), del mismo tamaño siempre
  const map = hasXY ? `<div class="osm pmapc" data-lat="${meta.lat}" data-lon="${meta.lon}"></div>` : "";
  return `<div class="msg placecard ${m.mine ? "me" : ""}">${map}<div class="pc">
    <small>${esc(m.mine ? "Propusiste" : m.name + " propone")} · ${ago(m.created)}${flag}</small>
    <b>📍 ${esc(meta.label)}</b>${meta.addr && meta.addr !== meta.label ? `<div class="small">${esc(meta.addr)}</div>` : ""}${meta.when ? `<div class="small">${esc(meta.when)}</div>` : ""}${mapLinks(meta)}</div></div>`;
}
function placeMaps(root) {
  $$(".pmapc", root).forEach(el => { const p = [+el.dataset.lat, +el.dataset.lon]; osmMap(el, { points: { a: p }, center: p, zoom: 16 }); });
}

/* Proponer un punto de encuentro: como en el delivery, se escriben la calle principal
   y la que la cruza; el mapa se centra en la esquina y se afina tocándolo. */
function placeSheet(edgeId, hasMinor, after, url) {
  const st = { pt: null };
  sheet(`<h3>Proponer punto de encuentro</h3>
    <p class="small muted">Escribe las calles: el mapa se centra en la esquina y puedes tocarlo para afinar el punto. Quien lo reciba podrá abrirlo en Google Maps.</p>
    <label for="pl">Nombre del lugar <span class="muted">(opcional)</span></label><input id="pl" maxlength="120" placeholder="Ej.: Consultorio dental, 2.º piso">
    <div class="pickchips" style="margin-top:8px">${PLACES.map(p => `<button type="button" data-p="${esc(p)}">${esc(p)}</button>`).join("")}</div>
    ${streetFields("q")}
    <div class="osm" id="qmap"></div>
    ${hasMinor ? `<div class="minorbanner">Como en este lazo hay una persona menor de edad, propón un lugar público. No se comparte la ubicación en vivo.</div>`
      : `<button type="button" class="btn ghost block" id="gps" style="margin-top:12px">◎ Usar mi ubicación actual</button><div class="hint" id="gpsok"></div>`}
    <label for="pw">¿Cuándo? <span class="muted">(opcional)</span></label><input id="pw" maxlength="60" placeholder="Sábado 11:00">
    <div class="btns"><button class="btn ghost" id="cx">Cancelar</button><button class="btn" id="ok">Enviar al chat</button></div>`, (root, close) => {
    const pts = {};
    const map = osmMap($("#qmap", root), { pick: "a", points: pts, center: [-0.2000, -78.4900], zoom: 13,
      onPick: (lat, lon) => { st.pt = [lat, lon]; } });
    const ss = bindStreetSearch(root, "q", map, (lat, lon) => { st.pt = [lat, lon]; pts.a = [lat, lon]; map.redraw(); },
      () => st.pt || map.getCenter());
    $$("[data-p]", root).forEach(b => b.onclick = () => { $("#pl", root).value = b.dataset.p; });
    const gps = $("#gps", root);
    if (gps) gps.onclick = () => {
      gps.disabled = true; gps.textContent = "Buscando tu ubicación…";
      getPos().then(p => {
        st.pt = [p.coords.latitude, p.coords.longitude]; pts.a = [...st.pt]; map.center(st.pt[0], st.pt[1], 17);
        if (!$("#pl", root).value.trim()) $("#pl", root).value = "Donde estoy ahora";
        gps.textContent = "Ubicación marcada en el mapa ✓"; $("#gpsok", root).textContent = "";
      }, e => { gps.disabled = false; gps.textContent = "◎ Usar mi ubicación actual"; $("#gpsok", root).textContent = geoError(e); });
    };
    $("#cx", root).onclick = close;
    $("#ok", root).onclick = async () => {
      const addr = ss.address();
      const label = $("#pl", root).value.trim() || addr || (st.pt ? "Punto en el mapa" : "");
      if (!st.pt && label.length < 3) return toast("Escribe las calles o toca el mapa para marcar el lugar.");
      try {
        await post(url || `/api/edges/${edgeId}/messages`, { place: { label, addr, when: $("#pw", root).value.trim(),
          lat: st.pt ? st.pt[0] : null, lon: st.pt ? st.pt[1] : null } });
        close(); after();
      } catch (e) { toast(e.message); }
    };
  });
}

function sparkline(vals, w = 300, h = 60) {
  if (vals.length < 2) return `<div class="small muted">Se dibujará cuando haya más intercambios.</div>`;
  const mx = Math.max(...vals, 0.0001), mn = Math.min(...vals, 0);
  const pts = vals.map((v, i) => `${(i / (vals.length - 1)) * w},${h - 4 - ((v - mn) / (mx - mn || 1)) * (h - 8)}`).join(" ");
  return `<svg viewBox="0 0 ${w} ${h}" width="100%" height="${h}" preserveAspectRatio="none" aria-label="Evolución">
    <polyline points="${pts}" fill="none" stroke="var(--rojo)" stroke-width="2.2" vector-effect="non-scaling-stroke"/></svg>`;
}

V.comunidad = async () => {
  const c = await api("/api/community");
  const me = S.me;
  const pct = Math.max(0, Math.min(100, 100 * me.capacity / (2 * me.k0)));
  const gini = c.gini;
  const giniTxt = gini < .2 ? "Tiende a ser muy repartida" : gini < .35 ? "Tiende a repartirse" : gini < .5 ? "Tiende a concentrarse" : "Tiende a concentrarse en pocas manos";
  const body = `
    <div class="acwrap psearch"><label for="ps">Buscar a una persona</label>
      <input id="ps" autocomplete="off" maxlength="40" enterkeyhint="go" placeholder="Escribe su nombre o usuario">
      <div class="acl" id="psl" role="listbox"></div></div>
    <div class="stats compact one"><div class="stat"><b>${c.people}</b><span>personas en la red</span></div></div>
    <div class="card"><h3 style="margin:0 0 8px">¿La capacidad de acceder a bienes y servicios se concentra en pocas manos o tiende a repartirse?</h3>
      <span class="tag ${gini < .35 ? "green" : "red"}">${giniTxt}</span>
      <h4 style="margin:12px 0 4px">La capacidad de trueque de cada persona</h4>
      ${histogram(c.capacities)}
      <p class="small">Cada barra es una persona de la red (sin nombres), ordenadas de menor a mayor. Mientras más alta la barra,
        más <b>capacidad de trueque</b> tiene esa persona: es una estimación de cuánto puede acceder, dentro de Ayni, a los bienes y
        servicios que ofrece la comunidad. Sube cuando recibes y baja cuando das.</p>
      <p class="small">El algoritmo Lotka-Volterra cuida que esa capacidad no se acumule en pocas manos, es decir, que no se forme un
        monopolio. Esto significa que el algoritmo favorece los intercambios que hacen que las barras tiendan a tener una altura similar.</p></div>
    <div class="card"><h3>Tu capacidad de trueque</h3>
      <div class="meter"><div class="k0"></div><div class="you" style="left:${pct}%" data-v="${me.capacity}"></div></div>
      <div class="row between small muted"><span>0 · ya diste mucho</span><span>K₀ = ${me.k0}</span><span>${2 * me.k0} · ya recibiste mucho</span></div>
      ${me.cap_origin ? `<p class="small"><b>Tu capacidad inicial salió de tu barrio.</b> La plusvalía de ${esc(me.cap_origin.barrio)} es ${me.cap_origin.r} veces el promedio de los barrios de Quito con dato (${esc(me.cap_origin.fuente)}), así que tu capacidad inicial fue ${me.cap_origin.r} × K₀.</p>` : ""}
      ${me.cap_origin && me.cap_origin.revisado ? `<p class="small"><b>Tu capacidad inicial ya fue revisada</b> tras tus primeros 10 intercambios.
        La red eligió 3 al azar: ${me.cap_origin.muestra.map(m => `«${esc(m.item)}» (${esc(m.nivel)})`).join(", ")}.
        ${me.cap_origin.ajuste_sigma > 0 ? `Como la mayoría eran caros, tu punto de partida subió ${me.cap_origin.ajuste_sigma} desviación${me.cap_origin.ajuste_sigma > 1 ? "es" : ""} estándar`
          : me.cap_origin.ajuste_sigma < 0 ? `Como la mayoría eran baratos, tu punto de partida bajó ${-me.cap_origin.ajuste_sigma} desviación${me.cap_origin.ajuste_sigma < -1 ? "es" : ""} estándar`
          : "Tu punto de partida se mantuvo"}: r pasó de ${me.cap_origin.r_inicial} a ${me.cap_origin.r}.</p>`
        : `<p class="small muted">Después de tus primeros 5 intercambios dando y 5 recibiendo, la red revisará una vez tu capacidad inicial con el precio de lo que diste y recibiste (tabla abierta en <code>precios.csv</code>).</p>`}
      <p class="small">Sube 1 cuando recibes y baja 1 cuando das. Mientras más cerca estés del lado izquierdo, más prioridad tienes cuando varias personas quieren lo mismo.
      ${me.bonus > 0 ? `<br><b>Tienes bonus de reciprocidad (${me.bonus})</b> por haber esperado más para recibir que para dar en el ciclo anterior.` : ""}</p>
      <div class="stats"><div class="stat"><b>${me.given}</b><span>diste</span></div><div class="stat"><b>${me.received}</b><span>recibiste</span></div>
        <div class="stat"><b>${me.pending_give + me.pending_receive}</b><span>en curso</span></div></div></div>
    <div class="sec">Lo que la red necesita</div>
    <div class="card">${c.demand.length ? c.demand.map(d => {
      const tot = d.wants + d.offers || 1;
      return `<div class="list-item"><div class="emoji">${d.icon}</div><div class="grow"><div class="row between"><b class="small">${esc(d.label)}</b>
        <span class="small muted">${d.wants} piden · ${d.offers} ofrecen</span></div>
        <div class="bar"><i style="width:${100 * d.wants / tot}%;background:var(--rojo)"></i><i style="width:${100 * d.offers / tot}%;background:var(--verde-hi)"></i></div></div>
</div>`;
    }).join("") : `<div class="muted small">Todavía no hay publicaciones.</div>`}</div>
    ${c.needed.length ? `<div class="sec">Pedidos recientes</div><div class="card">${c.needed.map(n =>
      `<span class="chip">${cat(n.category).icon} ${esc(n.title)} <span class="muted small">${esc(n.city)}</span></span>`).join("")}
      <div class="hint">Si sabes hacerlo o lo tienes, publícalo como oferta: así se cierran más lazos.</div></div>` : ""}
    <div class="card"><details open><summary>${ICON.cat} ¿Cómo decide la red?</summary>
      <ol class="catsteps small">
      <li>${ICON.cat}<div><b>Capacidad inicial.</b> Depende de la plusvalía de tu barrio: así la red sabe a quién priorizar para que el acceso no se concentre.</div></li>
      <li>${ICON.cat}<div><b>El par.</b> Cada persona ofrece algo y pide algo, a la vez. Sin par, nada entra a la red.</div></li>
      <li>${ICON.cat}<div><b>Disputas.</b> Si varias personas quieren lo mismo, deciden las ecuaciones de Lotka-Volterra mutualistas (Villacrés, 2024). Estas ecuaciones reflejan el comportamiento de dos especies que cuando interactúan se benefician mutuamente (como sucede con las abejas y las flores).</div></li>
      <li>${ICON.cat}<div><b>Lazos.</b> Con las asignaciones ya decididas se buscan círculos A→B→C→A: nadie necesita que la misma persona le devuelva.</div></li>
      <li>${ICON.cat}<div><b>Reciprocidad generalizada.</b> Si no se cierra un círculo, se puede recibir ahora y dar después.</div></li>
      <li>${ICON.cat}<div><b>Dos días.</b> Si un lazo no lo aceptan todas sus personas en dos días (un día, si incluye una oferta permanente), se busca un lazo con otras personas.</div></li>
      </ol><p class="small muted">Todo está registrado y cada persona puede ver los duelos que la involucraron.</p></details></div>`;
  return [frame("La red", body, "me"), root => {
    $$("[data-offer]", root).forEach(b => b.onclick = () => { S.prefillCat = b.dataset.offer; S.pubKind = "offer"; location.hash = "#/publicar"; });
    // buscar personas: al tocar la caja aparecen 5 sugerencias (quienes ofrecen lo primero de la Feria)
    const inp = $("#ps", root), list = $("#psl", root);
    let timer = 0, seq = 0;
    const show = async q => {
      const my = ++seq;
      const r = await api(`/api/people/search?q=${encodeURIComponent(q)}`).catch(() => []);
      if (my !== seq) return;
      list.innerHTML = r.length ? r.map(u => `<a role="option" class="psug" href="#/persona/${u.id}">${avx(u.id, u.name, u.avatar)}<span><b>${esc(u.name)}</b>
          <span class="muted">@${esc(u.username)}${u.barrio ? " · " + esc(u.barrio) : ""}</span></span></a>`).join("")
        : `<div class="small muted" style="padding:8px">No encontramos a nadie con ese nombre.</div>`;
      list.classList.add("on");
    };
    inp.addEventListener("focus", () => show(inp.value.trim()));
    inp.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(() => show(inp.value.trim()), 180); });
    inp.addEventListener("blur", () => setTimeout(() => list.classList.remove("on"), 200));
    // v0.12: tocar un nombre lleva a su perfil al instante (antes, al cerrarse el teclado del
    // celular la lista se movía y el toque se perdía); con Enter se va a quien coincide
    list.addEventListener("pointerdown", ev => {
      const a = ev.target.closest(".psug"); if (!a) return;
      ev.preventDefault(); list.classList.remove("on"); location.hash = a.getAttribute("href");
    });
    const norm = t => (t || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim().replace(/^@/, "");
    inp.addEventListener("keydown", async ev => {
      if (ev.key !== "Enter") return;
      ev.preventDefault();
      const q = inp.value.trim(); if (!q) return;
      clearTimeout(timer); seq++;
      const r = await api(`/api/people/search?q=${encodeURIComponent(q)}`).catch(() => []);
      if (!r.length) return toast("No encontramos a nadie con ese nombre.");
      const n = norm(q), hit = r.find(u => norm(u.name) === n || norm(u.username) === n) || r[0];
      inp.blur(); list.classList.remove("on"); location.hash = `#/persona/${hit.id}`;
    });
  }];
};

V.perfil = async () => {
  const [P, t, pub] = await Promise.all([api("/api/pairs"), api("/api/transparency"), api(`/api/people/${S.me.id}`)]);
  const me = S.me, cp = P.can_propose;
  const side = (l, kind, pr) => {
    if (!l) return kind === "want" && pr.reservation
      ? `<div class="pside want"><div class="emoji">✨</div><div class="grow"><div class="small muted">Deseas</div><b>Deseo aún no especificado</b>
          <div class="small">Ya cumpliste: elige qué deseas a cambio.</div>
          <button type="button" class="btn soft small-btn" data-res="${pr.reservation}" data-t="${esc(pr.offer.title)}">Elegir mi deseo</button></div></div>`
      : kind === "want" && pr.expired ? "" : kind === "want" && pr.lone ? `<div class="pside want lone"><span class="small muted">Sin deseo en par.</span> <a href="#/publicar">Complétalo</a></div>`
      : kind === "offer" && pr.lone ? `<div class="pside lone"><span class="small muted">Sin oferta en par.</span> <a href="#/publicar">Complétalo</a></div>` : "";
    const st = kind === "offer" ? (l.done ? `<span class="tag green">Cumplida ✓</span>` : `<span class="tag maizt">Aún no cumplida</span>`)
      : (l.done ? `<span class="tag green">Satisfecho ✓</span>` : `<span class="tag grey">Aún no satisfecho</span>`);
    return `<div class="pside ${kind}"><div class="emoji">${cat(l.category).icon}</div>
      <div class="grow"><div class="small muted">${kind === "offer" ? "Ofreces" : "Deseas"}</div><b>${esc(l.title)}</b> ${st}
        ${l.permanent ? `<div class="small"><span class="tag maizt">🔁 Permanente</span> ${pr.expired ? "terminó su mes" : l.permanent.vigente ? `hasta el ${dmy(l.permanent.until)}` : "terminó su mes"}${l.permanent.schedule ? " · " + esc(l.permanent.schedule) : ""}</div>` : ""}
        ${kind === "offer" ? thumbs(l.photos, "small") : ""}</div></div>`;
  };
  const pairs = P.pairs.map((pr, k) => `<div class="paircard">
      ${side(pr.offer, "offer", pr)}${side(pr.want, "want", pr)}
      <div class="pairbtns">
        ${pr.expired ? `<button type="button" class="btn small-btn" data-renew="${pr.offer.id}">🔁 Renovar un mes</button>` : ""}
        ${pr.can_edit && pr.offer ? `<button type="button" class="btn ghost small-btn" data-edit="${k}">✏️ Editar</button>` : ""}
        <button type="button" class="iconbtn" data-del="${k}" ${pr.can_delete ? "" : "disabled"} aria-label="Eliminar el par"
          title="${pr.can_delete ? "Eliminar el par" : pr.want && pr.want.active === 2 ? "Tu deseo ya se satisfizo: solo puedes editar la oferta" : "Está en un lazo acordado: termina o deshaz el lazo primero"}">🗑</button></div></div>`).join("");
  const body = `
    ${profileHead({ ...pub, display_name: me.display_name, interests: me.interests, skills: me.skills }, true)}
    <div class="btns" style="margin:-4px 0 12px"><a class="btn soft" href="#/persona/${me.id}/publico">👁 Ver mi perfil como lo ven los demás</a></div>
    <div class="card aboutcard"><b>Lo que hago, intercambio u ofrezco</b>
      <p class="small muted" style="margin:4px 0 8px">Cuenta qué tipo de cosas haces o intercambias, qué servicios ofreces, y tu experiencia y tus cualificaciones, laborales y personales. Lo ven todas las personas en tu perfil.</p>
      <textarea id="about" maxlength="1000" rows="4" placeholder="Ej.: Soy costurera hace 15 años; hago arreglos de ropa y confecciono a medida. También cocino comida vegana y doy clases de guitarra para principiantes.">${esc(me.bio || "")}</textarea>
      <div class="row between"><span class="small muted" id="aboutn">${(me.bio || "").length}/1000</span><button class="btn soft small-btn" id="aboutsv">Guardar</button></div></div>
    <div class="card ${cp.ok ? "okmsg" : "attn"}">${cp.ok
      ? `<b>✓ Puedes proponer un par nuevo</b> <span class="small">(una oferta y un deseo).</span>
         ${cp.open === 1 ? `<div class="small muted" style="margin-top:4px">Tienes 1 par con su oferta por cumplir. Si propones otro, para el siguiente tendrás que haber cumplido al menos una de esas dos ofertas.</div>` : ""}`
      : `<b>Por ahora no puedes proponer un par nuevo.</b><div class="small" style="margin-top:4px">${esc(cp.reason)}</div>`}</div>
    ${me.is_mod ? `<a class="card row between modlink" href="#/moderacion"><span><b>Moderación</b><br><span class="small muted">Fotos, reportes, pruebas y mensajes</span></span>
      ${me.mod_pending ? `<span class="tag red">${me.mod_pending} pendiente${me.mod_pending > 1 ? "s" : ""}</span>` : `<span class="tag green">Al día</span>`}</a>` : ""}
    <div class="sec">Tus publicaciones</div>
    <p class="small muted" style="margin:-4px 0 8px">Tus pares oferta-deseo que todavía no se cumplen o no se satisfacen. Lo terminado queda en el Historial.</p>
    <div class="card">${pairs || `<div class="muted small">No tienes pares pendientes.</div>`}</div>
    <div class="sec">Transparencia del algoritmo</div>
    <div class="card"><details><summary>Duelos Lotka-Volterra en que participaste (${t.duels.length})</summary>
      <p class="small muted mono">ẋ = r·x·(1 − α·x + β·y) · r=${t.params.r} α=${t.params.alpha} β=${t.params.beta} γ=${t.params.gamma} · K₀=${t.params.k0}</p>
      ${t.duels.map(d => `<div class="duel"><div>Tú · x=${d.mine_x.toFixed(1)}<br><span class="mono">${d.mine_dx.toFixed(4)}</span></div>
        <div>${d.won ? "✅ Ganaste" : "— Perdiste"}<br><span class="small muted">«${esc(d.item)}»</span></div>
        <div>${esc(d.other || "Otra")} · x=${d.other_x.toFixed(1)}<br><span class="mono">${d.other_dx.toFixed(4)}</span></div></div>`).join("") || `<div class="small muted">Aún ninguno.</div>`}
    </details></div>
    <button class="btn ghost block" id="out" style="margin-top:12px">Cerrar sesión</button>
    <p class="small muted" style="text-align:center;margin-top:18px">Ayni es software libre (AGPL-3.0). Sin publicidad, sin venta de datos, sin perfiles emocionales.</p>`;
  return [frame("Yo", body, "me"), root => {
    bindPhotos(root);
    bindProfileHead(root, { ...pub, display_name: me.display_name }, true);
    $("#about", root).oninput = ev => { $("#aboutn", root).textContent = `${ev.target.value.length}/1000`; };
    $("#aboutsv", root).onclick = async () => {
      try { S.me = await api("/api/me", { method: "PATCH", body: { bio: $("#about", root).value } }); toast("Guardado: ya se ve en tu perfil."); }
      catch (e) { toast(e.message); }
    };
    $$("[data-edit]", root).forEach(b => b.onclick = () => editListingSheet(P.pairs[+b.dataset.edit].offer));
    $$("[data-res]", root).forEach(b => b.onclick = () => { S.prefill = { mode: "reservado", res: { id: +b.dataset.res, title: b.dataset.t } }; location.hash = "#/publicar"; });
    $$("[data-renew]", root).forEach(b => b.onclick = () => renewSheet(+b.dataset.renew));
    $$("[data-del]", root).forEach(b => b.onclick = () => {
      const pr = P.pairs[+b.dataset.del];
      const target = pr.offer ? pr.offer.id : pr.want.id;
      sheet(`<h3 style="margin-top:0">¿Eliminar el par?</h3>
        <p>No se puede eliminar solo la oferta, o solo el deseo: deben eliminarse el par oferta ${pr.offer && pr.offer.permanent ? "permanente" : "ocasional"}-deseo.
        ¿Estás seguro de hacerlo?</p>
        <div class="small muted">${pr.offer ? `Oferta: «${esc(pr.offer.title)}»` : ""}${pr.want ? `<br>Deseo: «${esc(pr.want.title)}»` : ""}</div>
        <div class="btns"><button class="btn ghost" id="cx">No</button><button class="btn" id="ok">Sí, eliminar el par</button></div>`, (r2, close) => {
        $("#cx", r2).onclick = close;
        $("#ok", r2).onclick = async () => {
          try { await api(`/api/listings/${target}`, { method: "DELETE" }); close(); await refreshMe(); toast("Par eliminado."); route(); }
          catch (e) { toast(e.message); }
        };
      });
    });
    $("#out", root).onclick = async () => { await post("/api/logout"); S.me = null; location.hash = "#/"; route(); };
    $("#edit", root).onclick = () => sheet(`<h3 style="margin-top:0">Tu perfil</h3>
      <label>Nombre</label><input id="dn" value="${esc(me.display_name)}" maxlength="40">
      <div class="row"><div class="grow"><label>Ciudad</label><input id="ci" value="${esc(me.city)}" maxlength="60"></div>
        <div class="grow"><label>Barrio</label>${me.barrio ? `<div class="small" style="padding:10px 0"><b>${esc(me.barrio)}</b><br><span class="muted">El barrio no se puede cambiar.</span></div>`
          : `<input id="ba" value="" maxlength="60" placeholder="La Floresta">`}</div></div>
      <label>Lo que sabes hacer o puedes ofrecer</label><textarea id="sk" maxlength="400">${esc(me.skills || "")}</textarea>
      <label>Tus intereses <span class="muted">(separados por comas)</span></label><textarea id="in" maxlength="400">${esc(me.interests || "")}</textarea>
      <div class="btns"><button class="btn" id="sv">Guardar</button></div>`, (r, close) => {
        $("#sv", r).onclick = async () => {
          try {
            S.me = await api("/api/me", { method: "PATCH", body: { display_name: $("#dn", r).value, city: $("#ci", r).value,
              ...($("#ba", r) ? { barrio: $("#ba", r).value } : {}), skills: $("#sk", r).value, interests: $("#in", r).value } });
            close(); toast("Guardado."); route();
          } catch (e) { toast(e.message); }
        };
      });
  }];
};

V.moderacion = async () => {
  const [q, chats] = await Promise.all([api("/api/mod/queue"), api("/api/mod/chats")]);
  const REASON = Object.fromEntries(REASONS);
  const body = `<a href="#/perfil" class="small">← Perfil</a>
    <div class="card small">${q.review_mode === "manual" ? "🛡️ Revisión manual activada (AYNI_IMAGE_REVIEW=manual): toda foto espera tu aprobación."
      : q.classifier ? "🛡️ Filtro de desnudos activo (NudeNet): las fotos se publican al instante y se bloquean solas las que detecta con desnudos. El texto pasa por el filtro de palabras prohibidas."
      : "🛡️ Las fotos se publican al instante. El filtro de desnudos (NudeNet) no está instalado en esta computadora: instálalo con <code>pip install nudenet</code> para que bloquee solo las fotos con desnudos. Mientras tanto, cualquier persona puede reportar una foto y llega aquí."}</div>
    <a class="card row between modlink" href="#/mejorar"><span><b>Mejoremos Ayni juntos</b><br><span class="small muted">Ideas y errores que reporta la comunidad</span></span><span class="tag green">Ver</span></a>
    <h3 class="sec">Mensajes con la comunidad</h3>
    <div class="card"><div class="acwrap psearch"><label for="mps">Escribir a una persona</label>
      <input id="mps" autocomplete="off" maxlength="40" placeholder="Nombre o usuario"><div class="acl" id="mpsl"></div></div>
      ${chats.length ? chats.map(t => `<button type="button" class="list-item thread" data-mu="${t.user.id}">${avx(t.user.id, t.user.name, t.user.avatar)}
        <div class="grow"><div class="row between"><b>${esc(t.user.name)}</b><span class="small muted">${ago(t.when)}</span></div>
        <div class="small ${t.unread ? "" : "muted"}">${esc(t.last)}</div></div>${t.unread ? `<i class="badge">${t.unread}</i>` : ""}</button>`).join("")
        : `<div class="small muted" style="margin-top:8px">Todavía no hay conversaciones.</div>`}
      <details style="margin-top:10px"><summary class="small"><b>Mensaje a toda la comunidad</b></summary>
        <textarea id="bc" maxlength="2000" placeholder="Llega a cada persona como mensaje de Moderación."></textarea>
        <button class="btn soft" id="bcs" style="margin-top:8px">Enviar a todas las personas</button></details></div>
    <h3 class="sec">Pruebas de cumplimiento (${q.proofs.length})</h3>
    ${q.proofs.length ? q.proofs.map(p => `<div class="card">
      <div class="row between"><span class="tag ${p.kind.startsWith("sin_codigo") ? "green" : "red"}">${p.kind === "sin_codigo" ? "Entregó y no recibió el código" : p.kind === "sin_codigo_delivery" ? "Repartió y no recibió el código" : "Tercera vez sin código"}</span>
        <span class="small muted">${ago(p.created)}</span></div>
      <div class="small" style="margin-top:6px"><b>${esc(p.author)}</b>${p.item ? ` · ${esc(p.item)}` : ""}${p.kind === "excepcion" ? ` · sanciones previas: ${p.sanction_level}` : ""}</div>
      <div class="quote">${esc(p.explanation)}</div>${thumbs(p.files)}
      <p class="small muted">${p.kind.startsWith("sin_codigo") ? "Si hay pruebas suficientes, genera un código válido: se lo enviamos y, al registrarlo, su oferta queda cumplida." : "Si rechazas, se aplica la sanción del siguiente escalón."}</p>
      <div class="btns"><button class="btn ghost" data-pr="${p.id}" data-ok="0">Rechazar</button>
        ${p.kind.startsWith("sin_codigo") ? `<button class="btn ok" data-gc="${p.id}">Generar código válido</button>` : `<button class="btn ok" data-pr="${p.id}" data-ok="1">Aceptar pruebas</button>`}</div>
    </div>`).join("") : `<div class="card empty small">No hay pruebas pendientes.</div>`}
    <div class="sec">Fotos por revisar (${q.photos.length})</div>
    ${q.photos.length ? `<div class="modgrid">${q.photos.map(p => `<div class="card modphoto">
      <button type="button" class="thumb big" data-photo="${esc(p.url)}"><img src="${esc(p.thumb)}" alt=""></button>
      <div class="small"><b>${esc(p.listing)}</b><br><span class="muted">${esc(p.author)}${p.score != null ? ` · riesgo ${(p.score * 100).toFixed(0)} %` : ""}</span></div>
      <div class="btns"><button class="btn ghost" data-ph="${p.id}" data-ok="0">Rechazar</button><button class="btn ok" data-ph="${p.id}" data-ok="1">Aprobar</button></div>
    </div>`).join("")}</div>` : `<div class="card empty small">No hay fotos pendientes.</div>`}
    <div class="sec">Reportes abiertos (${q.reports.length})</div>
    ${q.reports.length ? q.reports.map(r => `<div class="card">
      <div class="row between"><span class="tag red">${esc(REASON[r.reason] || r.reason)}</span><span class="small muted">${ago(r.created)}</span></div>
      <div class="small muted" style="margin-top:6px">${{ listing: "Publicación", photo: "Foto", message: "Mensaje de chat", user: "Perfil", minga: "Actividad de Minga" }[r.kind]} de <b>${esc(r.author || "?")}</b> · reportó ${esc(r.reporter)}</div>
      ${r.text ? `<div class="quote">${esc(r.text)}</div>` : ""}
      ${thumbs(r.photos || [])}
      ${r.detail ? `<div class="small">Comentario: ${esc(r.detail)}</div>` : ""}
      <div class="btns"><button class="btn ghost" data-rep="${r.id}" data-a="descartar">Descartar</button>
        <button class="btn soft" data-rep="${r.id}" data-a="ocultar">Retirar contenido</button>
        <button class="btn" data-rep="${r.id}" data-a="suspender">Suspender cuenta</button></div>
    </div>`).join("") : `<div class="card empty small">No hay reportes abiertos.</div>`}
    <div class="sec">Equipo de moderación</div>
    <div class="card">${q.moderators.map(m => `<span class="chip">${esc(m.display_name)} <span class="muted small">@${esc(m.username)}${m.is_admin ? " · admin" : ""}</span></span>`).join("")}
      ${S.me.is_admin ? `<form id="addmod" class="row" style="margin-top:12px"><input name="u" placeholder="usuario a sumar" autocapitalize="none"><button class="btn soft">Sumar</button></form>` : ""}</div>`;
  return [frame("Moderación", body, "me"), root => {
    bindPhotos(root);
    // v0.12: código válido, conversaciones y mensaje a toda la comunidad
    $$("[data-gc]", root).forEach(b => b.onclick = async () => {
      try { const r = await post(`/api/mod/proofs/${b.dataset.gc}/code`); toast(`Código ${r.code} enviado a la persona.`); route(); } catch (e) { toast(e.message); }
    });
    $$("[data-mu]", root).forEach(b => b.onclick = () => modUserSheet(+b.dataset.mu));
    const mps = $("#mps", root), mpl = $("#mpsl", root);
    let mt = 0;
    mps.addEventListener("input", () => { clearTimeout(mt); mt = setTimeout(async () => {
      const q = mps.value.trim(); if (q.length < 2) { mpl.classList.remove("on"); return; }
      const r = await api(`/api/people/search?q=${encodeURIComponent(q)}`).catch(() => []);
      mpl.innerHTML = r.map(u => `<button type="button" class="psug" data-mu2="${u.id}">${avx(u.id, u.name, u.avatar)}<span><b>${esc(u.name)}</b> <span class="muted">@${esc(u.username)}</span></span></button>`).join("")
        || `<div class="small muted" style="padding:8px">Nadie con ese nombre.</div>`;
      mpl.classList.add("on");
      $$("[data-mu2]", mpl).forEach(x => x.onpointerdown = ev => { ev.preventDefault(); mpl.classList.remove("on"); modUserSheet(+x.dataset.mu2); });
    }, 180); });
    $("#bcs", root).onclick = async () => {
      const t = $("#bc", root).value.trim(); if (t.length < 3) return toast("Escribe el mensaje.");
      if (!confirmInline($("#bcs", root), "¿Enviar a TODAS las personas? Toca otra vez.")) return;
      try { const r = await post("/api/mod/broadcast", { body: t }); toast(`Enviado a ${r.sent} personas.`); route(); } catch (e) { toast(e.message); }
    };
    $$("[data-pr]", root).forEach(b => b.onclick = async () => {
      if (b.dataset.ok === "0" && !confirm("¿Rechazar estas pruebas?")) return;
      try { await post(`/api/mod/proofs/${b.dataset.pr}`, { accept: b.dataset.ok === "1" }); toast("Hecho."); await refreshMe(); route(); } catch (e) { toast(e.message); }
    });
    $$("[data-ph]", root).forEach(b => b.onclick = async () => {
      try { await post(`/api/mod/photos/${b.dataset.ph}`, { approve: b.dataset.ok === "1" }); await refreshMe(); route(); } catch (e) { toast(e.message); }
    });
    $$("[data-rep]", root).forEach(b => b.onclick = async () => {
      if (b.dataset.a === "suspender" && !confirm("¿Suspender la cuenta? Sus publicaciones dejarán de estar activas.")) return;
      try { await post(`/api/mod/reports/${b.dataset.rep}`, { action: b.dataset.a }); toast("Hecho."); await refreshMe(); route(); } catch (e) { toast(e.message); }
    });
    const f = $("#addmod", root);
    if (f) f.onsubmit = async ev => {
      ev.preventDefault();
      try { await post("/api/mod/moderators", { username: f.u.value, on: true }); toast("Sumada al equipo."); route(); } catch (e) { toast(e.message); }
    };
  }];
};

async function notifSheet() {
  const ns = await api("/api/notifications");
  sheet(`<h3 style="margin-top:0">Avisos</h3>${ns.length ? ns.map(n => `<div class="notif ${n.read ? "" : "new"}">
    ${n.link ? `<a href="${esc(n.link)}" data-close>${esc(n.body)}</a>` : n.loop_id ? `<a href="#/lazo/${n.loop_id}" data-close>${esc(n.body)}</a>` : esc(n.body)}<div class="small muted">${ago(n.created)}</div></div>`).join("") :
    `<div class="muted">Sin avisos.</div>`}`, (root, close) => $$("[data-close]", root).forEach(a => a.addEventListener("click", close)));
  await post("/api/notifications/read"); await refreshMe(); paintBadges();
}

// ----------------------------------------------------------------- router
async function refreshMe() {
  const prev = S.me && S.me.can_propose ? S.me.can_propose.ok : null;
  try { S.me = await api("/api/me"); } catch (e) { if (e.status === 401) S.me = null; return; }
  if (S.me && document.visibilityState === "visible") opened(); else appBadge(S.me && S.me.badge);
  // v0.12: al levantarse la restricción, un recuadro breve lo avisa
  if (prev === false && S.me && S.me.can_propose && S.me.can_propose.ok)
    flashBox("✓ Ya puedes proponer un nuevo par oferta-deseo.");
}
/* v0.12.14: Ayni está en uso: el número del ícono vuelve a cero.  En Android ese número lo
   pone el propio celular contando los avisos de Ayni que hay en la barra, así que también se
   retiran de la barra (se siguen viendo en la campanita). */
let openedAt = 0;
function opened() {
  appBadge(0);
  try {
    if (navigator.serviceWorker) navigator.serviceWorker.ready
      .then(r => r.getNotifications()).then(ns => ns.forEach(n => n.close())).catch(() => {});
  } catch {}
  if (Date.now() - openedAt > 20000) { openedAt = Date.now(); post("/api/opened").catch(() => {}); }
}
document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible" && S.me) opened(); });
/* v0.12: el número sobre el ícono de Ayni instalado (como en WhatsApp).  En 0 desaparece. */
function appBadge(n) {
  try {
    if (!("setAppBadge" in navigator)) return;
    n > 0 ? navigator.setAppBadge(n).catch(() => {}) : navigator.clearAppBadge().catch(() => {});
  } catch {}
}
/* Un recuadro que aparece unos segundos, lo justo para leerlo, y se va solo. */
function flashBox(text, ms = 5000) {
  const el = document.createElement("div");
  el.className = "flashbox"; el.setAttribute("role", "status"); el.textContent = text;
  document.body.appendChild(el);
  requestAnimationFrame(() => el.classList.add("on"));
  setTimeout(() => { el.classList.remove("on"); setTimeout(() => el.remove(), 400); }, ms);
}

function paintBadges() {
  const bell = $("#bell"); if (!bell || !S.me) return;
  bell.innerHTML = ICON.bell + (S.me.unread ? `<i class="badge">${S.me.unread}</i>` : "");
  const moto = $('.nav a[href="#/delivery"]');
  if (moto) { const b = $("i.badge", moto); if (b) b.remove(); if (S.me.delivery_badge) moto.insertAdjacentHTML("beforeend", `<i class="badge">${S.me.delivery_badge}</i>`); }
}

async function route() {
  clearInterval(S.tick); S.tick = null;
  $$(".sheet-bg").forEach(x => x.remove());      // al cambiar de pantalla se cierra cualquier hoja abierta
  if (S.cleanup) { S.cleanup(); S.cleanup = null; }
  if (!S.meta) {
    S.meta = await api("/api/meta");
    S.meta.categories.forEach(c => S.cats[c.key] = c);
  }
  const [, name = "feria", arg, arg2] = location.hash.split("/");
  if (name === "clave" || name === "correo") return PUBLIC[name](arg);      // v0.12: enlaces que llegan por correo
  if (!S.me) await refreshMe();
  if (!S.me) return V.auth();
  const view = name === "avisos" ? V.feria : (V[name] || V.feria);
  try {
    const [html, mount] = await view(arg, arg2);
    $("#app").onclick = null;              // cada vista instala su propio manejador de clics
    $("#app").innerHTML = html;
    $("#bell").onclick = notifSheet;
    $("#menu").onclick = openMenu;
    mount && mount($("#app"));
    if (!S.me.terms_accepted && !$(".termsgate")) termsGate();      // v0.12
    // una sola vez: ¿quieres avisos cuando la otra persona acepte?
    if (!S.pushTried && S.me.push_key && "Notification" in window && Notification.permission === "granted") { S.pushTried = true; enablePush(); }
    if (!S.me.notify_asked && !S.askedNotif && !S.firstRun) { S.askedNotif = true; setTimeout(() => notifSettings(true), 700); }
    if (name === "avisos") setTimeout(notifSheet, 50);      // v0.12.14: al tocar un aviso del celular
    // v0.13: la Guía de uso de cada entorno, una sola vez (al cambiar de entorno se cierra la anterior)
    if ($("#guiabox") && S.guiaRoute !== name) { S.guiaAfter = null; closeGuia(); }
    S.guiaRoute = name;
    if (S.me.terms_accepted && !arg) setTimeout(() => maybeGuia(name), 400);
    S.lastTodo = S.me.todo;
    window.scrollTo(0, 0);
  } catch (e) {
    if (e.status === 401) { S.me = null; return V.auth(); }
    toast(e.message);
  }
}

// Sondeo amable: cada 6 s actualiza avisos (y al instante cuando vuelves a la app
// o recuperas la conexión); si cambió algo de lo que estás viendo, refresca la vista.
let polling = false;
async function poll() {
  if (!S.me || document.hidden || polling) return;
  polling = true;
  try { await pollOnce(); } finally { polling = false; }
}
async function pollOnce() {
  const before = S.me.unread, pl = S.me.posible_last, al = S.me.agreed_last, ml = S.me.mod_last, dl = (S.me.alert_last || {}).id || 0;
  const sig = me => me ? [me.unread, me.msg_unread, me.delivery_badge, me.todo].join(",") : "";
  const sig0 = sig(S.me);
  await refreshMe(); paintBadges();
  if (S.me && sig(S.me) !== sig0) {
    // v0.12: si cambian los avisos, mensajes, deliveries o lazos, la vista abierta se actualiza sola
    // (sin recargar la página), salvo que estés escribiendo o tengas una hoja abierta.
    const v = location.hash.split("/")[1] || "feria";
    const typing = document.activeElement && /INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName);
    if (["mensajes", "delivery", "lazos", "lazo", "perfil"].includes(v) && !$(".sheet-bg") && !typing) route();
  }
  // v0.11: solo dos avisos suenan y vibran: posible lazo por aceptar, y lazo acordado
  if (S.me && S.me.agreed_last > al) alertEvent("acordado", "🎉 ¡Todas aceptaron! Tu lazo está acordado.");
  else if (S.me && S.me.posible_last > pl) alertEvent("posible", "🔔 Tienes un posible lazo por aceptar.");
  // v0.12: los mensajes de Moderación tienen su propio sonido
  if (S.me && S.me.mod_last > ml) alertEvent("mod", "📩 Tienes un mensaje de Moderación de Ayni.");
  // v0.12: delivery (te incluyeron, alguien tomó el pedido, o hay un pedido para ti): suena y vibra
  if (S.me && S.me.alert_last && S.me.alert_last.id > dl) {
    alertEvent("delivery", S.me.alert_last.body);
    if (location.hash.startsWith("#/delivery") && !$(".sheet-bg")) route();
  }
  // aviso del navegador, si la persona lo activó
  if (S.me && S.me.unread > before && S.me.notify_accept && "Notification" in window && Notification.permission === "granted")
    try { new Notification("Ayni", { body: `Tienes ${S.me.unread} aviso${S.me.unread > 1 ? "s" : ""} nuevo${S.me.unread > 1 ? "s" : ""}.`, icon: "/static/icon.svg" }); } catch {}
  const name = location.hash.split("/")[1] || "feria";
  if (S.me && S.me.todo !== S.lastTodo && (name === "feria" || name === "lazos") && !$(".sheet-bg")) route();
}
setInterval(poll, 6000);
document.addEventListener("visibilitychange", () => { if (!document.hidden) poll(); });
window.addEventListener("focus", poll);
window.addEventListener("online", poll);

// Cuenta regresiva de la próxima ronda
setInterval(async () => {
  const eta = $("#eta"); if (!eta || !S.meta) return;
  if (S.meta.next_round_in <= 0) { S.meta = { ...S.meta, ...(await api("/api/meta")) }; }
  S.meta.next_round_in = Math.max(0, S.meta.next_round_in - 1);
  const t = S.meta.next_round_in;
  eta.textContent = t <= 0 ? "Buscando lazos…" : `Próxima búsqueda de lazos en ${t > 90 ? Math.round(t / 60) + " min" : t + " s"}`;
}, 1000);

window.addEventListener("hashchange", route);
document.addEventListener("keydown", ev => { if (ev.key === "Escape") { const s = $$(".sheet-bg").pop(); if (s && !s.classList.contains("termsgate")) s.remove(); } });
if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
// v0.12: la pantalla de entrada (logo + flechas girando) se va cuando Ayni ya se dibujó
function hideSplash() {
  const sp = document.getElementById("splash"); if (!sp || sp.classList.contains("out")) return;
  sp.classList.add("out"); setTimeout(() => sp.remove(), 400);
}
setTimeout(hideSplash, 15000);          // por si la red falla: nunca se queda tapando la app
route().catch(() => {}).finally(hideSplash);
// v0.12: el QR de Ayni abre ayniapp.org/?instalar → se ofrece instalarla enseguida
if (new URLSearchParams(location.search).has("instalar")) {
  history.replaceState(null, "", "/" + location.hash);
  // en Android, Chrome tarda un poco en ofrecer su aviso de instalar: se espera un momento
  if (!isStandalone()) setTimeout(installSheet, INSTALL.evt || isIOS() ? 400 : 2500);
}

// ------------------------------------------------------------------ Minga
/* Minga: actividades colectivas que sostienen el sentido de comunidad.
   «Propuesta»: alguien convoca, cuenta el objetivo, el lugar, la hora, a quién
   le puede interesar y hasta cuándo apuntarse; quienes se apuntan comparten un
   chat grupal.  «Difusión»: se da a conocer una feria, un conversatorio, una
   fiesta… que ya existe.  En la tarjeta se ve el afiche tal cual. */
const MTYPE = { minga: "⛏️", feria: "🧺", charla: "🗣️", cultural: "🎭", fiesta: "🎉", deporte: "⚽", otro: "✨" };
const when = ts => new Date(ts * 1000).toLocaleString("es-EC", { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

function mcard(m) {
  const img = m.poster_thumb ? `<img src="${esc(m.poster_thumb)}" alt="Afiche de ${esc(m.title)}" loading="lazy">`
    : `${supremat(m.id * 7 + 3)}<span class="mtitle">${esc(m.title)}</span>`;
  return `<button type="button" class="mcard" data-m="${m.id}">
    <div class="mposter">${img}</div>
    <div class="mbody"><div class="small"><b>${MTYPE[m.type] || "✨"} ${esc(m.type_label)}</b> · ${esc(when(m.starts))}</div>
      <h4>${esc(m.title)}</h4>
      <div class="small muted">${m.online ? "💻 En línea" : `📍 ${esc(m.place)}`}</div>
      <div class="small mfoot"><span>${m.kind === "difusion" ? `difunde ${esc(m.author.name.split(" ")[0])}` : `${m.count} ${m.count === 1 ? "persona va" : "personas van"}`}</span>
        ${m.kind === "difusion" ? (m.mine ? `<span class="tag">La difundes</span>` : `<span class="tag grey">Difusión</span>`)
          : m.joined && !m.mine ? `<span class="tag green">Vas</span>` : m.mine ? `<span class="tag">La convocas</span>` : m.open ? `<span class="tag maizt">Apúntate</span>` : `<span class="tag grey">Plazo cerrado</span>`}</div></div>
  </button>`;
}

V.minga = async () => {
  const st = { offset: 0, done: false, loading: false, map: {}, q: "", category: "",
    endHtml: () => `<b>No hay más actividades por ahora</b>¿Se te ocurre una minga, una charla o una fiesta? Propónla.` };
  const body = `<section class="poster mingaposter"><i class="bar" aria-hidden="true"></i>
      <h2>Min<br><span>ga</span></h2>
      <p>Lo que hacemos juntas y juntos: mingas con pico y pala, ferias, conversatorios, música, fiestas, deporte. Propón una actividad o difunde una que ya existe.</p>
      <a class="btn maiz" href="#/proponer" style="text-decoration:none;display:inline-flex">Proponer o difundir</a>
    </section>
    <div class="mgrid" id="list"></div>
    <div id="more" class="endnote"></div>`;
  return [frame("Minga", body, "minga"), root => {
    const list = $("#list", root);
    const restart = feed(root, "/api/mingas", st, (items, fresh) => {
      if (fresh) list.innerHTML = items.length ? "" : `<div class="card empty" style="grid-column:1/-1"><div class="big">⛏️</div>
        <b>Todavía no hay actividades</b><div class="small">Sé quien convoque la primera.</div></div>`;
      // cada actividad una sola vez, aunque lleguen dos respuestas a la vez
      const seen = new Set($$("[data-m]", list).map(x => x.dataset.m));
      list.insertAdjacentHTML("beforeend", items.filter(m => !seen.has(String(m.id))).map(mcard).join(""));
    }, () => {});
    root.onclick = ev => {
      const c = ev.target.closest("[data-m]");
      if (c && st.map[c.dataset.m]) mingaSheet(st.map[c.dataset.m]);
    };
    restart();
  }];
};

function mingaSheet(m0) {
  sheet(`<div id="mz"></div>`, async (root, close) => {
    const draw = async () => {
      const m = await api(`/api/mingas/${m0.id}`);
      const q = m.lat != null ? `${m.lat},${m.lng}` : `${m.place}, Quito`;
      $("#mz", root).innerHTML = `
        ${m.poster ? `<button type="button" class="mfull" data-photo="${esc(m.poster)}" aria-label="Ver afiche completo"><img src="${esc(m.poster)}" alt="Afiche de ${esc(m.title)}"></button>`
          : `<div class="fimg">${supremat(m.id * 7 + 3)}</div>`}
        <div class="small" style="margin-top:12px"><span class="mkind ${m.kind} inline">${m.kind === "propuesta" ? "Propuesta" : "Difusión"}</span> ${MTYPE[m.type] || "✨"} ${esc(m.type_label)}</div>
        <h3>${esc(m.title)}</h3>
        <p><b>Objetivo.</b> ${esc(m.objective)}</p>
        <div class="mfacts">
          <div>📅 <b>${esc(when(m.starts))}</b></div>
          ${m.online ? `<div>💻 <b>En línea</b>${m.link ? ` · <a href="${esc(m.link)}" target="_blank" rel="noopener">entrar a la reunión ↗</a>`
              : m.has_link ? ` · <span class="muted">el enlace lo ven quienes se apuntan</span>` : ""}</div>`
            : `<div>📍 ${esc(m.place)} · <a href="https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(q)}" target="_blank" rel="noopener">ver en el mapa</a></div>`}
          ${m.audience ? `<div>👥 Para: ${esc(m.audience)}</div>` : ""}
          ${m.kind === "difusion" ? `<div>📣 Difunde <a href="#/persona/${m.author.id}">${esc(m.author.name)}</a>. La organiza otra persona o colectivo: los detalles están en el afiche.</div>`
            : `<div>⏳ ${m.open ? `Puedes apuntarte hasta el ${esc(when(m.join_until))}` : "Ya se cerró el plazo para apuntarse"}</div>
          <div>🙋 ${m.count} ${m.count === 1 ? "persona va" : "personas van"} · convoca <a href="#/persona/${m.author.id}">${esc(m.author.name)}</a></div>`}
        </div>
        ${m.members ? `<div style="margin-top:8px">${m.members.map(x => `<span class="chip">${esc(x.id === S.me.id ? "Tú" : x.name)}</span>`).join("")}</div>` : ""}
        <div class="btns">
          ${m.can_chat ? `<button class="btn" id="chat">Abrir chat grupal</button>` : ""}
          ${!m.mine && !m.joined && m.open ? `<button class="btn" id="join">Me apunto</button>` : ""}
          ${!m.mine && m.joined ? `<button class="btn ghost" id="leave">Ya no voy</button>` : ""}
          ${m.mine ? `<button class="btn soft" id="edit">✏️ Editar</button><button class="btn ghost" id="del">Retirar actividad</button>` : ""}
        </div>
        ${!m.mine ? `<button type="button" class="linkbtn" id="rep">Reportar esta actividad</button>` : ""}`;
      bindPhotos(root);
      const on = (id, fn) => { const b = $(id, root); if (b) b.onclick = fn; };
      on("#join", async () => { try { await post(`/api/mingas/${m.id}/join`); toast("¡Te apuntaste! Ya puedes entrar al chat grupal."); draw(); } catch (e) { toast(e.message); } });
      on("#leave", async () => { try { await api(`/api/mingas/${m.id}/join`, { method: "DELETE" }); draw(); } catch (e) { toast(e.message); } });
      on("#del", async () => { if (!confirm("¿Retirar esta actividad? Avisaremos a quienes se apuntaron.")) return;
        try { await api(`/api/mingas/${m.id}`, { method: "DELETE" }); close(); route(); } catch (e) { toast(e.message); } });
      on("#chat", () => mingaChat(m));
      on("#edit", () => { close(); location.hash = `#/proponer/${m.id}`; });
      on("#rep", () => { close(); reportSheet("minga", m.id); });
    };
    try { await draw(); } catch (e) { toast(e.message); close(); }
  });
}

function mingaChat(m) {
  sheet(`<h3>${esc(m.title)}</h3>
    <p class="small muted">Chat grupal de quienes se apuntaron. Organicen qué lleva cada quien, cómo llegar, a qué hora. Lo ven todas las personas del grupo: cuida tus datos personales.</p>
    <div class="chat" id="chat"></div>
    <form id="gf" class="chatbar"><input name="body" placeholder="Escribe al grupo…" maxlength="1000" autocomplete="off"><button class="btn">Enviar</button></form>`, (root) => {
    const chat = $("#chat", root);
    let sig = "";
    const load = async () => {
      if (!document.body.contains(root)) { clearInterval(timer); return; }
      const ms = await api(`/api/mingas/${m.id}/messages`);
      const now = ms.length + ":" + (ms.length ? ms[ms.length - 1].id : 0);
      if (now === sig) return;
      sig = now;
      chat.innerHTML = ms.length ? ms.map(x => `<div class="msg ${x.user_id === S.me.id ? "me" : ""}"><small>${esc(x.user_id === S.me.id ? "Tú" : x.name)} · ${ago(x.created)}${
        x.user_id === S.me.id ? "" : ` <button type="button" class="flag" data-report="minga" aria-label="Reportar">⚑</button>`}</small>${esc(x.body)}</div>`).join("")
        : `<div class="small muted">Rompe el hielo: saluda y cuenta qué puedes llevar.</div>`;
      chat.scrollTop = chat.scrollHeight;
    };
    const timer = setInterval(load, 4000);
    load();
    chat.onclick = ev => { const b = ev.target.closest("[data-report]"); if (b) reportSheet("minga", m.id); };
    $("#gf", root).onsubmit = async ev => {
      ev.preventDefault(); const inp = ev.target.body; const body = inp.value.trim(); if (!body) return;
      inp.value = ""; try { await post(`/api/mingas/${m.id}/messages`, { body }); load(); } catch (e) { toast(e.message); }
    };
  });
}

V.proponer = async (editId) => {
  if (S.me.banned) return [frame("Minga", `<div class="card attn"><h3>Por ahora no puedes proponer</h3><p>${esc(S.me.ban_message)}</p></div>`, "minga"), () => {}];
  const st = { kind: "propuesta", type: "minga", file: null, lat: null, lng: null };
  const TYPES = { minga: "Minga", feria: "Feria", charla: "Charla o conversatorio", cultural: "Cultura", fiesta: "Fiesta", deporte: "Deporte", otro: "Otro" };
  const pad = n => String(n).padStart(2, "0");
  const local = d => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
  const inWeek = new Date(Date.now() + 7 * 86400e3); inWeek.setHours(10, 0, 0, 0);
  const deadline = new Date(inWeek.getTime() - 86400e3); deadline.setHours(20, 0, 0, 0);
  // v0.12: al editar, el formulario llega lleno con lo que ya se publicó
  let ed = null;
  if (editId) {
    try { ed = await api(`/api/mingas/${editId}`); } catch { ed = null; }
    if (!ed || !ed.mine) return [frame("Minga", `<div class="card attn"><h3>No puedes editar esta actividad</h3><p>Solo quien la publicó puede corregirla.</p><a href="#/minga">← Minga</a></div>`, "minga"), () => {}];
    Object.assign(st, { kind: ed.kind, type: ed.type, lat: ed.lat, lng: ed.lng, online: ed.online, keepPoster: !!ed.poster });
  }
  const body = `<a href="#/minga" class="small">← Minga</a>
    ${ed ? `<h3 style="margin:10px 0 0">Editar ${ed.kind === "propuesta" ? "propuesta" : "difusión"}</h3>
      <p class="small muted">Corrige lo que haga falta. Si cambias la fecha, el lugar o el enlace, se avisa a quienes se apuntaron.</p>`
    : `<div class="seg" style="margin-top:8px"><button type="button" data-k="propuesta">Propongo</button><button type="button" data-k="difusion">Difundo</button></div>`}
    <p class="small muted" id="kh"></p>
    <form id="nf">
      <label>¿Qué tipo de actividad?</label>
      <div class="pickchips">${Object.entries(TYPES).map(([k, v]) => `<button type="button" data-t="${k}">${MTYPE[k]} ${esc(v)}</button>`).join("")}</div>
      <label for="ti">Nombre</label><input id="ti" maxlength="90" required placeholder="Minga de huerto en La Floresta">
      <label for="ob">Objetivo de la reunión</label><textarea id="ob" maxlength="800" required placeholder="Qué vamos a hacer y para qué. Ej.: preparar las camas de cultivo y sembrar habas para el huerto comunitario."></textarea>
      <label>¿Dónde?</label>
      <div class="seg" id="wseg"><button type="button" data-w="lugar">📍 En un lugar</button><button type="button" data-w="online">💻 En línea</button></div>
      <div id="wlugar"><label for="pl">Lugar</label><input id="pl" maxlength="160" placeholder="Dirección o lugar conocido">
      <div class="pickchips" style="margin-top:8px">${PLACES.slice(0, 6).map(p => `<button type="button" data-pl="${esc(p)}">${esc(p)}</button>`).join("")}
        <button type="button" id="geo">📍 Donde estoy</button></div></div>
      <div id="wonline" hidden><label for="lk">Enlace de la reunión <span class="muted">(opcional)</span></label>
        <input id="lk" type="url" maxlength="300" inputmode="url" placeholder="https://meet.jit.si/minga-huerto">
        <div class="hint" id="lkh"></div></div>
      <div class="row"><div class="grow"><label for="sa">Fecha y hora</label><input id="sa" type="datetime-local" value="${local(inWeek)}" required></div>
        <div class="grow" id="juw"><label for="ju">Apuntarse hasta</label><input id="ju" type="datetime-local" value="${local(deadline)}" required></div></div>
      <label for="au" id="aul">¿A qué personas les podría interesar?</label><input id="au" maxlength="240" placeholder="Gente con ganas de ensuciarse las manos, familias, estudiantes…">
      <label>Afiche o arte <span class="muted">(opcional, se muestra tal cual en la tarjeta)</span></label>
      <label class="posterpick" id="pp">${ed && ed.poster ? `<img src="${esc(ed.poster_thumb || ed.poster)}" alt=""><span>Cambiar afiche</span>` : `<span>＋ Subir afiche</span>`}<input type="file" accept="image/*" hidden id="pf"></label>
      ${ed && ed.poster ? `<button type="button" class="linkbtn" id="rmposter">Quitar el afiche</button>` : ""}
      <div class="hint">El afiche pasa por el filtro de desnudos y se borra su ubicación GPS. El texto pasa por el filtro de palabras prohibidas.</div>
      <button class="btn block" style="margin-top:22px" id="go">${ed ? "Guardar cambios" : "Publicar en Minga"}</button>
    </form>`;
  return [frame("Minga", body, "minga"), root => {
    const sync = () => {
      $$("[data-k]", root).forEach(b => b.classList.toggle("on", b.dataset.k === st.kind));
      $$("[data-t]", root).forEach(b => b.classList.toggle("on", b.dataset.t === st.type));
      $("#kh", root).textContent = st.kind === "propuesta"
        ? "Convocas tú: quienes se apunten antes del plazo entran a un chat grupal para organizarse."
        : "Das a conocer algo que organiza otra persona o colectivo (una feria, un concierto, un conversatorio). No tiene lista ni chat grupal: tú solo lo difundes.";
      $("#aul", root).innerHTML = st.kind === "propuesta" ? "¿A qué personas les podría interesar?" : `¿A quién le podría interesar? <span class="muted">(opcional)</span>`;
      $("#juw", root).hidden = st.kind !== "propuesta";          // la difusión no tiene lista ni chat
      $("#ju", root).required = st.kind === "propuesta";
      // v0.12: en línea → no hay lugar ni mapa; el enlace es opcional
      $$("[data-w]", root).forEach(b => b.classList.toggle("on", (b.dataset.w === "online") === !!st.online));
      $("#wlugar", root).hidden = !!st.online;
      $("#wonline", root).hidden = !st.online;
      $("#lkh", root).textContent = st.kind === "propuesta"
        ? "Solo lo ven quienes se apunten. Si aún no lo tienes, compártelo después en el chat grupal."
        : "Lo ve cualquier persona en el cartel de la actividad.";
    };
    $$("[data-w]", root).forEach(b => b.onclick = () => { st.online = b.dataset.w === "online"; sync(); });
    if (ed) {      // llenar el formulario con lo publicado
      $("#ti", root).value = ed.title; $("#ob", root).value = ed.objective; $("#au", root).value = ed.audience || "";
      if (!ed.online) $("#pl", root).value = ed.place;
      $("#lk", root).value = ed.link || "";
      $("#sa", root).value = local(new Date(ed.starts * 1000));
      $("#ju", root).value = local(new Date(ed.join_until * 1000));
      const rp = $("#rmposter", root);
      if (rp) rp.onclick = () => { st.keepPoster = false; st.file = null; rp.remove();
        $("#pp", root).innerHTML = `<span>＋ Subir afiche</span><input type="file" accept="image/*" hidden id="pf">`; $("#pf", root).onchange = onPick; };
    }
    $$("[data-k]", root).forEach(b => b.onclick = () => { st.kind = b.dataset.k; sync(); });
    $$("[data-t]", root).forEach(b => b.onclick = () => { st.type = b.dataset.t; sync(); });
    $$("[data-pl]", root).forEach(b => b.onclick = () => { $("#pl", root).value = b.dataset.pl + ", Quito"; st.lat = st.lng = null; });
    $("#pl", root).oninput = () => { st.lat = st.lng = null; };
    $("#geo", root).onclick = () => navigator.geolocation ? navigator.geolocation.getCurrentPosition(p => {
      st.lat = +p.coords.latitude.toFixed(5); st.lng = +p.coords.longitude.toFixed(5);
      if (!$("#pl", root).value) $("#pl", root).value = "Punto marcado en el mapa";
      toast("Ubicación agregada.");
    }, () => toast("No se pudo obtener la ubicación.")) : toast("Tu navegador no comparte ubicación.");
    const onPick = ev => {
      st.file = ev.target.files[0] || null;
      $("#pp", root).innerHTML = (st.file ? `<img src="${URL.createObjectURL(st.file)}" alt=""><span>Cambiar afiche</span>` : `<span>＋ Subir afiche</span>`)
        + `<input type="file" accept="image/*" hidden id="pf">`;
      $("#pf", root).onchange = onPick;
    };
    $("#pf", root).onchange = onPick;
    $("#nf", root).onsubmit = async ev => {
      ev.preventDefault();
      const fd = new FormData();
      if (!st.online && $("#pl", root).value.trim().length < 3) return toast("Escribe el lugar, o marca que es en línea.");
      if (st.sending) return;                    // evita publicar dos veces con un doble toque
      const sa = new Date($("#sa", root).value).getTime() / 1000;
      const ju = st.kind === "propuesta" ? new Date($("#ju", root).value).getTime() / 1000 : sa;
      if (!sa || !ju) return toast("Revisa la fecha y el plazo.");
      if (ju > sa) return toast("El plazo para apuntarse debe cerrar antes de la actividad.");
      st.sending = true;
      Object.entries({ kind: st.kind, type: st.type, title: $("#ti", root).value, objective: $("#ob", root).value,
        place: st.online ? "" : $("#pl", root).value, audience: $("#au", root).value, starts: sa, join_until: ju,
        online: st.online ? "1" : "0", link: st.online ? $("#lk", root).value.trim() : "" }).forEach(([k, v]) => fd.append(k, v));
      if (st.lat != null && !st.online) { fd.append("lat", st.lat); fd.append("lng", st.lng); }
      if (ed && !st.keepPoster && !st.file) fd.append("remove_poster", "1");
      const label = ed ? "Guardar cambios" : "Publicar en Minga";
      const go = $("#go", root); go.disabled = true; go.textContent = ed ? "Guardando…" : "Publicando…";
      try {
        if (st.file) fd.append("poster", await compressImage(st.file, 1800), "afiche.jpg");
        const m = await postForm(ed ? `/api/mingas/${ed.id}/edit` : "/api/mingas", fd);
        toast(ed ? "Cambios guardados." : m.kind === "propuesta" ? "Publicada. Cuando la gente se apunte, conversarán en el chat grupal." : "Difusión publicada en Minga.");
        location.hash = "#/minga";
      } catch (e) { toast(e.message); st.sending = false; go.disabled = false; go.textContent = label; }
    };
    sync();
  }];
};

// =================================================================== v0.6
/* Imagen de perfil: la foto si la persona la subió; si no, sus iniciales sobre
   un color.  Nunca un círculo vacío que diga «foto». */
function avx(id, name, avatar, cls = "") {
  return avatar ? `<img class="av ${cls}" src="${esc(avatar)}" alt="">` : `<div class="av ${cls}" style="background:${color(id)}">${initials(name)}</div>`;
}

/* Portada por defecto, «a lo Matisse»: campos de color y recortes de hojas con
   las paletas de «La alegría de vivir» y del gato con los peces rojos.  Sale
   del id de la persona: cada perfil tiene la suya y siempre la misma. */
function matisseCover(seed) {
  let x = (seed * 2654435761 + 977) >>> 0;
  const rnd = () => { x ^= x << 13; x ^= x >>> 17; x ^= x << 5; return ((x >>> 0) % 10000) / 10000; };
  const palettes = [
    ["#EC9BB0", "#F4C430", "#EE7F2D", "#7DB65A", "#6D3F8F", "#3B6FB6"],   // la alegría de vivir
    ["#2F8F4E", "#E8572A", "#1F3F98", "#EC9BB0", "#F6EBD9", "#F4C430"],   // el gato y los peces
  ];
  const P = palettes[Math.floor(rnd() * palettes.length)];
  const pick = () => P[Math.floor(rnd() * P.length)];
  const leaf = (cx, cy, s, rot, c) => {
    const pts = [];
    for (let i = 0; i <= 40; i++) {
      const t = i / 40 * 2 * Math.PI, r = 1 + 0.32 * Math.sin(5 * t);
      const px = Math.cos(t) * r * 0.45, py = Math.sin(t) * r, a = rot * Math.PI / 180;
      pts.push(`${(cx + s * (px * Math.cos(a) - py * Math.sin(a))).toFixed(1)},${(cy + s * (px * Math.sin(a) + py * Math.cos(a))).toFixed(1)}`);
    }
    return `<polygon points="${pts.join(" ")}" fill="${c}"/>`;
  };
  let out = `<rect width="900" height="360" fill="${P[0]}"/>`;
  out += `<path d="M0,${150 + rnd() * 80} C250,${40 + rnd() * 120} 520,${260 + rnd() * 80} 900,${90 + rnd() * 90} L900,360 L0,360 Z" fill="${P[1]}"/>`;
  out += `<path d="M0,${270 + rnd() * 40} C300,${200 + rnd() * 60} 600,${330} 900,${240 + rnd() * 50} L900,360 L0,360 Z" fill="${P[2]}"/>`;
  out += `<circle cx="${120 + rnd() * 660}" cy="${60 + rnd() * 80}" r="${36 + rnd() * 30}" fill="${P[5]}"/>`;
  for (let i = 0; i < 7; i++) out += leaf(40 + rnd() * 820, 60 + rnd() * 280, 40 + rnd() * 60, rnd() * 180, pick());
  return `<svg viewBox="0 0 900 360" preserveAspectRatio="xMidYMid slice" aria-hidden="true">${out}</svg>`;
}

/* Visor de historias (como en las redes): imágenes fijas que duran unos
   segundos; una barra delgada arriba muestra el tiempo que se consume.
   Tocar a la derecha avanza, a la izquierda retrocede. */
function stories(slides, { seconds = 6, onEnd, lockFirst = false, exitLabel = "" } = {}) {
  let i = 0, t0 = 0, raf = 0, paused = false, acc = 0;
  const bg = document.createElement("div");
  bg.className = "story-bg";
  bg.setAttribute("role", "dialog"); bg.setAttribute("aria-modal", "true");
  bg.innerHTML = `<div class="story">
      <div class="sbars">${slides.map(() => `<i><b></b></i>`).join("")}</div>
      <button class="sclose" aria-label="Cerrar">${exitLabel ? `<span class="sexit">${esc(exitLabel)}</span>` : "×"}</button>
      <div class="sbody"></div>
      <button class="snav prev" aria-label="Anterior"></button><button class="snav next" aria-label="Siguiente"></button>
    </div>`;
  document.body.appendChild(bg);
  const bars = $$(".sbars b", bg), body = $(".sbody", bg);
  const close = () => { cancelAnimationFrame(raf); bg.remove(); document.removeEventListener("keydown", key); onEnd && onEnd(); };
  const show = k => {
    if (k >= slides.length) return close();
    i = Math.max(0, k); acc = 0; t0 = performance.now();
    bars.forEach((b, j) => b.style.width = j < i ? "100%" : "0%");
    // v0.13 (Presentación): en la primera diapositiva no se puede pasar ni salir; desde la segunda, «Salir presentación»
    const locked = lockFirst && i === 0;
    $(".next", bg).disabled = locked; $(".sclose", bg).hidden = locked;
    const s = slides[i];
    body.innerHTML = `<img src="${esc(s.img)}" alt="" style="object-position:${s.pos || "center"}">${s.html ? `<div class="stext ${s.cls || ""}">${s.html}</div>` : ""}`;
  };
  const tick = now => {
    if (!paused) {
      const sec = slides[i].seconds || seconds;
      const p = Math.min(1, (acc + now - t0) / (sec * 1000));
      bars[i].style.width = (p * 100) + "%";
      if (p >= 1 && !slides[i].hold) show(i + 1);
    }
    if (document.body.contains(bg)) raf = requestAnimationFrame(tick);
  };
  const key = ev => { const locked = lockFirst && i === 0;
    if (ev.key === "ArrowRight" && !locked) show(i + 1); else if (ev.key === "ArrowLeft") show(i - 1); else if (ev.key === "Escape" && !locked) close(); };
  document.addEventListener("keydown", key);
  $(".sclose", bg).onclick = close;
  $(".prev", bg).onclick = () => show(i - 1);
  $(".next", bg).onclick = () => show(i + 1);
  // mantener presionado pausa (para leer con calma)
  // v0.13.1: la pausa se suelta SIEMPRE al levantar el dedo, aunque el toque se convierta en un
  // deslizamiento o salga de la imagen (antes la historia podía quedar congelada en la primera foto,
  // que no se puede saltar ni cerrar).  Y nunca dura más de 8 segundos.
  let pt = 0;
  const resume = () => { if (paused) { paused = false; t0 = performance.now(); } };
  body.addEventListener("pointerdown", () => { if (!paused) { paused = true; acc += performance.now() - t0; pt = performance.now(); } });
  ["pointerup", "pointercancel", "pointerleave", "lostpointercapture"].forEach(n => body.addEventListener(n, resume));
  window.addEventListener("pointerup", resume); window.addEventListener("blur", resume);
  bg.addEventListener("touchend", resume); bg.addEventListener("touchcancel", resume);
  const guard = setInterval(() => { if (!document.body.contains(bg)) return clearInterval(guard);
    if (paused && performance.now() - pt > 8000) resume(); }, 1000);
  show(0);
  raf = requestAnimationFrame(tick);
}

// ------------------------------------------------------------ presentación
/* v0.13: lo que antes se llamaba «Guía» ahora es la «Presentación» (historias).  La «Guía de uso»
   es el instructivo animado (static/guia): una vez en cada entorno y completo desde el menú. */
const GUIA = [
  ["diptico-2.jpg|50% 25%", "Ayni", "Ayni es la palabra kichwa para la reciprocidad: hoy por ti, mañana por mí. En esta feria, puedes recibir primero y dar después, o viceversa"],
  ["guia6.jpg|50% 20%", "Lo que sabes hacer vale", "Ayni es una feria sin dinero. Tu oficio, tu saber y tu tiempo son lo que circula."],
  ["guia2.jpg|50% 20%", "Ofrece y pide, en par", "Publica algo que ofreces junto con algo que deseas. Tu oferta entra a la Feria y tu deseo a «Se busca»."],
  ["guia3.jpg|50% 15%", "La red reparte en círculo", "Si varias personas quieren lo mismo, el algoritmo favorece el intercambio que tiende a disminuir el monopolio. Luego la red arma círculos: nadie necesita que la misma persona le devuelva."],
  ["guia1.jpg|50% 15%", "La palabra se cumple", "Cuando recibes, le dices tu código de 4 dígitos a quien te entregó. Al registrarlo, la red sabe que cumplió. La dignidad también es cumplir."],
  ["guia4.jpg|50% 30%", "Delivery: la red también se mueve", "Si lo que recibes está lejos, pide un delivery desde el botón Delivery. Alguien que ofrece entregas lo recoge y te lo lleva; ves cuándo lo recogió y a qué hora llega."],
  ["guia5.jpg|50% 25%", "Minga: volver a ser comunidad", "Propón mingas, ferias, conversatorios, fiestas. Quienes se apuntan se organizan en un chat grupal."],
  ["diptico-1.jpg|50% 20%", "Dejar de ser máquinas", "Tu trabajo no es tu cadena: es tu manera de existir con otras personas. Aquí florecemos juntas y juntos."],
];
function presentation(onEnd) {
  stories(GUIA.map(([im, t, b]) => ({ img: "/static/arte/" + im.split("|")[0], pos: im.split("|")[1], html: `<h3>${esc(t)}</h3><p>${esc(b)}</p>` })),
    { seconds: 7, lockFirst: true, exitLabel: "Salir presentación", onEnd });
}

/* v0.13: «Guía de uso» por entorno.  Se abre sola la primera vez que la persona entra a cada
   entorno (una sola vez), encima del contenido pero sin tapar la barra de abajo, con sus botones
   para retroceder, pausar y avanzar, y una × para cerrarla. */
const GUIA_CH = { feria: "Feria", pedidos: "Se busca", minga: "Minga", delivery: "Delivery", publicar: "+", lazos: "Lazos", perfil: "Yo" };
const guiaSeen = ch => { try { return localStorage.getItem("ayni_guia_" + ch) === "1"; } catch { return true; } };
const guiaMark = ch => { try { localStorage.setItem("ayni_guia_" + ch, "1"); } catch {} };
function closeGuia() { const g = $("#guiabox"); if (g) { g.remove(); const cb = S.guiaAfter; S.guiaAfter = null; cb && cb(); } }
function openGuia(ch, after) {
  closeGuia();
  guiaMark(ch);
  S.guiaAfter = after || null;
  const box = document.createElement("div");
  box.id = "guiabox"; box.className = "guiabox";
  box.setAttribute("role", "dialog"); box.setAttribute("aria-label", "Guía de uso");
  box.innerHTML = `<iframe src="/static/guia/index.html?ch=${encodeURIComponent(ch)}&embed=1" title="Guía de uso: ${esc(ch === "+" ? "Publicar" : ch)}"></iframe>`;
  document.body.appendChild(box);
}
addEventListener("message", ev => {
  if (ev.origin !== location.origin || !ev.data || !ev.data.ayniGuia) return;
  closeGuia();
});
function maybeGuia(name) {
  const ch = GUIA_CH[name || "feria"];
  if (!ch || guiaSeen(ch) || $(".story-bg") || $(".termsgate") || S.firstRunGuide) return;
  openGuia(ch);
}

// ---------------------------------------------------------- menú lateral
function openMenu() {
  const me = S.me;
  // v0.13: «Nuevo» junto a la Guía de uso y al juego, solo la primera vez que se abre el menú
  let fresh = false;
  try { fresh = localStorage.getItem("ayni_menu_new_013") !== "1"; localStorage.setItem("ayni_menu_new_013", "1"); } catch {}
  const item = (href, icon, label, extra = "") => `<a href="${href}" class="mitem" ${extra}>${icon}<span>${label}</span></a>`;
  const bg = sheet(`<div class="mhead">${avx(me.id, me.display_name, me.avatar, "big")}
      <div><b>${esc(me.display_name)}</b><div class="small muted">@${esc(me.username)}</div></div></div>
    <nav class="mlist">
      ${item("#/feria", ICON.feria, "Feria")}${item("#/pedidos", ICON.hand, "Se busca")}
      ${item("#/publicar", ICON.plus, "Dar y recibir")}${item("#/minga", ICON.minga, "Minga")}
      ${item("#/mensajes", ICON.chat, `Mensajes${me.msg_unread ? ` <i class="badge inl">${me.msg_unread}</i>` : ""}`, me.msg_unread ? 'data-hot="1"' : "")}
      ${item("#/delivery", ICON.moto, `Delivery${me.delivery_badge ? ` <i class="badge inl">${me.delivery_badge}</i>` : ""}`, me.delivery_badge ? 'data-hot="1"' : "")}
      ${item("#/lazos", ICON.loop, `Lazos${me.todo ? ` <i class="badge inl">${me.todo}</i>` : ""}`, me.todo ? 'data-hot="1"' : "")}${item("#/historial", ICON.hist, "Historial")}${item("#/perfil", ICON.me, "Yo")}
      ${item("#/comunidad", ICON.bond, "La red")}
      <a class="mitem" href="/static/juego/index.html">🍌<span>Juega${fresh ? `<sup class="newtag">Nuevo</sup>` : ""}</span></a>
      ${me.has_permanent ? item("#/guardados", "🔁", `Deseos guardados${me.reserved ? ` <i class="badge inl">${me.reserved}</i>` : ""}`) : ""}
      ${me.is_mod ? item("#/moderacion", "🛡️", "Moderación") : ""}
      <hr>
      <a class="mitem" href="/static/guia/index.html">${ICON.play}<span>Guía de uso${fresh ? `<sup class="newtag">Nuevo</sup>` : ""}</span></a>
      <button type="button" class="mitem" id="mg">🎞️<span>Presentación</span></button>
      <button type="button" class="mitem" id="mac">${ICON.cat}<span>Acerca de Ayni</span></button>
      ${item("#/mejorar", "🛠️", "Mejoremos Ayni juntos")}
      ${item("#/terminos", "📜", "Privacidad y términos")}
      ${isStandalone() ? "" : `<button type="button" class="mitem" data-install>📲<span>Instalar Ayni en el celular</span></button>`}
      <button type="button" class="mitem" id="mn">${ICON.bell}<span>Avisos y correo</span></button>
      <hr>
      <button type="button" class="mitem" id="mo">${ICON.out}<span>Salir</span></button>
    </nav>`, (root, close) => {
    $$("a.mitem, .mhead a", root).forEach(a => a.addEventListener("click", close));
    $("#mg", root).onclick = () => { close(); presentation(); };
    $("#mac", root).onclick = () => { close(); rioOpen(); acerca(); };
    const ib = $("[data-install]", root); if (ib) ib.addEventListener("click", close);
    $("#mn", root).onclick = () => { close(); notifSettings(false); };
    $("#mo", root).onclick = async () => { close(); await post("/api/logout"); S.me = null; location.hash = "#/"; route(); };
  });
  bg.classList.add("drawer");
}

// ------------------------------------------------------------- avisos
/* Se pregunta una vez: ¿quieres que te avisemos cuando la otra persona acepte
   un intercambio?  En la app, y si quieres también por correo. */
function notifSettings(first) {
  const me = S.me;
  sheet(`<h3 style="margin-top:0">${first ? "¿Te avisamos?" : "Avisos y correo"}</h3>
    <p class="small">Cuando la red te proponga un intercambio, las otras personas tienen dos días para aceptarlo. ¿Quieres que te avisemos cuando acepten?</p>
    <label class="check"><input type="checkbox" id="na" ${me.notify_accept ? "checked" : ""}> Sí, avísame dentro de la app</label>
    ${"Notification" in window ? `<div class="card" style="margin-top:10px"><b>Avisos en el celular</b>
      <p class="small" style="margin:4px 0 8px">La pantalla se enciende, suena y vibra cuando hay un posible lazo por aceptar, cuando los usuarios aceptan los posibles lazos y cuando se notifican los deliveries.</p>
      ${Notification.permission === "granted" ? `<div class="small">✓ Activados en este celular.</div>` : `<button type="button" class="btn soft" id="nb">Activar avisos en este celular</button>`}
      <div class="hint" id="nbh"></div></div>` : ""}
    ${first ? "" : `<div id="mailslot" style="margin-top:10px">${emailCard()}</div>`}
    <div class="btns">${first ? `<button class="btn ghost" id="no">Ahora no</button>` : ""}<button class="btn" id="ok">Guardar</button></div>`, (root, close) => {
    const slot = $("#mailslot", root);
    const paintMail = () => { slot.innerHTML = emailCard(); bindEmailCard(slot, paintMail); };
    if (slot) bindEmailCard(slot, paintMail);
    const nb = $("#nb", root);
    if (nb) nb.onclick = async () => {
      try { await Notification.requestPermission(); } catch {}
      if (Notification.permission !== "granted") { $("#nbh", root).innerHTML = location.protocol === "https:" || location.hostname === "localhost"
        ? "No se activaron: el navegador los bloqueó. Puedes permitirlos desde el candado junto a la dirección (Permisos → Notificaciones)."
        : "No se pueden activar aquí: los navegadores solo permiten avisos en direcciones seguras (https). Se podrán activar cuando Ayni esté publicada con su dominio."; return; }
      const ok = await enablePush();
      nb.remove(); $("#nbh", root).textContent = ok ? "✓ Activados. Te avisaremos aunque Ayni esté cerrada."
        : "✓ Activados mientras Ayni esté abierta. (Para avisos con la app cerrada hace falta que Ayni esté publicada con https.)";
    };
    // provisional (v0.11): sin aviso por correo
    const save = async (accept) => {
      try {
        S.me = await api("/api/me/notifications", { method: "PATCH", body: { notify_accept: accept, notify_email: false } });
        close(); toast(accept ? "Listo: te avisaremos." : "Guardado.");
      } catch (e) { toast(e.message); }
    };
    $("#ok", root).onclick = () => save($("#na", root).checked);
    const no = $("#no", root);
    if (no) no.onclick = () => save(true);
  });
}

// ----------------------------------------------------- perfil «red social»
function rateBlock(p) {
  if (!p.promised) return `<div class="rate"><b>Sin promesas todavía</b><span class="small muted">Cuando acepte su primer intercambio, aquí se verá cómo cumple.</span></div>`;
  const pct = x => Math.round(x * 100) + " %";
  const n = p.promised, c = p.fulfilled;
  const state = c === n - 1 ? ["green", "En la dinámica y al día: solo le falta su promesa en curso."]
    : c === n ? ["grey", "No debe nada, pero ahora mismo no tiene un intercambio en curso."]
    : ["red", `Le faltan ${n - 1 - c} entrega${n - 1 - c > 1 ? "s" : ""} además de la promesa en curso.`];
  return `<div class="rate"><div class="row between"><b>${c} de ${n} ofertas cumplidas</b><span class="tag ${state[0]}">${pct(p.rate)}</span></div>
    <div class="ratebar"><i style="width:${100 * p.rate}%"></i><u style="left:${100 * p.optimal}%" title="tasa óptima"></u></div>
    <div class="small">${state[1]}</div></div>`;
}

function profileHead(p, own) {
  const name = p.name || p.display_name;
  const has = (p.stories || []).length;
  return `<section class="social">
    <div class="cover" id="cover">${p.cover ? `<img src="${esc(p.cover)}" alt="" draggable="false" style="object-position:50% ${p.cover_pos ?? 50}%">` : matisseCover(p.id)}
      ${own ? `<div class="coverbtns">${p.cover ? `<button type="button" class="coverbtn" id="movecover">↕ Mover portada</button>` : ""}
        <label class="coverbtn">Cambiar portada<input type="file" accept="image/*" hidden id="upcover"></label></div>` : ""}</div>
    <div class="idrow">
      <div class="avwrap"><button type="button" class="avring ${has ? "has" : ""}" id="avbtn" aria-label="${has ? "Ver lo que hace" : "Foto de perfil"}">${avx(p.id, name, p.avatar, "huge")}</button>
        ${own ? `<button type="button" class="avedit" id="avedit" aria-label="Cambiar foto de perfil" title="Cambiar foto de perfil">📷</button>` : ""}</div>
      <div class="grow"><h2>${esc(name)}</h2>
        <div class="small muted">${esc(p.barrio ? p.barrio + ", " : "")}${esc(p.city || "")}</div></div>
      ${own ? `<button class="btn ghost small-btn" id="edit">Editar</button>`
        : `<button class="btn ${p.i_follow ? "ghost" : ""} small-btn" id="fol">${p.i_follow ? "Siguiendo" : "Seguir"}</button>`}
    </div>
    <div class="counts">
      <button type="button" data-fl="followers"><b>${p.followers}</b>seguidores</button>
      <button type="button" data-fl="following"><b>${p.following}</b>seguidos</button>
      <span><b>${p.fulfilled}</b>ofertas cumplidas</span>
      <span><b>${p.rating ?? "—"}</b>${p.rating ? stars(p.rating) : "sin reseñas"}</span>
    </div>
    ${p.interests ? `<div class="chips">${p.interests.split(",").map(t => t.trim()).filter(Boolean).map(t => `<span class="chip">${esc(t)}</span>`).join("")}</div>` : ""}
    ${p.skills ? `<p class="small" style="margin:8px 0 0"><b>Sabe de:</b> ${esc(p.skills)}</p>` : ""}
    ${has || own ? `<div class="whatido"><div class="small muted">${own ? "Lo que haces/ofreces: hasta 3 imágenes que se ven como historias al tocar tu foto" : "Lo que hace/ofrece"}</div>
      <div class="strip">${(p.stories || []).map(s => `<button type="button" class="sthumb" data-story="${s.id}"><img src="${esc(s.thumb)}" alt="">${own ? `<i data-delstory="${s.id}" aria-label="Quitar">×</i><i class="sedit" data-capstory="${s.id}" aria-label="Editar el texto">✎</i>` : ""}</button>`).join("")}
      ${own && has < 3 ? `<label class="sthumb add">＋<input type="file" accept="image/*" hidden id="upstory"></label>` : ""}</div>
      ${own && !has ? `<div class="hint">Muestra lo que haces más que lo que eres: tú en la bici, dando una charla, en el huerto, el afiche de tu asesoría jurídica… Así la gente sabe qué puedes ofrecer y qué podría gustarte.</div>` : ""}</div>` : ""}
  </section>`;
}

function bindProfileHead(root, p, own) {
  const name = p.name || p.display_name;
  const av = $("#avbtn", root);
  av.onclick = () => (p.stories || []).length
    ? stories(p.stories.map(s => ({ img: s.url, html: s.caption ? `<p>${esc(s.caption)}</p>` : "" })), { seconds: 5 })
    : own ? avatarSheet() : null;
  $$("[data-story]", root).forEach(b => b.onclick = ev => {
    if (ev.target.dataset.delstory || ev.target.dataset.capstory) return;
    const k = p.stories.findIndex(s => s.id === +b.dataset.story);
    stories(p.stories.slice(k).map(s => ({ img: s.url, html: s.caption ? `<p>${esc(s.caption)}</p>` : "" })), { seconds: 5 });
  });
  $$("[data-fl]", root).forEach(b => b.onclick = async () => {
    const ls = await api(`/api/people/${p.id}/follows?kind=${b.dataset.fl}`);
    sheet(`<h3 style="margin-top:0">${b.dataset.fl === "followers" ? "Seguidores" : "Seguidos"} de ${esc(name)}</h3>
      ${ls.length ? ls.map(u => `<a class="list-item" href="#/persona/${u.id}">${avx(u.id, u.name, u.avatar)}<div class="grow"><b>${esc(u.name)}</b>
        <div class="small muted">${esc(u.place || "")}</div></div></a>`).join("") : `<div class="muted small">Nadie todavía.</div>`}`,
      (r, close) => $$("a", r).forEach(a => a.addEventListener("click", close)));
  });
  const fol = $("#fol", root);
  if (fol) fol.onclick = async () => {
    try {
      await api(`/api/people/${p.id}/follow`, { method: p.i_follow ? "DELETE" : "POST" });
      if (p.i_follow) return route();
      // v0.12: por defecto se avisan sus ofertas; se pregunta si está de acuerdo
      sheet(`<h3 style="margin-top:0">Ahora sigues a ${esc(name)}</h3>
        <p>Desde ahora te avisaremos cada vez que ${esc(name)} ofrezca algo nuevo. ¿Estás de acuerdo?</p>
        <div class="btns"><button class="btn ghost" id="no">No, no me avises</button><button class="btn" id="si">Sí, avísame</button></div>`, (r2, close) => {
        $("#si", r2).onclick = () => { close(); route(); };
        $("#no", r2).onclick = async () => { await post(`/api/people/${p.id}/follow`, { notify: false }); close(); toast("Listo: no te avisaremos de sus ofertas."); route(); };
      });
    } catch (e) { toast(e.message); }
  };
  if (!own) return;
  // v0.12: mover la portada para centrarla (arrastrar arriba o abajo, como en Facebook)
  const mv = $("#movecover", root);
  if (mv) mv.onclick = () => {
    const cv = $("#cover", root), img = $("img", cv);
    let pos = +(p.cover_pos ?? 50), y0 = null, p0 = pos;
    cv.classList.add("moving");
    mv.outerHTML = `<span class="coverhint">Arrastra la imagen</span><button type="button" class="coverbtn" id="savecover">Guardar</button>`;
    // v0.12.15: los botones de la portada (Guardar, Cambiar portada) no inician el arrastre;
    // antes el arrastre «capturaba» el toque y el clic de Guardar nunca llegaba al botón
    // la imagen no se «arrastra» como archivo (eso cancelaba el movimiento)
    img.draggable = false; img.addEventListener("dragstart", e => e.preventDefault());
    const down = ev => { if (ev.target.closest(".coverbtns")) return; ev.preventDefault(); y0 = ev.clientY; p0 = pos; cv.setPointerCapture(ev.pointerId); };
    const move = ev => { if (y0 == null) return; pos = Math.max(0, Math.min(100, p0 - (ev.clientY - y0) * 100 / cv.clientHeight)); img.style.objectPosition = `50% ${pos}%`; };
    const up = () => { y0 = null; };
    cv.addEventListener("pointerdown", down); cv.addEventListener("pointermove", move);
    // soltar en cualquier lugar (o perder el toque) termina el arrastre
    ["pointerup", "pointercancel", "lostpointercapture"].forEach(k => cv.addEventListener(k, up));
    addEventListener("pointerup", up);
    $("#savecover", root).onclick = async ev => {
      ev.stopPropagation();
      const b = ev.currentTarget; b.disabled = true; b.textContent = "Guardando…";
      try { S.me = await api("/api/me", { method: "PATCH", body: { cover_pos: Math.round(pos) } }); p.cover_pos = S.me.cover_pos; toast("Portada guardada en su nueva posición."); route(); }
      catch (e) { toast(e.message); b.disabled = false; b.textContent = "Guardar"; }
    };
  };
  const ae = $("#avedit", root);
  if (ae) ae.onclick = () => avatarSheet();
  const up = async (url, file, extra = {}) => {
    const fd = new FormData();
    fd.append("image", await compressImage(file, 1600), "img.jpg");
    Object.entries(extra).forEach(([k, v]) => fd.append(k, v));
    try { await postForm(url, fd); await refreshMe(); route(); } catch (e) { toast(e.message); }
  };
  const uc = $("#upcover", root);
  if (uc) uc.onchange = async () => {
    const f = uc.files[0]; if (!f) return;
    // v0.12.15: se ve de inmediato y se avisa que sube (antes parecía que no pasaba nada)
    const cv = $("#cover", root), lab = uc.closest(".coverbtn");
    cv.querySelectorAll("img,svg").forEach(x => x.remove());
    cv.insertAdjacentHTML("afterbegin", `<img src="${URL.createObjectURL(f)}" alt="" style="object-position:50% 50%">`);
    if (lab) { lab.classList.add("busy"); lab.firstChild.textContent = "Subiendo…"; }
    toast("Subiendo tu portada…");
    await up("/api/me/image/cover", f);
    uc.value = "";
  };
  const us = $("#upstory", root);
  if (us) us.onchange = () => {
    const f = us.files[0]; if (!f) return;
    sheet(`<h3 style="margin-top:0">Lo que haces</h3><img src="${URL.createObjectURL(f)}" alt="" style="width:100%;max-height:50vh;object-fit:contain">
      <label for="cap">Una línea <span class="muted">(opcional)</span></label><input id="cap" maxlength="140" placeholder="Dando el taller de serigrafía en Casa Palenque">
      <div class="btns"><button class="btn" id="ok">Subir</button></div>`, (r, close) => {
      $("#ok", r).onclick = () => { close(); up("/api/me/stories", f, { caption: $("#cap", r).value }); };
    });
  };
  // v0.12: cambiar el texto de una imagen sin volver a subirla
  $$("[data-capstory]", root).forEach(x => x.onclick = ev => {
    ev.stopPropagation();
    const s = p.stories.find(y => y.id === +x.dataset.capstory); if (!s) return;
    sheet(`<h3 style="margin-top:0">Editar el texto</h3><img src="${esc(s.url)}" alt="" style="width:100%;max-height:45vh;object-fit:contain">
      <label for="cap">Una línea <span class="muted">(opcional)</span></label><input id="cap" maxlength="140" value="${esc(s.caption || "")}" placeholder="Dando el taller de serigrafía en Casa Palenque">
      <div class="btns"><button class="btn" id="ok">Guardar</button></div>`, (r, close) => {
      const inp = $("#cap", r); inp.focus(); inp.setSelectionRange(inp.value.length, inp.value.length);
      $("#ok", r).onclick = async () => {
        try { await api(`/api/me/stories/${s.id}`, { method: "PATCH", body: { caption: inp.value } });
          close(); toast("Texto guardado."); route(); } catch (e) { toast(e.message); }
      };
    });
  });
  $$("[data-delstory]", root).forEach(x => x.onclick = async ev => {
    ev.stopPropagation();
    if (!confirm("¿Quitar esta imagen?")) return;
    await api(`/api/me/stories/${x.dataset.delstory}`, { method: "DELETE" }); route();
  });
}

function avatarSheet() {
  const me = S.me;
  sheet(`<h3 style="margin-top:0">Tu foto de perfil</h3>
    <p class="small muted">Es opcional. Si no subes una, se muestran tus iniciales.</p>
    <div class="row" style="gap:14px">${avx(me.id, me.display_name, me.avatar, "huge")}
      <div class="grow"><label class="btn soft" style="display:inline-flex">Elegir foto<input type="file" accept="image/*" hidden id="fa"></label>
      ${me.avatar ? `<button type="button" class="linkbtn" id="ra">Quitar la foto</button>` : ""}</div></div>
    ${me.cover ? `<button type="button" class="linkbtn" id="rc">Volver a la portada de colores</button>` : ""}`, (r, close) => {
    $("#fa", r).onchange = async ev => {
      const f = ev.target.files[0]; if (!f) return;
      const fd = new FormData(); fd.append("image", await compressImage(f, 900), "a.jpg");
      try { S.me = await postForm("/api/me/image/avatar", fd); close(); route(); } catch (e) { toast(e.message); }
    };
    const ra = $("#ra", r);
    if (ra) ra.onclick = async () => { S.me = await api("/api/me/image/avatar", { method: "DELETE" }); close(); route(); };
    const rc = $("#rc", r);
    if (rc) rc.onclick = async () => { S.me = await api("/api/me/image/cover", { method: "DELETE" }); close(); route(); };
  });
}

// ------------------------------------------------------------- acerca de

// v0.10: «Acerca de Ayni» se ve como la guía (diapositivas tipo historias): un párrafo
// del texto del autor por imagen; la última lleva los enlaces y no avanza sola.
const ACERCA_TXT = [
  "Qué tal si circula aquello para lo que cada persona es buena haciendo; si, tus creaciones, conocimiento, aquello que haces como una forma de estar en el mundo, lo que construyes, lo que siembras, lo que tejes, tu sazón, aquello con lo que te sientes útil y que crees firmemente que puede servir a los demás, circula. Y circula de manera que cada persona pueda, en una buena medida, examinar la potencia de su ser a través de lo que puede dar, y a la vez satisfacer sus necesidades y deseos de objetos y servicios; todo esto sin necesidad de usar el dinero.",
  "Ayni busca posibilitar este tipo de experiencia donde el trabajo no es una mercancía, ni un medio de instrumentalizar las capacidades humanas para que funcione la máquina de producción capitalista. No, el fin de la existencia no es producir hasta la muerte, hasta extinguir la vida en la tierra, como si fuéramos herramientas alienadas del propio trabajo y de la propia vida. Un tipo de producción inmoral que intencionalmente favorece a unos pocos que naturalizan la desigualdad extrema, en una sociedad que está diseñada para glorificar la acumulación obscena de capital.",
  "Ayni es una invitación a recuperar nuestra humanidad, reconociendo nuestra potencia humana en lo colectivo; un esfuerzo para posibilitar incidir en la manera en cómo vivimos, permitiéndonos experimentar con modos de vida que se alejen de la instrumentalización del ser humano para enriquecer a unos pocos.",
  "Ayni está diseñada para gestionar las capacidades humanas de manera que cada intercambio de bienes o servicios se realice solo si beneficia a la totalidad de la comunidad. Aquí, 'beneficio' significa que cada usuario tiene la posibilidad de saciar ciertos deseos, mientras brinda aquello que le da sentido a parte de su día a día, permitiendo que la mayoría de usuarios tengan una capacidad similar de acceso a bienes y servicios. Es decir, cada intercambio tiende a disminuir el monopolio al acceso de bienes y servicios (tal como se puede verificar en el siguiente enlace).",
];
const ACERCA_LINKS = [
  ["Algorítmo usado para disminuir monopolio", "https://github.com/Juan-Villacres/TFM-ABM-Barter-Society"],
  ["A los jóvenes de Kropotkin", "https://share.google/VejUTDLjDu1xbLAPu"],
];
const ACERCA_IMG = ["diptico-1.jpg|50% 20%", "guia6.jpg|50% 20%", "guia5.jpg|50% 25%", "yo.jpg|50% 30%"];
/* v0.12: mientras se lee «Acerca de Ayni» suena un río.  Suena seguido de una diapositiva
   a otra (no vuelve a empezar al avanzar o retroceder), se repite sin costura, entra
   suave en unos 2 s y se apaga suave al cerrar.  El botón 🔊/🔇 lo silencia y Ayni
   recuerda la elección en este dispositivo.  Se usa Web Audio para que el bucle no
   tenga ese pequeño silencio que deja <audio loop>. */
const RIO = { ctx: null, buf: null, src: null, gain: null, url: "/static/sonido/rio.mp3" };
const rioMuted = () => { try { return localStorage.getItem("ayni-rio") === "0"; } catch { return false; } };
const rioSetMuted = m => { try { localStorage.setItem("ayni-rio", m ? "0" : "1"); } catch {} };
function rioOpen() {
  // el contexto de audio se crea dentro del toque, para que el celular deje sonar
  const AC = window.AudioContext || window.webkitAudioContext;
  if (!AC) return null;
  if (!RIO.ctx) RIO.ctx = new AC();
  if (RIO.ctx.state === "suspended") RIO.ctx.resume().catch(() => {});
  return RIO.ctx;
}
async function rioPlay() {
  const ctx = rioOpen(); if (!ctx || RIO.src) return;
  try {
    if (!RIO.buf) RIO.buf = await ctx.decodeAudioData(await (await fetch(RIO.url)).arrayBuffer());
  } catch { return; }
  if (RIO.src || !$(".story-bg.acerca")) return;          // se cerró mientras cargaba
  const g = ctx.createGain(); g.gain.setValueAtTime(0, ctx.currentTime);
  g.gain.linearRampToValueAtTime(0.55, ctx.currentTime + 2);          // entra suave
  const src = ctx.createBufferSource(); src.buffer = RIO.buf; src.loop = true;
  src.connect(g).connect(ctx.destination); src.start();
  RIO.src = src; RIO.gain = g;
}
function rioStop(sec = 1) {
  const { ctx, src, gain } = RIO; if (!src) return;
  RIO.src = RIO.gain = null;
  const t = ctx.currentTime;
  gain.gain.cancelScheduledValues(t); gain.gain.setValueAtTime(gain.gain.value, t);
  gain.gain.linearRampToValueAtTime(0, t + sec);            // se apaga suave
  try { src.stop(t + sec + 0.05); } catch {}
}
function acerca(onEnd) {
  const last = ACERCA_TXT.length - 1;
  const done = () => { rioStop(); onEnd && onEnd(); };
  stories(ACERCA_TXT.map((p, n) => ({
    img: "/static/arte/" + ACERCA_IMG[n].split("|")[0], pos: ACERCA_IMG[n].split("|")[1], cls: n === last ? "slong slast" : "slong",
    seconds: Math.max(12, Math.round(p.split(/\s+/).length / 3.2)),   // lo que toma leerlo con calma
    hold: n === last,
    html: `${n === 0 ? "<h3>Acerca de Ayni</h3>" : ""}<p>${esc(p)}</p>${n === last ? `<div class="slinks">${ACERCA_LINKS.map(([t, u]) =>
      `<a href="${u}" target="_blank" rel="noopener" title="${u}">${esc(t)} ↗</a>`).join("")}
      <button type="button" class="sback" data-sback>← Regresar a Ayni</button></div>` : ""}`,
  })), { onEnd: done });
  const bg = $$(".story-bg").pop(); if (!bg) return;
  bg.classList.add("acerca");
  // v0.13.2: la última diapositiva tiene «Regresar a Ayni», que cierra la historia
  bg.addEventListener("click", ev => { if (ev.target.closest("[data-sback]")) { ev.stopPropagation(); const x = $(".sclose", bg); if (x) x.click(); } });
  const btn = document.createElement("button");
  btn.type = "button"; btn.className = "ssound";
  const paint = () => { const m = rioMuted();
    btn.textContent = m ? "🔇" : "🔊"; btn.setAttribute("aria-label", m ? "Activar el sonido del río" : "Silenciar el río");
    btn.setAttribute("aria-pressed", String(m)); };
  btn.onclick = ev => { ev.stopPropagation(); const m = !rioMuted(); rioSetMuted(m); paint(); m ? rioStop(0.4) : rioPlay(); };
  $(".story", bg).appendChild(btn); paint();
  if (!rioMuted()) {
    rioPlay();
    // si el celular no dejó sonar (se abrió sin un toque), suena con el primer toque
    bg.addEventListener("pointerdown", () => { if (!rioMuted()) { rioOpen(); rioPlay(); } }, { once: true });
  }
}
/* v0.13.2: «Acerca de Ayni» ya no tiene página propia: se corre la historia (con el río) encima
   de donde estés y, al terminar o salir, sigues ahí.  #/acerca (enlaces viejos) abre la Feria y
   la historia encima. */
V.acerca = async () => {
  setTimeout(() => acerca(), 50);
  history.replaceState(null, "", "#/feria");
  return V.feria();
};

// --------------------------------------------- histograma de la capacidad
/* Histograma anónimo de la capacidad de trueque (como en el artículo):
   cuántas personas hay en cada franja, sin nombres. */
function histogram(caps) {
  // v0.9: una barra por persona, de menor a mayor, sin números, sobre una línea de base
  if (caps.length < 2) return `<div class="small muted">El dibujo aparece cuando la red tiene al menos 2 personas.</div>`;
  const v = [...caps].sort((a, b) => a - b), top = Math.max(...v, 0.001);
  const W = 320, H = 130, n = v.length, gap = n > 60 ? 0.5 : 2, bw = W / n;
  const bars = v.map((c, k) => {
    const h = Math.max(2, (H - 12) * Math.max(c, 0) / top);
    return `<rect x="${k * bw + gap / 2}" y="${H - 6 - h}" width="${Math.max(0.6, bw - gap)}" height="${h}" fill="var(--rojo)"/>`;
  }).join("");
  return `<svg class="hist" viewBox="0 0 ${W} ${H}" role="img" aria-label="Capacidad de trueque de cada persona">
    ${bars}<line x1="0" x2="${W}" y1="${H - 6}" y2="${H - 6}" stroke="currentColor" stroke-width="1.5"/></svg>`;
}


// ----------------------------------------------------------------- mensajes
/* Un solo lugar para conversar: cada intercambio (con quien das o recibes),
   cada minga a la que te apuntaste, y mensajes directos con alguien de la red. */
V.mensajes = async () => {
  const box = await api("/api/inbox");
  const icon = t => t.type === "minga" ? (t.poster ? `<img class="av" src="${esc(t.poster)}" alt="">` : `<div class="av" style="background:var(--verde)">⛏️</div>`)
    : t.type === "moderacion" ? `<div class="av" style="background:#1F3F98;color:#fff">🛡️</div>`
    : t.type === "envio" ? `<div class="av" style="background:var(--maiz)">🛵</div>`
    : avx(t.with.id, t.with.name, t.with.avatar);
  const label = { lazo: "Intercambio", minga: "Minga", persona: "Directo", moderacion: "Moderación", envio: "Delivery" };
  const body = box.length ? `<div class="card">${box.map((t, k) => `<button type="button" class="list-item thread" data-k="${k}">
      ${icon(t)}<div class="grow"><div class="row between"><b>${esc(t.title)}</b><span class="small muted">${t.when ? ago(t.when) : ""}</span></div>
      <div class="small muted"><span class="tag ${t.type === "minga" ? "maizt" : t.type === "lazo" ? "" : "grey"}">${label[t.type]}</span> ${esc(t.subtitle)}</div>
      <div class="small ${t.unread ? "" : "muted"}">${esc((t.last || "Sin mensajes todavía").slice(0, 90))}</div></div>
      ${t.unread ? `<i class="badge">${t.unread}</i>` : ""}</button>`).join("")}</div>`
    : `<div class="card empty"><div class="big">💬</div><b>Aún no tienes conversaciones</b>
      <div class="small">Aparecen cuando acuerdas un intercambio, te apuntas a una minga o le escribes a alguien desde su perfil.</div></div>`;
  return [frame("Mensajes", body, ""), root => {
    $$(".thread", root).forEach(b => b.onclick = () => {
      const t = box[+b.dataset.k];
      const after = () => setTimeout(route, 300);
      if (t.type === "lazo") chatSheet(t.id, t.with.name, false);
      else if (t.type === "minga") mingaChat({ id: t.id, title: t.title });
      else if (t.type === "moderacion") modChatSheet();
      else if (t.type === "envio") deliveryChatSheet(t.id);
      else dmSheet(t.with);
      const bg = $$(".sheet-bg").pop();
      if (bg) new MutationObserver((_, ob) => { if (!document.body.contains(bg)) { ob.disconnect(); after(); } }).observe(document.body, { childList: true });
    });
  }];
};

function dmSheet(u) {
  sheet(`<h3>${esc(u.name)}</h3>
    <p class="small muted">Mensaje directo. Para acordar un intercambio usa el chat de cada lazo; aquí pueden conversar de lo que quieran, con respeto.</p>
    <div class="chat" id="chat"></div>
    <form id="df" class="chatbar"><input name="body" placeholder="Escribe un mensaje…" maxlength="1000" autocomplete="off"><button class="btn">Enviar</button></form>`, (root) => {
    const chat = $("#chat", root);
    let sig = "";
    const load = async () => {
      if (!document.body.contains(root)) { clearInterval(timer); return; }
      let ms;
      try { ms = await api(`/api/people/${u.id}/messages`); } catch (e) { chat.innerHTML = `<div class="warn">${esc(e.message)}</div>`; clearInterval(timer); $("#df", root).hidden = true; return; }
      const now = ms.length + ":" + (ms.length ? ms[ms.length - 1].id : 0);
      if (now === sig) return;
      sig = now;
      chat.innerHTML = ms.length ? ms.map(x => `<div class="msg ${x.mine ? "me" : ""}"><small>${x.mine ? "Tú" : esc(x.name)} · ${ago(x.created)}${
        x.mine ? "" : ` <button type="button" class="flag" data-report="${x.id}" aria-label="Reportar">⚑</button>`}</small>${esc(x.body)}</div>`).join("")
        : `<div class="small muted">Escribe el primer mensaje.</div>`;
      chat.scrollTop = chat.scrollHeight;
    };
    const timer = setInterval(load, 4000);
    load();
    chat.onclick = ev => { const b = ev.target.closest("[data-report]"); if (b) reportSheet("dm", +b.dataset.report); };
    $("#df", root).onsubmit = async ev => {
      ev.preventDefault(); const inp = ev.target.body; const body = inp.value.trim(); if (!body) return;
      inp.value = ""; try { await post(`/api/people/${u.id}/messages`, { body }); load(); } catch (e) { toast(e.message); }
    };
  });
}


// ----------------------------------------------------------------- historial
/* Lo cumplido no se pierde: cada intercambio registrado con código (dando,
   recibiendo, llevando o recibiendo un delivery) queda aquí. */
V.historial = async () => {
  const h = await api("/api/history");
  const KIND = { dar: ["Diste", "green"], recibir: ["Recibiste", ""], llevar: ["Llevaste", "maizt"], delivery: ["Te llevaron", "grey"] };
  const fecha = ts => new Date(ts * 1000).toLocaleDateString("es-EC", { day: "numeric", month: "short", year: "numeric" });
  const body = h.length ? `<div class="card hist">${h.map(x => `<div class="hrow">
      <div class="hwhen">${fecha(x.when)}</div>
      <div class="grow"><span class="tag ${KIND[x.type][1]}">${KIND[x.type][0]}</span> <b>${esc(x.title)}</b>
        <div class="small muted">${x.type === "dar" ? "a" : x.type === "recibir" ? "de" : x.type === "llevar" ? "para" : "por"}
          <a href="#/persona/${x.with.id}">${esc(x.with.name)}</a>${x.want ? " · " + esc(x.want) : ""}${x.stars ? " · " + stars(x.stars) : ""}</div>
        ${x.type === "llevar" ? (x.stars ? (x.comment ? `<div class="small about-text">«${esc(x.comment)}»</div>` : "") : `<div class="small muted">Aún sin calificar.</div>`) : ""}
        ${x.type === "delivery" && x.can_review ? reviewBlock("delivery", x.delivery_id, x.my_review, `Califica el servicio de delivery de ${x.with.name}`) : ""}</div>
    </div>`).join("")}</div>`
    : `<div class="card empty"><div class="big">📜</div><b>Todavía no hay intercambios cumplidos</b>
       <div class="small">Cuando registres un código de entrega (o te registren el tuyo), quedará aquí.</div></div>`;
  return [frame("Historial", body, ""), () => {}];
};

// ----------------------------------------------------------------- delivery
/* Como en las apps de reparto, pero entre vecinas: quien pide ve en qué va su
   pedido y a qué hora llega; quien reparte ve los pedidos cerca y los toma.
   El tiempo sale de las calles de Quito (OpenStreetMap, sin servicios de pago)
   y, si quien maneja da su estimado, es el promedio de ambos. */
const DSTEPS = [["buscando", "Buscando"], ["asignado", "En camino a recoger"], ["recogido", "Recogido"], ["entregado", "Entregado"], ["cumplido", "Cumplido"]];
const hhmm = ts => new Date(ts * 1000).toLocaleTimeString("es-EC", { hour: "2-digit", minute: "2-digit" });

function dRoute(d, full = true) {
  return `<div class="droute">
    <div class="dstop"><i class="dot a"></i><div><b>${esc(full && d.pickup_addr ? d.pickup_addr : d.pickup_barrio)}</b>
      ${full && d.pickup_addr ? `<div class="small">${esc(d.pickup_barrio)}</div>` : ""}${full && d.pickup_ref ? `<div class="small muted">${esc(d.pickup_ref)}</div>` : ""}
      <div class="small muted">${d.edge_id ? `Recoger donde ${esc(d.origin.name)}` : "Recoger"}</div></div></div>
    <div class="dstop"><i class="dot b"></i><div><b>${esc(full && d.drop_addr ? d.drop_addr : d.drop_barrio)}</b>
      ${full && d.drop_addr ? `<div class="small">${esc(d.drop_barrio)}</div>` : ""}${full && d.drop_ref ? `<div class="small muted">${esc(d.drop_ref)}</div>` : ""}
      <div class="small muted">${d.edge_id ? `Entregar a ${esc(d.dest.name)}` : `Pedido de ${esc(d.requester.name)}`}</div></div></div>
  </div>`;
}

function dTime(d) {
  if (d.status === "recogido" && d.arrives) {
    const m = Math.max(1, Math.round((d.arrives - Date.now() / 1000) / 60));
    return `<div class="dclock"><b>${m}</b><span>min<br>llega aprox. ${hhmm(d.arrives)}</span></div>`;
  }
  if (["entregado", "cumplido"].includes(d.status)) return `<div class="dclock done"><b>✓</b><span>${d.status === "cumplido" ? "cumplido" : "entregado"}<br>${d.delivered ? hhmm(d.delivered) : ""}</span></div>`;
  if (d.status === "asignado" && d.arrives) {
    const m = Math.max(1, Math.round((d.arrives - Date.now() / 1000) / 60));
    return `<div class="dclock"><b>${m}</b><span>min<br>${d.at_pickup ? `recoge ~${hhmm(d.at_pickup)} · ` : ""}entrega ~${hhmm(d.arrives)}</span></div>`;
  }
  if (d.eta_min) return `<div class="dclock"><b>${d.eta_min}</b><span>min de viaje<br>${d.courier_min ? "ruta + estimado de quien maneja" : "desde la recogida"}</span></div>`;
  return `<div class="dclock"><b>—</b><span>sin estimado</span></div>`;
}

function dSteps(d) {
  if (d.status === "cancelado") return `<div class="small muted">Cancelado</div>`;
  const k = DSTEPS.findIndex(x => x[0] === d.status);
  return `<ol class="dsteps">${DSTEPS.map(([key, label], i) => `<li class="${i < k ? "past" : i === k ? "now" : ""}"><span>${label}</span></li>`).join("")}</ol>`;
}

function dCard(d) {
  const actions = [];
  if (d.role === "repartidor") {
    if (d.nav_url) actions.push(`<a class="btn big navbtn" href="${esc(d.nav_url)}" target="_blank" rel="noopener">🧭 Navegar con Google Maps
      <small>${d.status === "asignado" ? "Recoger y luego entregar" : "Hasta la entrega"}</small></a>`);
    if (d.status === "asignado") actions.push(`<button class="btn big" data-act="picked" data-id="${d.id}">📦 Recogí</button>`);
    if (d.status === "recogido") actions.push(`<button class="btn big" data-act="delivered" data-id="${d.id}">✅ Entregué</button>`);
    if (d.status === "entregado") actions.push(`<button class="btn big" data-act="code" data-id="${d.id}">Registrar el código del delivery</button>`,
      `<button class="linkbtn" data-act="claim" data-id="${d.id}">No me dieron el código</button>`);
    if (["asignado", "recogido"].includes(d.status)) actions.push(`<button class="btn soft" data-act="estimate" data-id="${d.id}">${d.courier_min ? `Tu estimado: ${Math.round(d.courier_min)} min · cambiar` : "Dar mi estimado de tiempo"}</button>`);
    if (d.status === "asignado") actions.push(`<button class="btn ghost" data-act="release" data-id="${d.id}">Ya no puedo llevarlo</button>`);
  } else if (["buscando", "asignado"].includes(d.status) && d.role !== "disponible" && d.can_cancel) {
    actions.push(`<button class="btn ghost" data-act="cancel" data-id="${d.id}">Cancelar el pedido</button>`);
  }
  // v0.12: chat grupal (quien pide, quien entrega y quien recibe la encomienda)
  if (d.chat) actions.push(`<button class="btn soft" data-dchat="${d.id}">💬 Chat del delivery${d.chat.unread ? ` <i class="badge">${d.chat.unread}</i>` : ""}</button>`);
  if (d.role === "disponible") actions.push(d.ready ? `<button class="btn big" data-act="accept" data-id="${d.id}">Tomar este delivery</button>`
    : `<button class="btn big" disabled>Tiene prioridad otra persona</button><div class="small muted" style="flex-basis:100%">Si nadie lo toma antes, podrás tomarlo a las ${hhmm(d.ready_at)}.</div>`);
  // coordinar la entrega por mensaje (quien pide ↔ quien reparte)
  if (!["cumplido", "cancelado"].includes(d.status) && d.role !== "repartidor")
    (d.contacts || []).forEach(p => actions.push(`<button class="btn soft msgbtn" data-msg="${p.id}" data-name="${esc(p.name)}">💬 Mensaje a ${esc(p.name)}${p.unread ? `<i class="badge" aria-label="${p.unread} sin leer">${p.unread}</i>` : ""}</button>`));
  const live = !["cumplido", "cancelado"].includes(d.status);
  const face = p => p.photo ? `<img class="av" src="${esc(p.photo)}" alt="Foto de ${esc(p.name)}">` : avx(p.id, p.name, null);
  // quien reparte ve a todas las personas que siguen su recorrido: foto, nombre (perfil), papel y mensaje
  const watchers = d.role === "repartidor" && (d.parties || []).length ? `<div class="watchers"><div class="small muted">Siguen tu recorrido</div>
    ${d.parties.map(p => `<div class="watcher">${face(p)}<div class="grow"><a href="#/persona/${p.id}"><b>${esc(p.name)}</b></a>
        <div class="small">${p.labels.map(esc).join(" · ")}</div></div>
        ${live && !p.me ? `<button class="btn soft small-btn msgbtn" data-msg="${p.id}" data-name="${esc(p.name)}">💬 Mensaje${p.unread ? `<i class="badge" aria-label="${p.unread} sin leer">${p.unread}</i>` : ""}</button>` : ""}</div>`).join("")}</div>` : "";
  // v0.12: quien reparte sabe si quien entrega y quien recibe la encomienda están en Ayni
  const ia = d.in_ayni || {};
  const inAyni = ["repartidor", "disponible"].includes(d.role) && live ? `<div class="inayni small ${ia.sender && ia.receiver ? "" : "warn"}">${
    ia.sender && ia.receiver ? "✓ <b>Quien entrega y quien recibe la encomienda están en Ayni.</b> Pueden seguir tu recorrido y escribirte."
    : ia.sender ? "⚠️ <b>Solo quien entrega la encomienda está en Ayni.</b> Quien la recibe no está en Ayni: coordinar la entrega puede ser más difícil. Quien pidió el delivery es responsable de avisarle."
    : ia.receiver ? "⚠️ <b>Solo quien recibe la encomienda está en Ayni.</b> Quien la entrega no está en Ayni: coordinar la recogida puede ser más difícil. Quien pidió el delivery es responsable de avisarle."
    : "⚠️ <b>Ni quien entrega ni quien recibe la encomienda están en Ayni.</b> Coordinar puede ser más difícil: quien pidió el delivery es responsable de avisarles para que estén pendientes de tu llegada."}</div>` : "";
  // las demás personas ven quién entrega y quién recibe la encomienda
  const who = d.role !== "repartidor" && d.role !== "disponible" && (d.sender || d.receiver) ? `<div class="watchers">
    ${[["Entrega la encomienda", d.sender], ["Recibe la encomienda", d.receiver]].filter(x => x[1]).map(([lab, p]) => `<div class="watcher">${face(p)}
      <div class="grow"><div class="small muted">${lab}</div><a href="#/persona/${p.id}"><b>${p.me ? "Tú" : esc(p.name)}</b></a></div></div>`).join("")}</div>` : "";
  return `<article class="card dcard ${d.status}">
    <div class="row between"><span class="tag ${d.status === "cumplido" ? "green" : d.status === "buscando" ? "maizt" : ""}">${esc((DSTEPS.find(x => x[0] === d.status) || ["", d.status])[1])}</span>
      <span class="small muted">${d.route_km ? d.route_km + " km · " : ""}${esc(d.franja || "")}</span></div>
    ${d.for_me ? `<div class="tag maizt">Te eligieron a ti</div>` : d.in_zone ? `<div class="tag">En tu zona</div>` : ""}
    <h3 class="ditem">${esc(d.item)}</h3>
    ${d.pickup_lat != null ? `<div class="osm dmap" data-dmap="${d.id}"></div>` : ""}
    <div class="dgrid">${dRoute(d, d.role !== "disponible")}${dTime(d)}</div>
    ${d.role === "disponible" ? `<div class="small muted">La dirección exacta y la referencia se ven al tomar el pedido.</div>` : ""}
    ${dSteps(d)}
    ${d.courier && d.role !== "repartidor" ? `<div class="courierid">${d.courier.photo ? `<img src="${esc(d.courier.photo)}" alt="Foto de ${esc(d.courier.name)}">` : avx(d.courier.id, d.courier.name, null)}
      <div><div class="small muted">${d.i_requested ? "Lleva tu pedido" : "Lleva el pedido"}</div><b><a href="#/persona/${d.courier.id}">${esc(d.courier.name)}</a></b>
        ${d.courier.plate ? `<div class="plate">${esc(d.courier.plate)}</div>` : ""}${d.courier.rating ? `<div class="small">${stars(d.courier.rating)} ${d.courier.rating} <span class="muted">(${d.courier.rating_n} delivery${d.courier.rating_n > 1 ? "s" : ""})</span></div>` : `<div class="small muted">Aún sin calificaciones como repartidor</div>`}</div></div>` : ""}
    ${inAyni}${who}${watchers}
    ${d.note ? `<div class="small muted">Nota: ${esc(d.note)}</div>` : ""}
    ${d.code ? `<div class="codebox"><span>Tu código del delivery: dáselo a ${esc(d.courier ? d.courier.name : "quien lleve tu pedido")} cuando te entregue</span><b>${esc(d.code)}</b></div>`
      : d.code_hint ? `<div class="small attn-text">${esc(d.code_hint)}</div>` : ""}
    ${d.role === "recibe" && d.status === "entregado" && d.edge_id ? `<div class="small attn-text">Dale tu código de recepción a ${esc(d.origin.name)} (lo ves en Lazos).</div>` : ""}
    ${d.can_review ? reviewBlock("delivery", d.id, d.my_review, `Califica el servicio de delivery de ${d.courier ? d.courier.name : ""}`) : ""}
    ${d.role === "repartidor" ? `<div class="revseen small">${d.review ? `<b>Calificación de ${esc(d.requester.name)}:</b> ${stars(d.review.rating)}
        ${d.review.comment ? `<div class="about-text">«${esc(d.review.comment)}»</div>` : ""}` : `<span class="muted">${esc(d.requester.name)} aún no califica este delivery.</span>`}</div>` : ""}
    ${actions.length ? `<div class="btns dbtns">${actions.join("")}</div>` : ""}
  </article>`;
}

V.delivery = async (tabName) => {
  await refreshMe();                // v0.12: los números de «Pedir» y «Repartir»
  let D = await api("/api/deliveries");
  if (tabName === "repartir" && !D.courier) {       // ofrecer entregas es una oferta: va al formulario
    S.prefill = { mode: "repartir" };
    return V.publicar();
  }
  const tab = tabName === "repartir" ? "repartir" : tabName === "involucrado" ? "involucrado" : "pedir";
  const render = D => tab === "involucrado" ? `
    <p class="small muted">Deliveries que pidió otra persona y en los que tú entregas o recibes la encomienda. Ves lo mismo que quien lo pidió: el mapa, los tiempos y a quien reparte.</p>
    ${D.involved.length ? D.involved.map(dCard).join("") : `<div class="card empty"><div class="big">📦</div><b>No estás en ninguna entrega ahora</b>
      <div class="small">Cuando alguien te incluya en un delivery (porque entregas o recibes la encomienda), aparecerá aquí.</div></div>`}`
    : tab === "pedir" ? `
    ${D.can_request.length ? `<h3 class="sec">Para tus intercambios acordados<small>Cosas que se pueden llevar</small></h3>
      ${D.can_request.map((c, k) => `<div class="card row between dreq">
        <div>${c.i_give ? `<b>Tú das «${esc(c.item)}» a ${esc(c.dest.name)}</b><div class="small muted">Pide un delivery para enviárselo.</div>`
                        : `<b>${esc(c.origin.name)} te da «${esc(c.item)}»</b><div class="small muted">Pide un delivery para recibirlo.</div>`}</div>
        <button class="btn" data-req="${k}">Pedir</button></div>`).join("")}` : ""}
    <h3 class="sec">Tus pedidos</h3>
    ${D.mine.length ? D.mine.map(dCard).join("") : `<div class="card empty"><div class="big">🛵</div><b>No tienes deliveries en curso</b>
      <div class="small">Pide uno con el botón «Pedir delivery»: marcas en el mapa dónde se recoge y dónde se entrega.</div></div>`}`
    : `${courierBox(D)}
    ${D.driving.length ? `<h3 class="sec">Tus viajes</h3>${D.driving.map(dCard).join("")}` : ""}
    <h3 class="sec">Pedidos disponibles<small>Toma uno; cuenta como una oferta tuya cumplida</small></h3>
    ${D.jobs.length ? D.jobs.map(dCard).join("") : `<div class="card empty"><div class="big">🗺️</div><b>No hay pedidos por ahora</b><div class="small">Te avisamos cuando aparezca uno.</div></div>`}`;
  const body = `
    <section class="dhero"><div class="dhero-t"><h2>Delivery</h2><p>De barrio a barrio, entre vecinas.${D.franja ? ` Ahora: ${esc(D.franja)}.` : ""}</p></div></section>
    <div class="dtabs3">
      <button type="button" class="dbtn pedir ${tab === "pedir" ? "on" : ""}" id="newd">${ICON.moto}<span>Pedir delivery</span>${S.me.delivery_counts.pedir ? `<i class="badge">${S.me.delivery_counts.pedir}</i>` : ""}</button>
      <a href="#/delivery/repartir" class="dbtn recoger ${tab === "repartir" ? "on" : ""}">📦<span>Ofrezco delivery y recoger</span>${S.me.delivery_counts.recoger ? `<i class="badge">${S.me.delivery_counts.recoger}</i>` : ""}</a>
      <a href="#/delivery/involucrado" class="dbtn invol ${tab === "involucrado" ? "on" : ""}">👥<span>Involucrado en una entrega</span>${S.me.delivery_counts.involucrado ? `<i class="badge">${S.me.delivery_counts.involucrado}</i>` : ""}</a></div>

    <div id="dlist">${render(D)}</div>`;
  return [frame("Delivery", body, "moto"), root => {
    const list = $("#dlist", root);
    const maps = () => $$("[data-dmap]", list).forEach(el => {
      const d = [...D.mine, ...D.involved, ...D.driving, ...D.jobs].find(x => x.id === +el.dataset.dmap);
      if (d && d.pickup_lat != null) osmMap(el, { fit: true, points: { a: [d.pickup_lat, d.pickup_lon], b: [d.drop_lat, d.drop_lon] } });
    });
    maps();
    // actualización silenciosa: solo si algo cambió, y sin volver a dibujar toda la pantalla
    let sig = JSON.stringify(D);
    S.tick = setInterval(async () => {
      if ($$(".sheet-bg").length || !location.hash.startsWith("#/delivery")) return;
      const D2 = await api("/api/deliveries").catch(() => null);
      if (!D2) return;
      const s2 = JSON.stringify(D2);
      if (s2 !== sig) { sig = s2; D = D2; list.innerHTML = render(D); maps(); }
    }, 15000);
    $$(".dtabs3 a", root).forEach(a => a.onclick = ev => { if (a.getAttribute("href") === location.hash) { ev.preventDefault(); route(); } });
    root.onclick = async ev => {
      if (ev.target.closest("#newd")) { S.prefill = { mode: "delivery" }; location.hash = "#/publicar"; return; }
      const r = ev.target.closest("[data-req]");
      if (r) { S.prefill = { mode: "delivery", edge: D.can_request[+r.dataset.req] }; location.hash = "#/publicar"; return; }
      const m = ev.target.closest("[data-msg]");
      if (m) return dmSheet({ id: +m.dataset.msg, name: m.dataset.name });
      const dc = ev.target.closest("[data-dchat]");
      if (dc) return deliveryChatSheet(+dc.dataset.dchat);
      const b = ev.target.closest("[data-act]");
      if (!b) return;
      const id = +b.dataset.id, act = b.dataset.act;
      try {
        if (act === "accept") return takeDelivery(id);
        if (act === "estimate") {
          return minutesSheet(false, async m => { await post(`/api/deliveries/${id}/estimate`, { minutes: m }); toast("Estimado guardado."); route(); });
        }
        if (act === "code") {
          return codeSheet(async code => {
            const r = await post(`/api/deliveries/${id}/code`, { code }); toast("Delivery cumplido. ¡Gracias!"); await refreshMe();
            if (r.renewed) renewedSheet(r.renewed); else route();
          });
        }
        if (act === "stopcourier") return stopCourier(D);
        if (act === "claim") return claimDeliverySheet(id);
        if (act === "courierdata") return courierDataSheet();
        if ((act === "cancel" || act === "release") && !confirmInline(b, "¿Seguro? Toca otra vez para confirmar.")) return;
        await post(`/api/deliveries/${id}/${act}`);
        toast({ picked: "Avisamos que recogiste.", delivered: "Avisamos que entregaste.", cancel: "Pedido cancelado.",
                release: "Listo: lo ofrecemos a otras personas que reparten." }[act] || "Listo.");
        route();
      } catch (e) { toast(e.message); }
    };
  }];
};

/* v0.12: chat grupal del delivery: quien lo pidió, quien entrega y quien recibe la encomienda */
function deliveryChatSheet(did) {
  sheet(`<h3 id="dct">Chat del delivery</h3><p class="small muted" id="dcm"></p>
    <div class="chat" id="chat"></div>
    <form id="df" class="chatbar"><input name="body" placeholder="Escribe un mensaje…" maxlength="1000" autocomplete="off"><button class="btn">Enviar</button></form>`, (root) => {
    const chat = $("#chat", root);
    let sig = "";
    const draw = r => {
      $("#dct", root).textContent = `Chat del delivery «${r.item}»`;
      $("#dcm", root).textContent = "Solo lo ven: " + r.members.map(m => `${m.id === S.me.id ? "tú" : m.name} (${m.labels.join(", ").toLowerCase()})`).join(" · ") + ". Quien reparte no lo ve.";
      const s2 = JSON.stringify(r.messages);
      if (s2 === sig) return; sig = s2;
      chat.innerHTML = r.messages.map(m => `<div class="msg ${m.mine ? "me" : ""}"><small>${esc(m.mine ? "Tú" : m.name)} · ${ago(m.created)}</small>${esc(m.body)}</div>`).join("")
        || `<div class="small muted">Aún no hay mensajes. Coordinen aquí la entrega.</div>`;
      chat.scrollTop = chat.scrollHeight;
    };
    const load = async () => { try { draw(await api(`/api/deliveries/${did}/chat`)); } catch (e) { toast(e.message); } };
    load();
    const t = setInterval(() => { if (!document.body.contains(root)) return clearInterval(t); load(); }, 5000);
    $("#df", root).onsubmit = async ev => {
      ev.preventDefault();
      const f = ev.target, body = f.body.value.trim(); if (!body) return;
      try { draw(await post(`/api/deliveries/${did}/chat`, { body })); f.body.value = ""; refreshMe().then(paintBadges); } catch (e) { toast(e.message); }
    };
  });
}

/* v0.12: la calificación del servicio de delivery de quien reparte, con sus últimas opiniones */
function courierRatingCard(r) {
  if (!r) return "";
  return `<div class="card crating"><div class="row between"><b>⭐ Tu calificación como repartidor</b>
      ${r.avg ? `<span>${stars(r.avg)} <b>${r.avg}</b> <span class="small muted">(${r.n})</span></span>` : `<span class="small muted">Aún sin calificaciones</span>`}</div>
    ${r.reviews.length ? r.reviews.map(v => `<div class="review"><div class="row between"><b class="small">${esc(v.author)}</b><span class="small muted">${ago(v.created)}</span></div>
        ${stars(v.rating)} <span class="small muted">«${esc(v.item)}»</span>${v.comment ? `<p class="about-text">${esc(v.comment)}</p>` : ""}</div>`).join("")
      : `<p class="small muted" style="margin:6px 0 0">Quien te pide un delivery puede calificar tu servicio con estrellas y dejar su opinión. Aquí verás las últimas.</p>`}</div>`;
}

function courierBox(D) {
  const off = D.my_offers || [];
  if (!off.length) return (D.zones.length ? `<div class="small muted">Repartes por: ${D.zones.map(esc).join(", ")}.</div>` : "")
    + (D.courier_rating && D.courier_rating.n ? courierRatingCard(D.courier_rating) : "");
  const o = off[0], pm = o.permanent;
  return `<div class="card courierbox"><div class="row between"><b>🛵 Tu oferta de reparto</b>
      <span class="tag ${pm ? "maizt" : ""}">${pm ? (pm.vigente ? "Permanente" : "Permanente (terminó)") : "Ocasional"}</span></div>
    <div class="small">${esc(o.description || o.title).replace(/\n/g, " · ")}</div>
    ${pm ? `<div class="small muted">Se renueva con cada delivery cumplido hasta el ${dmy(pm.until)}. Cada vez ganas un deseo.</div>`
      : `<div class="small muted">Ocasional: termina con tu próximo delivery cumplido.</div>`}
    <div class="small">Placa: <b>${esc(S.me.plate || "—")}</b> ${S.me.courier_photo ? "· foto ✓" : "· <span class=\"attn-text\">falta tu foto</span>"}</div>
    <div class="btns"><button class="btn soft" data-act="courierdata" data-id="0">Placa y foto</button>
      <button class="btn ghost" data-act="stopcourier" data-id="0">Dejar de repartir</button></div></div>
    ${courierRatingCard(D.courier_rating)}
    ${D.zones.length ? `<div class="small muted">Repartes por: ${D.zones.map(esc).join(", ")}.</div>` : ""}`;
}
const dmy = ts => new Date(ts * 1000).toLocaleDateString("es-EC", { day: "numeric", month: "short" });

async function stopCourier(D) {
  sheet(`<h3 style="margin-top:0">¿Dejar de repartir?</h3>
    <p class="small">Tu oferta de reparto sale de la Feria y ya no te llegarán pedidos nuevos. Los viajes que ya tomaste siguen.</p>
    <div class="btns"><button class="btn ghost" id="cx">No</button><button class="btn" id="ok">Dejar de repartir</button></div>`, (root, close) => {
    $("#cx", root).onclick = close;
    $("#ok", root).onclick = async () => {
      try { for (const o of D.my_offers) await api(`/api/listings/${o.id}`, { method: "DELETE" }); close(); await refreshMe(); toast("Listo: ya no ofreces entregas."); route(); }
      catch (e) { toast(e.message); }
    };
  });
}

/* Placa y foto de la cara de quien reparte: se ingresan una vez y se pueden cambiar. */
function courierDataSheet(after) {
  const me = S.me;
  sheet(`<h3 style="margin-top:0">Placa y foto</h3>
    <p class="small muted">Las ve quien te pide un delivery, para reconocerte al llegar.</p>
    <label for="cpl">Placa del vehículo</label><input id="cpl" maxlength="10" value="${esc(me.plate || "")}" placeholder="PBA-1234 (si vas en bici o a pie: BICI o PIE)">
    <label>Foto de tu cara</label>
    <div class="row" style="gap:14px;align-items:center" id="cface">${me.courier_photo ? `<img class="facepic" src="${esc(me.courier_photo)}" alt="Tu foto">` : `<div class="facepic empty">🙂</div>`}
      ${photoButtons("cp")}</div>
    <div class="btns"><button class="btn" id="ok">Guardar</button></div>`, (root, close) => {
    bindPhotoButtons(root, "cp", b => saveCourierPhoto(b, root, "#cface .facepic"));
    $("#ok", root).onclick = async () => {
      try { S.me = await api("/api/me", { method: "PATCH", body: { plate: $("#cpl", root).value } }); close(); after ? after() : route(); }
      catch (e) { toast(e.message); }
    };
  });
}

function confirmInline(btn, msg) {
  if (btn.dataset.sure) return true;
  btn.dataset.sure = "1"; btn.textContent = msg;
  setTimeout(() => { delete btn.dataset.sure; }, 4000);
  return false;
}

function requestSheet_v08(c, barrios) {
  const opts = barrios.map(b => `<option value="${esc(b)}">`).join("");
  sheet(`<h3>Pedir delivery</h3>
    <p class="small muted">«${esc(c.item)}» · de ${esc(c.origin.name)} a ${esc(c.dest.name)}</p>
    <form id="rf" class="stack">
      <datalist id="barrios">${opts}</datalist>
      <label>Barrio donde se recoge<input name="pickup_barrio" list="barrios" required value="${esc(c.origin.barrio)}"></label>
      <label>Referencia (calle, casa, piso)<input name="pickup_ref" maxlength="200" placeholder="Opcional; solo la ve quien toma el delivery"></label>
      <label>Barrio donde se entrega<input name="drop_barrio" list="barrios" required value="${esc(c.dest.barrio)}"></label>
      <label>Referencia de entrega<input name="drop_ref" maxlength="200" placeholder="Opcional"></label>
      <label>Nota para quien lleva<input name="note" maxlength="300" placeholder="Ej.: es frágil, llamar al llegar"></label>
      <div class="card destim" id="est">Calculando el tiempo…</div>
      <button class="btn big">Pedir delivery</button>
    </form>`, (root, close) => {
    const f = $("#rf", root);
    const est = async () => {
      const a = f.pickup_barrio.value.trim(), b = f.drop_barrio.value.trim();
      if (!a || !b) { $("#est", root).textContent = "Escribe los dos barrios para ver el tiempo."; return; }
      const e = await api(`/api/deliveries/estimate?from=${encodeURIComponent(a)}&to=${encodeURIComponent(b)}`).catch(() => ({}));
      $("#est", root).innerHTML = e.minutos ? `<b>~${e.minutos} min</b> de viaje · ${e.km} km<div class="small muted">${esc(e.franja)} · ${esc(e.fuente)}. Quien maneje podrá ajustarlo con su experiencia.</div>`
        : `No conocemos ese barrio todavía: quien tome el delivery dará su estimado.`;
    };
    f.pickup_barrio.onchange = f.drop_barrio.onchange = est; est();
    f.onsubmit = async ev => {
      ev.preventDefault();
      try {
        await post("/api/deliveries", { edge_id: c.edge_id, ...Object.fromEntries(new FormData(f)) });
        close(); toast("Pedido enviado: avisamos a quienes reparten."); route();
      } catch (e) { toast(e.message); }
    };
  });
}

/* v0.11: al tomar un pedido se lee dónde está quien reparte (si lo permite) para sumar
   el tramo hasta la recogida.  No se guarda la ubicación: solo los minutos. */
async function takeDelivery(id) {
  toast("Calculando el tiempo desde donde estás…");
  let pos = null, why = "";
  try { const p = await getPos(); pos = { lat: p.coords.latitude, lon: p.coords.longitude }; } catch (e) { why = geoError(e); }
  const pv = await post(`/api/deliveries/${id}/preview`, pos || {}).catch(() => ({}));
  minutesSheet(true, async m => {
    await post(`/api/deliveries/${id}/accept`, { minutes: m, ...(pos || {}) });
    toast("¡Tomaste el delivery! Usa «Navegar con Google Maps» para ir."); await refreshMe(); route();
  }, { ...pv, why });
}

function minutesSheet(accepting, done, pv = {}) {
  const route_ = pv.approach_min ? `<div class="card destim"><b>~${pv.total_min} min</b> en total según las calles
      <div class="small">~${pv.approach_min} min desde donde estás hasta la recogida + ~${Math.round(pv.route_min)} min hasta la entrega.</div></div>`
    : accepting && pv.route_min ? `<div class="card destim"><b>~${Math.round(pv.route_min)} min</b> desde la recogida hasta la entrega
      <div class="small muted">${esc(pv.why || "No usamos tu ubicación")}: no sumamos el tramo hasta la recogida.</div></div>` : "";
  sheet(`<h3>${accepting ? "Tomar el delivery" : "Tu estimado"}</h3>${route_}
    <p>¿Según tu experiencia, cuánto te tomará <b>en total</b>: llegar a recoger y llevar el pedido?</p>
    <p class="small muted">Mostraremos el promedio entre tu estimado y el de las calles; si lo dejas vacío, se usa solo el de las calles.</p>
    <form id="mf" class="stack"><label>Minutos<input name="m" type="number" min="1" max="240" inputmode="numeric" placeholder="${pv.total_min ? "Ej.: " + pv.total_min : "Ej.: 25"}"></label>
      <button class="btn big">${accepting ? "Tomar el delivery" : "Guardar"}</button></form>`, (root, close) => {
    $("#mf", root).onsubmit = async ev => {
      ev.preventDefault();
      const v = ev.target.m.value.trim();
      try { await done(v ? +v : null); close(); } catch (e) { toast(e.message); }
    };
  });
}

function codeSheet(done) {
  sheet(`<h3>Código del delivery</h3>
    <p class="small">Pídeselo a quien pidió el delivery: lo ve en su pantalla de Delivery.</p>
    <form id="cf" class="stack"><input name="code" inputmode="numeric" maxlength="4" pattern="[0-9]{4}" class="codein" placeholder="0000" required>
      <button class="btn big">Registrar</button></form>`, (root, close) => {
    $("#cf", root).onsubmit = async ev => { ev.preventDefault(); try { await done(ev.target.code.value.trim()); close(); } catch (e) { toast(e.message); } };
  });
}


// ------------------------------------------------------------ v0.12
/* Conversación de cada persona con Moderación de Ayni (solo Moderación la ve). */
function modChatSheet() {
  sheet(`<h3>🛡️ Moderación de Ayni</h3>
    <p class="small muted">Esta conversación es solo entre tú y Moderación. Puedes responder aquí.</p>
    <div class="chat" id="chat"></div>
    <form id="mf" class="chatbar"><input name="body" placeholder="Escribe tu respuesta…" maxlength="2000" autocomplete="off"><button class="btn">Enviar</button></form>`, root => {
    const chat = $("#chat", root);
    const load = async () => {
      const ms = await api("/api/modchat").catch(() => []);
      chat.innerHTML = ms.map(m => `<div class="msg ${m.from_mod ? "" : "me"} ${m.from_mod ? "modmsg" : ""}"><small>${m.from_mod ? (m.auto ? "Moderación (automático)" : "Moderación") : "Tú"} · ${ago(m.created)}</small>${esc(m.body).replace(/\n/g, "<br>")}</div>`).join("")
        || `<div class="small muted">Sin mensajes todavía.</div>`;
      chat.scrollTop = chat.scrollHeight; refreshMe().then(paintBadges);
    };
    load();
    $("#mf", root).onsubmit = async ev => {
      ev.preventDefault();
      const f = ev.target;
      try { await post("/api/modchat", { body: f.body.value }); f.body.value = ""; load(); } catch (e) { toast(e.message); }
    };
  });
}
V["moderacion-chat"] = async () => { const r = await V.mensajes(); return [r[0], root => { r[1](root); modChatSheet(); }]; };
V.renovar = async id => { const r = await V.perfil(); return [r[0], root => { r[1](root); renewSheet(+id); }]; };
V["mod-chat"] = async uid => { const r = await V.moderacion(); return [r[0], root => { r[1](root); modUserSheet(+uid); }]; };

/* Moderación: conversar con una persona y, si hace falta, penalizarla. */
async function modUserSheet(uid) {
  const C = await api(`/api/mod/chats/${uid}`);
  const pen = C.user.penalty_until && C.user.penalty_until * 1000 > Date.now();
  sheet(`<h3>${esc(C.user.name)}</h3>
    ${C.user.suspended ? `<div class="warn small">Cuenta bloqueada.</div>` : pen ? `<div class="warn small">Penalizada hasta el ${dmy(C.user.penalty_until)}.</div>` : ""}
    <div class="chat" id="chat">${C.messages.map(m => `<div class="msg ${m.from_mod ? "me" : ""}"><small>${m.from_mod ? (m.auto ? "Automático" : "Moderación" + (m.mod_name ? " · " + esc(m.mod_name) : "")) : esc(C.user.name)} · ${ago(m.created)}</small>${esc(m.body).replace(/\n/g, "<br>")}</div>`).join("") || `<div class="small muted">Sin mensajes todavía.</div>`}</div>
    <form id="mf" class="chatbar"><input name="body" placeholder="Escribe como Moderación…" maxlength="2000" autocomplete="off"><button class="btn">Enviar</button></form>
    ${C.user.suspended ? "" : `<button type="button" class="btn ghost block" id="pen" style="margin-top:12px">⚖️ Penalizar</button>
    ${pen ? `<button type="button" class="linkbtn" id="lift">Levantar la penalización</button>` : ""}`}`, (root, close) => {
    const chat = $("#chat", root); chat.scrollTop = chat.scrollHeight;
    $("#mf", root).onsubmit = async ev => {
      ev.preventDefault();
      try { await post(`/api/mod/chats/${uid}`, { body: ev.target.body.value }); close(); modUserSheet(uid); } catch (e) { toast(e.message); }
    };
    const lift = $("#lift", root);
    if (lift) lift.onclick = async () => { await post(`/api/mod/penalize/${uid}`, { kind: "lift" }); close(); toast("Penalización levantada."); modUserSheet(uid); };
    const pb = $("#pen", root);
    if (pb) pb.onclick = () => sheet(`<h3 style="margin-top:0">Penalizar a ${esc(C.user.name)}</h3>
      <p class="small">Durante la penalización no puede proponer pares oferta-deseo por ningún camino; sí puede cumplir lo que ya ofreció.</p>
      <div class="stack">
        <button class="btn soft" data-k="1m">1 mes sin proponer pares</button>
        <button class="btn soft" data-k="2m">2 meses sin proponer pares</button>
        <button class="btn danger" data-k="ban">Expulsar de Ayni para siempre</button></div>
      <p class="small muted">Expulsar elimina la cuenta: su nombre desaparece de los registros y en los historiales se verá «Usuario bloqueado por atentar contra las normas de la comunidad».</p>`, (r2, close2) => {
      $$("[data-k]", r2).forEach(b => b.onclick = async () => {
        if (b.dataset.k === "ban" && !confirmInline(b, "¿Seguro? Toca otra vez: no se puede deshacer.")) return;
        try { await post(`/api/mod/penalize/${uid}`, { kind: b.dataset.k }); close2(); close(); toast("Listo."); route(); }
        catch (e) { toast(e.message); }
      });
    });
  });
}

/* Quien repartió y no recibió el código lo reporta; Moderación revisa y puede darle un código válido. */
function claimDeliverySheet(id) {
  const files = [];
  sheet(`<h3>No me dieron el código</h3>
    <p class="small">Cuéntale a Moderación qué pasó y, si tienes, sube fotos que muestren la entrega. Si hay pruebas suficientes, Moderación te dará un código válido para registrar tu delivery.</p>
    <label for="ex">¿Qué pasó?</label><textarea id="ex" maxlength="1000" placeholder="Entregué el paquete el martes a las 15:00 en la puerta…"></textarea>
    <label class="btn soft" style="display:inline-flex;margin-top:10px">＋ Agregar foto<input type="file" accept="image/*" hidden id="cf"></label>
    <div class="strip" id="cfs"></div>
    <div class="btns"><button class="btn ghost" id="cx">Cancelar</button><button class="btn" id="ok">Enviar a Moderación</button></div>`, (root, close) => {
    $("#cf", root).onchange = async ev => {
      const f = ev.target.files[0]; if (!f || files.length >= 3) return;
      files.push(await compressImage(f));
      $("#cfs", root).innerHTML = files.map(b => `<span class="sthumb"><img src="${URL.createObjectURL(b)}" alt=""></span>`).join("");
    };
    $("#cx", root).onclick = close;
    $("#ok", root).onclick = async () => {
      const fd = new FormData(); fd.append("explanation", $("#ex", root).value);
      files.forEach((b, i) => fd.append("photos", b, `prueba${i}.jpg`));
      try { await postForm(`/api/deliveries/${id}/claim`, fd); close(); toast("Enviado. Moderación lo revisará."); }
      catch (e) { toast(e.message); }
    };
  });
}

/* Foto con la cámara del celular o de la computadora (o subida desde el equipo). */
function cameraSheet(done) {
  sheet(`<h3 style="margin-top:0">Tomar foto</h3>
    <div class="cam"><video id="v" autoplay playsinline muted></video></div>
    <div class="hint" id="ch"></div>
    <div class="btns"><button class="btn ghost" id="cx">Cancelar</button><button class="btn" id="shot">📸 Tomar</button></div>`, (root, close) => {
    let stream = null;
    const stop = () => { if (stream) stream.getTracks().forEach(t => t.stop()); };
    const bg = root.closest(".sheet-bg") || root;
    new MutationObserver((_, ob) => { if (!document.body.contains(bg)) { ob.disconnect(); stop(); } }).observe(document.body, { childList: true });
    (async () => {
      try {
        if (!navigator.mediaDevices || !window.isSecureContext) throw new Error("insecure");
        stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "user", width: { ideal: 1280 } }, audio: false });
        $("#v", root).srcObject = stream;
      } catch (e) {
        $("#ch", root).textContent = e.message === "insecure" ? "La cámara solo funciona en páginas seguras (https). Usa «Subir foto»."
          : "No pudimos abrir la cámara (¿diste permiso?). Usa «Subir foto».";
        $("#shot", root).disabled = true;
      }
    })();
    $("#cx", root).onclick = () => { stop(); close(); };
    $("#shot", root).onclick = () => {
      const v = $("#v", root), c = document.createElement("canvas");
      c.width = v.videoWidth; c.height = v.videoHeight; c.getContext("2d").drawImage(v, 0, 0);
      c.toBlob(b => { stop(); close(); if (b) done(b); }, "image/jpeg", .88);
    };
  });
}
function photoButtons(id) {
  return `<div class="row" style="gap:8px;flex-wrap:wrap"><button type="button" class="btn soft" data-cam="${id}">📸 Tomar foto</button>
    <label class="btn ghost" style="display:inline-flex">⬆ Subir foto<input type="file" accept="image/*" hidden data-upl="${id}"></label></div>`;
}
function bindPhotoButtons(root, id, onBlob) {
  const c = $(`[data-cam="${id}"]`, root), u = $(`[data-upl="${id}"]`, root);
  if (c) c.onclick = () => cameraSheet(onBlob);
  if (u) u.onchange = async () => { if (u.files[0]) onBlob(await compressImage(u.files[0], 900)); };
}
async function saveCourierPhoto(blob, root, sel, which = "courier_photo") {
  const fd = new FormData(); fd.append("image", blob, "cara.jpg");
  try {
    S.me = await postForm(`/api/me/image/${which}`, fd);
    const el = $(sel, root); if (el) el.outerHTML = `<img class="facepic" src="${esc(S.me[which])}?t=${Date.now()}" alt="Tu foto">`;
    toast("Foto guardada.");
  } catch (e) { toast(e.message); }
}

/* v0.12: correo opcional, solo para recuperar la clave (plan B: una cuenta de Gmail de Ayni) */
/* v0.12: el usuario se revisa mientras se escribe (mismas reglas que el servidor). */
function usernameProblem(v) {
  v = (v || "").trim();
  if (!v) return "";
  if (/\s/.test(v)) return "El usuario no puede tener espacios. Prueba, por ejemplo, " + v.replace(/\s+/g, "") + " o " + v.replace(/\s+/g, ".") + ".";
  const bad = [...new Set(v.replace(/[\p{L}\p{N}._]/gu, ""))].join(" ");
  if (bad) return `El usuario solo puede tener letras, números, punto o guion bajo. Quita: ${bad}`;
  if (v.length < 3) return "El usuario debe tener al menos 3 caracteres.";
  if (v.length > 30) return "El usuario puede tener como máximo 30 caracteres.";
  return "";
}
/* v0.12: botón 👁 para ver u ocultar la contraseña. */
function eyes(root) {
  $$('input[type="password"]', root).forEach(inp => {
    if (inp.dataset.eye) return; inp.dataset.eye = 1;
    const w = document.createElement("div"); w.className = "pwwrap";
    inp.parentNode.insertBefore(w, inp); w.appendChild(inp);
    const b = document.createElement("button");
    b.type = "button"; b.className = "eyebtn"; b.textContent = "👁"; b.setAttribute("aria-label", "Mostrar la contraseña"); b.setAttribute("aria-pressed", "false");
    b.onclick = () => { const show = inp.type === "password"; inp.type = show ? "text" : "password";
      b.setAttribute("aria-pressed", String(show)); b.setAttribute("aria-label", show ? "Ocultar la contraseña" : "Mostrar la contraseña");
      b.classList.toggle("on", show); inp.focus(); };
    w.appendChild(b);
  });
}

function forgotSheet() {
  sheet(`<h3 style="margin-top:0">¿Olvidaste tu Clave o Usuario?</h3>
    <p class="small">Escribe tu correo. Si tu cuenta tiene un correo confirmado, te enviaremos un enlace para elegir una clave o usuario nuevo.</p>
    <input id="fw" type="email" inputmode="email" autocapitalize="none" autocomplete="email" placeholder="tu correo">
    <div class="hint" id="fh">Si te registraste sin correo, no podemos recuperar tu clave; puedes crear una cuenta nueva o escribir a Moderación desde otra cuenta.</div>
    <div class="btns"><button class="btn ghost" id="cx">Cerrar</button><button class="btn" id="ok">Enviar el enlace</button></div>`, (root, close) => {
    $("#cx", root).onclick = close;
    $("#ok", root).onclick = async () => {
      try {
        const v = $("#fw", root).value.trim();
        if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(v)) return toast("Escribe tu correo (por ejemplo, nombre@gmail.com).");
        const r = await post("/api/password/forgot", { who: v });
        $("#fh", root).innerHTML = `<b>${esc(r.message)}</b>${S.mailFrom ? ` Llega desde <b>${esc(S.mailFrom)}</b>.` : ""}`;
        $("#ok", root).remove();
      } catch (e) { toast(e.message); }
    };
  });
}
const publicPage = inner => {
  $("#app").innerHTML = `<div class="auth"><img class="logo" src="/static/logo.svg" alt=""><h1>Ayni</h1><div class="panel">${inner}</div></div>`;
};
const PUBLIC = {
  clave(tok) {
    publicPage(`<h3 style="margin-top:0">Elige una clave o usuario nuevo</h3>
      <p class="small" id="cu">Revisando el enlace…</p>
      <form id="cf"><label for="nu">Usuario nuevo <span class="muted">(opcional: déjalo vacío para seguir con el mismo)</span></label>
      <input id="nu" autocapitalize="none" autocomplete="username" maxlength="30" placeholder="tu_usuario">
      <label for="np">Clave nueva <span class="muted">(opcional: déjala vacía para seguir con la misma)</span></label><input id="np" type="password" minlength="6" autocomplete="new-password">
      <label for="np2">Repite la clave nueva</label><input id="np2" type="password" minlength="6" autocomplete="new-password">
      <button class="btn block" style="margin-top:20px">Guardar y entrar</button></form>`);
    eyes($("#app"));
    post("/api/password/reset", { token: tok, check: true })
      .then(r => { $("#cu").innerHTML = `Tu usuario actual es <b>${esc(r.username)}</b>. Puedes cambiar tu clave, tu usuario o ambos.`; })
      .catch(e => { $("#cu").textContent = e.message; });
    $("#cf").onsubmit = async ev => {
      ev.preventDefault();
      const nu = $("#nu").value.trim(), np = $("#np").value;
      if (!nu && !np) return toast("Escribe una clave nueva, un usuario nuevo o ambos.");
      if (np !== $("#np2").value) return toast("Las dos claves no son iguales.");
      try {
        S.me = await post("/api/password/reset", { token: tok, password: np, username: nu });
        toast(nu && np ? "Listo: cambiaron tu usuario y tu clave." : nu ? "Listo: tu usuario cambió." : "Listo: tu clave cambió.");
        location.hash = "#/feria";
      } catch (e) { toast(e.message); }
    };
  },
  correo(st) {
    publicPage(st === "ok" ? `<h3 style="margin-top:0">✓ Tu correo quedó confirmado</h3>
        <p class="small">Si algún día olvidas tu clave o tu usuario, en la pantalla de entrada toca «¿Olvidaste tu clave o usuario?» y te enviaremos un enlace.</p>
        <a class="btn block" href="#/feria">Ir a Ayni</a>`
      : `<h3 style="margin-top:0">Este enlace ya se usó o venció</h3>
        <p class="small">Entra a Ayni y, en ☰ → «Avisos y correo», pide que te enviemos otro.</p>
        <a class="btn block" href="#/perfil">Ir a Ayni</a>`);
  },
};
function emailCard() {
  const me = S.me;
  const st = !me.email ? `<span class="tag grey">Sin correo</span>` : me.email_ok ? `<span class="tag green">Confirmado</span>` : `<span class="tag maizt">Falta confirmarlo</span>`;
  return `<div class="card mailcard"><div class="row between"><b>Correo para recuperar tu clave</b>${st}</div>
    <p class="small muted" style="margin:6px 0">Opcional. Ayni lo usa solo para enviarte un enlace si olvidas tu clave o tu usuario; no te enviará avisos ni publicidad.
      ${me.mail_from ? `Los correos llegan desde <b>${esc(me.mail_from)}</b>; si no los ves, revisa la carpeta de spam.` : "Si no ves el correo, revisa la carpeta de spam."}</p>
    ${me.email && !me.email_ok ? `<p class="small attn-text">Te enviamos un enlace a <b>${esc(me.email)}</b>. Ábrelo para confirmarlo.</p>` : ""}
    <div class="row" style="gap:8px"><input id="myemail" type="email" maxlength="120" value="${esc(me.email || "")}" placeholder="nombre@correo.com" style="flex:1">
      <button class="btn soft" id="saveemail">${me.email && !me.email_ok ? "Reenviar" : "Guardar"}</button></div>
    ${me.email ? `<button class="linkbtn" id="rmemail">Quitar mi correo</button>` : ""}</div>`;
}
function bindEmailCard(root, done = route) {
  const b = $("#saveemail", root); if (!b) return;
  b.onclick = async () => {
    const v = $("#myemail", root).value.trim();
    try {
      if (v === (S.me.email || "") && S.me.email_ok) return toast("Ese correo ya está confirmado.");
      S.me = await post("/api/me/email", { email: v });
      toast(v ? `Te enviamos un correo a ${v} para confirmarlo. Revisa también la carpeta de spam.` : "Listo: quitamos tu correo.");
      done();
    } catch (e) { toast(e.message); }
  };
  const rm = $("#rmemail", root);
  if (rm) rm.onclick = async () => {
    if (!confirmInline(rm, "Sin correo no podrás recuperar tu clave. Toca otra vez para quitarlo.")) return;
    S.me = await post("/api/me/email", { email: "" }); toast("Listo: quitamos tu correo."); done();
  };
}

/* v0.12: política de privacidad y términos de uso (borrador) */
function termsSheet() {
  sheet(`<div class="terms-text">${TERMS_HTML}</div><div class="btns"><button class="btn" id="cx">Cerrar</button></div>`, (root, close) => { $("#cx", root).onclick = close; });
}
V.terminos = async () => [frame("Privacidad y términos", `<div class="card terms-text">${TERMS_HTML}</div>`, ""), () => {}];
function termsGate() {
  const bg = sheet(`<h3 style="margin-top:0">Antes de seguir</h3>
    <p class="small">Ayni actualizó su política de privacidad y sus términos de uso: ahora es solo para personas mayores de edad. Para seguir formando parte de la comunidad, léelos y acéptalos.</p>
    <div class="terms-text scroll">${TERMS_HTML}</div>
    <label class="check"><input type="checkbox" id="ta"> Tengo 18 años o más y acepto la política de privacidad y los términos de uso.</label>
    <div class="btns"><button class="btn ghost" id="out">Salir</button><button class="btn" id="ok" disabled>Aceptar y seguir</button></div>`, (root, close) => {
    $("#ta", root).onchange = ev => { $("#ok", root).disabled = !ev.target.checked; };
    $("#ok", root).onclick = async () => { S.me = await post("/api/me/terms"); close(); };
    $("#out", root).onclick = async () => { await post("/api/logout"); S.me = null; close(); location.hash = "#/"; route(); };
  });
  bg.classList.add("termsgate");
  bg.addEventListener("click", e => { if (e.target === bg) e.stopImmediatePropagation(); }, true);   // no se cierra tocando afuera
}

// ------------------------------------------------------------ v0.11: pantallas nuevas
/* Deseos guardados: cada vez que se cumple una oferta permanente se gana un deseo.
   Aquí se eligen los que quedaron para después: solo «Lo que deseas». */
V.guardados = async () => {
  const rs = await api("/api/reservations");
  const body = `<section class="poster pairposter"><i class="bar" aria-hidden="true"></i><h2>Deseos<br><span>guardados</span></h2>
      <p>Ya cumpliste con tus ofertas permanentes. Por cada vez que cumpliste tienes derecho a un deseo: elígelo cuando quieras.</p></section>
    ${rs.length ? rs.map(r => `<div class="card row between"><div><div class="small muted">Por cumplir «${esc(r.title)}» · ${dmy(r.created)}</div>
        <b>${r.source === "delivery" ? "🛵 Un delivery que llevaste" : "🔁 Tu oferta permanente se renovó"}</b></div>
        <button class="btn" data-res="${r.id}" data-t="${esc(r.title)}">Elegir mi deseo</button></div>`).join("")
      : `<div class="card empty"><div class="big">🔁</div><b>No tienes deseos guardados</b><div class="small">Cuando cumplas una oferta permanente y elijas «Después», tu deseo aparecerá aquí.</div></div>`}`;
  return [frame("Deseos guardados", body, "plus"), root => {
    $$("[data-res]", root).forEach(b => b.onclick = () => { S.prefill = { mode: "reservado", res: { id: +b.dataset.res, title: b.dataset.t } }; location.hash = "#/publicar"; });
  }];
};

/* v0.12: Editar = reemplazar la oferta por la editada (no se crea otra): tipo, texto,
   modalidad, unidades, fotos y, si es permanente, días y horas. */
function editListingSheet(l) {
  if (!l) return;
  const HIDE = new Set(["entregas", "transporte"]);
  const st = { category: l.category, mode: l.mode, units: l.units, photos: [...(l.photos || [])], dias: new Set() };
  let sch = {};
  if (l.permanent && l.permanent.schedule) sch = l.permanent;
  const isD = l.category === "entregas";
  sheet(`<h3 style="margin-top:0">Editar tu oferta</h3>
    <p class="small muted">Lo que guardes reemplaza a tu oferta (no se crea otra).</p>
    ${isD ? "" : `<label>Tipo</label><div class="cats mini">${Object.entries(S.cats).filter(([k]) => !HIDE.has(k)).map(([k, c]) =>
      `<button type="button" data-ec="${k}" class="cat ${k === st.category ? "on" : ""}" aria-pressed="${k === st.category}"><b>${c.icon}</b>${esc(c.label)}</button>`).join("")}</div>`}
    <div id="ehf" ${st.category === "huecas" ? "" : "hidden"}><label for="ehn">Nombre de la hueca</label><input id="ehn" maxlength="60" value="${esc((l.hueca || {}).name || "")}">
      <label>Dirección de la hueca</label>${placeFields("eh", l.hueca || {})}</div>
    <label for="et">¿Qué ofreces?</label><input id="et" maxlength="80" value="${esc(l.title)}">
    <label for="ek">Palabras clave <span class="muted">(opcional)</span></label><input id="ek" maxlength="120" value="${esc(l.keywords || "")}">
    <label for="ed">Detalles</label><textarea id="ed" maxlength="500">${esc(l.description || "")}</textarea>
    ${isD ? "" : `<label>Modalidad</label><div class="seg" id="emode">${Object.entries(MODE).map(([k, v]) => `<button type="button" data-em="${k}" class="${k === st.mode ? "on" : ""}">${v}</button>`).join("")}</div>
    <label>¿Cuántas unidades u horas?</label><div class="row" style="gap:10px;align-items:center"><button type="button" class="btn ghost" id="um">−</button><b id="uv">${st.units}</b><button type="button" class="btn ghost" id="up">＋</button></div>
    <div class="unote" id="unote" ${st.units > 1 ? "" : "hidden"}>Ojo: en Ayni lo que cuenta es la <b>oferta</b>, no las unidades. Aunque marques varias, tu oferta está en un solo lazo a la vez y, cuando se cumple (con el código de quien la recibe), cuenta como <b>una</b> entrega: −1 en tu capacidad de trueque y +1 en la de quien recibe. Las unidades solo informan cuánto puedes dar.</div>`}
    ${l.permanent && !isD ? `<label>Días de tu oferta permanente</label><div class="pickchips">${["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"].map(x => `<button type="button" data-ed="${x}">${x}</button>`).join("")}</div>
      <div class="row" style="gap:10px"><label style="flex:1">Desde<input id="eds" type="time" value="09:00"></label><label style="flex:1">Hasta<input id="edh" type="time" value="18:00"></label></div>` : ""}
    <label>Fotos <span class="muted">(hasta 3)</span></label><div class="strip" id="eph"></div>
    <div class="btns"><button class="btn ghost" id="cx">Cancelar</button><button class="btn" id="ok">Guardar cambios</button></div>`, (root, close) => {
    const drawPh = () => {
      $("#eph", root).innerHTML = st.photos.map(ph => `<span class="sthumb"><img src="${esc(ph.thumb)}" alt=""><i data-dph="${ph.id}" aria-label="Quitar">×</i></span>`).join("")
        + (st.photos.length < 3 ? `<label class="sthumb add">＋<input type="file" accept="image/*" hidden id="eadd"></label>` : "");
      $$("[data-dph]", root).forEach(x => x.onclick = async () => {
        try { await api(`/api/photos/${x.dataset.dph}`, { method: "DELETE" }); st.photos = st.photos.filter(p => p.id !== +x.dataset.dph); drawPh(); }
        catch (e) { toast(e.message); }
      });
      const ad = $("#eadd", root);
      if (ad) ad.onchange = async () => {
        if (!ad.files[0]) return;
        try { const ph = await uploadPhoto(l.id, ad.files[0]); st.photos.push(ph); drawPh(); toast(ph.status === "aprobada" ? "Foto agregada." : "Foto subida: se mostrará cuando la revisen."); }
        catch (e) { toast(e.message); }
      };
    };
    drawPh();
    let ehp = null;
    const showH = () => { $("#ehf", root).hidden = st.category !== "huecas"; if (st.category === "huecas" && !ehp) ehp = bindPlace(root, "eh", l.hueca || {}); };
    showH();
    $$("[data-ec]", root).forEach(b => b.onclick = () => { st.category = b.dataset.ec; $$("[data-ec]", root).forEach(x => { x.classList.toggle("on", x === b); x.setAttribute("aria-pressed", x === b); }); showH(); });
    $$("[data-em]", root).forEach(b => b.onclick = () => { st.mode = b.dataset.em; $$("[data-em]", root).forEach(x => { x.classList.toggle("on", x === b); x.setAttribute("aria-pressed", x === b); }); });
    const um = $("#um", root);
    if (um) { const un = () => { $("#uv", root).textContent = st.units; $("#unote", root).hidden = st.units < 2; };
      um.onclick = () => { st.units = Math.max(1, st.units - 1); un(); };
      $("#up", root).onclick = () => { st.units = Math.min(50, st.units + 1); un(); }; }
    // v0.12.15: los días que ya tenía la oferta aparecen marcados
    const had = String((l.permanent && l.permanent.schedule) || "");
    $$("[data-ed]", root).forEach(b => { if (had.includes(b.dataset.ed)) { st.dias.add(b.dataset.ed); b.classList.add("on"); } });
    $$("[data-ed]", root).forEach(b => b.onclick = () => { st.dias.has(b.dataset.ed) ? st.dias.delete(b.dataset.ed) : st.dias.add(b.dataset.ed); b.classList.toggle("on"); b.setAttribute("aria-pressed", b.classList.contains("on")); });
    $("#cx", root).onclick = () => { close(); route(); };
    $("#ok", root).onclick = async () => {
      const body = { title: $("#et", root).value, keywords: $("#ek", root).value, description: $("#ed", root).value };
      if (st.photos.length) body.show_photo = true;       // v0.12.15: si la oferta tiene fotos, se ven en la Feria
      if (!isD) Object.assign(body, { category: st.category, mode: st.mode, units: st.units });
      if (l.permanent && !isD && st.dias.size) body.schedule = { dias: [...st.dias], desde: $("#eds", root).value, hasta: $("#edh", root).value };
      if (st.category === "huecas") {
        try {
          const name = $("#ehn", root).value.trim();
          if (name.length < 2) throw new Error("Escribe el nombre de la hueca.");
          body.hueca = { name, place: ehp.get("la hueca") };
        } catch (e) { return toast(e.message); }
      }
      try { await api(`/api/listings/${l.id}`, { method: "PATCH", body }); close(); toast("Guardado: tu oferta quedó reemplazada por la editada."); route(); }
      catch (e) { toast(e.message); }
    };
  });
}

/* v0.12: al terminar el mes de una oferta permanente, se puede renovar igual por otro mes. */
async function renewSheet(id) {
  const ls = await api("/api/listings").catch(() => []);
  const l = ls.find(x => x.id === id);
  sheet(`<h3 style="margin-top:0">🔁 ¿Renovar tu oferta permanente?</h3>
    ${l ? `<p>«${esc(l.title)}»${l.permanent && l.permanent.schedule ? ` · ${esc(l.permanent.schedule)}` : ""}</p>` : ""}
    <p class="small">Terminó su mes: ya no aparece en la Feria ni se empareja. Si la renuevas, se registra otra vez igual, por un mes más.</p>
    <div class="btns"><button class="btn ghost" id="cx">No, por ahora</button><button class="btn" id="ok">Sí, renovar</button></div>`, (root, close) => {
    $("#cx", root).onclick = close;
    $("#ok", root).onclick = async () => {
      try { await post(`/api/listings/${id}/renew`); close(); await refreshMe(); toast("Renovada: vuelve a estar en la Feria por un mes."); route(); }
      catch (e) { if (!e.data || !e.data.blocked) toast(e.message); close(); }
    };
  });
}

/* «Mejoremos Ayni juntos»: ideas y errores.  Moderación los ve todos. */
V.mejorar = async () => {
  const F = await api("/api/feedback");
  const ST = { nuevo: "Nuevo", visto: "Visto", hecho: "Hecho ✓" };
  const body = `<section class="poster pairposter"><i class="bar" aria-hidden="true"></i><h2>Mejoremos<br><span>Ayni juntos</span></h2>
      <p>Ayni la hacemos entre todas y todos. Cuéntanos qué mejorar, qué te gustaría que tenga, o un error que encontraste.</p></section>
    <form class="card" id="fb">
      <div class="seg"><button type="button" data-k="idea" class="on">💡 Una idea</button><button type="button" data-k="error">🐞 Un error</button></div>
      <label for="fbt" id="fbl">¿Qué te gustaría que Ayni tenga o haga mejor?</label>
      <textarea id="fbt" maxlength="2000" placeholder="Ej.: que se pueda ofrecer algo solo los fines de semana…"></textarea>
      <button class="btn block" style="margin-top:12px">Enviar</button>
    </form>
    <h3 class="sec">${F.all ? "Lo que ha llegado" : "Lo que has enviado"}</h3>
    ${F.items.length ? F.items.map(f => `<div class="card"><div class="row between"><span class="tag ${f.kind === "error" ? "red" : "maizt"}">${f.kind === "error" ? "🐞 Error" : "💡 Idea"}</span>
        <span class="small muted">${F.all ? esc(f.name) + " · " : ""}${ago(f.created)} · ${ST[f.status]}</span></div>
        <div class="quote">${esc(f.body)}</div>
        ${F.all ? `<div class="btns">${["visto", "hecho"].map(x => `<button class="btn ghost small-btn" data-fs="${f.id}" data-v="${x}">${ST[x]}</button>`).join("")}</div>` : ""}</div>`).join("")
      : `<div class="card empty small">Todavía nada.</div>`}`;
  return [frame("Mejoremos Ayni juntos", body, ""), root => {
    let kind = "idea";
    $$("[data-k]", root).forEach(b => b.onclick = () => {
      kind = b.dataset.k; $$("[data-k]", root).forEach(x => x.classList.toggle("on", x === b));
      $("#fbl", root).textContent = kind === "error" ? "¿Qué pasó? Cuéntanos dónde estabas, qué tocaste y qué esperabas que pasara." : "¿Qué te gustaría que Ayni tenga o haga mejor?";
    });
    $("#fb", root).onsubmit = async ev => {
      ev.preventDefault();
      try { await post("/api/feedback", { kind, body: $("#fbt", root).value, page: document.referrer ? "" : location.hash }); toast("¡Gracias! Lo leeremos con cariño."); route(); }
      catch (e) { toast(e.message); }
    };
    $$("[data-fs]", root).forEach(b => b.onclick = async () => { await post(`/api/feedback/${b.dataset.fs}`, { status: b.dataset.v }); route(); });
  }];
};

// ------------------------------------------------------------ v0.11: utilidades
/* Ubicación del celular.  Primero con GPS fino; si no responde (adentro de casa
   pasa a menudo), un segundo intento menos preciso.  Los mensajes dicen qué pasó. */
function getPos() {
  return new Promise((ok, no) => {
    if (!window.isSecureContext) return no({ insecure: true });
    if (!navigator.geolocation) return no({ nogeo: true });
    navigator.geolocation.getCurrentPosition(ok, e1 => {
      if (e1.code === 1) return no(e1);
      navigator.geolocation.getCurrentPosition(ok, no, { enableHighAccuracy: false, timeout: 15000, maximumAge: 300000 });
    }, { enableHighAccuracy: true, timeout: 7000, maximumAge: 60000 });
  });
}
function geoError(e) {
  if (e && e.insecure) return "El navegador solo da la ubicación en páginas seguras (https). Cuando Ayni esté publicada con https funcionará; por ahora marca el punto en el mapa.";
  if (e && e.code === 1) return "No diste permiso para usar tu ubicación. Actívalo tocando el candado junto a la dirección de la página → Permisos → Ubicación.";
  if (e && (e.code === 2 || e.code === 3)) return "Tu celular no logró ubicarse (sin señal de GPS). Revisa que la ubicación del celular esté encendida, o marca el punto en el mapa.";
  return "Tu navegador no da la ubicación; marca el punto en el mapa.";
}

/* Sonidos de Ayni, hechos con el propio navegador (sin archivos ni servicios):
   uno suave para «posible lazo» y otro triunfal para «¡lazo acordado!». */
const AYNI_SOUND = { ctx: null };
document.addEventListener("pointerdown", () => {          // los navegadores piden un toque antes de sonar
  if (!AYNI_SOUND.ctx) try { AYNI_SOUND.ctx = new (window.AudioContext || window.webkitAudioContext)(); } catch {}
}, { once: true });
function chime(kind) {
  const c = AYNI_SOUND.ctx; if (!c) return;
  const notes = kind === "acordado" ? [[523, 0, .14], [659, .14, .14], [784, .28, .14], [1047, .42, .5]]
              : kind === "mod" ? [[740, 0, .18], [587, .2, .18], [440, .4, .35]]       // v0.12: Moderación, tres notas que bajan
              : kind === "delivery" ? [[660, 0, .09], [660, .13, .09], [990, .3, .28]]   // v0.12: delivery, «pip-pip-piii» de moto
              : [[880, 0, .16], [1319, .18, .3]];
  for (const [f, t, d] of notes) {
    const o = c.createOscillator(), g = c.createGain(), t0 = c.currentTime + t;
    o.type = kind === "acordado" ? "triangle" : kind === "mod" ? "square" : kind === "delivery" ? "sawtooth" : "sine"; o.frequency.value = f;
    g.gain.setValueAtTime(0, t0); g.gain.linearRampToValueAtTime(kind === "mod" || kind === "delivery" ? .1 : .25, t0 + .02); g.gain.exponentialRampToValueAtTime(.001, t0 + d);
    o.connect(g).connect(c.destination); o.start(t0); o.stop(t0 + d + .05);
  }
}
const VIBRA = { posible: [180, 90, 180], acordado: [90, 60, 90, 60, 90, 60, 420], mod: [400, 120, 400], delivery: [120, 80, 120, 80, 300] };
function alertEvent(kind, body) {
  chime(kind);
  try { navigator.vibrate && navigator.vibrate(VIBRA[kind]); } catch {}
  toast(body);
}

/* Avisos push: se activan con el permiso de notificaciones (gratuitos, sin cuentas). */
async function enablePush() {
  try {
    if (!("serviceWorker" in navigator) || !("PushManager" in window) || !S.me || !S.me.push_key) return false;
    if (Notification.permission !== "granted") return false;
    const reg = await navigator.serviceWorker.ready;
    let sub = await reg.pushManager.getSubscription();
    if (!sub) {
      const raw = atob(S.me.push_key.replace(/-/g, "+").replace(/_/g, "/") + "==".slice(0, (4 - S.me.push_key.length % 4) % 4));
      sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: Uint8Array.from(raw, ch => ch.charCodeAt(0)) });
    }
    await post("/api/push/subscribe", sub.toJSON());
    return true;
  } catch { return false; }
}

/* Estrellas fuera de la caja de reseña: se puede calificar sin escribir nada. */
function reviewBlock(kind, id, my, label) {
  const r = my ? my.rating : 0;
  return `<div class="revblock" data-rkind="${kind}" data-rid="${id}" data-rating="${r}">
    <div class="small"><b>${esc(label)}</b></div>
    <div class="rate5" role="radiogroup" aria-label="Calificación">${[1, 2, 3, 4, 5].map(i =>
      `<button type="button" data-star="${i}" class="${i <= r ? "on" : ""}" aria-label="${i} de 5">★</button>`).join("")}
      <span class="small muted rstate">${r ? "Calificaste ✓" : "Toca las estrellas"}</span></div>
    <details ${(my && my.comment) || kind === "delivery" ? "open" : ""}><summary class="small">${kind === "delivery" ? "Tu opinión y recomendaciones sobre el servicio (opcional)" : my && my.comment ? "Tu reseña" : "Agregar una reseña (opcional)"}</summary>
      <textarea maxlength="600" placeholder="${kind === "delivery" ? "Ej.: llegó a tiempo, cuidó bien el paquete, muy amable; lo recomiendo…" : "Puntual, amable, lo que recibiste estaba muy bien…"}">${esc((my && my.comment) || "")}</textarea>
      <button type="button" class="btn soft small-btn" data-savecomment>Guardar reseña</button></details>
  </div>`;
}
document.addEventListener("click", async ev => {
  const b = ev.target.closest(".revblock [data-star], .revblock [data-savecomment]");
  if (!b) return;
  const box = b.closest(".revblock");
  const url = box.dataset.rkind === "delivery" ? `/api/deliveries/${box.dataset.rid}/review` : `/api/edges/${box.dataset.rid}/review`;
  try {
    if (b.dataset.star) {
      const r = +b.dataset.star;
      await post(url, { rating: r });
      box.dataset.rating = r;
      $$("[data-star]", box).forEach(x => x.classList.toggle("on", +x.dataset.star <= r));
      $(".rstate", box).textContent = "Calificaste ✓";
    } else {
      const r = +box.dataset.rating;
      if (!r) return toast("Primero toca las estrellas.");
      await post(url, { rating: r, comment: $("textarea", box).value });
      toast("Reseña guardada.");
    }
  } catch (e) { toast(e.message); }
});

/* Tras cumplir una oferta permanente: ¿qué deseas a cambio, ahora o después? */
function renewedSheet(r) {
  sheet(`<h3 style="margin-top:0">🔁 Tu oferta se renovó</h3>
    <p>«${esc(r.title)}» sigue en la Feria. Por cumplirla ganaste un deseo: ¿qué te gustaría recibir de la red?</p>
    <p class="small muted">Si lo eliges después, queda en el menú ☰ → <b>Deseos guardados</b>.</p>
    <div class="btns"><button class="btn ghost" id="later">Después</button><button class="btn" id="now">Elegir ahora</button></div>`, (root, close) => {
    $("#now", root).onclick = () => { close(); S.prefill = { mode: "reservado", res: { id: r.reservation_id, title: r.title } }; location.hash = "#/publicar"; if (location.hash === "#/publicar") route(); };
    $("#later", root).onclick = () => { close(); toast("Guardado: lo encuentras en ☰ → Deseos guardados."); };
  });
}

/* Buscador de calles (calle principal + la que la cruza → esquina en el mapa).
   Lo usan el delivery y el punto de encuentro de los mensajes. */
function streetFields(k) {
  return `<div class="acwrap"><label for="${k}c1">Calle principal</label>
      <input id="${k}c1" autocomplete="off" maxlength="80" placeholder="Empieza a escribir: Amazonas, Av. 6 de Diciembre…">
      <div class="acl" id="${k}c1l" role="listbox"></div></div>
    <div class="acwrap"><label for="${k}c2">Calle que la cruza</label>
      <input id="${k}c2" autocomplete="off" maxlength="80" placeholder="Ej.: Colón">
      <div class="acl" id="${k}c2l" role="listbox"></div></div>
    <label for="${k}num">Número <span class="muted">(opcional)</span></label>
    <input id="${k}num" maxlength="20" placeholder="Ej.: N24-55">
    <div class="small dfound" id="${k}found"></div>`;
}
function bindStreetSearch(root, k, map, onPoint, near) {
  const qs = p => p ? `&lat=${p[0]}&lon=${p[1]}` : "";
  const state = { c1: null };
  for (const f of ["c1", "c2"]) {
    const inp = $(`#${k}${f}`, root), list = $(`#${k}${f}l`, root);
    let timer = 0, seq = 0, items = [], idx = -1;
    const close = () => { list.innerHTML = ""; list.classList.remove("on"); idx = -1; };
    const choose = async it => {
      inp.value = it.name; close();
      if (f === "c1") { state.c1 = it; map.center(it.lat, it.lon, 16); }
      await corner();
      if (f === "c1") $(`#${k}c2`, root).focus();
    };
    inp.addEventListener("input", () => {
      clearTimeout(timer);
      const q = inp.value.trim();
      if (q.length < 2) return close();
      timer = setTimeout(async () => {
        const my = ++seq;
        const c1 = f === "c2" ? $(`#${k}c1`, root).value.trim() : "";
        const r = await api(`/api/calles?q=${encodeURIComponent(q)}${qs(near())}${c1 ? "&cruza=" + encodeURIComponent(c1) : ""}`).catch(() => []);
        if (my !== seq) return;
        items = r; idx = -1;
        list.innerHTML = r.length ? r.map((it, i) => `<button type="button" role="option" data-i="${i}"><b>${esc(it.name)}</b>
            <span class="muted">${it.km != null ? `a ${it.km} km` : ""}</span></button>`).join("")
          : `<div class="small muted" style="padding:8px">${f === "c2" ? "No encontramos una calle con ese nombre que cruce la principal." : "No encontramos esa calle; revisa cómo se escribe."}</div>`;
        list.classList.add("on");
      }, 180);
    });
    list.addEventListener("pointerdown", ev => { const b = ev.target.closest("[data-i]"); if (b) { ev.preventDefault(); choose(items[+b.dataset.i]); } });
    inp.addEventListener("keydown", ev => {
      const bs = $$("[data-i]", list);
      if (!bs.length) return;
      if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
        ev.preventDefault(); idx = (idx + (ev.key === "ArrowDown" ? 1 : -1) + bs.length) % bs.length;
        bs.forEach((b, i) => b.classList.toggle("sel", i === idx));
      } else if (ev.key === "Enter" && idx >= 0) { ev.preventDefault(); choose(items[idx]); }
      else if (ev.key === "Escape") close();
    });
    inp.addEventListener("blur", () => setTimeout(close, 150));
  }
  async function corner() {
    const a = $(`#${k}c1`, root).value.trim(), b = $(`#${k}c2`, root).value.trim(), out = $(`#${k}found`, root);
    if (!a || !b) { out.textContent = ""; return; }
    // primero cerca de lo que se ve en el mapa; si no, cerca del centro de Quito
    let r = null;
    for (const p of [near(), state.c1 ? [state.c1.lat, state.c1.lon] : null, [-0.1950, -78.4950]]) {
      if (!p && r) continue;
      r = await api(`/api/esquina?a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}${qs(p)}`).catch(() => ({}));
      if (r && r.lat != null) break;
    }
    if (r && r.lat != null) {
      map.center(r.lat, r.lon, 17); onPoint(r.lat, r.lon);
      out.innerHTML = `📍 Marcamos la esquina <b>${esc(a)} y ${esc(b)}</b>. Si no es exacto, toca el mapa para afinar.`;
    } else out.innerHTML = `No encontramos dónde se cruzan esas calles. Toca el mapa para marcar el punto.`;
  }
  return { address: () => { const a = $(`#${k}c1`, root).value.trim(), b = $(`#${k}c2`, root).value.trim(), n = $(`#${k}num`, root).value.trim();
    return a ? `${a}${n ? " " + n : ""}${b ? " y " + b : ""}` : ""; } };
}

// ----------------------------------------------------------------- mapa
/* Un mapa mínimo, sin librerías ni servicios de pago: teselas libres de
   OpenStreetMap, arrastrar para moverse, ＋/− para acercar, tocar para marcar. */
/* v0.12: dirección de un lugar fijo (una Hueca): barrio, calle principal, calle que cruza,
   número y referencia, con un mapa que se centra en la esquina y se afina tocándolo. */
function placeFields(k, init = {}) {
  return `<div class="dpt placebox">
    <label for="${k}bar">Barrio <span class="muted">(opcional; ayuda a encontrar las calles)</span></label>
    <input id="${k}bar" list="${k}barl" maxlength="80" placeholder="Ej.: La Floresta" value="${esc(init.barrio || "")}"><datalist id="${k}barl"></datalist>
    <div class="acwrap"><label for="${k}c1">Calle principal</label>
      <input id="${k}c1" autocomplete="off" maxlength="80" placeholder="Empieza a escribir: Madrid, Av. 6 de Diciembre…" value="${esc(init.c1 || init.addr || "")}">
      <div class="acl" id="${k}c1l" role="listbox"></div></div>
    <div class="acwrap"><label for="${k}c2">Calle que la cruza</label>
      <input id="${k}c2" autocomplete="off" maxlength="80" placeholder="Ej.: Andalucía" value="${esc(init.c2 || "")}">
      <div class="acl" id="${k}c2l" role="listbox"></div></div>
    <label for="${k}num">Número de casa o local <span class="muted">(opcional)</span></label>
    <input id="${k}num" maxlength="20" placeholder="Ej.: E14-120">
    <div class="small dfound" id="${k}found">${init.lat ? "📍 Así está marcada ahora. Toca el mapa para moverla." : ""}</div>
    <div class="osm" id="map${k}"></div>
    <div class="small muted">Al elegir las dos calles, el punto va solo a la esquina. Si hace falta, toca el mapa para afinarlo; ＋ y − para acercar, ◎ usa tu ubicación.</div>
    <label for="${k}ref">Referencia <span class="muted">(opcional)</span></label>
    <input id="${k}ref" maxlength="200" placeholder="Ej.: frente al parque, local con toldo rojo" value="${esc(init.ref || "")}"></div>`;
}
async function barriosCoords() {
  if (!S.bcoords) S.bcoords = (await api("/api/deliveries").catch(() => ({}))).barrios || [];
  return S.bcoords;
}
function bindPlace(root, k, init = {}) {
  const pts = { [k]: init.lat ? [init.lat, init.lon] : null }, street = {};
  let near = pts[k], B = [];
  const nearestB = (lat, lon) => (B.reduce((m, b) => { const d = (b.lat - lat) ** 2 + (b.lon - lon) ** 2; return !m || d < m.d ? { d, b } : m; }, null) || {}).b?.name;
  const map = osmMap($(`#map${k}`, root), { pick: k, points: pts, center: pts[k] || undefined, zoom: pts[k] ? 17 : 13,
    onPick: (lat, lon) => { near = [lat, lon]; const bar = $(`#${k}bar`, root); if (!bar.value) { const n = nearestB(lat, lon); if (n) bar.value = n; } } });
  barriosCoords().then(b => { B = b; $(`#${k}barl`, root).innerHTML = B.map(x => `<option value="${esc(x.name)}">`).join(""); });
  $(`#${k}bar`, root).addEventListener("change", ev => {
    const b = B.find(x => x.name.toLowerCase() === ev.target.value.trim().toLowerCase());
    if (b) { map.center(b.lat, b.lon, 16); near = [b.lat, b.lon]; }
    corner();
  });
  const qs = p => p ? `&lat=${p[0]}&lon=${p[1]}` : "";
  for (const f of ["c1", "c2"]) {
    const inp = $(`#${k}${f}`, root), list = $(`#${k}${f}l`, root);
    let timer = 0, seq = 0, items = [];
    const close = () => { list.innerHTML = ""; list.classList.remove("on"); };
    const choose = async it => {
      inp.value = it.name; close(); street[f] = it;
      if (f === "c1") { map.center(it.lat, it.lon, 16); if (!near) near = [it.lat, it.lon]; }
      await corner();
      if (f === "c1") $(`#${k}c2`, root).focus();
    };
    inp.addEventListener("input", () => {
      street[f] = null; clearTimeout(timer);
      const q = inp.value.trim();
      if (q.length < 2) return close();
      timer = setTimeout(async () => {
        const my = ++seq, c1 = f === "c2" ? $(`#${k}c1`, root).value.trim() : "";
        const r = await api(`/api/calles?q=${encodeURIComponent(q)}${qs(near)}${c1 ? "&cruza=" + encodeURIComponent(c1) : ""}`).catch(() => []);
        if (my !== seq) return;
        items = r;
        list.innerHTML = r.length ? r.map((it, i) => `<button type="button" role="option" data-i="${i}"><b>${esc(it.name)}</b>
            <span class="muted">${it.km != null ? `a ${it.km} km` : ""}${nearestB(it.lat, it.lon) ? " · " + esc(nearestB(it.lat, it.lon)) : ""}</span></button>`).join("")
          : `<div class="small muted" style="padding:8px">${f === "c2" ? "No encontramos una calle con ese nombre que cruce la principal." : "No encontramos esa calle; revisa cómo se escribe."}</div>`;
        list.classList.add("on");
      }, 180);
    });
    list.addEventListener("pointerdown", ev => { const b = ev.target.closest("[data-i]"); if (b) { ev.preventDefault(); choose(items[+b.dataset.i]); } });
    inp.addEventListener("blur", () => setTimeout(close, 150));
  }
  async function corner() {
    const a = $(`#${k}c1`, root).value.trim(), b = $(`#${k}c2`, root).value.trim(), out = $(`#${k}found`, root);
    if (!a || !b) return;
    const p = near || (street.c1 ? [street.c1.lat, street.c1.lon] : null);
    const r = await api(`/api/esquina?a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}${qs(p)}`).catch(() => ({}));
    if (r && r.lat != null) {
      pts[k] = [r.lat, r.lon]; near = pts[k]; map.center(r.lat, r.lon, 17);
      out.innerHTML = `📍 Marcamos la esquina <b>${esc(a)} y ${esc(b)}</b>. Si no es exacto, toca el mapa para afinar.`;
      const bar = $(`#${k}bar`, root); if (!bar.value) { const n = nearestB(r.lat, r.lon); if (n) bar.value = n; }
    } else out.innerHTML = `No encontramos dónde se cruzan esas calles. Toca el mapa para marcar el lugar.`;
  }
  return {
    get(label) {
      if (!pts[k]) throw new Error(`Marca en el mapa dónde está ${label}.`);
      const c1 = $(`#${k}c1`, root).value.trim(), c2 = $(`#${k}c2`, root).value.trim(), n = $(`#${k}num`, root).value.trim();
      if (!c1) throw new Error(`Escribe la calle principal de ${label}.`);
      return { lat: pts[k][0], lon: pts[k][1], addr: `${c1}${n ? " " + n : ""}${c2 ? " y " + c2 : ""}`,
               barrio: $(`#${k}bar`, root).value.trim(), ref: $(`#${k}ref`, root).value.trim() };
    },
  };
}
/* Mapa de solo lectura de una Hueca, con el enlace de Google Maps para llegar. */
function huecaBox(h, title = "") {
  if (!h) return "";
  return `<div class="huecabox"><div class="row between"><b>🍢 ${esc(h.name)}</b>${title ? `<span class="small muted">${esc(title)}</span>` : ""}</div>
    <div class="small">${esc(h.addr)}${h.barrio ? " · " + esc(h.barrio) : ""}${h.ref ? `<div class="muted">${esc(h.ref)}</div>` : ""}</div>
    <div class="osm small-osm" data-hmap="${h.lat},${h.lon}"></div>
    <a class="btn soft block" target="_blank" rel="noopener" href="https://www.google.com/maps/dir/?api=1&destination=${h.lat},${h.lon}">🧭 Cómo llegar · abrir en Google Maps</a></div>`;
}
function bindHuecaMaps(root) {
  $$("[data-hmap]", root).forEach(el => {
    if (el.dataset.on) return; el.dataset.on = 1;
    const [lat, lon] = el.dataset.hmap.split(",").map(Number);
    osmMap(el, { points: { h: [lat, lon] }, center: [lat, lon], zoom: 16 });
  });
}

function osmMap(el, o = {}) {
  const T = 256, pts = o.points || {};
  let z = o.zoom || 13, c = o.center || [-0.2100, -78.4950];
  if (o.fit) {
    const ps = Object.values(pts).filter(Boolean);
    if (ps.length) {
      c = [ps.reduce((a, p) => a + p[0], 0) / ps.length, ps.reduce((a, p) => a + p[1], 0) / ps.length];
      const span = Math.max(...ps.map(p => Math.abs(p[0] - c[0])), ...ps.map(p => Math.abs(p[1] - c[1])), 0.002);
      z = Math.max(11, Math.min(16, Math.floor(Math.log2(0.6 * 360 / (span * 2 * 4)))));
    }
  }
  el.innerHTML = `<div class="tiles"></div><div class="pins"></div>
    <div class="mz"><button type="button" data-z="1" aria-label="Acercar">＋</button><button type="button" data-z="-1" aria-label="Alejar">−</button>${o.pick ? `<button type="button" data-gps aria-label="Mi ubicación">◎</button>` : ""}</div>
    <a class="attr" href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">© OpenStreetMap</a>`;
  const tiles = el.querySelector(".tiles"), pins = el.querySelector(".pins");
  const proj = (lat, lon) => { const n = T * 2 ** z, sl = Math.sin(lat * Math.PI / 180);
    return [(lon + 180) / 360 * n, (0.5 - Math.log((1 + sl) / (1 - sl)) / (4 * Math.PI)) * n]; };
  const unproj = (x, y) => { const n = T * 2 ** z, k = Math.PI - 2 * Math.PI * y / n;
    return [180 / Math.PI * Math.atan(0.5 * (Math.exp(k) - Math.exp(-k))), x / n * 360 - 180]; };
  let frame = 0;
  const draw = () => {
    cancelAnimationFrame(frame);
    frame = requestAnimationFrame(() => {
      const W = el.clientWidth || 300, H = el.clientHeight || 220, [cx, cy] = proj(c[0], c[1]), x0 = cx - W / 2, y0 = cy - H / 2, n = 2 ** z;
      let h = "";
      for (let tx = Math.floor(x0 / T); tx <= Math.floor((x0 + W) / T); tx++)
        for (let ty = Math.floor(y0 / T); ty <= Math.floor((y0 + H) / T); ty++) {
          if (ty < 0 || ty >= n) continue;
          h += `<img src="https://tile.openstreetmap.org/${z}/${((tx % n) + n) % n}/${ty}.png" style="left:${Math.round(tx * T - x0)}px;top:${Math.round(ty * T - y0)}px" alt="" draggable="false">`;
        }
      tiles.innerHTML = h;
      pins.innerHTML = Object.entries(pts).filter(([, p]) => p).map(([k, p]) => {
        const [px, py] = proj(p[0], p[1]);
        return `<i class="pin ${k}" style="left:${px - x0}px;top:${py - y0}px"></i>`;
      }).join("");
    });
  };
  let drag = null;
  el.addEventListener("pointerdown", ev => {
    if (ev.target.closest(".mz,.attr")) return;
    drag = { x: ev.clientX, y: ev.clientY, c: [...c], moved: 0 }; el.setPointerCapture(ev.pointerId);
  });
  el.addEventListener("pointermove", ev => {
    if (!drag) return;
    const dx = ev.clientX - drag.x, dy = ev.clientY - drag.y;
    drag.moved = Math.max(drag.moved, Math.abs(dx) + Math.abs(dy));
    const [px, py] = proj(drag.c[0], drag.c[1]);
    c = unproj(px - dx, py - dy); draw();
  });
  el.addEventListener("pointerup", ev => {
    const d = drag; drag = null;
    if (!d || d.moved > 6 || !o.pick) return;
    const r = el.getBoundingClientRect(), [cx, cy] = proj(c[0], c[1]);
    const [lat, lon] = unproj(cx - r.width / 2 + (ev.clientX - r.left), cy - r.height / 2 + (ev.clientY - r.top));
    pts[o.pick] = [lat, lon]; draw(); o.onPick && o.onPick(lat, lon);
  });
  el.addEventListener("wheel", ev => { ev.preventDefault(); z = Math.max(10, Math.min(19, z + (ev.deltaY < 0 ? 1 : -1))); draw(); }, { passive: false });
  el.querySelectorAll("[data-z]").forEach(b => b.onclick = () => { z = Math.max(10, Math.min(19, z + +b.dataset.z)); draw(); });
  const gps = el.querySelector("[data-gps]");
  if (gps) gps.onclick = () => getPos().then(p => {
    c = [p.coords.latitude, p.coords.longitude]; z = 17; pts[o.pick] = [...c]; draw(); o.onPick && o.onPick(c[0], c[1]);
  }, e => toast(geoError(e)));
  draw();
  return { redraw: draw, center: (lat, lon, zz) => { c = [lat, lon]; if (zz) z = zz; draw(); }, getCenter: () => [...c] };
}
