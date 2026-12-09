// Miraru — tu historial de Netflix (v1.12).
//
// En «Actividad de visionado» (netflix.com/viewingactivity) aparece un botón
// de Miraru. Al pulsarlo: se cargan todas las filas (pulsando «Mostrar más»
// por ti), se lee el título y la fecha de cada una y se manda a Miraru, que
// reparte: anime a tu lista y el resto a «Series y pelis». No se lee nada
// más de tu cuenta.
(function () {
  'use strict';
  const EN_PRUEBAS = typeof module !== 'undefined';
  const RE_FECHA = /(?<!\d)(\d{1,2})[/.-](\d{1,2})[/.-](\d{2,4})(?!\d)/;   // sin \b: «3/12/26Fool…»

  // v1.13: Netflix movió la página a /settings/viewed (antes /viewingactivity).
  const RUTA = /\/viewingactivity|\/settings\/viewed/i;
  function filas(doc) {
    const out = [], vistos = new Set();
    let enlaces = doc.querySelectorAll('a[data-uia$="title-link"]');
    if (!enlaces.length) enlaces = doc.querySelectorAll('a[href*="/title/"]');
    for (const a of enlaces) {
      const li = a.closest('li,[data-uia$="list-item"],[data-uia$="list-item+description"]') || a.parentElement;
      if (!li || vistos.has(li)) continue;
      vistos.add(li);
      const titulo = (a.textContent || '').replace(/\s+/g, ' ').trim();
      const m = (li.textContent || '').match(RE_FECHA);
      if (titulo) out.push({titulo, fecha: m ? m[0] : ''});
    }
    return out;
  }

  // v1.13.1: el archivo de «Descargar todo» trae TODO el historial de golpe
  // (pulsar «Mostrar más» cientos de veces tardaba minutos y a veces la página se recargaba).
  function leerCsv(texto) {
    const out = [];
    for (const l of String(texto || '').split(/\r?\n/).slice(1)) {
      const m = l.match(/^"((?:[^"]|"")*)","([^"]*)"$/);
      if (m && m[1].trim()) out.push({titulo: m[1].replace(/""/g, '"').trim().slice(0, 400), fecha: m[2].trim().slice(0, 40)});
    }
    return out;
  }

  if (EN_PRUEBAS) { module.exports = {filas, RUTA, leerCsv}; return; }
  if (window.__miraruNetflixHist) return;
  window.__miraruNetflixHist = true;

  const I18N = window.MiraruI18n;
  const tr = (t, v) => (I18N ? I18N.tr(t, v) : t);
  const css = `
#miraru-nf{position:fixed;right:20px;bottom:20px;z-index:2147483000;width:320px;padding:16px;border-radius:14px;
  background:#16131f;color:#edecf4;border:1px solid #2f2847;box-shadow:0 18px 50px rgba(0,0,0,.55);
  font:14px/1.45 Inter,"Segoe UI",system-ui,sans-serif}
#miraru-nf b{display:block;font-size:15px;margin-bottom:4px}
#miraru-nf p{margin:0 0 12px;color:#b3abcf;font-size:13px}
#miraru-nf button{border:0;border-radius:10px;padding:9px 14px;font:700 13px inherit;cursor:pointer;background:#7c3aed;color:#fff}
#miraru-nf button.sec{background:transparent;color:#b3abcf}
#miraru-nf .barra{height:6px;border-radius:99px;background:#2f2847;overflow:hidden;margin:8px 0 6px}
#miraru-nf .barra i{display:block;height:100%;width:0;background:#7c3aed;transition:width .3s}
#miraru-nf .x{position:absolute;top:8px;right:10px;background:none;color:#8a82a8;padding:4px 6px;font-size:16px}
#miraru-nf input{width:100%;box-sizing:border-box;margin:0 0 10px;padding:8px 10px;border-radius:9px;border:1px solid #2f2847;background:#0f0d16;color:#edecf4;font:13px inherit}
#miraru-nf .fila{display:flex;gap:8px;flex-wrap:wrap}`;

  function caja() {
    let c = document.getElementById('miraru-nf');
    if (c) return c;
    const st = document.createElement('style'); st.textContent = css; document.head.appendChild(st);
    c = document.createElement('div'); c.id = 'miraru-nf'; c.setAttribute('role', 'dialog');
    document.body.appendChild(c);
    return c;
  }
  function pintar(titulo, texto, botones, progreso) {
    const c = caja(); c.innerHTML = '';
    const x = document.createElement('button'); x.className = 'x'; x.textContent = '×'; x.title = 'Cerrar';
    x.onclick = () => c.remove();
    const b = document.createElement('b'); b.textContent = titulo;
    const p = document.createElement('p'); p.textContent = texto;
    c.append(x, b, p);
    if (progreso != null) {
      const ba = document.createElement('div'); ba.className = 'barra';
      const i = document.createElement('i'); i.style.width = Math.round(progreso * 100) + '%';
      ba.appendChild(i); c.appendChild(ba);
    }
    (botones || []).forEach(([txt, fn, sec]) => {
      const bt = document.createElement('button'); bt.textContent = txt; if (sec) bt.className = 'sec';
      bt.onclick = fn; c.appendChild(bt);
    });
  }

  const espera = ms => new Promise(r => setTimeout(r, ms));
  async function cargarTodo() {
    for (let k = 0; k < 400; k++) {
      const mas = [...document.querySelectorAll('button')].find(b => /mostrar m[áa]s|show more|afficher plus|mehr anzeigen|ver m[áa]s|mostra altro/i.test(b.textContent || ''));
      if (!mas || mas.disabled) break;
      mas.click();
      pintar('Miraru', tr('Cargando tu historial… ({n} filas)', {n: filas(document).length}), [], null);
      await espera(900);
    }
    return filas(document);
  }

  async function importar() {
    pintar('Miraru', tr('Leyendo tu historial…'), [], null);
    let lista = [];
    try {
      const r = await chrome.runtime.sendMessage({tipo: 'netflix-csv'});
      if (r && r.csv) lista = leerCsv(r.csv);
    } catch (_) {}
    if (!lista.length) lista = await cargarTodo();
    if (!lista.length) {
      pintar('Miraru', tr('No encuentro filas en esta página. Entra en tu perfil de Netflix y abre «Actividad de visionado».'), [], null);
      return;
    }
    // v1.14.2: ¿de quién es este perfil? Lo tuyo va a tu lista; lo de otros, aparte.
    let perfil = '';
    try { perfil = ((await chrome.runtime.sendMessage({tipo: 'netflix-perfil'})) || {}).perfil || ''; } catch (_) {}
    const eleccion = await preguntarPerfil(perfil, lista.length);
    if (!eleccion) { const c = document.getElementById('miraru-nf'); if (c) c.remove(); return; }
    pintar('Miraru', tr('Enviando {n} títulos a Miraru…', {n: lista.length}), [], 0);
    let r;
    try { r = await chrome.runtime.sendMessage({tipo: 'netflix-historial', entradas: lista, perfil: eleccion.perfil,
                                                mios: eleccion.mio ? [eleccion.perfil] : []}); } catch (_) { r = null; }
    if (!r || !r.ok) {
      pintar('Miraru', r && r.error === 'cerrado' ? tr('Miraru está cerrado: ábrelo y vuelve a intentarlo') : tr('No se pudo enviar: {e}', {e: (r && r.error) || 'error'}),
             [[tr('Reintentar'), importar]], null);
      return;
    }
    vigilar(r.trabajo);
  }

  function preguntarPerfil(perfil, n) {
    return new Promise(listo => {
      const c = caja(); c.innerHTML = '';
      const x = document.createElement('button'); x.className = 'x'; x.textContent = '×'; x.title = 'Cerrar';
      x.onclick = () => listo(null);
      const b = document.createElement('b'); b.textContent = tr('¿De quién es este perfil?');
      const p = document.createElement('p');
      p.textContent = tr('{n} títulos. Lo tuyo va a tu lista con el nombre del perfil; lo de otra persona se guarda aparte y no toca tu lista.', {n});
      const inp = document.createElement('input'); inp.type = 'text'; inp.maxLength = 60; inp.value = perfil;
      inp.placeholder = tr('Nombre del perfil (p. ej. Lucas)'); inp.setAttribute('aria-label', tr('Nombre del perfil'));
      const fila = document.createElement('div'); fila.className = 'fila';
      const elegir = mio => () => {
        const v = inp.value.trim();
        if (!v) { inp.style.borderColor = '#f87171'; inp.focus(); return; }
        listo({perfil: v, mio});
      };
      const b1 = document.createElement('button'); b1.textContent = tr('Es mío: a mi lista'); b1.onclick = elegir(true);
      const b2 = document.createElement('button'); b2.className = 'sec'; b2.textContent = tr('Es de otra persona'); b2.onclick = elegir(false);
      fila.append(b1, b2);
      c.append(x, b, p, inp, fila);
      (perfil ? b1 : inp).focus();
    });
  }

  async function vigilar(id) {
    for (;;) {
      let t = null;
      try { t = await chrome.runtime.sendMessage({tipo: 'trabajo-estado', id}); } catch (_) {}
      if (!t) { await espera(1500); continue; }
      if (t.estado === 'en_curso') {
        pintar('Miraru', tr('Repartiendo tu historial: {a} de {b}', {a: t.hechos || 0, b: t.total || '?'}) + (t.detalle ? ' · ' + t.detalle : ''),
               [], t.total ? (t.hechos || 0) / t.total : 0);
        await espera(1500);
        continue;
      }
      const r = t.resultado || {};
      const n = x => (Array.isArray(x) ? x.length : x || 0);
      const ap = Object.entries(r.aparte || {});
      pintar('✓ ' + tr('Historial importado'),
        (ap.length ? tr('Guardado aparte en Miraru: {p} ({n} títulos). Tu lista no se ha tocado.', {p: ap[0][0], n: ap[0][1]}) :
        tr('{a} anime a tu lista · {s} series y {p} películas a «Series y pelis».', {a: n(r.anime), s: n(r.series), p: n(r.peliculas)})) +
        (r.fallos ? ' ' + tr('{f} no se pudieron leer.', {f: r.fallos}) : ''),
        [[tr('Abrir Miraru'), () => chrome.runtime.sendMessage({tipo: 'abrir-miraru'}).catch(() => {})], [tr('Cerrar'), () => document.getElementById('miraru-nf').remove(), true]], 1);
      return;
    }
  }

  function ofrecer() {
    if (!RUTA.test(location.pathname)) { const c = document.getElementById('miraru-nf'); if (c) c.remove(); return; }
    pintar(tr('Miraru: importa tu historial'),
      tr('Leo los títulos y fechas de esta página (cargo todas las filas por ti) y los paso a Miraru: el anime a tu lista y el resto a «Series y pelis».'),
      [[tr('Importar a Miraru'), importar], [tr('Ahora no'), () => document.getElementById('miraru-nf').remove(), true]], null);
    // Abierta desde Miraru («Importar desde Netflix»): empieza sola, sin otro clic.
    if (/miraru-importar/.test(location.hash)) { history.replaceState(null, '', location.pathname + location.search); importar(); }
  }
  (I18N ? I18N.cargar() : Promise.resolve()).catch(() => {}).then(() => setTimeout(ofrecer, 1200));
  // Netflix cambia de página sin recargar
  let ruta = location.pathname;
  setInterval(() => { if (location.pathname !== ruta) { ruta = location.pathname; setTimeout(ofrecer, 1500); } }, 1500);
})();
