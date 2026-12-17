// v1.23: reglas de webs que se actualizan solas.
//
// Cómo reconocer cada web (selectores CSS y patrones de la dirección) vive en
// reglas.json. La extensión trae una copia y, cada 12 h, descarga la última de
// GitHub: si una web cambia su página, se arregla sin esperar a la revisión de
// las tiendas. Son SOLO DATOS: nunca se ejecuta nada descargado. Todo pasa por
// validar(), que tira cualquier campo que no conozca, limita tamaños y descarta
// patrones peligrosos (cuantificadores anidados que colgarían la página).
(function (raiz) {
  'use strict';

  const ESQUEMA = 1;
  const PLATAFORMAS = ['primevideo', 'disneyplus', 'max', 'appletv', 'skyshowtime', 'movistarplus', 'filmin',
                       'paramountplus'];
  const MAX_SEL = 12, MAX_LARGO = 200, MAX_LECTOR = 300;

  function selectores(v) {
    if (!Array.isArray(v)) return [];
    return v.filter(s => typeof s === 'string' && s.trim() && s.length <= MAX_LARGO && !/[<>{}]/.test(s))
      .map(s => s.trim()).slice(0, MAX_SEL);
  }

  // Un patrón de dirección: corto, compilable, con un grupo para el capítulo y
  // sin cuantificadores anidados del tipo (a+)+ o (.*)* (ReDoS).
  function patron(p) {
    if (typeof p !== 'string' || !p || p.length > 150) return '';
    if (/\([^)]*[+*][^)]*\)\s*[+*{]/.test(p) || /\\[1-9]/.test(p)) return '';
    try {
      const re = new RegExp(p, 'i');
      if (!/\((?!\?)/.test(p)) return '';      // necesita un grupo que capture el capítulo
      re.test('x');
      return p;
    } catch (_) { return ''; }
  }

  function dominio(d) {
    d = String(d || '').trim().toLowerCase().replace(/^www\./, '');
    return /^(?=.{3,80}$)[a-z0-9-]+(\.[a-z0-9-]+)+$/.test(d) ? d : '';
  }

  function validar(datos) {
    if (!datos || typeof datos !== 'object' || datos.esquema !== ESQUEMA) return null;
    const version = Number(datos.version);
    if (!Number.isInteger(version) || version < 1) return null;
    const out = {esquema: ESQUEMA, version, plataformas: {}, lector: []};
    const pl = datos.plataformas && typeof datos.plataformas === 'object' ? datos.plataformas : {};
    for (const id of PLATAFORMAS) {
      const r = pl[id];
      if (!r || typeof r !== 'object') continue;
      const serie = selectores(r.serie), ep = selectores(r.ep);
      if (serie.length || ep.length) out.plataformas[id] = {serie, ep};
    }
    for (const r of (Array.isArray(datos.lector) ? datos.lector : []).slice(0, MAX_LECTOR)) {
      if (!r || typeof r !== 'object') continue;
      const d = dominio(r.dominio);
      if (!d) continue;
      const regla = {dominio: d, titulo: selectores(r.titulo), capitulo: selectores(r.capitulo),
                     capitulo_url: patron(r.capitulo_url)};
      if (regla.titulo.length && (regla.capitulo.length || regla.capitulo_url)) out.lector.push(regla);
    }
    return out;
  }

  // ¿Qué regla del lector toca a este host? (el dominio o cualquier subdominio)
  function reglaLector(reglas, host) {
    host = String(host || '').toLowerCase().replace(/^www\./, '');
    return ((reglas && reglas.lector) || []).find(r => host === r.dominio || host.endsWith('.' + r.dominio)) || null;
  }

  // Lee título y capítulo con una regla ya validada.
  function leerConRegla(regla, doc, url) {
    if (!regla || !doc) return null;
    const txt = sels => {
      for (const s of sels || []) {
        let el = null;
        try { el = doc.querySelector(s); } catch (_) { el = null; }
        const t = el && String(el.textContent || el.getAttribute && el.getAttribute('content') || '').replace(/\s+/g, ' ').trim();
        if (t) return t;
      }
      return '';
    };
    const titulo = txt(regla.titulo).slice(0, 150);
    let cap = NaN;
    if (regla.capitulo_url) {
      const m = String(url || '').match(new RegExp(regla.capitulo_url, 'i'));
      if (m && m[1]) cap = parseFloat(String(m[1]).replace(',', '.'));
    }
    if (!(cap > 0)) {
      const m = txt(regla.capitulo).match(/(\d{1,5}(?:[.,]\d{1,2})?)/);
      if (m) cap = parseFloat(m[1].replace(',', '.'));
    }
    if (!titulo || titulo.length < 2 || !(cap > 0) || cap > 20000) return null;
    return {titulo, capitulo: Math.round(cap * 100) / 100, lector: true};
  }

  // Une los selectores remotos (primero) con los que trae la extensión.
  function selectoresPlataforma(reglas, id, base) {
    const r = reglas && reglas.plataformas && reglas.plataformas[id];
    if (!r) return base;
    const unir = (a, b) => [...new Set([...(a || []), ...(b || [])])];
    return Object.assign({}, base, {serie: unir(r.serie, base.serie), ep: unir(r.ep, base.ep)});
  }

  const api = {ESQUEMA, validar, reglaLector, leerConRegla, selectoresPlataforma};
  if (typeof module !== 'undefined') module.exports = api;
  else raiz.MiraruReglas = api;
})(typeof self !== 'undefined' ? self : this);
