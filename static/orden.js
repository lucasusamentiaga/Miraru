/* Miraru — «¿En qué orden lo veo?» (v2.18.30).
 *
 *   MiraruOrden.abrir('Attack on Titan')
 *
 * Una ventana con la saga entera en orden de visionado: la historia principal
 * numerada sobre un raíl, y los extras (OVAs, especiales, spin-offs) colgando de
 * aquello de lo que salen. Los resúmenes y las otras versiones se ven, pero
 * apagados, porque se pueden saltar. Si ya llevas parte, marca lo visto y
 * «Vas por aquí». «Solo lo imprescindible» deja nada más la historia principal.
 *
 * Los textos van en español: i18n-dom.js los traduce.
 */
(function () {
  'use strict';
  if (window.MiraruOrden) return;
  const tr = s => (window.miraruTraducir ? window.miraruTraducir(s) : s);

  const CSS = `
.mor-fondo{position:fixed;inset:0;z-index:9000;background:rgba(6,4,14,.7);display:flex;align-items:center;justify-content:center;
  padding:16px;animation:morF .2s ease-out}
.mor{width:min(640px,100%);max-height:min(88vh,900px);display:flex;flex-direction:column;background:var(--card,#16131f);
  color:var(--fg,#edecf4);border:1px solid var(--border,#2b2542);border-radius:16px;overflow:hidden;
  font:14px/1.5 Inter,system-ui,sans-serif;animation:morE .35s cubic-bezier(.16,1,.3,1)}
@keyframes morF{from{opacity:0}}@keyframes morE{from{opacity:0;transform:translateY(12px) scale(.985)}}
.mor-cab{position:relative;padding:20px 22px 14px;border-bottom:1px solid var(--border,#2b2542)}
.mor-cab h2{margin:0;font-size:20px;font-weight:800;letter-spacing:-.02em;text-wrap:balance;padding-right:36px}
.mor-saga{margin:2px 0 0;font-size:14px;color:var(--light,#c4b1ff);font-weight:600}
.mor-res{margin:8px 0 0;font-size:13px;color:var(--muted,#a49dc0)}
.mor-res b{color:var(--fg,#edecf4);font-weight:700}
.mor-x{position:absolute;top:14px;right:14px;width:32px;height:32px;border-radius:9px;border:0;background:none;color:var(--muted,#a49dc0);
  font-size:20px;line-height:1;cursor:pointer}
.mor-x:hover{background:var(--card2,#110e1c);color:var(--fg,#fff)}
.mor-modo{display:inline-flex;gap:2px;margin-top:12px;padding:3px;border-radius:10px;background:var(--card2,#110e1c);border:1px solid var(--border,#2b2542)}
.mor-modo button{border:0;background:none;color:var(--muted,#a49dc0);font:600 12.5px/1 inherit;font-family:inherit;padding:7px 12px;border-radius:7px;cursor:pointer;
  transition:background-color .18s,color .18s}
.mor-modo button[aria-pressed="true"]{background:var(--accent,#7c3aed);color:#fff}
.mor-cuerpo{overflow-y:auto;padding:14px 22px 20px;overscroll-behavior:contain}
.mor-lista{list-style:none;margin:0;padding:0;position:relative}
.mor-paso{position:relative;display:grid;grid-template-columns:34px 44px 1fr auto;gap:0 12px;align-items:center;padding:9px 0}
/* el raíl de la historia principal */
.mor-paso::before{content:'';position:absolute;left:16px;top:0;bottom:0;width:2px;background:var(--border,#2b2542)}
.mor-paso:first-child::before{top:50%}.mor-paso:last-child::before{bottom:50%}
.mor-n{position:relative;z-index:1;width:34px;height:34px;border-radius:50%;display:grid;place-items:center;font-weight:800;font-size:13.5px;
  background:var(--card2,#110e1c);border:2px solid var(--accent,#7c3aed);color:var(--fg,#edecf4)}
.mor-paso.visto .mor-n{background:#059669;border-color:#059669;color:#fff}
.mor-paso.visto:not(.rama) .mor-n::after{content:'✓';position:absolute;right:-4px;bottom:-4px;width:15px;height:15px;border-radius:50%;background:#fff;color:#059669;font-size:10px;font-weight:900;display:grid;place-items:center}
.mor-paso.aqui .mor-n{background:var(--accent,#7c3aed);color:#fff;box-shadow:0 0 0 5px rgba(124,58,237,.22)}
.mor-img{width:44px;height:62px;border-radius:7px;object-fit:cover;background:var(--card2,#110e1c)}
.mor-t{min-width:0}
.mor-t b{display:block;font-size:14px;font-weight:650;line-height:1.3;overflow:hidden;text-overflow:ellipsis;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical}
.mor-t small{display:block;font-size:12px;color:var(--muted,#a49dc0);margin-top:2px}
.mor-et{display:inline-flex;align-items:center;gap:5px;margin-top:5px;font-size:11.5px;font-weight:600;padding:2px 8px;border-radius:999px;
  background:rgba(124,58,237,.14);color:var(--light,#c4b1ff)}
.mor-paso.extra .mor-et{background:rgba(148,163,184,.12);color:#cbd5e1}
.mor-paso.resumen .mor-et,.mor-paso.alternativa .mor-et{background:rgba(148,163,184,.08);color:var(--muted,#a49dc0)}
.mor-aqui{display:inline-block;margin-left:6px;font-size:11px;font-weight:800;color:#fff;background:var(--accent,#7c3aed);padding:2px 7px;border-radius:999px;vertical-align:1px}
/* extras: cuelgan del raíl, más pequeños */
.mor-paso.rama{grid-template-columns:34px 34px 1fr auto;padding:6px 0 6px 0}
.mor-paso.rama .mor-n{width:14px;height:14px;margin-left:10px;border-width:2px;font-size:0;background:var(--card,#16131f);border-color:var(--border,#3a3256)}
.mor-paso.rama.visto .mor-n{background:#059669;border-color:#059669}
.mor-paso.rama .mor-img{width:34px;height:48px;border-radius:6px}
.mor-paso.rama .mor-t b{font-size:13px;font-weight:600}
.mor-paso.resumen .mor-t b,.mor-paso.alternativa .mor-t b{color:var(--muted,#a49dc0)}
.mor-paso.resumen .mor-img,.mor-paso.alternativa .mor-img{opacity:.55;filter:grayscale(.4)}
.mor-acc{display:flex;gap:6px}
.mor-acc button{border:1px solid var(--border,#2b2542);background:var(--card2,#110e1c);color:var(--fg,#edecf4);font:600 12px/1 inherit;font-family:inherit;
  padding:8px 11px;border-radius:9px;cursor:pointer;white-space:nowrap;transition:background-color .18s,border-color .18s}
.mor-acc button:hover{border-color:var(--accent,#7c3aed)}
.mor-acc button.p{background:var(--accent,#7c3aed);border-color:transparent;color:#fff}
.mor-acc button:disabled{opacity:.6;cursor:default}
.mor-ok{font-size:12px;font-weight:700;color:#34d399;white-space:nowrap}
.mor-pie{margin:14px 0 0;font-size:12px;color:var(--muted,#a49dc0);text-align:center}
.mor-estado{text-align:center;padding:26px 10px 30px;color:var(--muted,#a49dc0)}
.mor-solo .mor-paso.rama{display:none}
.mor button:focus-visible,.mor-x:focus-visible{outline:2px solid var(--accent,#7c3aed);outline-offset:2px}
.mor-paso{animation:morP .4s cubic-bezier(.22,1,.36,1) both;animation-delay:calc(var(--i,0) * 28ms)}
@keyframes morP{from{opacity:0;transform:translateX(-6px)}}
@media (max-width:520px){.mor-paso{grid-template-columns:30px 38px 1fr}.mor-acc{grid-column:3;margin-top:6px}.mor-n{width:30px;height:30px}
  .mor-paso::before{left:14px}.mor-paso.rama .mor-n{margin-left:8px}.mor-img{width:38px;height:54px}}
[data-motion="reducido"] .mor,[data-motion="reducido"] .mor-fondo,[data-motion="reducido"] .mor-paso{animation:none}
@media (prefers-reduced-motion:reduce){.mor,.mor-fondo,.mor-paso{animation:none}}`;

  const FORMATO = {TV: 'Serie', TV_SHORT: 'Serie corta', ONA: 'Serie web', MOVIE: 'Película', OVA: 'OVA', SPECIAL: 'Especial',
                   MANGA: 'Manga', NOVEL: 'Novela', ONE_SHOT: 'One-shot'};

  function el(tag, cls, txt) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (txt != null) e.textContent = tr(txt);
    return e;
  }
  function css() {
    if (document.getElementById('mor-css')) return;
    const st = document.createElement('style'); st.id = 'mor-css'; st.textContent = CSS; document.head.appendChild(st);
  }
  const horas = h => h >= 1 ? '~' + h + ' h' : '<1 h';

  // v2.18.32: opts = {tipo: 'anime'|'manga', anilist_id}. Con el ID la saga sale
  // de lo que ya tienes (fiable); el manga tiene su propia saga y se «lee».
  async function abrir(nombre, opts) {
    if (!nombre || document.querySelector('.mor-fondo')) return;
    opts = opts || {};
    const manga = opts.tipo === 'manga';
    css();
    const fondo = el('div', 'mor-fondo');
    const caja = el('div', 'mor');
    caja.setAttribute('role', 'dialog'); caja.setAttribute('aria-modal', 'true'); caja.setAttribute('aria-labelledby', 'mor-t');
    const cab = el('div', 'mor-cab');
    const h = el('h2', null, manga ? '¿En qué orden lo leo?' : '¿En qué orden lo veo?'); h.id = 'mor-t';
    const saga = el('p', 'mor-saga'); saga.textContent = nombre; saga.setAttribute('data-no-i18n', '');
    const x = el('button', 'mor-x', '×'); x.type = 'button'; x.setAttribute('aria-label', tr('Cerrar'));
    cab.append(h, saga, x);
    const cuerpo = el('div', 'mor-cuerpo');
    const espera = el('div', 'mor-estado');
    espera.innerHTML = '<img class="mascota-pant" src="/static/mascota-curioso.svg" alt="" width="72" height="72">';
    espera.append(el('p', null, 'Buscando toda la saga…'));
    cuerpo.append(espera);
    caja.append(cab, cuerpo); fondo.append(caja);
    const cerrar = () => { fondo.remove(); document.removeEventListener('keydown', esc, true); };
    const esc = e => { if (e.key === 'Escape') { e.stopPropagation(); cerrar(); } };
    x.onclick = cerrar;
    fondo.addEventListener('mousedown', e => { if (e.target === fondo) cerrar(); });
    document.addEventListener('keydown', esc, true);
    document.body.append(fondo);
    x.focus();

    let d = null;
    try {
      const r = await fetch('/api/orden', {method: 'POST', headers: {'Content-Type': 'application/json'},
                                           body: JSON.stringify({nombre, tipo: manga ? 'manga' : 'anime', anilist_id: +opts.anilist_id || 0})});
      if (r.ok) d = await r.json();
    } catch (_) { /* sin conexión */ }
    if (!fondo.isConnected) return;
    if (!d || !d.ok || !(d.pasos || []).length) {
      espera.querySelector('p').textContent = tr(!d ? 'Ahora mismo no se puede consultar. Inténtalo en un rato.'
                                                  : manga ? 'No he encontrado más partes ni historias paralelas: este manga va solo.'
                                                  : 'No he encontrado más temporadas ni películas: este anime va solo.');
      return;
    }
    saga.textContent = d.nombre;
    pintar(cab, cuerpo, d, cerrar, manga);
  }

  function pintar(cab, cuerpo, d, cerrar, manga) {
    const r = d.resumen || {};
    const res = el('p', 'mor-res');
    const b1 = document.createElement('b');
    b1.textContent = r.principales + ' ' + tr(r.principales === 1 ? 'imprescindible' : 'imprescindibles') + ' · ' + horas(r.horas_principal) + (manga ? ' ' + tr('de lectura') : '');
    res.append(b1);
    const resto = [];
    if (r.extras) resto.push(r.extras + ' ' + tr(r.extras === 1 ? 'extra opcional' : 'extras opcionales'));
    if (r.saltables) resto.push(r.saltables + ' ' + tr('que te puedes saltar'));
    if (resto.length) res.append(' · ' + resto.join(' · '));
    res.setAttribute('data-no-i18n', '');
    cab.append(res);

    const lista = el('ol', 'mor-lista');
    const modo = el('div', 'mor-modo'); modo.setAttribute('role', 'group'); modo.setAttribute('aria-label', tr('Qué enseñar'));
    const bTodo = el('button', null, 'Todo'), bSolo = el('button', null, 'Solo lo imprescindible');
    [bTodo, bSolo].forEach(b => { b.type = 'button'; });
    let solo = false;
    try { solo = localStorage.getItem('miraru_orden_solo') === '1'; } catch (_) { /* nada */ }
    const ponerModo = v => {
      solo = v;
      bTodo.setAttribute('aria-pressed', String(!v)); bSolo.setAttribute('aria-pressed', String(v));
      lista.classList.toggle('mor-solo', v);
      try { localStorage.setItem('miraru_orden_solo', v ? '1' : '0'); } catch (_) { /* nada */ }
    };
    bTodo.onclick = () => ponerModo(false); bSolo.onclick = () => ponerModo(true);
    modo.append(bTodo, bSolo);
    if (r.extras || r.saltables) cab.append(modo);

    let n = 0;
    d.pasos.forEach((p, i) => {
      const principal = p.tipo === 'principal';
      const visto = p.mio && p.mio.estado === 'completado';
      const li = el('li', 'mor-paso ' + p.tipo + (principal ? '' : ' rama') + (visto ? ' visto' : '') + (i === d.siguiente ? ' aqui' : ''));
      li.style.setProperty('--i', String(Math.min(i, 20)));
      const num = el('span', 'mor-n');
      if (principal) num.textContent = String(++n);       // el número es su sitio en el orden, lo hayas visto o no
      num.setAttribute('aria-hidden', 'true');
      const img = document.createElement('img'); img.className = 'mor-img'; img.alt = ''; img.loading = 'lazy';
      if (p.imagen) img.src = p.imagen; else img.style.visibility = 'hidden';
      const t = el('div', 'mor-t');
      const nom = document.createElement('b'); nom.textContent = p.nombre; nom.setAttribute('data-no-i18n', '');
      if (i === d.siguiente) {
        const yaViste = d.pasos.slice(0, i).some(q => q.mio && q.mio.estado === 'completado');
        nom.append(el('span', 'mor-aqui', p.mio ? 'Vas por aquí' : yaViste ? 'Lo siguiente' : 'Empieza aquí'));
      }
      const meta = [tr(FORMATO[p.formato] || p.formato)];
      if (p.formato !== 'MOVIE' && p.capitulos && p.capitulos !== '?') meta.push(p.capitulos + (manga ? ' caps' : ' eps'));
      meta.push(p.anio ? String(p.anio) : tr('Próximamente'));
      if (p.mio && !visto && p.mio.vistos) meta.push(tr('vas por el') + ' ' + p.mio.vistos);
      const sm = document.createElement('small'); sm.textContent = meta.join(' · '); sm.setAttribute('data-no-i18n', '');
      const et = el('span', 'mor-et', p.motivo);
      t.append(nom, sm, et);
      const acc = el('div', 'mor-acc');
      if (p.mio) {
        if (visto) acc.append(el('span', 'mor-ok', manga ? '✓ Leído' : '✓ Visto'));
        else {
          const b = el('button', null, 'Abrir'); b.type = 'button';
          b.onclick = () => { cerrar(); if (typeof window.abrirModal === 'function') window.abrirModal(encodeURIComponent(p.mio.nombre)); else location.href = '/app#anime=' + encodeURIComponent(p.mio.nombre); };
          acc.append(b);
        }
      } else if (p.anilist_id && p.tipo !== 'resumen') {
        const b = el('button', principal ? 'p' : null, '+ Añadir'); b.type = 'button';
        b.onclick = async () => {
          b.disabled = true; b.textContent = '…';
          try {
            const rr = await fetch('/api/animes/por-id', {method: 'POST', headers: {'Content-Type': 'application/json'},
                                                          body: JSON.stringify({anilist_id: p.anilist_id, tipo: manga ? 'manga' : 'anime'})});
            if (rr.ok || rr.status === 409) {
              const ok = el('span', 'mor-ok', rr.ok ? '✓ Añadido' : '✓ Ya en tu lista'); b.replaceWith(ok);
              window.dispatchEvent(new CustomEvent('miraru-lista-cambio'));
            } else { b.disabled = false; b.textContent = tr('+ Añadir'); }
          } catch (_) { b.disabled = false; b.textContent = tr('+ Añadir'); }
        };
        acc.append(b);
      }
      li.append(num, img, t, acc);
      lista.append(li);
    });
    cuerpo.innerHTML = '';
    cuerpo.append(lista, el('p', 'mor-pie', manga ? 'Orden de publicación: el recomendado para no perderte ninguna sorpresa.'
                                                  : 'Orden de estreno: el recomendado para no perderte ninguna sorpresa.'));
    ponerModo(solo);
    const aqui = lista.querySelector('.aqui');
    if (aqui && d.siguiente > 2) setTimeout(() => aqui.scrollIntoView({block: 'center'}), 60);
  }

  window.MiraruOrden = {abrir};
  // Enlace directo: /app#orden=<nombre>
  function porHash() {
    if (!location.hash.startsWith('#orden=')) return;
    const n = decodeURIComponent(location.hash.slice(7));
    history.replaceState(null, '', location.pathname + location.search);
    setTimeout(() => abrir(n), 300);
  }
  addEventListener('hashchange', porHash);
  porHash();
})();
