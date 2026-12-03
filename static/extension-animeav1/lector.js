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

  if (EN_PRUEBAS) { module.exports = {leerTitulo}; return; }

  const enviados = new Set();
  let actual = null, inicio = 0, revisando = null;

  function enviar() {
    if (!actual || enviados.has(actual.clave)) return;
    enviados.add(actual.clave);
    try {
      chrome.runtime.sendMessage({tipo: 'manga-leido', titulo: actual.titulo, capitulo: actual.capitulo,
                                  url: location.origin + location.pathname}).catch(() => {});
    } catch (_) { /* extensión actualizada: se ignora */ }
  }

  function comprobar() {
    if (!actual || enviados.has(actual.clave)) return;
    const alto = Math.max(document.documentElement.scrollHeight, document.body ? document.body.scrollHeight : 0);
    const bajado = (scrollY + innerHeight) / Math.max(1, alto);
    // Leído de verdad: pasada la mitad del capítulo, o 90 s en él (lectores de una página).
    if (bajado >= 0.5 || Date.now() - inicio >= 90000) enviar();
  }

  function mirar() {
    const d = leerTitulo(document.title, location.href);
    if (!d || !pareceLector(document)) { actual = null; return; }
    const clave = location.hostname + '|' + d.titulo.toLowerCase() + '|' + d.capitulo;
    if (actual && actual.clave === clave) return;
    actual = Object.assign(d, {clave});
    inicio = Date.now();
  }

  // Las webs que cargan el capítulo siguiente sin recargar: se vigila la dirección y el título.
  let url = location.href, titulo = document.title;
  setInterval(() => {
    if (location.href !== url || document.title !== titulo) { url = location.href; titulo = document.title; setTimeout(mirar, 1500); }
    comprobar();
  }, 2000);
  addEventListener('scroll', () => {
    if (revisando) return;
    revisando = setTimeout(() => { revisando = null; comprobar(); }, 800);
  }, {passive: true});
  // Las imágenes tardan en cargar: se mira un par de veces.
  setTimeout(mirar, 2500);
  setTimeout(mirar, 8000);
})();
