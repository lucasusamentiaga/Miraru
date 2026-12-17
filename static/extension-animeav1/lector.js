// Miraru — manga y manhwa en cualquier web (v1.12; reescrito en la 1.20).
//
// No hace falta una lista de lectores: se mira lo que dice la propia página.
// Si el título o la dirección dicen «Capítulo 1100» / «Chapter 150» / «Cap. 12.5»
// y la página tiene pinta de lector (muchas imágenes altas seguidas), cuando
// llegas al final del capítulo (o llevas un buen rato en él) se manda a Miraru
// el título y el número. Miraru solo lo apunta si el título es, entero, el de
// un manga de AniList o de tu lista; si duda, te deja elegir la obra aquí
// mismo y se acuerda para la próxima. Al pasar al capítulo siguiente (aunque
// la web no recargue la página) se vuelve a mirar.
//
// v1.20: reglas para las webs más usadas (ManhwaWeb con sus otros títulos y
// la lista de capítulos, WEBTOON), capítulos con decimales y «¿Qué obra es?»
// cuando el título está traducido.
//
// No lee nada más de la página: ni textos, ni cuentas, ni lo que escribes.
(function () {
  'use strict';
  const EN_PRUEBAS = typeof module !== 'undefined';
  if (!EN_PRUEBAS) {
    if (window.__miraruLector) return;
    window.__miraruLector = true;
  }
  const NUM = '(\\d{1,5}(?:[.,]\\d{1,2})?)';
  const RE_CAP = new RegExp('(?:cap[ií]tulo|chapter|chap\\.?|ch\\.?|cap\\.?|chapitre|kapitel|capitolo|episodio|episode|[ée]pisode|folge|ep\\.?|#)\\s*[-:#]?\\s*' + NUM, 'i');
  const RE_URL = /(?:cap[ií]tulo|chapter|chap|capitulo|cap|ch|c|chapitre|kapitel|episode|episodio|ep)[-_/=]?(\d{1,5}(?:[.-]\d{1,2})?)(?:\/|$|[?#._-])/i;
  const SEP = /\s+[|–—·•»]\s+|\s+-\s+/;

  function numero(t) { return parseFloat(String(t).replace(',', '.').replace(/-(\d{1,2})$/, '.$1')); }
  // 12.00 → 12; 12.5 → 12.5
  function redondo(n) { return Math.round(n * 100) / 100; }

  // «One Piece Capítulo 1100 - Leer Manga Online | TuMangaOnline» → {titulo: One Piece, capitulo: 1100}
  function leerTitulo(titulo, url) {
    const t = String(titulo || '').replace(/\s+/g, ' ').trim();
    const m = t.match(RE_CAP);
    let cap = m ? numero(m[1]) : NaN, nombre = '';
    if (m) {
      // Lo que va antes de «Capítulo N» (en su trozo del título)
      const antes = t.slice(0, m.index).split(SEP).filter(Boolean);
      nombre = (antes.pop() || '').replace(/[-:|,–—\s]+$/, '').replace(/\b(?:vol\.?|volume|tomo)\s*\d+\s*$/i, '').trim();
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
    nombre = nombre.replace(/\b(manga|manhwa|manhua|leer|read|online|raw|webtoon|novela)\b/gi, ' ').replace(/\s+/g, ' ').trim();
    if (!nombre || !(cap > 0) || nombre.length < 2 || nombre.length > 150) return null;
    return {titulo: nombre, capitulo: redondo(cap)};
  }

  // ── Reglas por web (lo que la página no dice en el título) ───────────────
  // ManhwaWeb: /leer/<obra>_<id>-<capítulo>_<n>; su API da los otros títulos
  // (inglés, romaji) y la lista de capítulos.
  function urlManhwaweb(url) {
    const m = String(url || '').match(/manhwaweb\.com\/leer\/([a-z0-9-]+_\d+)-(\d{1,5}(?:\.\d{1,2})?)(?:_\d+)?\/?(?:[?#]|$)/i);
    return m ? {obra: m[1], capitulo: redondo(parseFloat(m[2]))} : null;
  }
  function fichaManhwaweb(d) {
    if (!d || typeof d !== 'object') return null;
    const titulos = [d.the_real_name, d.name_esp, ...(Array.isArray(d.others_name) ? d.others_name : [])]
      .map(x => String(x || '').trim()).filter(x => x.length >= 2);
    const caps = (Array.isArray(d.chapters) ? d.chapters : []).map(c => Number(c && c.chapter)).filter(n => n > 0);
    return {titulos: [...new Set(titulos)], ultimo: caps.length ? Math.max(...caps) : 0};
  }
  // WEBTOON: ?episode_no=N y el nombre de la serie en la cabecera.
  function urlWebtoon(url) {
    const m = String(url || '').match(/webtoons\.com\/[a-z-]+\/[^/]+\/([^/]+)\/[^?]*\?(?:.*&)?episode_no=(\d{1,5})/i);
    return m ? {slug: m[1], capitulo: parseInt(m[2], 10)} : null;
  }

  const REGLAS = [
    {host: /(^|\.)manhwaweb\.com$/, async leer(doc, url) {
      const u = urlManhwaweb(url);
      if (!u) return null;
      let ficha = null;
      try {
        const r = await fetch('https://api.manhwaweb.com/manhwa/see/' + encodeURIComponent(u.obra), {credentials: 'omit'});
        if (r.ok) ficha = fichaManhwaweb(await r.json());
      } catch (_) { /* sin la API: con el título de la página */ }
      const titulos = ficha && ficha.titulos.length ? ficha.titulos : [];
      if (!titulos.length) {
        const d = leerTitulo(doc.title, url);
        if (d) titulos.push(d.titulo);
      }
      if (!titulos.length) return null;
      return {titulo: titulos[0], alternativos: titulos.slice(1, 8), capitulo: u.capitulo, lector: true,
              obra: {sitio: 'manhwaweb', id: u.obra, ultimo: ficha ? ficha.ultimo : 0,
                     url: 'https://manhwaweb.com/manhwa/' + u.obra}};
    }},
    {host: /(^|\.)webtoons\.com$/, async leer(doc, url) {
      const u = urlWebtoon(url);
      if (!u) return null;
      const h = doc.querySelector('.subj_info .subj, h1.subj, .info .subj');
      const nombre = ((h && h.textContent) || u.slug.replace(/-/g, ' ')).replace(/\s+/g, ' ').trim();
      return nombre ? {titulo: nombre, capitulo: u.capitulo, lector: true} : null;
    }},
  ];

  // ¿Es un lector? Varias imágenes altas (las páginas del capítulo).
  function pareceLector(doc) {
    let altas = 0;
    for (const im of doc.images) {
      const w = im.naturalWidth || im.width, h = im.naturalHeight || im.height;
      if (w >= 300 && h >= 400 && h / w > 1.1) altas++;
      if (altas >= 2) return true;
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
    const sel = [...doc.querySelectorAll('select')].find(x => /cap|chap|ch\b|episod/i.test((x.name || '') + (x.id || '') + (x.className || '')));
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
  // v1.23: reglas descargadas (reglas.json, solo datos y ya validadas por la
  // extensión). Van después de las de aquí y antes de lo genérico.
  async function detectarTodo(doc, url, host, remotas) {
    const regla = REGLAS.find(r => r.host.test(host || ''));
    if (regla) {
      try {
        const d = await regla.leer(doc, url);
        if (d) return d;
      } catch (_) { /* la regla falla: lo genérico */ }
    }
    const R = (typeof self !== 'undefined' && self.MiraruReglas) || (EN_PRUEBAS ? require('./reglas.js') : null);
    if (R && remotas) {
      try {
        const d = R.leerConRegla(R.reglaLector(remotas, host), doc, url);
        if (d) return d;
      } catch (_) { /* regla rota: lo genérico */ }
    }
    return detectar(doc, url);
  }

  // Leído = has llegado al final (o casi), o llevas un buen rato en el capítulo
  // (lectores de una página por pantalla, donde no se baja).
  function leido(bajado, segundos) { return bajado >= 0.82 || segundos >= 150; }

  if (EN_PRUEBAS) {
    module.exports = {leerTitulo, candidatos, detectar, detectarTodo, urlManhwaweb, fichaManhwaweb, urlWebtoon, leido};
    return;
  }

  let _remotas;
  async function reglasRemotas() {
    if (_remotas !== undefined) return _remotas;
    try { _remotas = (await chrome.storage.local.get('reglas')).reglas || null; } catch (_) { _remotas = null; }
    return _remotas;
  }

  const enviados = new Set();
  let actual = null, inicio = 0, revisando = null, excluida = false;
  try {
    chrome.storage.local.get('lector_excluir').then(({lector_excluir = []}) => {
      excluida = lector_excluir.includes(location.hostname);
    }).catch(() => {});
  } catch (_) {}

  const TXT = {
    es: ['Deshacer', 'No apuntar en esta web', 'Añadido a tu manga · cap. ', 'Cap. ', ' apuntado', '¿Qué obra es?',
         'Elige cuál es y Miraru lo recordará.', 'Ninguna', 'Cerrar'],
    en: ['Undo', "Don't track on this site", 'Added to your manga · ch. ', 'Ch. ', ' logged', 'Which series is this?',
         'Pick the right one and Miraru will remember it.', 'None of these', 'Close'],
    fr: ['Annuler', 'Ne pas suivre sur ce site', 'Ajouté à tes mangas · ch. ', 'Ch. ', ' noté', "C'est quelle œuvre ?",
         'Choisis la bonne et Miraru s’en souviendra.', 'Aucune', 'Fermer'],
    de: ['Rückgängig', 'Auf dieser Seite nicht erfassen', 'Zu deinen Mangas hinzugefügt · Kap. ', 'Kap. ', ' erfasst', 'Welches Werk ist das?',
         'Wähle das richtige, Miraru merkt es sich.', 'Keins davon', 'Schließen'],
    pt: ['Desfazer', 'Não registrar neste site', 'Adicionado aos seus mangás · cap. ', 'Cap. ', ' registrado', 'Qual obra é essa?',
         'Escolha a certa e o Miraru vai lembrar.', 'Nenhuma', 'Fechar'],
  };
  let idioma = (navigator.language || 'es').slice(0, 2);
  try {
    chrome.storage.local.get(['idioma', 'idiomaMiraru']).then(r => {
      const l = (r && (r.idioma || r.idiomaMiraru)) || '';
      if (TXT[l]) idioma = l;
    }).catch(() => {});
  } catch (_) {}
  const tx = i => (TXT[idioma] || TXT.es)[i];

  const ESTILO = `
    .c{display:flex;align-items:center;gap:10px;max-width:360px;padding:10px 12px 10px 14px;border-radius:12px;background:#16131f;color:#edecf4;
       border:1px solid #2f2847;box-shadow:0 10px 30px rgba(0,0,0,.45);font:13px/1.35 "Segoe UI",system-ui,sans-serif;
       animation:e .32s cubic-bezier(.22,1,.36,1)}
    @keyframes e{from{opacity:0;transform:translateY(8px)}}
    @media (prefers-reduced-motion:reduce){.c,.e{animation:none}}
    .t{flex:1;min-width:0}.t b{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
    .t small{color:#b3abcf}
    button{border:0;background:none;color:#c4b5fd;font:700 12px inherit;cursor:pointer;padding:6px 6px;border-radius:7px}
    button:hover,button:focus-visible{background:#231d36;outline:none}
    .e{width:340px;max-width:calc(100vw - 36px);padding:14px;border-radius:14px;background:#16131f;color:#edecf4;border:1px solid #2f2847;
       box-shadow:0 14px 40px rgba(0,0,0,.5);font:13px/1.35 "Segoe UI",system-ui,sans-serif;animation:e .32s cubic-bezier(.22,1,.36,1)}
    .e h2{margin:0 0 2px;font-size:15px}.e p{margin:0 0 10px;color:#b3abcf}
    .o{display:flex;gap:10px;align-items:center;width:100%;text-align:left;padding:6px;border-radius:10px;color:#edecf4;font-weight:600}
    .o img,.o i{width:34px;height:48px;border-radius:5px;object-fit:cover;flex:none;background:#231d36}
    .o span{min-width:0}.o small{display:block;color:#b3abcf;font-weight:500;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
    .p{display:flex;justify-content:space-between;margin-top:8px}`;

  function burbuja() {
    const host = document.createElement('div');
    host.style.cssText = 'position:fixed;right:18px;bottom:18px;z-index:2147483000';
    const sh = host.attachShadow({mode: 'open'});
    return {host, sh};
  }

  // Aviso pequeño abajo a la derecha (en su propia burbuja: la web no le cambia el estilo).
  function avisar(r) {
    if (r && r.accion === 'elegir' && Array.isArray(r.opciones) && r.opciones.length) return elegir(r);
    if (!r || !r.ok || !r.nombre || r.accion === 'ya estaba') return;
    const {host, sh} = burbuja();
    sh.innerHTML = `<style>${ESTILO}</style><div class="c" role="status"><span>📖</span><div class="t"><b></b><small></small></div>
      <button class="d"></button><button class="x">🚫</button></div>`;
    sh.querySelector('.d').textContent = tx(0);
    sh.querySelector('.x').title = tx(1);
    sh.querySelector('.x').setAttribute('aria-label', tx(1));
    sh.querySelector('b').textContent = r.nombre;
    const cap = String(r.capitulo);
    sh.querySelector('small').textContent = (r.accion === 'añadido' ? tx(2) : tx(3)) + cap + (r.accion === 'añadido' ? '' : tx(4));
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

  // v1.20: «¿Qué obra es?» cuando el título de la web no casa entero (suele ser
  // un título traducido). Lo elegido se recuerda en Miraru.
  function elegir(r) {
    if (document.getElementById('miraru-elegir')) return;
    const {host, sh} = burbuja();
    host.id = 'miraru-elegir';
    sh.innerHTML = `<style>${ESTILO}</style><div class="e" role="dialog" aria-labelledby="t"><h2 id="t"></h2><p></p><div class="l"></div>
      <div class="p"><button class="n"></button><button class="x"></button></div></div>`;
    sh.querySelector('h2').textContent = tx(5);
    sh.querySelector('p').textContent = tx(6);
    sh.querySelector('.n').textContent = tx(7);
    sh.querySelector('.x').textContent = tx(8);
    const lista = sh.querySelector('.l');
    const mandar = async id => {
      host.remove();
      if (!actual) return;
      try {
        const res = await chrome.runtime.sendMessage({tipo: 'manga-elegir', titulo: actual.titulo, alternativos: actual.alternativos || [],
                                                      capitulo: actual.capitulo, anilist_id: id, obra: actual.obra || null});
        avisar(res);
      } catch (_) {}
    };
    r.opciones.slice(0, 5).forEach(o => {
      const b = document.createElement('button');
      b.className = 'o';
      b.type = 'button';
      const img = document.createElement(o.imagen ? 'img' : 'i');
      if (o.imagen) { img.src = o.imagen; img.alt = ''; img.referrerPolicy = 'no-referrer'; }
      const s = document.createElement('span');
      s.textContent = o.titulo;
      const sm = document.createElement('small');
      sm.textContent = [o.original !== o.titulo ? o.original : '', o.formato, o.capitulos ? o.capitulos + ' cap.' : ''].filter(Boolean).join(' · ');
      s.appendChild(sm);
      b.append(img, s);
      b.onclick = () => mandar(o.id);
      lista.appendChild(b);
    });
    sh.querySelector('.n').onclick = () => mandar(0);
    sh.querySelector('.x').onclick = () => host.remove();
    (document.body || document.documentElement).appendChild(host);
  }

  function enviar() {
    if (!actual || excluida || enviados.has(actual.clave)) return;
    enviados.add(actual.clave);
    try {
      chrome.runtime.sendMessage({tipo: 'manga-leido', titulo: actual.titulo, alternativos: actual.alternativos || [],
                                  capitulo: actual.capitulo, obra: actual.obra || null,
                                  url: location.origin + location.pathname}).then(avisar).catch(() => {});
    } catch (_) { /* extensión actualizada: se ignora */ }
  }

  function comprobar() {
    if (!actual || enviados.has(actual.clave)) return;
    const alto = Math.max(document.documentElement.scrollHeight, document.body ? document.body.scrollHeight : 0);
    const bajado = (scrollY + innerHeight) / Math.max(1, alto);
    if (leido(bajado, (Date.now() - inicio) / 1000)) enviar();
  }

  // Lo barato primero: si ni el título ni la dirección hablan de un capítulo,
  // no se mira nada más (ni imágenes ni la página).
  let pinta = null, mirando = false;
  async function mirar() {
    if (excluida) { actual = null; return; }
    if (mirando) return;
    mirando = true;
    try {
      pinta = await detectarTodo(document, location.href, location.hostname, await reglasRemotas());
    } finally { mirando = false; }
    if (!pinta || (!pinta.lector && !pareceLector(document))) { actual = null; return; }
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
