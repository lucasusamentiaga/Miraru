/* Miraru — pestaña «∑ Total» de Estadísticas (v2.18.42: sacada de stats.html,
   que pasaba de 2.000 líneas). Usa las piezas comunes de stats.html
   (_voKpi, _voSeccion, _voLista, _stTr, renderDonut, COLORS, makeAnimeRow,
   abrirListaKpi, _thumbUrl), que ya existen cuando se pinta. */
'use strict';
// v2.18.32: «Total»: todo junto (anime, manga, series y pelis) y un resumen.
async function _pintarTotal() {
  const cont = document.getElementById('vista-otro');
  cont.innerHTML = '<div class="vo-vacio"><div class="wrap-spin"></div></div>';
  let d;
  try { d = await (await fetch('/api/stats/total', {cache: 'no-store'})).json(); }
  catch (_) { cont.innerHTML = ''; cont.append(_voSeccion('Sin datos aún', document.createElement('div'))); return; }
  cont.innerHTML = '';
  const fmt = n => Number(n || 0).toLocaleString('es-ES');
  const h = n => fmt(Math.round(n || 0));
  // Resumen
  const rec = document.createElement('div'); rec.className = 'section';
  const t = document.createElement('h2'); t.textContent = _stTr('Tu resumen');
  const p = document.createElement('p'); p.className = 'tt-recap';
  const P = {}; (d.partes || []).forEach(x => { P[x.id] = x; });
  p.append(_stTr('Llevas') + ' ');
  const bh = document.createElement('b'); bh.textContent = h(d.horas) + ' h';
  p.append(bh, ' ' + _stTr('entre anime, manga, series y películas') + ' (≈ ');
  const bd = document.createElement('b'); bd.textContent = fmt(d.dias); p.append(bd, ' ' + _stTr('días seguidos') + '). ');
  const frase = [];
  if (P.anime && P.anime.horas) frase.push([h(P.anime.horas) + ' h', 'de anime']);
  if (P.pelis_anime && P.pelis_anime.horas) frase.push([h(P.pelis_anime.horas) + ' h', 'en películas de anime']);
  if (P.manga && P.manga.horas) frase.push([h(P.manga.horas) + ' h', 'leyendo manga']);
  if (P.series && P.series.horas) frase.push([h(P.series.horas) + ' h', 'de series']);
  if (P.pelis && P.pelis.horas) frase.push([h(P.pelis.horas) + ' h', 'de cine']);
  frase.forEach(([v, txt], i) => {
    const b = document.createElement('b'); b.textContent = v;
    p.append(i === 0 ? '' : (i === frase.length - 1 ? ' ' + _stTr('y') + ' ' : ', '), b, ' ' + _stTr(txt));
  });
  if (frase.length) p.append('. ');
  const bt = document.createElement('b'); bt.textContent = fmt(d.titulos_vistos);
  p.append(_stTr('Has terminado') + ' ', bt, ' ' + _stTr('títulos (cada saga cuenta como uno)') + '.');
  rec.append(t, p);
  // Barra de reparto de horas (una sola barra: parte de un todo)
  const partes = (d.partes || []).filter(x => x.minutos > 0);
  if (partes.length) {
    const barra = document.createElement('div'); barra.className = 'tt-barra'; barra.setAttribute('role', 'img');
    barra.setAttribute('aria-label', partes.map(x => _stTr(x.nombre) + ' ' + x.pct + '%').join(', '));
    const tip = document.createElement('div'); tip.className = 'tt-tip'; tip.hidden = true; document.body.append(tip);
    const ley = document.createElement('ul'); ley.className = 'tt-ley';
    partes.forEach((x, i) => {
      const c = 'var(--tt' + (i + 1) + ')';
      const sp = document.createElement('span'); sp.style.flex = String(x.minutos); sp.style.setProperty('--c', c); sp.tabIndex = 0;
      const texto = _stTr(x.nombre) + ' · ' + h(x.horas) + ' h · ' + String(x.pct).replace('.', ',') + '%';
      const ver = e => { tip.textContent = texto; tip.hidden = false; const r = sp.getBoundingClientRect();
        tip.style.left = Math.min(innerWidth - tip.offsetWidth - 8, Math.max(8, (e && e.clientX || r.left + r.width / 2) - tip.offsetWidth / 2)) + 'px';
        tip.style.top = (r.top - tip.offsetHeight - 8) + 'px'; };
      sp.onmousemove = ver; sp.onfocus = () => ver(); sp.onmouseleave = sp.onblur = () => { tip.hidden = true; };
      barra.append(sp);
      const li = document.createElement('li'); li.style.setProperty('--c', c);
      const ic = document.createElement('i'); ic.setAttribute('aria-hidden', 'true');
      const sm = document.createElement('small'); sm.textContent = h(x.horas) + ' h · ' + String(x.pct).replace('.', ',') + '%';
      li.append(ic, _stTr(x.nombre) + ' ', sm); ley.append(li);
    });
    // Tabla (la misma información, accesible y para imprimir)
    const det = document.createElement('details'); det.className = 'tt-det';
    const sum = document.createElement('summary'); sum.textContent = _stTr('Ver como tabla');
    const tb = document.createElement('table'); tb.className = 'tt-tabla';
    tb.innerHTML = '<thead><tr><th></th><th></th><th>%</th></tr></thead>';
    tb.querySelectorAll('th')[0].textContent = _stTr('Apartado'); tb.querySelectorAll('th')[1].textContent = _stTr('Horas');
    const tbody = document.createElement('tbody');
    partes.forEach(x => { const tr = document.createElement('tr');
      [_stTr(x.nombre), h(x.horas), String(x.pct).replace('.', ',')].forEach(v => { const td = document.createElement('td'); td.textContent = v; tr.append(td); });
      tbody.append(tr); });
    tb.append(tbody); det.append(sum, tb);
    rec.append(barra, ley, det);
  }
  cont.append(rec);
  // Cifras
  const kp = document.createElement('div'); kp.className = 'grid vo-kpis'; kp.style.marginBottom = '16px';
  kp.append(_voKpi('🗂️', fmt(d.titulos_vistos), 'Títulos vistos', () => abrirListaKpi('titulos_total')), _voKpi('▶️', fmt(d.episodios), 'Episodios vistos'),
            _voKpi('🎬', fmt(d.peliculas), 'Películas vistas'), _voKpi('📄', fmt(d.capitulos), 'Capítulos leídos'),
            _voKpi('🔁', fmt(d.revisiones), 'Veces que repetiste algo', d.revisiones ? () => abrirListaKpi('repetidos_total') : null), _voKpi('⭐', d.nota_media ? String(d.nota_media).replace('.', ',') : '–', 'Nota media'),
            _voKpi('📚', fmt(d.titulos), 'Títulos en tu biblioteca'), _voKpi('🏆', fmt(d.terminados), 'Terminados'));
  cont.append(kp);
  // Géneros + mejor valorados
  const dos = document.createElement('div'); dos.className = 'grid-2'; dos.style.marginBottom = '16px';
  const gc = document.createElement('div'); gc.className = 'genre-cloud';
  Object.entries(d.generos || {}).forEach(([g, n]) => {
    const pill = document.createElement('span'); pill.className = 'genre-pill';
    const c = document.createElement('span'); c.className = 'count'; c.textContent = '×' + n;
    pill.append(document.createTextNode(g + ' '), c); gc.append(pill);
  });
  const hrefDe = a => a.tipo === 'media' ? '/peliculas' : a.tipo === 'manga' ? '/manga#anime=' + encodeURIComponent(a.nombre) : '/app#anime=' + encodeURIComponent(a.nombre);
  _pintarTotalExtra(cont, d, hrefDe, gc);
  dos.className = '';
  dos.append(_voSeccion('Lo mejor de todo', _voLista(d.top || [], (a, i) => makeAnimeRow(a, true, {rank: i + 1, href: hrefDe(a)}))));
  cont.append(dos);
}

// v2.18.41: más cifras en «∑ Total», en gráficos sencillos de un solo color.
function _txTip() {
  let t = document.getElementById('tx-tip');
  if (!t) { t = document.createElement('div'); t.id = 'tx-tip'; t.className = 'tt-tip'; t.hidden = true; document.body.append(t); }
  return t;
}
function _txHover(el, texto) {
  const tip = _txTip();
  const ver = () => { tip.textContent = texto; tip.hidden = false; const r = el.getBoundingClientRect();
    tip.style.left = Math.min(innerWidth - tip.offsetWidth - 8, Math.max(8, r.left + r.width / 2 - tip.offsetWidth / 2)) + 'px';
    tip.style.top = Math.max(8, r.top - tip.offsetHeight - 8) + 'px'; };
  el.tabIndex = 0; el.setAttribute('aria-label', texto);
  el.addEventListener('mouseenter', ver); el.addEventListener('focus', ver);
  el.addEventListener('mouseleave', () => { tip.hidden = true; }); el.addEventListener('blur', () => { tip.hidden = true; });
}
function _txColumnas(datos) {           // [{et, v, txt}]
  const max = Math.max(1, ...datos.map(x => x.v));
  const c = document.createElement('div'); c.className = 'tx-cols'; c.setAttribute('role', 'list');
  datos.forEach(x => {
    const col = document.createElement('div'); col.className = 'tx-col' + (x.v ? '' : ' cero'); col.setAttribute('role', 'listitem');
    const b = document.createElement('b'); b.style.height = Math.max(2, Math.round(x.v * 100 / max)) + '%';
    const sp = document.createElement('span'); sp.textContent = x.et;
    col.append(b, sp); _txHover(col, x.txt); c.append(col);
  });
  return c;
}
function _txFilas(datos) {              // [{et, v, txt, val}]
  const max = Math.max(1, ...datos.map(x => x.v));
  const w = document.createElement('div'); w.className = 'tx-filas';
  datos.forEach(x => {
    const f = document.createElement('div'); f.className = 'tx-fila';
    const et = document.createElement('span'); et.textContent = x.et; et.setAttribute('data-no-i18n', '');
    const bar = document.createElement('div'); bar.className = 'bar';
    const i = document.createElement('i'); i.style.width = Math.max(1, Math.round(x.v * 100 / max)) + '%'; bar.append(i);
    const em = document.createElement('em'); em.textContent = x.val;
    f.append(et, bar, em); _txHover(f, x.txt); w.append(f);
  });
  return w;
}
function _txTabla(cabeceras, filas) {   // misma información, como tabla
  const det = document.createElement('details'); det.className = 'tt-det';
  const sum = document.createElement('summary'); sum.textContent = _stTr('Ver como tabla');
  const tb = document.createElement('table'); tb.className = 'tt-tabla';
  const th = document.createElement('tr'); cabeceras.forEach(c => { const x = document.createElement('th'); x.textContent = c; th.append(x); });
  const thead = document.createElement('thead'); thead.append(th);
  const tbody = document.createElement('tbody');
  filas.forEach(r => { const tr = document.createElement('tr'); r.forEach(v => { const td = document.createElement('td'); td.textContent = v; tr.append(td); }); tbody.append(tr); });
  tb.append(thead, tbody); det.append(sum, tb); return det;
}
function _pintarTotalExtra(cont, d, hrefDe, nubeGeneros) {
  const fmt = n => Number(n || 0).toLocaleString('es-ES');
  const loc = (document.documentElement.lang || 'es').slice(0, 2) === 'pt' ? 'pt-BR' : (document.documentElement.lang || 'es');
  // 1) Tu biblioteca por apartado
  const ICO = {anime: '📺', manga: '📖', series: '🎞️', pelis: '🎬'}, IR = {anime: '/app', manga: '/manga', series: '/peliculas', pelis: '/peliculas'};
  const ap = document.createElement('div'); ap.className = 'tx-apartados';
  (d.por_tipo || []).forEach(x => {
    const a = document.createElement('a'); a.className = 'tx-ap'; a.href = IR[x.id];
    const t = document.createElement('div'); t.className = 'tx-ap-t'; t.textContent = ICO[x.id] + ' ' + _stTr(x.nombre);
    const n = document.createElement('div'); n.className = 'tx-ap-n'; n.textContent = fmt(x.titulos);
    const sm = document.createElement('small'); sm.textContent = _stTr('títulos'); n.append(sm);
    const pr = document.createElement('div'); pr.className = 'tx-prog'; pr.setAttribute('aria-hidden', 'true');
    const i = document.createElement('i'); i.style.width = (x.titulos ? Math.round(x.terminados * 100 / x.titulos) : 0) + '%'; pr.append(i);
    const m = document.createElement('div'); m.className = 'tx-ap-m';
    m.textContent = _stTr('{t} terminados · {v} en curso').replace('{t}', fmt(x.terminados)).replace('{v}', fmt(x.viendo));
    a.append(t, n, pr, m); ap.append(a);
  });
  if (ap.children.length) cont.append(_voSeccion('Tu biblioteca por apartado', ap));
  // 2) Actividad por mes + rachas
  const fila = document.createElement('div'); fila.className = 'grid-2'; fila.style.marginBottom = '16px';
  const meses = (d.meses || []).map(x => {
    const [y, m] = x.mes.split('-').map(Number);
    const nom = new Date(y, m - 1, 1).toLocaleDateString(loc, {month: 'short'}).replace('.', '');
    const largo = new Date(y, m - 1, 1).toLocaleDateString(loc, {month: 'long', year: 'numeric'});
    return {et: nom, v: x.n, txt: largo + ': ' + _stTr('{n} episodios y capítulos').replace('{n}', fmt(x.n))};
  });
  const act = document.createElement('div');
  if (meses.some(x => x.v)) {
    act.append(_txColumnas(meses), _txTabla([_stTr('Mes'), _stTr('Episodios y capítulos')], meses.map(x => [x.txt.split(':')[0], fmt(x.v)])));
  } else {
    const p = document.createElement('p'); p.className = 'tx-nota'; p.textContent = _stTr('Marca episodios con +1 y aquí verás tu ritmo mes a mes.'); act.append(p);
  }
  const r = d.racha || {}, total12 = meses.reduce((a, x) => a + x.v, 0);
  const sem = d.semana || [];
  const dias = [...Array(7)].map((_, i) => new Date(2024, 0, 1 + i).toLocaleDateString(loc, {weekday: 'long'}));   // 1-1-2024 = lunes
  const top = sem.length ? sem.indexOf(Math.max(...sem)) : -1;
  const rach = document.createElement('div'); rach.className = 'tx-rachas';
  [[fmt(r.actual) + ' ' + _stTr(r.actual === 1 ? 'día' : 'días'), 'Racha actual'],
   [fmt(r.max) + ' ' + _stTr(r.max === 1 ? 'día' : 'días'), 'Tu mejor racha'],
   [fmt(Math.round(total12 / 12)), 'Al mes, de media'],
   [top >= 0 && sem[top] ? dias[top] : '–', 'Tu día favorito']].forEach(([v, t]) => {
    const k = document.createElement('div'); k.className = 'tx-r';
    const b = document.createElement('b'); b.textContent = v; b.setAttribute('data-no-i18n', '');
    const sm = document.createElement('small'); sm.textContent = _stTr(t);
    k.append(b, sm); rach.append(k);
  });
  act.append(rach);
  fila.append(_voSeccion('Tu ritmo en los últimos 12 meses', act));
  // 3) Qué días ves
  const semEl = document.createElement('div');
  if (sem.some(Boolean)) {
    semEl.append(_txFilas(sem.map((v, i) => ({et: dias[i], v, val: fmt(v), txt: dias[i] + ': ' + _stTr('{n} episodios y capítulos').replace('{n}', fmt(v))}))));
    const p = document.createElement('p'); p.className = 'tx-nota'; p.textContent = _stTr('Lo que has marcado el último año, según el día de la semana.'); semEl.append(p);
  } else {
    const p = document.createElement('p'); p.className = 'tx-nota'; p.textContent = _stTr('Sin datos aún'); semEl.append(p);
  }
  fila.append(_voSeccion('Qué días ves más', semEl));
  cont.append(fila);
  // 4) Notas + géneros
  const dos = document.createElement('div'); dos.className = 'grid-2'; dos.style.marginBottom = '16px';
  const notas = Object.entries(d.notas || {}).map(([k, v]) => ({et: k, v, txt: _stTr('Nota {k}: {n} títulos').replace('{k}', k).replace('{n}', fmt(v))}));
  const nEl = document.createElement('div');
  if (notas.some(x => x.v)) nEl.append(_txColumnas(notas), _txTabla([_stTr('Nota'), _stTr('Títulos')], notas.map(x => [x.et, fmt(x.v)])));
  else { const p = document.createElement('p'); p.className = 'tx-nota'; p.textContent = _stTr('Pon nota a lo que ves y aquí verás cómo puntúas.'); nEl.append(p); }
  dos.append(_voSeccion('Cómo puntúas', nEl));
  const gen = Object.entries(d.generos || {}).slice(0, 8);
  dos.append(_voSeccion('Tus géneros', gen.length
    ? _txFilas(gen.map(([g, n]) => ({et: g, v: n, val: fmt(n), txt: g + ': ' + _stTr('{n} títulos').replace('{n}', fmt(n))})))
    : nubeGeneros));
  cont.append(dos);
  // 5) Dónde se va tu tiempo
  const mt = d.mas_tiempo || [];
  if (mt.length) {
    const max = Math.max(...mt.map(x => x.horas));
    const ul = document.createElement('ul'); ul.className = 'tx-tiempo';
    mt.forEach(x => {
      const li = document.createElement('li');
      const img = document.createElement('img'); img.alt = ''; img.loading = 'lazy';
      if (x.imagen) img.src = _thumbUrl(x.imagen); img.onerror = () => { img.style.visibility = 'hidden'; };
      const t = document.createElement('div'); t.className = 't';
      const a = document.createElement('a'); a.href = hrefDe(x); a.textContent = x.nombre; a.setAttribute('data-no-i18n', '');
      const l = document.createElement('div'); l.className = 'l';
      const bar = document.createElement('div'); bar.className = 'bar'; bar.setAttribute('aria-hidden', 'true');
      const i = document.createElement('i'); i.style.width = Math.max(2, Math.round(x.horas * 100 / max)) + '%'; bar.append(i);
      const em = document.createElement('em'); em.textContent = fmt(Math.round(x.horas)) + ' h';
      l.append(bar, em); t.append(a, l); li.append(img, t); ul.append(li);
    });
    const e = document.createElement('div'); e.className = 'grid-2'; e.style.marginBottom = '16px';
    // Estados junto al tiempo
    const est = Object.entries(d.estados || {}).sort((a, b) => b[1] - a[1]);
    const NOM = {pendiente: 'Pendiente', viendo: 'Viendo', completado: 'Completado', abandonado: 'Abandonado', pausa: 'En pausa'};
    const dn = document.createElement('div'); dn.className = 'donut-wrap';
    if (est.length) renderDonut(dn, est.map(([k, v], i) => ({label: _stTr(NOM[k] || k), value: v, color: COLORS[i % COLORS.length]})));
    e.append(_voSeccion('Dónde se va tu tiempo', ul), _voSeccion('Por estado, en total', dn));
    cont.append(e);
  }
}

