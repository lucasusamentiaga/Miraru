// Miraru — Netflix y Crunchyroll (v1.5; v1.6: Netflix por la ficha del vídeo).
//
// Cuando terminas un episodio (pasado el 80 %), avisa a Miraru con lo que
// enseña la página: el nombre de la serie, la temporada y el episodio. Miraru
// mira en AniList qué anime es y lo apunta; lo que no es anime no se apunta.
// No lee nada más de la página ni de tu cuenta.
//
// Crunchyroll pone el vídeo dentro de un marco (iframe) de otro dominio: ese
// marco solo avisa de «visto» y la página principal pone el nombre.
(function () {
  'use strict';

  // Tras actualizar la extensión, las pestañas ya abiertas se quedan con el
  // script viejo y sin poder hablar con ella: no rompe nada, se ignora.
  function mandar(msg) {
    try { return chrome.runtime.sendMessage(msg).catch(() => {}); } catch (_) { return Promise.resolve(); }
  }

  const UMBRAL = 0.8;          // parte del episodio que tiene que haber pasado
  const MIN_SEG = 240;         // menos de 4 min: avance, tráiler o anuncio
  const EN_PRUEBAS = typeof module !== 'undefined';

  // ── Lectura de lo que enseña cada servicio ─────────────────────────────────
  // «T3:E5», «S3:E5», «St. 3: F. 5», «Temp. 3 Ep. 5», «E5», «Ep. 5»…
  function leerTemporadaEpisodio(texto) {
    const t = String(texto || '');
    // v1.16: «Temporada 1, Ep. 3», «Season 1 Episode 3», «T1 E3», «S1 · E3»…
    let m = t.match(/(?:\bT|\bS|\bSt\.?|\bTemporada|\bTemp\.?|\bSaison|\bStaffel|\bSeason)\s*(\d{1,3})\s*(?:[:·,\-|]\s*|\s+)(?:E|Ep\.?|F\.?|Folge|Episodio|Épisode|Episode|Cap\.?|Capítulo)\s*(\d{1,5})/i);
    if (m) return {temporada: +m[1], episodio: +m[2]};
    m = t.match(/\b(\d{1,2})x(\d{1,4})\b/);                    // «1x03»
    if (m) return {temporada: +m[1], episodio: +m[2]};
    m = t.match(/(?:^|\s)(?:E|Ep\.?|Episodio|Épisode|Episode|Folge|F\.)\s*(\d{1,5})\b/i);
    if (m) return {temporada: 1, episodio: +m[1]};
    return null;
  }

  // Netflix: en los controles del reproductor, [data-uia="video-title"] tiene
  // <h4>Serie</h4><span>T1:E5</span><span>Título del episodio</span>.
  // Si es una película, solo el nombre.
  function leerNetflix(doc) {
    const caja = doc.querySelector('[data-uia="video-title"]');
    if (!caja) return null;
    const h = caja.querySelector('h4');
    const spans = [...caja.querySelectorAll('span')].map(s => s.textContent.trim()).filter(Boolean);
    const serie = (h ? h.textContent : (spans.length ? '' : caja.textContent)).trim();
    if (!serie) return null;
    const te = spans.map(leerTemporadaEpisodio).find(Boolean);
    if (!te) return {servicio: 'netflix', serie};                     // película
    const tituloEp = spans.find(s => !leerTemporadaEpisodio(s)) || '';
    return {servicio: 'netflix', serie, temporada: te.temporada, episodio: te.episodio, titulo_ep: tituloEp};
  }

  // Crunchyroll: el JSON-LD de la página (TVEpisode) es lo más fiable; si no
  // está, la cabecera de la página.
  function leerCrunchyroll(doc) {
    for (const s of doc.querySelectorAll('script[type="application/ld+json"]')) {
      let j;
      try { j = JSON.parse(s.textContent); } catch (_) { continue; }
      for (const x of [].concat(j, (j && j['@graph']) || [])) {
        if (!x || !/Episode/i.test(String(x['@type'] || ''))) continue;
        const serie = (x.partOfSeries && x.partOfSeries.name) || '';
        const ep = parseInt(x.episodeNumber, 10);
        if (!serie) continue;
        const temp = x.partOfSeason || {};
        return {servicio: 'crunchyroll', serie: String(serie).trim(),
                temporada: parseInt(temp.seasonNumber, 10) || 1,
                temporada_nombre: String(temp.name || '').trim(),
                episodio: ep > 0 ? ep : null, titulo_ep: String(x.name || '').trim()};
      }
    }
    const serieEl = doc.querySelector('a.show-title-link h4, a[href*="/series/"] h4, [data-t="show-title-link"] h4');
    const tituloEl = doc.querySelector('h1.title, h1[class*="title"], [data-t="episode-title"]');
    if (!serieEl || !tituloEl) return null;
    const te = leerTemporadaEpisodio(tituloEl.textContent) || {};
    // Crunchyroll pone la temporada en un desplegable («S3: …») si la hay.
    const tSel = doc.querySelector('[data-t="season-info"], .season-info');
    const tNum = tSel && (tSel.textContent.match(/S(?:eason)?\s*(\d+)/i) || [])[1];
    return {servicio: 'crunchyroll', serie: serieEl.textContent.trim(),
            temporada: +tNum || te.temporada || 1, episodio: te.episodio || null,
            titulo_ep: tituloEl.textContent.trim()};
  }

  // v1.6: Netflix por su propia ficha del vídeo (la que usa su reproductor),
  // con el id de /watch/<id>. No depende de que los controles estén a la
  // vista (Netflix los esconde, y con ellos el nombre). Si falla, la página.
  function leerNetflixMeta(j, id) {
    const v = j && j.video;
    if (!v || !v.title) return null;
    const serie = String(v.title).trim();
    if (v.type === 'movie') return {servicio: 'netflix', serie};
    for (const t of v.seasons || []) {
      for (const e of t.episodes || []) {
        if (String(e.id || e.episodeId) === String(id)) {
          return {servicio: 'netflix', serie, temporada: Number(t.seq) || 1, episodio: Number(e.seq) || null,
                  temporada_nombre: '', titulo_ep: String(e.title || '').trim()};
        }
      }
    }
    return null;
  }

  // ── v1.16: las demás plataformas (se activan desde la ventana de la extensión) ──
  // Cada una pone el nombre en un sitio distinto; si cambian la web, quedan la
  // ficha que el navegador enseña en sus controles multimedia (mediaSession) y
  // el título de la pestaña.
  const PLATAFORMAS = [
    {id: 'primevideo', host: /(^|\.)primevideo\.com$|(^|\.)amazon\.(com|es|co\.uk|de|fr|it)$/,
     serie: ['.atvwebplayersdk-title-text', '[data-testid="title-text"]', '[class*="atvwebplayersdk-title"]',
             '[data-automation-id="title"]'],
     ep: ['.atvwebplayersdk-subtitle-text', '[data-testid="subtitle-text"]', '[class*="atvwebplayersdk-subtitle"]',
          '[data-automation-id="subtitle"]']},
    {id: 'disneyplus', host: /(^|\.)disneyplus\.com$/,
     serie: ['.title-field', '[data-testid="title-field"]', '.title-bug-area .title'],
     ep: ['.subtitle-field', '[data-testid="subtitle-field"]']},
    {id: 'max', host: /(^|\.)max\.com$|(^|\.)hbomax\.com$/,
     serie: ['[data-testid="player-ux-asset-title"]', '[class*="TitleContainer"] h1'],
     ep: ['[data-testid="player-ux-season-episode"]', '[data-testid="player-ux-asset-subtitle"]']},
    {id: 'appletv', host: /^tv\.apple\.com$/, serie: ['.video-title', '[data-testid="title"]'], ep: ['.video-subtitle']},
    {id: 'skyshowtime', host: /(^|\.)skyshowtime\.com$/, serie: ['[data-testid="playback-title"]', '.playback-header__title'],
     ep: ['[data-testid="playback-subtitle"]', '.playback-header__subtitle']},
    {id: 'movistarplus', host: /(^|\.)movistarplus\.es$/, serie: ['.player-title', '[class*="player"] h1'], ep: ['.player-subtitle']},
    {id: 'filmin', host: /(^|\.)filmin\.(es|pt)$/, serie: ['.player-title', '[class*="PlayerTitle"]'], ep: ['.player-subtitle']},
    {id: 'paramountplus', host: /(^|\.)paramountplus\.com$/, serie: ['.header-title', '[class*="title"] h1'], ep: ['.header-subtitle']},
  ];
  const plataformaDe = host => PLATAFORMAS.find(p => p.host.test(host)) || null;

  const _txt = (doc, sels) => {
    for (const sel of sels || []) {
      let el = null;
      try { el = doc.querySelector(sel); } catch (_) { el = null; }
      const t = el && String(el.textContent || '').replace(/\s+/g, ' ').trim();
      if (t) return t;
    }
    return '';
  };
  // Quita «Ver », « | Prime Video», « - Disney+», «Temporada 1»… del nombre.
  // v1.21: también «Prime Video: Beast Games» (el título de la pestaña de Prime).
  const PLAT_NOMBRES = 'Amazon Prime Video|Prime Video|Amazon\\.?\\w*|Disney\\+?|HBO Max|Max|Apple TV\\+?|SkyShowtime|Movistar Plus\\+?|Filmin|Paramount\\+?';
  const PREFIJO_PLAT = new RegExp('^\\s*(?:' + PLAT_NOMBRES + ')\\s*[:|\\-–—]\\s*', 'i');
  function limpiarSerie(t) {
    return String(t || '')
      .replace(PREFIJO_PLAT, '')
      .replace(/\s*[|\-–—:]\s*(Prime Video|Amazon\.?\w*|Disney\+?|Max|HBO Max|Apple TV\+?|SkyShowtime|Movistar Plus\+?|Filmin|Paramount\+?)\s*$/i, '')
      .replace(/^(Ver|Watch|Mira|Regarder|Ansehen)\s+/i, '')
      .replace(/\s*[:\-–—,]?\s*(Temporada|Season|Saison|Staffel|T|S)\s*\d+.*$/i, '')
      .trim();
  }
  // Lo que la web enseña en sus controles multimedia: título del episodio en
  // title y la serie en artist/album en casi todas.
  function leerMedia(meta) {
    if (!meta || !meta.title) return null;
    const titulo = String(meta.title || '').trim();
    const serie = String(meta.album || meta.artist || '').trim();
    const te = leerTemporadaEpisodio(titulo) || leerTemporadaEpisodio(serie);
    if (serie && serie !== titulo) return {serie: limpiarSerie(serie) || serie, te, titulo_ep: titulo};
    return {serie: limpiarSerie(titulo) || titulo, te};
  }
  function leerPlataforma(doc, plat, meta) {
    if (!plat) return null;
    let serie = _txt(doc, plat.serie), ep = _txt(doc, plat.ep), fuente = serie ? 'web' : '';
    let te = leerTemporadaEpisodio(ep) || leerTemporadaEpisodio(serie);
    let tituloEp = ep ? ep.replace(/^.*?(?:E|Ep\.?|Episodio|Episode|Folge|F\.)\s*\d+\s*[:·\-–—.]?\s*/i, '').trim() : '';
    if (!serie) {
      const m = leerMedia(meta);
      if (m) { serie = m.serie; te = te || m.te; tituloEp = tituloEp || m.titulo_ep || ''; fuente = 'media'; }
    }
    if (!serie) { serie = limpiarSerie(doc.title || ''); fuente = 'pestaña'; }
    serie = limpiarSerie(serie) || serie;
    if (!serie) return null;
    if (!te) return {servicio: plat.id, serie, fuente};             // película (o no se sabe el episodio)
    return {servicio: plat.id, serie, temporada: te.temporada, episodio: te.episodio, titulo_ep: tituloEp, fuente};
  }
  // v1.21: cuál de dos lecturas del mismo vídeo es mejor. Antes la última siempre
  // ganaba: al esconderse los controles de Prime se leía el título de la pestaña
  // («Prime Video: Beast Games», sin episodio) y tapaba la buena.
  const PESO = {web: 3, media: 2, 'pestaña': 1};
  function mejorLectura(a, b) {
    if (!a) return b;
    if (!b) return a;
    if (!!a.episodio !== !!b.episodio) return a.episodio ? a : b;
    return (PESO[b.fuente] || 3) >= (PESO[a.fuente] || 3) ? b : a;
  }
  // Lo que se ve en la página, para saber por qué no se leyó el episodio.
  function pistas(doc, meta) {
    const out = ['titulo=' + String(doc.title || '').slice(0, 120)];
    if (meta) out.push('media=' + [meta.title, meta.artist, meta.album].filter(Boolean).join(' | ').slice(0, 200));
    const vistos = new Set();
    for (const el of doc.querySelectorAll('[class*="title" i], [class*="subtitle" i], [data-testid*="title" i], h1, h2')) {
      const t = String(el.textContent || '').replace(/\s+/g, ' ').trim();
      if (!t || t.length > 120 || vistos.has(t)) continue;
      vistos.add(t);
      out.push((el.className && typeof el.className === 'string' ? el.className.split(/\s+/)[0] : el.tagName) + '=' + t);
      if (out.length >= 16) break;
    }
    return out.join(' ; ').slice(0, 1500);
  }

  if (EN_PRUEBAS) {
    module.exports = {leerTemporadaEpisodio, leerNetflix, leerCrunchyroll, leerNetflixMeta, leerPlataforma, plataformaDe,
                      limpiarSerie, leerMedia, mejorLectura, pistas};
    return;
  }

  // ── En la página ───────────────────────────────────────────────────────────
  const host = location.hostname;
  const esNetflix = /(^|\.)netflix\.com$/.test(host);
  const esCrunchy = /(^|\.)crunchyroll\.com$/.test(host);
  const plat = (esNetflix || esCrunchy) ? null : plataformaDe(host);
  const servicio = esNetflix ? 'netflix' : esCrunchy ? 'crunchyroll' : plat ? plat.id : '';
  if (!servicio) return;
  const enMarco = window.top !== window;
  const _meta = () => { try { return navigator.mediaSession && navigator.mediaSession.metadata; } catch (_) { return null; } };
  // v1.23: selectores descargados (reglas.json, ya validados) delante de los de aquí.
  let platR = plat;
  if (plat) {
    try {
      chrome.storage.local.get('reglas').then(({reglas}) => {
        const r = reglas && reglas.plataformas && reglas.plataformas[plat.id];
        if (!r) return;
        const unir = (x, y) => [...new Set([...(Array.isArray(x) ? x : []), ...y])];
        platR = Object.assign({}, plat, {serie: unir(r.serie, plat.serie), ep: unir(r.ep, plat.ep)});
      }).catch(() => {});
    } catch (_) { /* sin almacenamiento: los de aquí */ }
  }
  const leer = () => (esNetflix ? leerNetflix(document) : esCrunchy ? leerCrunchyroll(document) : leerPlataforma(document, platR, _meta()));
  // En las plataformas nuevas no hay una URL fija del reproductor: basta un vídeo largo.
  const enReproductor = () => esNetflix ? location.pathname.startsWith('/watch/')
                                        : esCrunchy ? (enMarco || /\/watch\//.test(location.pathname))
                                        : !enMarco && [...document.querySelectorAll('video')].some(x => x.duration > MIN_SEG);

  // Netflix esconde los controles (y con ellos el nombre) a los pocos
  // segundos: se guarda lo último que se vio para este vídeo.
  let ultimo = null, ultimoUrl = '';
  function recordar() {
    if (enMarco) return;
    if (location.href !== ultimoUrl) { ultimo = null; ultimoUrl = location.href; }
    const d = leer();
    if (d) ultimo = mejorLectura(ultimo, d);
  }

  // Para enseñar los controles un momento (y leer el nombre) si hace falta.
  function despertarControles() {
    const p = document.querySelector('.watch-video, [data-uia="player"], .webPlayerSDKContainer, .atvwebplayersdk-overlays-container, video');
    if (!p) return;
    const r = p.getBoundingClientRect();
    for (const t of ['mousemove', 'mouseover']) {
      p.dispatchEvent(new MouseEvent(t, {bubbles: true, clientX: r.left + r.width / 2, clientY: r.top + r.height / 2}));
    }
  }

  const fichasNetflix = new Map();     // id de /watch/ → lo leído de su ficha
  async function netflixPorFicha() {
    const id = (location.pathname.match(/\/watch\/(\d+)/) || [])[1];
    if (!id) return null;
    if (fichasNetflix.has(id)) return fichasNetflix.get(id);
    let d = null;
    try {
      const r = await fetch('/nq/website/memberapi/release/metadata?movieid=' + id, {credentials: 'include'});
      if (r.ok) d = leerNetflixMeta(await r.json(), id);
    } catch (_) { /* sin ficha: se usa la página */ }
    fichasNetflix.set(id, d);
    return d;
  }

  async function datos() {
    if (esNetflix) {
      const f = await netflixPorFicha();
      if (f) return f;
    }
    recordar();
    // v1.21: sin episodio (o sin nombre) se sacan los controles un momento y se vuelve a leer.
    if (!ultimo || (!ultimo.episodio && !esCrunchy)) {
      despertarControles();
      await new Promise(r => setTimeout(r, 700));
      recordar();
    }
    if (ultimo && !ultimo.episodio && plat) ultimo = Object.assign({}, ultimo, {pistas: pistas(document, _meta())});
    return ultimo;
  }

  const avisados = new Set();     // un aviso por vídeo
  const sinNombre = new Set();    // vídeos de los que ya se avisó que no hay nombre
  let ultimoAhora = 0;
  // v1.6.1: lo que estás viendo ahora (para la ventana de la extensión):
  // nombre, episodio y cuánto llevas. Así se ve si lo ha leído bien ANTES
  // de llegar al final.
  async function avisarAhora(v) {
    if (Date.now() - ultimoAhora < 5000) return;
    ultimoAhora = Date.now();
    const progreso = v && v.duration ? Math.min(1, v.currentTime / v.duration) : null;
    if (enMarco) {
      mandar({tipo: 'streaming-ahora', marco: true, progreso});
      return;
    }
    const d = esNetflix ? (await netflixPorFicha()) || ultimo : ultimo;
    mandar({tipo: 'streaming-ahora', servicio, datos: d || null, progreso, umbral: UMBRAL,
            duracion: v && isFinite(v.duration) ? Math.round(v.duration) : 0});
  }

  async function vigilar() {
    if (!enReproductor()) return;
    recordar();
    const v = [...document.querySelectorAll('video')].find(x => x.duration > MIN_SEG && isFinite(x.duration));
    if (v && !v.paused) avisarAhora(v);
    else if (!enMarco && !v) avisarAhora(null);
    if (!v || v.currentTime / v.duration < UMBRAL) return;
    const clave = location.href + '|' + Math.round(v.duration);
    if (avisados.has(clave)) return;
    if (enMarco) {
      // El vídeo de Crunchyroll está en un marco: que la página ponga el nombre.
      avisados.add(clave);
      mandar({tipo: 'streaming-visto-marco'});
      return;
    }
    const d = await datos();
    if (d) {
      avisados.add(clave);
      mandar({tipo: 'streaming-visto', datos: d});
    } else if (!sinNombre.has(clave)) {
      // Se sigue intentando en cada vuelta (los controles pueden volver a
      // salir), pero el aviso de «no pude leerlo» solo una vez.
      sinNombre.add(clave);
      mandar({tipo: 'streaming-sin-datos', servicio});
    }
  }

  // v1.22: «✓ Apuntado en Miraru» un momento dentro del reproductor, con Deshacer.
  function avisoApuntado(msg) {
    if (enMarco) return;
    document.getElementById('miraru-apuntado')?.remove();
    const host = document.createElement('div');
    host.id = 'miraru-apuntado';
    const raiz = host.attachShadow({mode: 'closed'});
    const st = document.createElement('style');
    st.textContent = `:host{all:initial;position:fixed;z-index:2147483646;top:20px;right:20px}
      .c{display:flex;align-items:center;gap:12px;padding:10px 12px 10px 14px;border-radius:12px;background:rgba(14,11,24,.92);
        color:#f1eef9;font:500 14px/1.3 system-ui,"Segoe UI",sans-serif;box-shadow:0 6px 20px rgba(0,0,0,.45);
        border:1px solid rgba(255,255,255,.12);animation:e .35s cubic-bezier(.16,1,.3,1) both;max-width:360px}
      .ok{width:24px;height:24px;flex:none;border-radius:50%;background:#16a34a;display:grid;place-items:center;font-weight:800}
      b{display:block;font-size:12px;color:#86efac;font-weight:700} span.n{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
      button{all:unset;cursor:pointer;font-weight:700;font-size:13px;color:#c4b5fd;padding:4px 6px;border-radius:6px}
      button:hover{background:rgba(255,255,255,.08)} button:focus-visible{outline:2px solid #a78bfa}
      @keyframes e{from{opacity:0;transform:translateY(-8px)}}
      @media (prefers-reduced-motion:reduce){.c{animation:none}}`;
    const c = document.createElement('div'); c.className = 'c'; c.setAttribute('role', 'status');
    const ok = document.createElement('span'); ok.className = 'ok'; ok.textContent = '✓';
    const t = document.createElement('div'); t.style.minWidth = '0';
    const b = document.createElement('b'); b.textContent = (msg.textos && msg.textos.ok) || 'Miraru';
    const n = document.createElement('span'); n.className = 'n'; n.textContent = msg.nombre + (msg.ep ? ' · ' + msg.ep : '');
    t.append(b, n); c.append(ok, t);
    if (msg.deshacer) {
      const d = document.createElement('button'); d.type = 'button';
      d.textContent = (msg.textos && msg.textos.deshacer) || '↩';
      d.onclick = async () => {
        d.disabled = true;
        let r = null;
        try { r = await chrome.runtime.sendMessage({tipo: 'deshacer', ...msg.deshacer}); } catch (_) { /* nada */ }
        if (r && r.ok) { b.textContent = (msg.textos && msg.textos.hecho) || '↩'; d.remove(); }
        else d.disabled = false;
      };
      c.append(d);
    }
    raiz.append(st, c);
    (document.fullscreenElement || document.body).appendChild(host);
    setTimeout(() => host.remove(), 7000);
  }

  chrome.runtime.onMessage.addListener((msg, _s, responder) => {
    if (msg && msg.tipo === 'miraru-apuntado') { avisoApuntado(msg); return false; }
    if (msg && msg.tipo === 'streaming-datos' && !enMarco) {
      datos().then(responder);
      return true;
    }
    return false;
  });

  // v1.16: ¿de quién es este perfil de Netflix? Se pregunta una vez por perfil.
  // Lo de un perfil que no es tuyo se guarda aparte y no toca tu lista.
  async function preguntarPerfil() {
    if (enMarco || document.getElementById('miraru-perfil')) return;
    let r = null;
    try { r = await chrome.runtime.sendMessage({tipo: 'netflix-perfil-estado'}); } catch (_) { return; }
    if (!r || !r.perfil || r.estado) return;               // sin perfil, ya decidido o Miraru cerrado
    try { if (sessionStorage.getItem('miraru-perfil-' + r.perfil)) return; } catch (_) { /* nada */ }
    const tr = (t, v) => (window.I18N && I18N.tr ? I18N.tr(t, v) : t.replace(/\{(\w+)\}/g, (_, k) => (v || {})[k]));
    const caja = document.createElement('div'); caja.id = 'miraru-perfil';
    caja.setAttribute('role', 'dialog'); caja.setAttribute('aria-label', 'Miraru');
    caja.style.cssText = 'position:fixed;left:20px;bottom:20px;z-index:2147483647;max-width:340px;padding:14px 16px;border-radius:14px;' +
      'background:#181426;color:#edecf4;border:1px solid #2b2542;box-shadow:0 16px 40px -12px rgba(0,0,0,.7);' +
      'font:14px/1.45 system-ui,-apple-system,Segoe UI,sans-serif';
    const t = document.createElement('div'); t.style.cssText = 'font-weight:700;margin-bottom:4px';
    t.textContent = tr('Miraru: ¿el perfil «{p}» es tuyo?', {p: r.perfil});
    const sub = document.createElement('div'); sub.style.cssText = 'font-size:12.5px;color:#a49dc0;margin-bottom:10px';
    sub.textContent = tr('Lo que veas en tu perfil se apunta en tu lista. Lo de otra persona se guarda aparte.');
    const fila = document.createElement('div'); fila.style.cssText = 'display:flex;gap:8px';
    const boton = (txt, prim, mio) => {
      const b = document.createElement('button'); b.type = 'button'; b.textContent = tr(txt);
      b.style.cssText = 'flex:1;padding:8px 10px;border-radius:9px;cursor:pointer;font:600 13px system-ui,sans-serif;' +
        (prim ? 'background:#7c3aed;color:#fff;border:0' : 'background:transparent;color:#edecf4;border:1px solid #2b2542');
      b.onclick = async () => {
        caja.remove();
        try { await chrome.runtime.sendMessage({tipo: 'netflix-perfil-decidir', perfil: r.perfil, mio}); } catch (_) { /* nada */ }
      };
      return b;
    };
    const x = document.createElement('button'); x.type = 'button'; x.textContent = '×'; x.setAttribute('aria-label', tr('Ahora no'));
    x.style.cssText = 'position:absolute;top:6px;right:8px;background:none;border:0;color:#a49dc0;font-size:18px;cursor:pointer';
    x.onclick = () => { caja.remove(); try { sessionStorage.setItem('miraru-perfil-' + r.perfil, '1'); } catch (_) { /* nada */ } };
    fila.append(boton('Sí, es mío', true, true), boton('Es de otra persona', false, false));
    caja.append(x, t, sub, fila);
    document.body.appendChild(caja);
  }
  if (esNetflix && !enMarco) {
    setTimeout(preguntarPerfil, 4000);
    let ultimaRuta = location.pathname;
    setInterval(() => { if (location.pathname !== ultimaRuta) { ultimaRuta = location.pathname; setTimeout(preguntarPerfil, 2500); } }, 2000);
  }

  if (esNetflix) setInterval(() => { if (enReproductor()) netflixPorFicha(); }, 5000);   // leerla pronto
  setInterval(vigilar, 2000);
  setInterval(recordar, 1500);
})();
