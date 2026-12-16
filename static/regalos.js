/* Miraru — Regalos (v2.18.40): una semana de Plus por tu cumpleaños y otra
   por apoyar a Miraru en Instagram. Plus de prueba local (solo en este PC).

   - MiraruRegalos.abrir(): la ventana con tu cumpleaños (solo día y mes) y el
     premio de Instagram.
   - El día de tu cumpleaños, una felicitación con el regalo (por turno: nunca
     encima de otra ventana automática).
   - MiraruRegalos.invitar(caja): una línea en el inicio para quien aún no ha
     dicho su cumpleaños (sin ventana).                                       */
(function () {
  'use strict';
  if (window.MiraruRegalos) return;
  const tr = s => (window.miraruTraducir ? window.miraruTraducir(s) : s);
  const lang = () => (document.documentElement.lang || 'es').slice(0, 2);
  const locale = () => ({pt: 'pt-BR', en: 'en-GB'})[lang()] || lang();

  const CSS = `
.mrg-bg{position:fixed;inset:0;z-index:var(--z-aviso,1100);display:grid;place-items:center;padding:16px;background:rgba(6,4,12,.66);animation:mrgF .18s ease}
.mrg{position:relative;width:100%;max-width:460px;max-height:90vh;overflow:auto;background:var(--card,#181426);color:var(--fg,#edecf4);
  border:1px solid var(--border,#2b2542);border-radius:var(--r-lg,18px);box-shadow:var(--shadow-lg,0 24px 60px rgba(0,0,0,.6));padding:20px 20px 18px;
  animation:mrgP .28s cubic-bezier(.16,1,.3,1)}
.mrg h2{margin:0 36px 4px 0;font:800 19px/1.25 var(--font-display,"Space Grotesk",Inter,sans-serif);letter-spacing:-.01em}
.mrg>p{margin:0 0 14px;color:var(--muted,#a49dc0);font-size:13.5px;line-height:1.5}
.mrg-x{position:absolute;top:12px;right:12px;width:34px;height:34px;border:0;border-radius:10px;background:none;color:var(--muted,#a49dc0);font-size:22px;cursor:pointer}
.mrg-x:hover{background:var(--card2,#110e1c);color:var(--fg,#fff)}
.mrg-sec{padding:14px;border-radius:var(--r-md,13px);background:var(--card2,#110e1c);border:1px solid var(--border-soft,#1e1930);margin-top:10px}
.mrg-sec h3{display:flex;align-items:center;gap:8px;margin:0 0 4px;font-size:15px;font-weight:700}
.mrg-sec p{margin:0 0 10px;font-size:13px;line-height:1.5;color:var(--muted,#a49dc0)}
.mrg-fila{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
.mrg select{padding:8px 10px;border-radius:9px;border:1px solid var(--border,#2b2542);background:var(--card,#181426);color:var(--fg,#edecf4);font:inherit;font-size:13px}
.mrg-b{padding:9px 14px;border-radius:10px;border:1px solid var(--border,#2b2542);background:var(--card,#181426);color:var(--fg,#edecf4);font:inherit;font-size:13px;font-weight:600;cursor:pointer;text-decoration:none;display:inline-flex;align-items:center;gap:6px}
.mrg-b:hover{border-color:var(--accent2,#a855f7)}
.mrg-b.pri{background:var(--grad-accent,linear-gradient(135deg,#7c3aed,#d946ef));color:#fff;border-color:transparent}
.mrg-b.ig{background:linear-gradient(135deg,#f09433,#dc2743 55%,#bc1888);color:#fff;border-color:transparent}
.mrg-b[disabled]{opacity:.45;cursor:not-allowed}
.mrg-ok{display:flex;gap:8px;align-items:center;font-size:13px;font-weight:600;color:var(--success,#34d399)}
.mrg-nota{font-size:12px;color:var(--muted,#a49dc0);margin:8px 0 0}
.mrg-fiesta{text-align:center}
.mrg-fiesta .ico{font-size:46px;line-height:1;margin:6px 0 10px}
.mrg-fiesta h2{margin:0 0 6px}
.mrg-fiesta .mrg-fila{justify-content:center;margin-top:14px}
.mrg-conf{position:absolute;inset:0;pointer-events:none;overflow:hidden;border-radius:inherit}
.mrg-conf i{position:absolute;top:-12px;width:7px;height:12px;border-radius:2px;opacity:.9;animation:mrgC 2.6s cubic-bezier(.22,.61,.36,1) forwards}
.mrg-inv{flex-basis:100%;display:flex;flex-wrap:wrap;justify-content:center;align-items:center;gap:6px 10px;margin-top:10px;font-size:13.5px;color:var(--muted,#a49dc0)}
.mrg-inv button{border:0;background:none;font:inherit;cursor:pointer;padding:4px 6px;border-radius:7px}
.mrg-inv .si{color:var(--light,#c4b1ff);font-weight:700}
.mrg-inv .si:hover{text-decoration:underline}
.mrg-inv .no{color:var(--muted,#a49dc0)}
@keyframes mrgF{from{opacity:0}}@keyframes mrgP{from{opacity:0;transform:translateY(8px) scale(.98)}}
@keyframes mrgC{to{transform:translateY(420px) rotate(540deg);opacity:0}}
@media (prefers-reduced-motion:reduce){.mrg-bg,.mrg{animation:none}.mrg-conf{display:none}}
[data-motion=reducido] .mrg-bg,[data-motion=reducido] .mrg{animation:none}[data-motion=reducido] .mrg-conf{display:none}`;

  function css() {
    if (document.getElementById('mrg-css')) return;
    const s = document.createElement('style'); s.id = 'mrg-css'; s.textContent = CSS;
    document.head.appendChild(s);
  }
  function el(tag, cls, txt) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (txt != null) e.textContent = txt;
    return e;
  }
  async function api(ruta, metodo, cuerpo) {
    try {
      const r = await fetch(ruta, {method: metodo || 'GET', cache: 'no-store',
        headers: cuerpo ? {'Content-Type': 'application/json'} : undefined, body: cuerpo ? JSON.stringify(cuerpo) : undefined});
      return r.ok ? await r.json() : null;
    } catch (_) { return null; }
  }
  const fecha = ts => new Date(ts * 1000).toLocaleDateString(locale(), {day: 'numeric', month: 'long'});
  const diaMes = (d, m) => new Date(2000, m - 1, d).toLocaleDateString(locale(), {day: 'numeric', month: 'long'});

  // ── Ventana ───────────────────────────────────────────────────────────────
  let _cerrar = null;
  function modal(clase, alCerrar) {
    css();
    const bg = el('div', 'mrg-bg');
    const box = el('div', 'mrg ' + (clase || ''));
    box.setAttribute('role', 'dialog');
    box.setAttribute('aria-modal', 'true');
    box.tabIndex = -1;
    const antes = document.activeElement;
    const x = el('button', 'mrg-x', '×');
    x.type = 'button';
    x.setAttribute('aria-label', tr('Cerrar'));
    const cerrar = () => {
      bg.remove();
      document.removeEventListener('keydown', esc, true);
      _cerrar = null;
      try { antes && antes.focus && antes.focus(); } catch (_) {}
      if (alCerrar) alCerrar();
    };
    const esc = e => { if (e.key === 'Escape') { e.stopPropagation(); cerrar(); } };
    document.addEventListener('keydown', esc, true);
    x.onclick = cerrar;
    bg.addEventListener('click', e => { if (e.target === bg) cerrar(); });
    box.appendChild(x);
    bg.appendChild(box);
    document.body.appendChild(bg);
    setTimeout(() => { try { box.focus({preventScroll: true}); } catch (_) {} }, 30);
    _cerrar = cerrar;
    return {box, cerrar};
  }

  function selectorFecha(valor) {
    const fila = el('div', 'mrg-fila');
    const dia = el('select'); dia.setAttribute('aria-label', tr('Día'));
    const mes = el('select'); mes.setAttribute('aria-label', tr('Mes'));
    for (let i = 1; i <= 31; i++) { const o = el('option', '', String(i)); o.value = i; dia.appendChild(o); }
    for (let m = 1; m <= 12; m++) {
      const o = el('option', '', new Date(2000, m - 1, 1).toLocaleDateString(locale(), {month: 'long'}));
      o.value = m;
      mes.appendChild(o);
    }
    mes.setAttribute('data-no-i18n', '');
    dia.value = valor ? valor.dia : new Date().getDate();
    mes.value = valor ? valor.mes : new Date().getMonth() + 1;
    fila.append(dia, mes);
    return {fila, dia, mes};
  }

  function pintarCumple(sec, d, repintar) {
    sec.textContent = '';
    sec.appendChild(el('h3', '', '🎂 ' + tr('Tu cumpleaños')));
    if (d.regalo_cumple.disponible) {
      sec.appendChild(el('p', '', tr('¡Hoy es tu cumpleaños! Tu semana de Plus te espera: actívala hoy, mañana ya no estará.')));
      const b = el('button', 'mrg-b pri', '🎁 ' + tr('Activar mi semana de Plus'));
      b.type = 'button';
      b.onclick = async () => { b.disabled = true; await activarCumple(); repintar(); };
      sec.appendChild(b);
      return;
    }
    if (!d.ya_plus && d.regalo_cumple.activado && d.regalo_cumple.fin * 1000 > Date.now()) {
      sec.appendChild(el('div', 'mrg-ok', '✓ ' + tr('Regalo de cumpleaños activado hasta el') + ' ' + fecha(d.regalo_cumple.fin)));
    }
    if (!d.cumple) {
      sec.appendChild(el('p', '', d.ya_plus ? tr('Dime tu cumpleaños (solo el día y el mes) y ese día Miraru te felicitará.')
                                             : tr('Dime tu cumpleaños (solo el día y el mes) y ese día te regalo una semana de Miraru Plus.')));
      const f = selectorFecha(null);
      const g = el('button', 'mrg-b pri', tr('Guardar')); g.type = 'button';
      g.onclick = async () => {
        g.disabled = true;
        await api('/api/regalos/cumple', 'POST', {dia: +f.dia.value, mes: +f.mes.value});
        try { localStorage.setItem('miraru_cumple_no', '1'); } catch (_) {}
        repintar();
      };
      f.fila.appendChild(g);
      sec.appendChild(f.fila);
      sec.appendChild(el('p', 'mrg-nota', tr('Se guarda solo en este PC y puedes borrarlo cuando quieras. Sin año: no necesitamos saber tu edad.')));
      return;
    }
    const p = el('p', '');
    p.append(tr('Tu cumpleaños:') + ' ');
    const b = el('b', '', diaMes(d.cumple.dia, d.cumple.mes));
    b.setAttribute('data-no-i18n', '');
    p.append(b, '. ' + (d.ya_plus ? tr('Ese día Miraru te felicitará.') : tr('Ese día te regalo una semana de Plus.')));
    sec.appendChild(p);
    const fila = el('div', 'mrg-fila');
    const cambiar = el('button', 'mrg-b', tr('Cambiar')); cambiar.type = 'button';
    cambiar.onclick = () => {
      const f = selectorFecha(d.cumple);
      const g = el('button', 'mrg-b pri', tr('Guardar')); g.type = 'button';
      g.onclick = async () => { g.disabled = true; await api('/api/regalos/cumple', 'POST', {dia: +f.dia.value, mes: +f.mes.value}); repintar(); };
      f.fila.appendChild(g);
      fila.replaceWith(f.fila);
    };
    const borrar = el('button', 'mrg-b', tr('Borrar')); borrar.type = 'button';
    let armado = 0;
    borrar.onclick = async () => {        // doble clic para confirmar (sin confirm())
      if (!armado) {
        borrar.textContent = tr('Pulsa otra vez para borrarlo');
        armado = setTimeout(() => { armado = 0; borrar.textContent = tr('Borrar'); }, 3000);
        return;
      }
      clearTimeout(armado);
      await api('/api/regalos/cumple', 'DELETE');
      repintar();
    };
    fila.append(cambiar, borrar);
    sec.appendChild(fila);
  }

  function pintarInstagram(sec, d, repintar) {
    sec.textContent = '';
    const h = el('h3', '', '📸 ' + tr('Apoya a Miraru en Instagram'));
    sec.appendChild(h);
    if (d.ya_plus) {
      // v2.18.41: con Plus ya no hay premio que dar; seguir es solo apoyar.
      sec.appendChild(el('p', '', tr('Ya tienes Miraru Plus, así que no hay semana de regalo. Si te apetece apoyar igualmente, sígueme:')));
      const a = el('a', 'mrg-b ig', tr('Abrir Instagram'));
      a.href = d.instagram.url; a.target = '_blank'; a.rel = 'noopener';
      sec.appendChild(a);
      return;
    }
    if (d.instagram.activado) {
      sec.appendChild(el('p', '', tr('¡Gracias por apoyar! Ya tienes tu semana de Plus de regalo.')));
      if (d.instagram.fin * 1000 > Date.now()) sec.appendChild(el('div', 'mrg-ok', '✓ ' + tr('Plus de regalo hasta el') + ' ' + fecha(d.instagram.fin)));
      return;
    }
    const p = el('p', '');
    p.append(tr('Miraru lo hace una sola persona. Si te gusta, sígueme en Instagram y, como gracias por apoyar, te regalo una semana de Plus.') + ' ');
    const ig = el('b', '', '@lucasuazz_'); ig.setAttribute('data-no-i18n', '');
    p.appendChild(ig);
    sec.appendChild(p);
    const fila = el('div', 'mrg-fila');
    const abrir = el('a', 'mrg-b ig', tr('Abrir Instagram'));
    abrir.href = d.instagram.url; abrir.target = '_blank'; abrir.rel = 'noopener';
    const ya = el('button', 'mrg-b pri', tr('Ya te sigo')); ya.type = 'button';
    let abierto = false;
    try { abierto = sessionStorage.getItem('miraru_ig_abierto') === '1'; } catch (_) {}
    ya.disabled = !abierto;
    abrir.addEventListener('click', () => {
      try { sessionStorage.setItem('miraru_ig_abierto', '1'); } catch (_) {}
      setTimeout(() => { ya.disabled = false; }, 1200);
    });
    ya.onclick = async () => {
      ya.disabled = true;
      const r = await api('/api/regalos/instagram', 'POST');
      if (r && r.plus) window.dispatchEvent(new CustomEvent('miraru-plus', {detail: r.plus}));
      repintar();
    };
    fila.append(abrir, ya);
    sec.appendChild(fila);
    sec.appendChild(el('p', 'mrg-nota', tr('Una vez por instalación. Seguirme no es obligatorio: Miraru sigue igual de gratis.')));
  }

  async function abrir() {
    if (document.querySelector('.mrg-bg')) return;
    const d = await api('/api/regalos');
    if (!d) return;
    const {box} = modal('');
    box.setAttribute('aria-labelledby', 'mrg-t');
    const h = el('h2', '', '🎁 ' + tr('Regalos de Miraru Plus')); h.id = 'mrg-t';
    box.append(h, el('p', '', d.ya_plus ? tr('Ya tienes Miraru Plus: estos regalos son para quien aún no lo tiene.')
                                        : tr('Una semana de Plus gratis, sin pagar nada. Se activa solo en este PC.')));
    const sc = el('section', 'mrg-sec'), si = el('section', 'mrg-sec');
    box.append(sc, si);
    const repintar = async () => {
      const n = await api('/api/regalos');
      if (!n) return;
      pintarCumple(sc, n, repintar);
      pintarInstagram(si, n, repintar);
    };
    pintarCumple(sc, d, repintar);
    pintarInstagram(si, d, repintar);
  }

  async function activarCumple() {
    const r = await api('/api/regalos/cumple/activar', 'POST');
    if (r && r.plus) window.dispatchEvent(new CustomEvent('miraru-plus', {detail: r.plus}));
    return r;
  }

  // ── Felicitación el día de tu cumpleaños ─────────────────────────────────
  function confeti(box) {
    const c = el('div', 'mrg-conf');
    const colores = ['var(--accent,#7c3aed)', 'var(--accent3,#d946ef)', '#fbbf24', '#34d399', '#60a5fa', '#fb7185'];
    for (let i = 0; i < 28; i++) {
      const p = el('i');
      p.style.left = (Math.random() * 100) + '%';
      p.style.background = colores[i % colores.length];
      p.style.animationDelay = (Math.random() * 0.6) + 's';
      p.style.transform = 'rotate(' + Math.round(Math.random() * 180) + 'deg)';
      c.appendChild(p);
    }
    box.appendChild(c);
  }

  function felicitar(d, nombre, fin) {
    const {box, cerrar} = modal('mrg-fiesta', fin);
    box.setAttribute('aria-labelledby', 'mrg-ft');
    confeti(box);
    box.appendChild(el('div', 'ico', '🎂'));
    const h = el('h2', '', nombre ? tr('¡Feliz cumpleaños,') + ' ' + nombre + '!' : tr('¡Feliz cumpleaños!'));
    h.id = 'mrg-ft';
    h.setAttribute('data-no-i18n', '');
    box.appendChild(h);
    const p = el('p', '');
    const fila = el('div', 'mrg-fila');
    if (d.plus_de_pago) {
      p.textContent = tr('Gracias por estar en Miraru. Que hoy veas algo que te encante.');
      const ok = el('button', 'mrg-b pri', tr('¡Gracias!')); ok.type = 'button'; ok.onclick = cerrar;
      fila.appendChild(ok);
    } else {
      p.textContent = tr('Te regalo una semana de Miraru Plus. Actívala hoy: mañana ya no estará.');
      const ok = el('button', 'mrg-b pri', '🎁 ' + tr('Activar mi semana de Plus')); ok.type = 'button';
      ok.onclick = async () => {
        ok.disabled = true;
        const r = await activarCumple();
        p.textContent = r && r.fin ? tr('¡Listo! Tienes Plus hasta el') + ' ' + fecha(r.fin) + '.' : tr('No se pudo activar. Prueba desde «Regalos».');
        ok.remove(); no.textContent = tr('Cerrar');
      };
      const no = el('button', 'mrg-b', tr('Ahora no')); no.type = 'button'; no.onclick = cerrar;
      fila.append(ok, no);
    }
    box.append(p, fila);
  }

  // Mismo turno que las demás ventanas automáticas (novedades.js): nunca se solapan.
  function turno(fn) {
    const antes = window.__miraruCola || Promise.resolve();
    const p = antes.then(() => new Promise(fin => {
      let hecho = false;
      const acabar = () => { if (!hecho) { hecho = true; fin(); } };
      try { fn(acabar); } catch (e) { acabar(); }
    }));
    window.__miraruCola = p.catch(() => {});
    return p;
  }
  const hayOtro = () => !!document.querySelector('.modal-bg.open, .mtour-on, .mdlg-fondo, .mnv-bg, .mnav-bg, .mrg-bg, #miraru-prefs, #mplus, #wrap-fondo') ||
    document.body.classList.contains('mtour-on');
  function cuandoLibre(fn, n) {
    n = n || 0;
    if (hayOtro() && n < 300) { setTimeout(() => cuandoLibre(fn, n + 1), 800); return; }
    fn();
  }

  async function arrancar() {
    if (!/^\/(app|manga)?\/?$/.test(location.pathname)) return;
    const sal = document.getElementById('saludo');
    if (sal && sal.querySelector('.saludo-t')) invitar(sal);
    const d = await api('/api/regalos');
    if (!d || !d.es_cumple) return;
    const hoy = new Date().toISOString().slice(0, 10);
    let visto = false;
    try { visto = localStorage.getItem('miraru_cumple_visto') === hoy; } catch (_) {}
    if (visto || (!d.regalo_cumple.disponible && !d.plus_de_pago)) return;
    let nombre = '';
    try { nombre = ((await (await fetch('/api/perfil', {cache: 'no-store'})).json()).nombre_usuario || '').trim(); } catch (_) {}
    setTimeout(() => turno(fin => cuandoLibre(() => {
      try { localStorage.setItem('miraru_cumple_visto', hoy); } catch (_) {}
      felicitar(d, nombre, fin);
    })), 2200);
  }

  // ── Invitación en el inicio (sin ventana) ────────────────────────────────
  async function invitar(caja) {
    if (!caja) return;
    let no = false;
    try { no = localStorage.getItem('miraru_cumple_no') === '1'; } catch (_) {}
    if (no || caja.querySelector('.mrg-inv')) return;
    const d = await api('/api/regalos');
    if (!d || d.cumple || d.ya_plus) return;
    css();
    const fila = el('div', 'mrg-inv');
    const si = el('button', 'si', tr('Dime tu cumpleaños')); si.type = 'button';
    const nn = el('button', 'no', tr('Ahora no')); nn.type = 'button';
    fila.append('🎂 ' + tr('¿Cuándo es tu cumpleaños?') + ' ' + tr('Ese día te regalo una semana de Plus.'), si, nn);
    si.onclick = () => { fila.remove(); abrir(); };
    nn.onclick = () => { try { localStorage.setItem('miraru_cumple_no', '1'); } catch (_) {} fila.remove(); };
    caja.appendChild(fila);
  }

  window.MiraruRegalos = {abrir, invitar, cerrar: () => _cerrar && _cerrar()};
  if (location.hash === '#regalos') setTimeout(abrir, 600);
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', arrancar);
  else arrancar();
})();
