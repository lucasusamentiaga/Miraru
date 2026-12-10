/* Avisos (v2.18.8) — el panel de la campana de arriba.
 *
 * Antes el botón «Avisos» solo encendía o apagaba los avisos del navegador (y
 * no se veía de qué animes avisaba ni qué había salido). Ahora abre un panel:
 *   - Ya puedes ver: episodios emitidos que aún no has visto (+1 desde aquí).
 *   - Próximos episodios: cuándo sale el siguiente de lo que sigues.
 *   - Te avisa de: qué animes vigila y por qué; se pueden quitar.
 *   - Avisos en el escritorio: encendidos / apagados / bloqueados (y cómo arreglarlo).
 * El número rojo de la campana son los animes con episodios por ver.
 *
 * Usa funciones de index.html: abrirModal, toast, _tr, _thumbUrl, cargar,
 * activarAvisosEscritorio, desactivarAvisosEscritorio, probarAvisoEscritorio.
 */
(function () {
  'use strict';
  if (window.MiraruAvisos) return;
  const tr = s => (window._tr ? window._tr(s) : s);
  let _datos = null, _cargando = null;

  function css() {
    if (document.getElementById('mav-css')) return;
    const st = document.createElement('style');
    st.id = 'mav-css';
    st.textContent = `
.mav{position:fixed;z-index:8600;width:min(400px,calc(100vw - 24px));max-height:min(78vh,640px);display:flex;flex-direction:column;
  background:var(--card,#181426);color:var(--fg,#edecf4);border:1px solid var(--border,#2b2542);border-radius:16px;
  box-shadow:0 22px 60px rgba(0,0,0,.5);font-size:13px;line-height:1.45;overflow:hidden;animation:mavIn .2s cubic-bezier(.25,1,.5,1)}
@keyframes mavIn{from{opacity:0;transform:translateY(-6px)}}
.mav-cab{display:flex;align-items:center;gap:8px;padding:14px 16px 10px}
.mav-cab h2{margin:0;flex:1;font-size:16px;font-weight:800;letter-spacing:-.01em}
.mav-ib{border:0;background:transparent;color:var(--muted,#a49dc0);width:30px;height:30px;border-radius:8px;cursor:pointer;font-size:16px;display:grid;place-items:center}
.mav-ib:hover{background:var(--card2,#110e1c);color:var(--fg,#fff)}
.mav-ib:focus-visible,.mav button:focus-visible{outline:2px solid var(--accent,#7c3aed);outline-offset:2px}
.mav-cuerpo{overflow-y:auto;overscroll-behavior:contain;padding:0 8px 8px}
.mav-esc{margin:0 8px 10px;padding:11px 12px;border-radius:12px;display:flex;gap:10px;align-items:center;background:var(--card2,#110e1c);border:1px solid var(--border,#2b2542)}
.mav-esc .t{flex:1;min-width:0}
.mav-esc b{display:block;font-size:13px}
.mav-esc small{display:block;color:var(--muted,#a49dc0);font-size:12px;line-height:1.4}
.mav-win{margin:0 8px 10px;border-radius:12px;background:var(--card2,#110e1c);border:1px solid var(--border,#2b2542)}
.mav-win .fila{display:flex;gap:10px;align-items:center;padding:11px 12px}
.mav-win .fila + .fila{border-top:1px solid var(--border,#2b2542)}
.mav-win .t{flex:1;min-width:0}
.mav-win b{display:block;font-size:13px}
.mav-win small{display:block;color:var(--muted,#a49dc0);font-size:12px;line-height:1.4}
.mav-win .ir{flex:none;height:28px;padding:0 10px;border-radius:8px;border:1px solid var(--border,#2b2542);background:transparent;color:inherit;font:600 12px inherit;cursor:pointer}
.mav-win .ir:hover{border-color:var(--accent,#7c3aed)}
.mav-win small.ult{color:var(--success,#34d399);margin-top:2px}
.mav-h24{font:inherit;font-size:12px;color:var(--fg,#edecf4);background:var(--card,#181426);border:1px solid var(--border,#2b2542);border-radius:6px;padding:1px 4px;margin:0 2px;cursor:pointer}
.mav-aldia{display:flex;align-items:center;gap:12px;text-align:left}
.mav-aldia img{flex:none;width:44px;height:44px}
.mav-reg{margin:6px 8px 10px;border-radius:12px;border:1px solid var(--border,#2b2542)}
.mav-reg summary{cursor:pointer;padding:10px 12px;font-weight:700;font-size:12px;color:var(--muted,#a49dc0);list-style:none}
.mav-reg summary::-webkit-details-marker{display:none}
.mav-reg summary::before{content:'›';display:inline-block;margin-right:6px;transition:transform .15s}
.mav-reg[open] summary::before{transform:rotate(90deg)}
.mav-reg-f{display:flex;gap:8px;align-items:center;padding:6px 12px;border-top:1px solid var(--border,#2b2542);font-size:12px}
.mav-reg-f .n{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.mav-reg-f .w{flex:none;color:var(--muted,#a49dc0);font-variant-numeric:tabular-nums}
.mav-reg-f.mal .w{color:#f87171}
.mav-seg{margin:0 8px 10px;padding:10px 12px;border-radius:12px;background:rgba(220,38,38,.08);border:1px solid rgba(248,113,113,.35)}
.mav-seg b{display:block;font-size:13px}
.mav-seg small{display:block;color:var(--muted,#a49dc0);font-size:12px;line-height:1.4}
.mav-pausa{flex:none;border:1px solid var(--border,#2b2542);background:transparent;color:var(--muted,#a49dc0);border-radius:8px;height:28px;padding:0 9px;font:600 12px inherit;cursor:pointer}
.mav-pausa:hover{color:inherit;border-color:var(--accent,#7c3aed)}
.mav-esc.mal{border-color:rgba(245,158,11,.45);background:rgba(245,158,11,.08)}
.mav-win .fila.mav-apagadas{background:rgba(245,158,11,.09);border-radius:11px 11px 0 0}
.mav-win .fila.mav-apagadas b{color:#fbbf24}
.mav-win .fila.mav-apagadas .ir{border-color:rgba(245,158,11,.5)}
.mav-win .fila.mav-apagadas .ir:hover{border-color:#fbbf24}
.mav-sw{position:relative;width:40px;height:22px;flex:none;border-radius:99px;border:0;cursor:pointer;background:var(--border,#2b2542);transition:background .2s}
.mav-sw::after{content:'';position:absolute;top:3px;left:3px;width:16px;height:16px;border-radius:50%;background:#fff;transition:transform .2s cubic-bezier(.25,1,.5,1)}
.mav-sw[aria-checked="true"]{background:var(--accent,#7c3aed)}
.mav-sw[aria-checked="true"]::after{transform:translateX(18px)}
.mav-h{display:flex;align-items:baseline;gap:6px;margin:12px 8px 4px;font-size:12.5px;font-weight:700;color:var(--muted,#a49dc0)}
.mav-h span{font-weight:500}
.mav-fila{display:flex;align-items:center;gap:10px;padding:7px 8px;border-radius:10px;cursor:pointer}
.mav-fila:hover{background:var(--card2,#110e1c)}
.mav-fila img,.mav-fila .ph{width:30px;height:42px;border-radius:5px;object-fit:cover;flex:none;background:var(--card2,#110e1c)}
.mav-fila .i{flex:1;min-width:0}
.mav-fila .n{font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.mav-fila .s{font-size:12px;color:var(--muted,#a49dc0)}
.mav-fila .s.nuevo{color:#34d399;font-weight:600}
.mav-mas1{flex:none;border:0;border-radius:8px;padding:6px 10px;font:inherit;font-size:12px;font-weight:700;cursor:pointer;background:var(--accent,#7c3aed);color:#fff}
.mav-mas1:disabled{opacity:.6}
.mav-quitar{flex:none;border:0;background:transparent;color:var(--muted,#a49dc0);border-radius:7px;padding:4px 8px;cursor:pointer;font:inherit;font-size:12px}
.mav-quitar:hover{background:rgba(220,38,38,.14);color:#f87171}
.mav-tag{font-size:11px;padding:1px 7px;border-radius:99px;background:var(--card2,#110e1c);border:1px solid var(--border,#2b2542);color:var(--muted,#a49dc0);white-space:nowrap}
.mav-vacio{margin:4px 8px 6px;padding:10px 12px;border-radius:10px;font-size:12.5px;color:var(--muted,#a49dc0);background:var(--card2,#110e1c)}
.mav-pie{display:flex;gap:8px;flex-wrap:wrap;padding:10px 16px 14px;border-top:1px solid var(--border,#2b2542)}
.mav-btn{border:1px solid var(--border,#2b2542);background:var(--card2,#110e1c);color:var(--fg,#fff);border-radius:9px;padding:7px 11px;font:inherit;font-size:12.5px;font-weight:600;cursor:pointer}
.mav-btn:hover{border-color:var(--accent,#7c3aed)}
.mav-cargando{padding:18px 16px;color:var(--muted,#a49dc0);font-size:12.5px}
#btn-notif-perm .notif-badge{top:-7px;right:-7px;height:17px;min-width:17px;font-size:10px;box-shadow:0 0 0 2px var(--bg,#0d0b14);animation:mavLatido .5s cubic-bezier(.25,1,.5,1)}
@keyframes mavLatido{from{transform:scale(.4)}}
[data-theme=light] .mav{background:#fff}
@media (prefers-reduced-motion:reduce){.mav,#btn-notif-perm .notif-badge{animation:none}.mav-sw,.mav-sw::after{transition:none}}
@media (max-width:560px){.mav{left:12px!important;right:12px!important;width:auto}}`;
    document.head.appendChild(st);
  }

  const el = (tag, cls, txt) => { const e = document.createElement(tag); if (cls) e.className = cls; if (txt != null) e.textContent = tr(txt); return e; };
  function portada(src) {
    if (!src) return el('span', 'ph');
    const i = document.createElement('img');
    i.alt = ''; i.loading = 'lazy';
    i.src = window._thumbUrl ? window._thumbUrl(src) : src;
    i.onerror = () => { i.style.visibility = 'hidden'; };
    return i;
  }
  function idioma() {
    try { return localStorage.getItem('lang') || document.documentElement.lang || 'es'; } catch (e) { return 'es'; }
  }
  function cuando(ts) {
    const d = new Date(ts * 1000), hoy = new Date(), L = idioma();
    const dias = Math.round((new Date(d.toDateString()) - new Date(hoy.toDateString())) / 86400000);
    const hora = d.toLocaleTimeString(L, {hour: '2-digit', minute: '2-digit'});
    if (dias === -1) return tr('ayer') + ' ' + hora;              // v2.18.20: también para lo que ya pasó
    if (dias < -1) return d.toLocaleDateString(L, {day: 'numeric', month: 'short'}) + ' · ' + hora;
    if (dias <= 0) return tr('hoy') + ' ' + hora;
    if (dias === 1) return tr('mañana') + ' ' + hora;
    if (dias < 7) return d.toLocaleDateString(L, {weekday: 'long'}) + ' ' + hora;
    return d.toLocaleDateString(L, {day: 'numeric', month: 'long'}) + ' · ' + hora;
  }

  // ── Estado de los avisos en el escritorio ──────────────────────────────────
  function escritorio() {
    if (!('Notification' in window)) return 'no';
    if (Notification.permission === 'denied') return 'bloqueado';
    let on = null;
    try { on = localStorage.getItem('notif_enabled'); } catch (e) {}
    return on === '1' && Notification.permission === 'granted' ? 'on' : 'off';
  }

  async function cargar(refrescar) {
    if (_cargando && !refrescar) return _cargando;
    _cargando = fetch('/api/notif/check' + (refrescar ? '?refrescar=1' : ''))
      .then(r => r.ok ? r.json() : null).then(d => { if (d) _datos = d; pintarInsignia(); return _datos; })
      .catch(() => _datos).finally(() => { setTimeout(() => { _cargando = null; }, 0); });
    return _cargando;
  }

  // La campana: el número rojo = animes con episodios por ver.
  function pintarInsignia() {
    const btn = document.getElementById('btn-notif-perm');
    if (!btn) return;
    css();                     // el número rojo usa estos estilos aunque el panel no se haya abierto
    const esc = escritorio();
    const n = (_datos && _datos.pendientes || []).length;
    // v2.18.20: la campana tachada solo si de verdad no te llega nada: los avisos de
    // Windows (icono del reloj), el móvil o los del navegador cuentan como «activados».
    const activos = esc === 'on' || (_datos && _datos.nativos) ||
      !!(_sis && ((_sis.bandeja && _sis.avisos_windows && !_sis.notif_windows_apagadas) || (_sis.movil && _sis.movil.activo) || (_sis.telegram && _sis.telegram.activo)));
    const ico = activos ? '🔔' : '🔕';
    btn.innerHTML = '';
    btn.append(document.createTextNode(ico + ' '), el('span', '', 'Avisos'));
    btn.style.borderColor = '';
    if (n) {
      const b = el('span', 'notif-badge');
      b.textContent = n > 99 ? '99+' : String(n);
      btn.append(b);
    }
    btn.setAttribute('aria-haspopup', 'dialog');
    btn.setAttribute('aria-expanded', document.getElementById('mav') ? 'true' : 'false');
    btn.title = n ? tr('Episodios nuevos') + ': ' + n : tr('Avisos de episodios nuevos');
  }

  function cerrar() {
    const p = document.getElementById('mav');
    if (p) p.remove();
    document.removeEventListener('mousedown', fuera, true);
    document.removeEventListener('keydown', teclaEsc, true);
    pintarInsignia();
  }
  function fuera(e) {
    const p = document.getElementById('mav');
    if (p && !p.contains(e.target) && !e.target.closest('#btn-notif-perm')) cerrar();
  }
  function teclaEsc(e) { if (e.key === 'Escape') { e.stopPropagation(); cerrar(); document.getElementById('btn-notif-perm')?.focus(); } }

  function colocar(p) {
    const b = document.getElementById('btn-notif-perm');
    if (!b) { p.style.top = '70px'; p.style.right = '16px'; return; }
    const r = b.getBoundingClientRect();
    p.style.top = Math.round(r.bottom + 8) + 'px';
    const ancho = Math.min(400, innerWidth - 24);
    p.style.left = Math.round(Math.max(12, Math.min(r.left, innerWidth - ancho - 12))) + 'px';
  }

  // v2.18.12: en Windows avisa Miraru desde el icono junto al reloj, aunque cierres el navegador.
  let _sis = null;
  async function cargarSistema() {
    try { const r = await fetch('/api/sistema/segundo-plano'); _sis = r.ok ? await r.json() : null; } catch (e) { _sis = null; }
    return _sis;
  }
  async function cambiarSistema(cambio) {
    try {
      const r = await fetch('/api/sistema/segundo-plano', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(cambio)});
      if (r.ok) _sis = await r.json();
    } catch (e) {}
    return _sis;
  }
  function deWindows() { return !!(_sis && _sis.windows && _sis.bandeja); }

  function bloqueWindows(cuerpo, p) {
    const caja = el('div', 'mav-win');
    // v2.18.23: con las notificaciones de Windows apagadas no se ve ningún aviso:
    // se dice arriba del todo, con el camino para encenderlas.
    if (_sis.notif_windows_apagadas) {
      const f0 = el('div', 'fila mav-apagadas'), t0 = el('div', 't');
      const soloMiraru = _sis.notif_windows_apagadas === 'miraru';
      t0.append(el('b', '', soloMiraru ? 'Windows tiene apagados los avisos de Miraru' : 'Windows tiene los avisos apagados'),
                el('small', '', 'No verás ningún aviso de Windows hasta que los enciendas en Configuración › Notificaciones.'));
      const ir0 = el('button', 'ir', 'Encender ›'); ir0.type = 'button';
      ir0.onclick = async () => {
        try { await fetch('/api/sistema/abrir-ajustes-notificaciones', {method: 'POST'}); } catch (e) {}
        if (window.toast) window.toast(tr(soloMiraru ? 'Enciende «Miraru» en la ventana que se ha abierto' : 'Enciende «Notificaciones» en la ventana que se ha abierto'), 'ok');
      };
      f0.append(t0, ir0);
      caja.append(f0);
    }
    const f1 = el('div', 'fila'), t1 = el('div', 't');
    const on = !!_sis.avisos_windows;
    t1.append(el('b', '', on ? 'Avisos de Windows: activados' : 'Avisos de Windows: desactivados'),
              el('small', '', on ? 'Te llegan aunque cierres el navegador: Miraru sigue funcionando junto al reloj.'
                                 : 'Actívalos para enterarte de cada episodio aunque no tengas Miraru abierto.'));
    const sw = el('button', 'mav-sw'); sw.type = 'button';
    sw.setAttribute('role', 'switch'); sw.setAttribute('aria-checked', String(on)); sw.setAttribute('aria-label', tr('Avisos de Windows'));
    sw.onclick = async () => { sw.disabled = true; await cambiarSistema({avisos_windows: !on}); pintar(cuerpo, p); };
    f1.append(t1, sw);
    const f2 = el('div', 'fila'), t2 = el('div', 't');
    t2.append(el('b', '', 'Abrir Miraru al encender el PC'),
              el('small', '', 'Se abre en segundo plano, sin ventanas: solo para avisarte.'));
    // v2.18.20: la prueba de que funciona: cuándo se abrió solo la última vez
    if (_sis.arranque && _sis.ultimo_arranque_windows) {
      const u = el('small', 'ult', tr('Se abrió solo') + ': ' + cuando(_sis.ultimo_arranque_windows));
      u.setAttribute('data-no-i18n', ''); t2.append(u);
    }
    f2.append(t2);
    if (_sis.arranque === null || _sis.arranque === undefined) {
      // Versión de la Store: el interruptor lo tiene Windows («Aplicaciones de arranque»).
      const ir = el('button', 'ir', 'Activar en Windows ›'); ir.type = 'button';
      ir.onclick = async () => { await cambiarSistema({arranque: true}); if (window.toast) window.toast(tr('Enciende «Miraru» en la lista que se ha abierto'), 'ok'); };
      f2.append(ir);
    } else {
      const sw2 = el('button', 'mav-sw'); sw2.type = 'button';
      sw2.setAttribute('role', 'switch'); sw2.setAttribute('aria-checked', String(!!_sis.arranque));
      sw2.setAttribute('aria-label', tr('Abrir Miraru al encender el PC'));
      sw2.onclick = async () => { sw2.disabled = true; await cambiarSistema({arranque: !_sis.arranque}); pintar(cuerpo, p); };
      f2.append(sw2);
    }
    // v2.18.18: el móvil, en la misma caja (programados = ya esperan su hora en el servidor de avisos)
    const m = _sis.movil || {};
    const tg = _sis.telegram || {};
    const f3 = el('div', 'fila'), t3 = el('div', 't');
    if (tg.activo) {   // v2.18.24: Telegram (portada y botón «Marcar visto»)
      t3.append(el('b', '', 'Avisos en Telegram: conectados'),
                el('small', '', m.activo ? 'Con portada y botón para marcarlo. ntfy también sigue encendido.'
                                         : 'Con portada y botón para marcarlo como visto, estés donde estés.'));
    } else {
    t3.append(el('b', '', m.activo ? 'Avisos en el móvil: activados' : 'Avisos en el móvil: sin conectar'),
              el('small', '', m.activo
                ? (m.programados ? m.programados + ' ' + tr('episodios ya programados: te llegan aunque el PC esté apagado.')
                                 : tr('Te llegan aunque el PC esté apagado, en cuanto sale el episodio.'))
                  + (m.en_cola ? ' ' + m.en_cola + ' ' + tr('pendientes de reenviar.') : '')
                : 'Escanea un código con el móvil y te llega cada episodio, estés donde estés.'));
    }
    const ir3 = el('button', 'ir', (m.activo || tg.activo) ? 'Ajustes ›' : 'Conectar ›'); ir3.type = 'button';
    ir3.onclick = () => { cerrar(); if (window.MiraruPlus) window.MiraruPlus.abrir('movil'); };
    f3.append(t3, ir3);
    caja.append(f1, f2, f3, filaSilencio(cuerpo, p));
    return caja;
  }

  // v2.18.21: horas sin avisos (no se pierde nada: llega al acabar)
  function filaSilencio(cuerpo, p) {
    const s = _sis.silencio || {activo: false, desde: 0, hasta: 8};
    const f = el('div', 'fila'), t = el('div', 't');
    const hora = h => String(h).padStart(2, '0') + ':00';
    t.append(el('b', '', 'Sin avisos de noche'));
    const peq = el('small', '');
    if (s.activo) {
      const sel = (v, lbl, campo) => {
        const x = document.createElement('select'); x.className = 'mav-h24'; x.setAttribute('data-nativo', ''); x.setAttribute('aria-label', tr(lbl));
        for (let h = 0; h < 24; h++) { const o = document.createElement('option'); o.value = h; o.textContent = hora(h); if (h === v) o.selected = true; x.append(o); }
        x.onchange = async () => { await cambiarSistema({silencio: {...s, [campo]: +x.value}}); pintar(cuerpo, p); };
        return x;
      };
      peq.append(document.createTextNode(tr('De') + ' '), sel(s.desde, 'Desde', 'desde'), document.createTextNode(' ' + tr('a') + ' '),
                 sel(s.hasta, 'Hasta', 'hasta'), document.createTextNode('. ' + tr('Lo que salga en ese rato te llega al acabar.')));
    } else {
      peq.textContent = tr('Te avisa a cualquier hora, también de madrugada.');
    }
    t.append(peq);
    const sw = el('button', 'mav-sw'); sw.type = 'button';
    sw.setAttribute('role', 'switch'); sw.setAttribute('aria-checked', String(!!s.activo)); sw.setAttribute('aria-label', tr('Sin avisos de noche'));
    sw.onclick = async () => { sw.disabled = true; await cambiarSistema({silencio: {...s, activo: !s.activo}}); pintar(cuerpo, p); };
    f.append(t, sw);
    return f;
  }

  // v2.18.18: «Últimos avisos»: qué se mandó, por dónde y si salió bien
  let _regN = 0;
  async function bloqueRegistro(cuerpo) {
    const n = ++_regN;          // el panel se repinta: solo vale la última petición
    let r = [];
    try { const x = await fetch('/api/notif/registro'); r = x.ok ? (await x.json()).registro || [] : []; } catch (e) {}
    if (n !== _regN || !r.length || !document.getElementById('mav')) return;
    cuerpo.querySelector('.mav-reg')?.remove();
    const det = el('details', 'mav-reg');
    const sum = el('summary', '', 'Últimos avisos enviados');
    const c = el('span'); c.textContent = ' · ' + r.length; sum.append(c);
    det.append(sum);
    r.slice(0, 12).forEach(x => {
      const f = el('div', 'mav-reg-f' + (x.ok ? '' : ' mal'));
      const q = el('span', 'q'); q.textContent = x.canal.startsWith('movil') ? '📲' : '🖥';
      const n = el('span', 'n'); n.textContent = x.titulo.replace(/^📺 /, ''); n.setAttribute('data-no-i18n', '');
      const w = el('span', 'w'); w.textContent = x.ok ? cuando(x.t) : tr('falló') + ' · ' + cuando(x.t);
      if (x.canal.includes('programado')) w.textContent = tr('programado') + ' · ' + w.textContent;
      f.append(q, n, w); det.append(f);
    });
    cuerpo.append(det);
  }

  // v2.18.13: lo que tienes a medias y las webs bloqueadas
  let _extra = {medias: [], bloqueados: []};
  async function cargarExtra() {
    try {
      const [a, b] = await Promise.all([fetch('/api/a-medias').then(r => r.ok ? r.json() : {}),
                                        fetch('/api/seguridad/bloqueados').then(r => r.ok ? r.json() : {})]);
      _extra = {medias: a.a_medias || [], bloqueados: b.bloqueados || []};
    } catch (e) {}
  }

  async function abrir() {
    if (document.getElementById('mav')) { cerrar(); return; }
    await Promise.all([_sis ? null : cargarSistema(), cargarExtra()]);
    css();
    const p = el('div', 'mav');
    p.id = 'mav';
    p.setAttribute('role', 'dialog');
    p.setAttribute('aria-label', tr('Avisos'));
    const cab = el('div', 'mav-cab');
    cab.append(el('h2', '', 'Avisos'));
    const ref = el('button', 'mav-ib', '↻'); ref.type = 'button'; ref.title = tr('Comprobar ahora'); ref.setAttribute('aria-label', tr('Comprobar ahora'));
    const x = el('button', 'mav-ib', '×'); x.type = 'button'; x.setAttribute('aria-label', tr('Cerrar')); x.onclick = cerrar;
    cab.append(ref, x);
    const cuerpo = el('div', 'mav-cuerpo');
    cuerpo.append(el('div', 'mav-cargando', 'Comprobando episodios…'));
    p.append(cab, cuerpo);
    document.body.append(p);
    colocar(p);
    document.addEventListener('mousedown', fuera, true);
    document.addEventListener('keydown', teclaEsc, true);
    pintarInsignia();
    ref.onclick = async () => { ref.disabled = true; await cargar(true); ref.disabled = false; pintar(cuerpo, p); };
    // Lo último que se sabe sale al momento; el servidor guarda lo de AniList 10 min.
    if (_datos) pintar(cuerpo, p, _datos);
    _cargando = null;
    const d = await cargar();
    if (document.getElementById('mav')) pintar(cuerpo, p, d);
    x.focus();
  }

  function pintar(cuerpo, p, d) {
    d = d || _datos || {pendientes: [], proximos: [], vigilados: []};
    cuerpo.innerHTML = '';
    cuerpo.append(deWindows() ? bloqueWindows(cuerpo, p) : bloqueEscritorio(cuerpo, p));
    const blq = _extra.bloqueados || [];
    if (blq.length) {
      const sg = el('div', 'mav-seg');
      const nombres = blq.slice(0, 3).map(b => b.sitio).join(', ');
      sg.append(el('b', '', '🛡️ Miraru ha bloqueado ' + (blq.length === 1 ? 'una web' : blq.length + ' webs')));
      const sm = el('small'); sm.setAttribute('data-no-i18n', '');
      sm.textContent = nombres + ' ' + tr('intentó cambiar cosas de tu lista y no pudo. No tienes que hacer nada.');
      sg.append(sm);
      cuerpo.append(sg);
    }

    // Ya puedes ver
    const pend = d.pendientes || [];
    const h1 = el('h3', 'mav-h', 'Ya puedes ver');
    if (pend.length) { const c = el('span'); c.textContent = '· ' + pend.length; h1.append(c); }
    cuerpo.append(h1);
    if (!pend.length) {
      // v2.18.19: al día → el zorro contento
      const alDia = (d.vigilados || []).length > 0;
      const v = el('div', 'mav-vacio mav-aldia');
      const z = document.createElement('img'); z.src = alDia ? '/static/mascota-feliz.svg' : '/static/mascota.svg'; z.alt = ''; z.width = z.height = 44;
      v.append(z, el('span', '', alDia ? 'Estás al día: no hay episodios nuevos sin ver.' : 'Aquí saldrán los episodios nuevos de lo que sigues.'));
      cuerpo.append(v);
    }
    pend.forEach(x => {
      const f = el('div', 'mav-fila');
      const i = el('div', 'i');
      const n = el('div', 'n'); n.textContent = x.nombre; n.setAttribute('data-no-i18n', '');
      const s = el('div', 's nuevo');
      s.textContent = x.nuevos > 1 ? tr('Episodios') + ' ' + x.siguiente + '–' + x.ultimo_emitido + ' ' + tr('ya disponibles')
                                   : tr('Episodio') + ' ' + x.siguiente + ' ' + tr('ya disponible');
      s.setAttribute('data-no-i18n', '');
      i.append(n, s);
      const b = el('button', 'mav-mas1', '+1 visto'); b.type = 'button';
      b.title = tr('Marcar el episodio') + ' ' + x.siguiente + ' ' + tr('como visto');
      b.onclick = async e => {
        e.stopPropagation(); b.disabled = true;
        try {
          const r = await fetch('/api/animes/' + encodeURIComponent(x.nombre) + '/plus1', {method: 'POST'});
          if (!r.ok) throw 0;
          if (window.toast) window.toast('✓ ' + x.nombre + ' · ep ' + x.siguiente, 'ok');
          if (typeof window.cargar === 'function') window.cargar();
          _cargando = null;
          await cargar();
          pintar(cuerpo, p);
        } catch (_) { b.disabled = false; if (window.toast) window.toast(tr('No se pudo guardar'), 'err'); }
      };
      f.onclick = () => { cerrar(); if (window.abrirModal) window.abrirModal(encodeURIComponent(x.nombre)); };
      f.append(portada(x.imagen), i, b);
      cuerpo.append(f);
    });

    // A medias (v2.18.13)
    // Lo que ya sale en «Ya puedes ver» no se repite aquí.
    const enPend = new Set((d.pendientes || []).map(x => x.nombre));
    const med = (_extra.medias || []).filter(x => !enPend.has(x.nombre));
    if (med.length) {
      const hm = el('h3', 'mav-h', 'Lo tienes a medias');
      const c = el('span'); c.textContent = '· ' + med.length; hm.append(c);
      cuerpo.append(hm);
      med.slice(0, 5).forEach(x => {
        const f = el('div', 'mav-fila');
        const i = el('div', 'i');
        const n = el('div', 'n'); n.textContent = x.nombre; n.setAttribute('data-no-i18n', '');
        const s2 = el('div', 's'); s2.setAttribute('data-no-i18n', '');
        s2.textContent = tr('Sin tocar desde hace') + ' ' + x.dias + ' ' + tr('días') + ' · ' + tr(x.tipo === 'manga' ? 'cap.' : 'ep') + ' ' + x.siguiente;
        i.append(n, s2);
        const pz = el('button', 'mav-pausa', 'Pausar'); pz.type = 'button';
        pz.title = tr('Pasarlo a «En pausa»: deja de salir aquí');
        pz.onclick = async e => {
          e.stopPropagation(); pz.disabled = true;
          try {
            const r = await fetch('/api/animes/' + encodeURIComponent(x.nombre), {method: 'PATCH', headers: {'Content-Type': 'application/json'},
                                                                                    body: JSON.stringify({estado_usuario: 'pausa'})});
            if (!r.ok) throw 0;
            _extra.medias = _extra.medias.filter(y => y.nombre !== x.nombre);
            if (typeof window.cargar === 'function') window.cargar();
            pintar(cuerpo, p);
            if (window.toast) window.toast('⏸ ' + x.nombre + ' · ' + tr('en pausa'), 'ok');
          } catch (_) { pz.disabled = false; }
        };
        f.onclick = () => { cerrar(); if (window.abrirModal) window.abrirModal(encodeURIComponent(x.nombre)); };
        f.append(portada(x.imagen), i, pz);
        cuerpo.append(f);
      });
    }

    // Próximos
    const prox = d.proximos || [];
    if (prox.length) {
      cuerpo.append(el('h3', 'mav-h', 'Próximos episodios'));
      prox.forEach(x => {
        const f = el('div', 'mav-fila');
        const i = el('div', 'i');
        const n = el('div', 'n'); n.textContent = x.nombre; n.setAttribute('data-no-i18n', '');
        const s = el('div', 's'); s.textContent = tr('Ep') + ' ' + x.ep + ' · ' + cuando(x.at); s.setAttribute('data-no-i18n', '');
        i.append(n, s);
        f.onclick = () => { cerrar(); if (window.abrirModal) window.abrirModal(encodeURIComponent(x.nombre)); };
        f.append(portada(x.imagen), i);
        cuerpo.append(f);
      });
    }

    // Te avisa de
    const vig = d.vigilados || [];
    const h3 = el('h3', 'mav-h', 'Te avisa de');
    if (vig.length) { const c = el('span'); c.textContent = '· ' + vig.length; h3.append(c); }
    cuerpo.append(h3);
    if (!vig.length) {
      cuerpo.append(el('div', 'mav-vacio', 'Todavía de nada. Te avisa solo de lo que estás viendo y sigue en emisión; para cualquier otro, abre su ficha, pulsa ✏️ y marca «Notificar nuevos eps».'));
    }
    vig.forEach(x => {
      const f = el('div', 'mav-fila');
      const i = el('div', 'i');
      const n = el('div', 'n'); n.textContent = x.nombre; n.setAttribute('data-no-i18n', '');
      i.append(n);
      const t = el('span', 'mav-tag', x.motivo === 'campana' ? '🔔 Lo pediste tú' : '▶ Lo estás viendo');
      const q = el('button', 'mav-quitar', 'Quitar'); q.type = 'button';
      q.title = tr('Dejar de avisar de este anime');
      q.onclick = async e => {
        e.stopPropagation(); q.disabled = true;
        try {
          const r = await fetch('/api/notif/vigilar', {method: 'POST', headers: {'Content-Type': 'application/json'},
                                                       body: JSON.stringify({nombre: x.nombre, activo: false})});
          if (!r.ok) throw 0;
          await cargar(true); pintar(cuerpo, p);
          if (window.toastUndo) {
            window.toastUndo(tr('Ya no te aviso de') + ' ' + x.nombre, async () => {
              await fetch('/api/notif/vigilar', {method: 'POST', headers: {'Content-Type': 'application/json'},
                                                 body: JSON.stringify({nombre: x.nombre, activo: true})});
              await cargar(true);
              if (document.getElementById('mav')) pintar(cuerpo, p);
            });
          }
        } catch (_) { q.disabled = false; }
      };
      f.onclick = () => { cerrar(); if (window.abrirModal) window.abrirModal(encodeURIComponent(x.nombre)); };
      f.append(portada(x.imagen), i, t, q);
      cuerpo.append(f);
    });

    bloqueRegistro(cuerpo);

    // Pie
    p.querySelector('.mav-pie')?.remove();
    const pie = el('div', 'mav-pie');
    if (deWindows() && _sis.avisos_windows) {
      const pr = el('button', 'mav-btn', 'Probar un aviso'); pr.type = 'button';
      pr.onclick = async () => {
        pr.disabled = true;
        try { const r = await fetch('/api/sistema/aviso-prueba', {method: 'POST'}); const d = await r.json();
              if (window.toast) window.toast(d.notif_windows_apagadas ? tr('Windows tiene los avisos apagados')
                                             : d.ok ? tr('Mira la esquina de la pantalla') : tr('Windows no dejó enseñar el aviso'), d.ok && !d.notif_windows_apagadas ? 'ok' : 'err'); } catch (e) {}
        pr.disabled = false;
      };
      pie.append(pr);
    } else if (escritorio() === 'on') {
      const pr = el('button', 'mav-btn', 'Probar un aviso'); pr.type = 'button';
      pr.onclick = () => window.probarAvisoEscritorio && window.probarAvisoEscritorio();
      pie.append(pr);
    }
    if (_sis && _sis.movil && _sis.movil.activo) {
      // v2.18.21: probar el móvil sin salir del panel
      const pm = el('button', 'mav-btn', '📲 Probar en el móvil'); pm.type = 'button';
      pm.onclick = async () => {
        pm.disabled = true;
        let ok = false;
        try { ok = (await fetch('/api/plus/movil/probar', {method: 'POST'})).ok; } catch (e) {}
        if (window.toast) window.toast(ok ? tr('Mira el móvil: debería llegarte ahora') : tr('No se pudo enviar. ¿Hay internet?'), ok ? 'ok' : 'err');
        pm.disabled = false;
        bloqueRegistro(cuerpo);
      };
      pie.append(pm);
    } else {
      const mv = el('button', 'mav-btn', '📲 Avisos en el móvil'); mv.type = 'button';
      mv.onclick = () => { cerrar(); if (window.MiraruPlus) window.MiraruPlus.abrir('movil'); };
      pie.append(mv);
    }
    p.append(pie);
  }

  function reactivar() { try { return localStorage.getItem('miraru_reactivar_avisos') === '1'; } catch (e) { return false; } }

  function bloqueEscritorio(cuerpo, p) {
    const est = escritorio();
    const caja = el('div', 'mav-esc' + (est === 'bloqueado' || est === 'no' ? ' mal' : ''));
    const t = el('div', 't');
    if (est === 'no') {
      t.append(el('b', '', 'Este navegador no muestra avisos'), el('small', '', 'Los episodios nuevos seguirán saliendo aquí, en la campana.'));
      caja.append(t);
      return caja;
    }
    if (est === 'bloqueado') {
      t.append(el('b', '', 'El navegador tiene bloqueados los avisos de Miraru'),
               el('small', '', 'Para desbloquearlos: pulsa el candado 🔒 a la izquierda de la dirección, busca «Notificaciones» y elige «Permitir». Luego vuelve a abrir este panel.'));
      caja.append(t);
      return caja;
    }
    const on = est === 'on';
    t.append(el('b', '', on ? 'Avisos en el escritorio: activados' : 'Avisos en el escritorio: desactivados'),
             el('small', '', on ? 'Cuando salga un episodio de lo que sigues, te llega un aviso de Windows mientras Miraru esté abierto.'
                                : reactivar() ? 'Miraru tiene dirección nueva (miraru.localhost) y el navegador pide el permiso otra vez: vuelve a activarlos.'
                                : 'Actívalos para enterarte de cada episodio nuevo aunque estés en otra ventana.'));
    const sw = el('button', 'mav-sw'); sw.type = 'button';
    sw.setAttribute('role', 'switch'); sw.setAttribute('aria-checked', String(on));
    sw.setAttribute('aria-label', tr('Avisos en el escritorio'));
    sw.onclick = async () => {
      sw.disabled = true;
      if (on) await window.desactivarAvisosEscritorio();
      else if (await window.activarAvisosEscritorio()) { try { localStorage.removeItem('miraru_reactivar_avisos'); } catch (e) {} }
      sw.disabled = false;
      pintar(cuerpo, p);
      pintarInsignia();
    };
    caja.append(t, sw);
    return caja;
  }

  window.MiraruAvisos = {abrir, cerrar, cargar, pintarInsignia};
  // Al cargar y cada 30 min: el número de la campana al día.
  cargarSistema().then(pintarInsignia);
  cargar();
  setInterval(() => cargar(), 30 * 60 * 1000);
})();
