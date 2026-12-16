// Miraru — manga en cualquier web (v1.12).
//
// No hay una lista de lectores: se mira lo que dice la propia página. Si el
// título o la dirección dicen «Capítulo 1100» / «Chapter 150» / «Cap. 12» y la
// página tiene pinta de lector (muchas imágenes altas seguidas), cuando de
// verdad lo estás leyendo (has bajado más de la mitad o llevas 90 s) se manda
// a Miraru el título y el número. Miraru solo lo apunta si el título es,
// entero, el de un manga de AniList o de tu lista. Al pasar al capítulo
// siguiente (aunque la web no recargue la página) se vuelve a mirar.
//
// No lee nada más de la página: ni textos, ni cuentas, ni lo que escribes.
(function () {
  'use strict';
  const EN_PRUEBAS = typeof module !== 'undefined';
  if (!EN_PRUEBAS) {
    if (window.__miraruLector) return;
    window.__miraruLector = true;
  }
  const RE_CAP = /(?:cap[ií]tulo|chapter|chap\.?|ch\.?|cap\.?|chapitre|kapitel|episodio|ep\.?|#)\s*[-:#]?\s*(\d{1,5}(?:[.,]\d{1,2})?)/i;
  const RE_URL = /(?:cap[ií]tulo|chapter|chap|capitulo|cap|ch|c|chapitre|kapitel)[-_/=]?(\d{1,5}(?:[.-]\d{1,2})?)(?:\/|$|[?#.-])/i;
  const SEP = /\s+[|–—·•»]\s+|\s+-\s+/;

  function numero(t) { return parseFloat(String(t).replace(',', '.').replace(/-(\d)$/, '.$1')); }

  // «One Piece Capítulo 1100 - Leer Manga Online | TuMangaOnline» → {titulo: One Piece, capitulo: 1100}
  function leerTitulo(titulo, url) {
    const t = String(titulo || '').replace(/\s+/g, ' ').trim();
    const m = t.match(RE_CAP);
    let cap = m ? numero(m[1]) : NaN, nombre = '';
    if (m) {
      // Lo que va antes de «Capítulo N» (en su trozo del título)
      const antes = t.slice(0, m.index).split(SEP).filter(Boolean);
      nombre = (antes.pop() || '').replace(/[-:|,–—\s]+$/, '').trim();
      if (!nombre) {
        // «Capítulo 5 - One Piece | Web»: el trozo siguiente
        const despues = t.slice(m.index + m[0].length).split(SEP).map(s => s.trim()).filter(Boolean);
        nombre = (despues[0] || '').replace(/^[-:|,–—\s]+/, '').trim();
      }
    }
    if (!m) {
      // Sin «Capítulo»: el primer trozo del título («Blue Lock 290 | Web» o
      // «Solo Leveling | Web» con el capítulo en la dirección).
      const primero = (t.split(SEP)[0] || '').trim();
      const fin = primero.match(/^(.+?)\s+(\d{1,5}(?:[.,]\d{1,2})?)$/);
      if (fin) { nombre = fin[1]; cap = numero(fin[2]); }
      else nombre = primero;
    }
    if (!(cap > 0) && url) {
      const u = String(url).toLowerCase();
      const mu = u.match(RE_URL);
      if (mu) cap = numero(mu[1]);
    }
    nombre = nombre.replace(/\b(manga|manhwa|manhua|leer|read|online|raw)\b/gi, ' ').replace(/\s+/g, ' ').trim();
    if (!nombre || !(cap > 0) || nombre.length < 2 || nombre.length > 150) return null;
    return {titulo: nombre, capitulo: Math.floor(cap)};
  }

  // ¿Es un lector? Varias imágenes altas (las páginas del capítulo).
  function pareceLector(doc) {
    let altas = 0;
    for (const im of doc.images) {
      const w = im.naturalWidth || im.width, h = im.naturalHeight || im.height;
      if (w >= 300 && h >= 400 && h / w > 1.1) altas++;
      if (altas >= 3) return true;
    }
    // Lectores que pintan en <canvas> (MangaDex, MANGA Plus…)
    return doc.querySelectorAll('canvas').length >= 2;
  }

  // v1.13: si el título no lo dice, se mira lo que la web pone para compartir
  // (og:title), el encabezado de la página y el desplegable de capítulos.
  function candidatos(doc) {
    const c = [doc.title];
    const og = doc.querySelector('meta[property="og:title"],meta[name="twitter:title"]');
    if (og && og.content) c.push(og.content);
    const h = doc.querySelector('h1');
    if (h) c.push(h.textContent);
    const sel = [...doc.querySelectorAll('select')].find(x => /cap|chap|ch\b/i.test((x.name || '') + (x.id || '') + (x.className || '')));
    const opt = sel && sel.options[sel.selectedIndex];
    if (opt && h) c.push(h.textContent + ' ' + opt.textContent);
    return c.map(x => String(x || '').replace(/\s+/g, ' ').trim().slice(0, 300)).filter(Boolean);
  }
  function detectar(doc, url) {
    for (const t of candidatos(doc)) {
      const d = leerTitulo(t, url);
      if (d) return d;
    }
    return null;
  }

  if (EN_PRUEBAS) { module.exports = {leerTitulo, candidatos, detectar}; return; }

  const enviados = new Set();
  let actual = null, inicio = 0, revisando = null, excluida = false;
  try {
    chrome.storage.local.get('lector_excluir').then(({lector_excluir = []}) => {
      excluida = lector_excluir.includes(location.hostname);
    }).catch(() => {});
  } catch (_) {}

  const TXT = {
    es: ['Deshacer', 'No apuntar en esta web', 'Añadido a tu manga · cap. ', 'Cap. ', ' apuntado'],
    en: ['Undo', "Don't track on this site", 'Added to your manga · ch. ', 'Ch. ', ' logged'],
    fr: ['Annuler', 'Ne pas suivre sur ce site', 'Ajouté à tes mangas · ch. ', 'Ch. ', ' noté'],
    de: ['Rückgängig', 'Auf dieser Seite nicht erfassen', 'Zu deinen Mangas hinzugefügt · Kap. ', 'Kap. ', ' erfasst'],
    pt: ['Desfazer', 'Não registrar neste site', 'Adicionado aos seus mangás · cap. ', 'Cap. ', ' registrado'],
  }[(navigator.language || 'es').slice(0, 2)] || null;
  const tx = i => (TXT || {0: 'Deshacer', 1: 'No apuntar en esta web', 2: 'Añadido a tu manga · cap. ', 3: 'Cap. ', 4: ' apuntado'})[i];

  // Aviso pequeño abajo a la derecha (en su propia burbuja: la web no le cambia el estilo).
  function avisar(r) {
    if (!r || !r.ok || !r.nombre || r.accion === 'ya estaba') return;
    const host = document.createElement('div');
    host.style.cssText = 'position:fixed;right:18px;bottom:18px;z-index:2147483000';
    const sh = host.attachShadow({mode: 'open'});
    sh.innerHTML = `<style>
      .c{display:flex;align-items:center;gap:10px;max-width:360px;padding:10px 12px 10px 14px;border-radius:12px;background:#16131f;color:#edecf4;
         border:1px solid #2f2847;box-shadow:0 10px 30px rgba(0,0,0,.45);font:13px/1.35 "Segoe UI",system-ui,sans-serif;
         animation:e .32s cubic-bezier(.22,1,.36,1)}
      @keyframes e{from{opacity:0;transform:translateY(8px)}}
      @media (prefers-reduced-motion:reduce){.c{animation:none}}
      .t{flex:1;min-width:0}.t b{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
      .t small{color:#b3abcf}
      button{border:0;background:none;color:#c4b5fd;font:700 12px inherit;cursor:pointer;padding:6px 6px;border-radius:7px}
      button:hover{background:#231d36}
    </style><div class="c" role="status"><span>📖</span><div class="t"><b></b><small></small></div>
      <button class="d"></button><button class="x">🚫</button></div>`;
    sh.querySelector('.d').textContent = tx(0);
    sh.querySelector('.x').title = tx(1);
    sh.querySelector('.x').setAttribute('aria-label', tx(1));
    sh.querySelector('b').textContent = r.nombre;
    sh.querySelector('small').textContent = (r.accion === 'añadido' ? tx(2) : tx(3)) + r.capitulo + (r.accion === 'añadido' ? '' : tx(4));
    const quitar = () => host.remove();
    sh.querySelector('.d').onclick = async () => {
      quitar();
      try { await chrome.runtime.sendMessage({tipo: 'manga-deshacer', nombre: r.nombre, capitulo: r.capitulo, anterior: r.anterior || 0, accion: r.accion}); } catch (_) {}
    };
    sh.querySelector('.x').onclick = async () => {
      quitar();
      excluida = true;
      try {
        const {lector_excluir = []} = await chrome.storage.local.get('lector_excluir');
        if (!lector_excluir.includes(location.hostname)) lector_excluir.push(location.hostname);
        await chrome.storage.local.set({lector_excluir});
        await chrome.runtime.sendMessage({tipo: 'manga-deshacer', nombre: r.nombre, capitulo: r.capitulo, anterior: r.anterior || 0, accion: r.accion});
      } catch (_) {}
    };
    (document.body || document.documentElement).appendChild(host);
    setTimeout(quitar, 7000);
  }

  function enviar() {
    if (!actual || excluida || enviados.has(actual.clave)) return;
    enviados.add(actual.clave);
    try {
      chrome.runtime.sendMessage({tipo: 'manga-leido', titulo: actual.titulo, capitulo: actual.capitulo,
                                  url: location.origin + location.pathname}).then(avisar).catch(() => {});
    } catch (_) { /* extensión actualizada: se ignora */ }
  }

  function comprobar() {
    if (!actual || enviados.has(actual.clave)) return;
    const alto = Math.max(document.documentElement.scrollHeight, document.body ? document.body.scrollHeight : 0);
    const bajado = (scrollY + innerHeight) / Math.max(1, alto);
    // Leído de verdad: pasada la mitad del capítulo, o 90 s en él (lectores de una página).
    if (bajado >= 0.5 || Date.now() - inicio >= 90000) enviar();
  }

  // Lo barato primero: si ni el título ni la dirección hablan de un capítulo,
  // no se mira nada más (ni imágenes ni la página).
  let pinta = null;
  function mirar() {
    if (excluida) { actual = null; return; }
    pinta = detectar(document, location.href);
    if (!pinta || !pareceLector(document)) { actual = null; return; }
    const clave = location.hostname + '|' + pinta.titulo.toLowerCase() + '|' + pinta.capitulo;
    if (actual && actual.clave === clave) return;
    actual = Object.assign({}, pinta, {clave});
    inicio = Date.now();
  }

  // Webs que cargan el capítulo siguiente sin recargar: se vigila la dirección y el título.
  let url = location.href, titulo = document.title;
  setInterval(() => {
    if (document.hidden) return;
    if (location.href !== url || document.title !== titulo) { url = location.href; titulo = document.title; setTimeout(mirar, 1500); }
    comprobar();
  }, 2000);
  addEventListener('scroll', () => {
    if (revisando) return;
    revisando = setTimeout(() => {
      revisando = null;
      // Lectores con carga perezosa: las páginas aparecen al bajar.
      if (!actual && pinta) mirar();
      comprobar();
    }, 800);
  }, {passive: true});
  // Las imágenes tardan en cargar: se mira un par de veces.
  setTimeout(mirar, 2500);
  setTimeout(mirar, 8000);
})();
