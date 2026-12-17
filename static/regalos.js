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

  // ── Felicitación el día de tu cumpleaños (v2.18.48: rediseñada) ──────────
  // Escena a pantalla completa en dos tiempos: 1) la tarta con las velas
  // encendidas y el zorro con gorro («Pide un deseo»); 2) al soplar, las velas
  // se apagan, sale el confeti y aparece la felicitación con tu año en Miraru
  // y el regalo. Sin movimiento si el sistema lo pide (todo se ve igual).
  const CSS_FIESTA = `
.mcu-bg{position:fixed;inset:0;z-index:var(--z-aviso,1100);display:grid;place-items:center;padding:20px;overflow:auto;
  background:radial-gradient(60% 50% at 50% 34%,rgba(var(--accent-rgb,225,29,72),.34),transparent 72%),radial-gradient(120% 80% at 50% 110%,rgba(251,191,36,.10),transparent 60%),#0b0712;animation:mrgF .4s ease}
.mcu-cv{position:fixed;inset:0;width:100%;height:100%;pointer-events:none;z-index:2}
.mcu{position:relative;z-index:1;width:min(560px,100%);text-align:center;color:#fff;display:flex;flex-direction:column;align-items:center}
.mcu-x{position:fixed;top:14px;right:14px;z-index:3;width:40px;height:40px;border:0;border-radius:12px;background:rgba(255,255,255,.08);color:#fff;font-size:24px;cursor:pointer}
.mcu-x:hover{background:rgba(255,255,255,.16)}
.mcu-x:focus-visible,.mcu-sop:focus-visible,.mcu .mrg-b:focus-visible{outline:2px solid #fff;outline-offset:3px}
.mcu-pre{font:600 13px/1.4 var(--font-ui,Inter,sans-serif);letter-spacing:.02em;color:rgba(255,255,255,.72);margin:0 0 6px}
.mcu-esc{position:relative;width:min(420px,88vw);aspect-ratio:420/250;margin:4px 0 8px;cursor:pointer}
.mcu-esc svg.tarta{position:absolute;left:43%;bottom:0;width:60%;transform:translateX(-50%);overflow:visible}
.mcu-zorro{position:absolute;right:0;bottom:0;width:27%;transform-origin:50% 100%;animation:mcuZ 2.4s var(--ease,cubic-bezier(.16,1,.3,1)) infinite alternate}
.mcu-zorro img{width:100%;height:auto;display:block}
.mcu-gorro{position:absolute;left:30%;top:-26%;width:36%;transform:rotate(-14deg)}
@keyframes mcuZ{from{transform:rotate(-3deg)}to{transform:rotate(4deg)}}
.mcu .llama{transform-box:fill-box;transform-origin:50% 100%;animation:mcuL .9s ease-in-out infinite alternate}
.mcu .llama:nth-of-type(2n){animation-duration:.7s}
@keyframes mcuL{from{transform:scale(1,1) rotate(-3deg)}to{transform:scale(.88,1.1) rotate(3deg)}}
.mcu.sopladas .llama{animation:mcuOff .35s ease-in forwards}
@keyframes mcuOff{to{transform:scale(0,.2);opacity:0}}
.mcu .humo{opacity:0;transform-box:fill-box;transform-origin:50% 100%}
.mcu.sopladas .humo{animation:mcuH 1.6s .2s ease-out forwards}
@keyframes mcuH{0%{opacity:.7;transform:translateY(0) scale(.6)}100%{opacity:0;transform:translateY(-38px) scale(1.4)}}
.mcu h2{margin:4px 0 10px;font:700 clamp(30px,6vw,46px)/1.08 var(--font-display,"Space Grotesk",sans-serif);letter-spacing:-.02em;text-wrap:balance}
.mcu h2 .n{color:var(--light,#fda4af)}
.mcu-paso1 p{margin:0 0 18px;font-size:15px;color:rgba(255,255,255,.8)}
.mcu-sop{display:inline-flex;align-items:center;gap:10px;padding:14px 26px;border:0;border-radius:999px;cursor:pointer;
  font:700 16px var(--font-ui,Inter,sans-serif);color:#fff;background:var(--accent,#e11d48);box-shadow:0 10px 30px rgba(var(--accent-rgb,225,29,72),.45);
  transition:transform .2s var(--ease,ease),box-shadow .2s}
.mcu-sop:hover{transform:translateY(-2px);box-shadow:0 14px 38px rgba(var(--accent-rgb,225,29,72),.6)}
.mcu-paso2{display:none;flex-direction:column;align-items:center;width:100%}
.mcu.sopladas .mcu-paso1{display:none}
.mcu.sopladas .mcu-paso2{display:flex}
.mcu.sopladas .mcu-paso2>*{animation:mcuIn .7s var(--ease,cubic-bezier(.16,1,.3,1)) both}
.mcu.sopladas .mcu-paso2>*:nth-child(2){animation-delay:.15s}.mcu.sopladas .mcu-paso2>*:nth-child(3){animation-delay:.3s}
.mcu.sopladas .mcu-paso2>*:nth-child(4){animation-delay:.45s}
@keyframes mcuIn{from{opacity:0;transform:translateY(14px)}}
.mcu-msg{margin:0 0 16px;font-size:15px;line-height:1.55;color:rgba(255,255,255,.84);max-width:42ch}
.mcu-anio{display:flex;align-items:center;gap:14px;width:100%;max-width:420px;padding:12px 14px;margin:0 0 16px;border-radius:14px;text-align:left;
  background:rgba(255,255,255,.07);border:1px solid rgba(255,255,255,.12)}
.mcu-anio img{width:46px;height:64px;border-radius:8px;object-fit:cover;flex-shrink:0;background:rgba(255,255,255,.08)}
.mcu-anio .cif{display:flex;gap:16px;margin-top:2px}
.mcu-anio .cif b{display:block;font:700 22px/1 var(--font-display,"Space Grotesk",sans-serif);color:#fff}
.mcu-anio .cif span{font-size:11.5px;color:rgba(255,255,255,.7)}
.mcu-anio .fav{font-size:12.5px;color:rgba(255,255,255,.78);margin-top:8px;line-height:1.35}
.mcu-anio .fav b{color:#fff}
.mcu-anio .tit{font-size:11.5px;font-weight:700;letter-spacing:.03em;color:var(--light,#fda4af)}
.mcu-regalo{width:100%;max-width:420px;padding:16px;border-radius:16px;background:linear-gradient(135deg,rgba(var(--accent-rgb,225,29,72),.32),rgba(var(--accent-rgb,225,29,72),.12));
  border:1px solid rgba(var(--accent-rgb,225,29,72),.55)}
.mcu-regalo .q{font-size:13px;color:rgba(255,255,255,.75);margin:0 0 2px}
.mcu-regalo .r{font:700 19px/1.25 var(--font-display,"Space Grotesk",sans-serif);margin:0 0 12px}
.mcu .mrg-fila{justify-content:center}
.mcu .mrg-b{color:#fff;background:rgba(255,255,255,.08);border-color:rgba(255,255,255,.18)}
.mcu .mrg-b.pri{background:#fff;color:#1a0f1f;border-color:#fff}
.mcu-ok{font-size:14px;font-weight:600;color:#86efac;margin:0}
@media (prefers-reduced-motion:reduce){.mcu-bg,.mcu .llama,.mcu-zorro,.mcu.sopladas .mcu-paso2>*{animation:none}.mcu.sopladas .llama{opacity:0}.mcu-cv{display:none}}
[data-motion=reducido] .mcu-bg,[data-motion=reducido] .mcu .llama,[data-motion=reducido] .mcu-zorro,[data-motion=reducido] .mcu.sopladas .mcu-paso2>*{animation:none}
[data-motion=reducido] .mcu.sopladas .llama{opacity:0}[data-motion=reducido] .mcu-cv{display:none}`;

  const quieto = () => {
    try { if (matchMedia('(prefers-reduced-motion: reduce)').matches) return true; } catch (_) {}
    return document.documentElement.getAttribute('data-motion') === 'reducido';
  };

  // Confeti de verdad (canvas, gravedad y giro) desde las dos esquinas de abajo y el centro.
  function confeti(cv) {
    if (quieto()) return;
    const cx = cv.getContext('2d');
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    const tam = () => { cv.width = innerWidth * dpr; cv.height = innerHeight * dpr; };
    tam();
    const acc = (getComputedStyle(document.documentElement).getPropertyValue('--accent') || '#e11d48').trim();
    const colores = [acc, '#ffffff', '#fbbf24', '#fda4af', '#a78bfa', '#34d399', '#60a5fa'];
    const ps = [];
    const lanzar = (x, y, ang, n, fuerza) => {
      for (let i = 0; i < n; i++) {
        const a = ang + (Math.random() - .5) * 0.9, v = fuerza * (.55 + Math.random() * .6);
        ps.push({x: x * dpr, y: y * dpr, vx: Math.cos(a) * v * dpr, vy: Math.sin(a) * v * dpr, g: .32 * dpr,
          w: (6 + Math.random() * 6) * dpr, h: (8 + Math.random() * 8) * dpr, r: Math.random() * 6, vr: (Math.random() - .5) * .35,
          c: colores[(Math.random() * colores.length) | 0], f: Math.random() < .25, t: 0});
      }
    };
    const W = innerWidth, H = innerHeight;
    lanzar(0, H, -Math.PI / 3.2, 110, 24);
    lanzar(W, H, -Math.PI + Math.PI / 3.2, 110, 24);
    setTimeout(() => lanzar(W / 2, H * .42, -Math.PI / 2, 90, 15), 260);
    let raf = 0;
    const paso = () => {
      cx.clearRect(0, 0, cv.width, cv.height);
      let vivos = 0;
      for (const p of ps) {
        p.t++; p.vx *= .985; p.vy = p.vy * .985 + p.g; p.x += p.vx; p.y += p.vy; p.r += p.vr;
        if (p.y > cv.height + 40) continue;
        vivos++;
        cx.save(); cx.translate(p.x, p.y); cx.rotate(p.r);
        cx.globalAlpha = Math.max(0, Math.min(1, 1.4 - p.t / 260));
        cx.fillStyle = p.c;
        if (p.f) { cx.beginPath(); cx.arc(0, 0, p.w / 2.4, 0, Math.PI * 2); cx.fill(); }
        else cx.fillRect(-p.w / 2, -p.h / 2 * Math.abs(Math.cos(p.t / 7)), p.w, p.h * Math.abs(Math.cos(p.t / 7)) + 1);
        cx.restore();
      }
      if (vivos || ps.length < 300) raf = requestAnimationFrame(paso);
      else cx.clearRect(0, 0, cv.width, cv.height);
    };
    raf = requestAnimationFrame(paso);
    return () => cancelAnimationFrame(raf);
  }

  const SVG_TARTA = `<svg class="tarta" viewBox="0 0 240 200" aria-hidden="true">
  <defs><linearGradient id="mcuT" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#2a1433"/><stop offset="1" stop-color="#150a1c"/></linearGradient>
  <radialGradient id="mcuG" cx=".5" cy=".6" r=".6"><stop offset="0" stop-color="#ffd27a" stop-opacity=".55"/><stop offset="1" stop-color="#ffd27a" stop-opacity="0"/></radialGradient></defs>
  <ellipse cx="120" cy="192" rx="112" ry="8" fill="#000" opacity=".35"/>
  <rect x="26" y="112" width="188" height="78" rx="12" fill="url(#mcuT)"/>
  <path d="M26 124q0-12 12-12h164q12 0 12 12v10q-9 10-18 0t-18 2q-9 12-20 0t-20 4q-10 10-20 0t-20 2q-10 12-20 0t-20 2q-9 10-18-2t-16 0z" fill="var(--accent,#e11d48)"/>
  <rect x="26" y="160" width="188" height="6" fill="var(--accent,#e11d48)" opacity=".55"/>
  <circle cx="58" cy="178" r="3" fill="#fbbf24"/><circle cx="96" cy="176" r="3" fill="#fff"/><circle cx="140" cy="179" r="3" fill="#fbbf24"/><circle cx="182" cy="176" r="3" fill="#fff"/>
  <text x="120" y="152" text-anchor="middle" font-size="22" font-weight="700" fill="#fff" font-family="serif">見</text>
  ${[78, 120, 162].map((x, i) => `
  <rect x="${x - 4}" y="${68 - (i === 1 ? 8 : 0)}" width="8" height="${44 + (i === 1 ? 8 : 0)}" rx="3" fill="${i === 1 ? '#fff' : '#fda4af'}"/>
  <path d="M${x - 4} ${80 - (i === 1 ? 8 : 0)}l8 -6M${x - 4} ${92 - (i === 1 ? 8 : 0)}l8 -6M${x - 4} ${104 - (i === 1 ? 8 : 0)}l8 -6" stroke="var(--accent,#e11d48)" stroke-width="2"/>
  <circle cx="${x}" cy="${50 - (i === 1 ? 8 : 0)}" r="20" fill="url(#mcuG)" class="llama"/>
  <path class="llama" d="M${x} ${40 - (i === 1 ? 8 : 0)}c6 8 7 13 7 17a7 7 0 0 1-14 0c0-5 3-10 7-17z" fill="#ffb547"/>
  <path class="llama" d="M${x} ${48 - (i === 1 ? 8 : 0)}c3 4 3 7 3 9a3 3 0 0 1-6 0c0-2 1-5 3-9z" fill="#fff6d5"/>
  <path class="humo" d="M${x} ${62 - (i === 1 ? 8 : 0)}c-5-6 5-10 0-16s5-10 0-14" stroke="#cbd5e1" stroke-width="3" fill="none" stroke-linecap="round"/>`).join('')}
</svg>`;
  const SVG_GORRO = `<svg class="mcu-gorro" viewBox="0 0 60 70" aria-hidden="true"><path d="M30 2L56 64H4z" fill="var(--accent,#e11d48)"/>
  <path d="M30 2L56 64H4z" fill="none" stroke="#fff" stroke-width="0" /><path d="M17 33l26 0M11 48l38 0" stroke="#fbbf24" stroke-width="5" stroke-linecap="round"/>
  <circle cx="30" cy="5" r="6" fill="#fbbf24"/><rect x="2" y="60" width="56" height="8" rx="4" fill="#fff"/></svg>`;

  function felicitar(d, nombre, fin) {
    css();
    if (!document.getElementById('mcu-css')) {
      const st = document.createElement('style'); st.id = 'mcu-css'; st.textContent = CSS_FIESTA; document.head.appendChild(st);
    }
    const bg = el('div', 'mcu-bg mrg-bg');
    bg.style.background = '';
    const cv = el('canvas', 'mcu-cv');
    const box = el('div', 'mcu');
    box.setAttribute('role', 'dialog'); box.setAttribute('aria-modal', 'true'); box.setAttribute('aria-labelledby', 'mcu-t'); box.tabIndex = -1;
    const antes = document.activeElement;
    let parar = null;
    const cerrar = () => {
      if (parar) parar();
      bg.remove(); document.removeEventListener('keydown', esc, true); _cerrar = null;
      try { antes && antes.focus && antes.focus(); } catch (_) {}
      if (fin) fin();
    };
    const esc = e => { if (e.key === 'Escape') { e.stopPropagation(); cerrar(); } };
    document.addEventListener('keydown', esc, true);
    _cerrar = cerrar;
    const x = el('button', 'mcu-x', '×'); x.type = 'button'; x.setAttribute('aria-label', tr('Cerrar')); x.onclick = cerrar;

    // Escena: tarta + zorro con gorro
    const escena = el('div', 'mcu-esc');
    escena.innerHTML = SVG_TARTA;
    const zorro = el('div', 'mcu-zorro');
    const img = el('img'); img.src = '/static/mascota-feliz.svg'; img.alt = '';
    zorro.append(img); zorro.insertAdjacentHTML('beforeend', SVG_GORRO);
    escena.appendChild(zorro);

    // Paso 1: pide un deseo
    const p1 = el('div', 'mcu-paso1');
    p1.append(el('p', 'mcu-pre', tr('Hoy es un día especial')));
    const t1 = el('h2', '', tr('Pide un deseo…')); t1.id = 'mcu-t';
    const sop = el('button', 'mcu-sop', '🌬️ ' + tr('Soplar las velas')); sop.type = 'button';
    p1.append(t1, el('p', '', tr('…y sopla las velas.')), sop);

    // Paso 2: la felicitación
    const p2 = el('div', 'mcu-paso2');
    const h = el('h2', ''); h.setAttribute('data-no-i18n', '');
    if (nombre) { const n = el('span', 'n', nombre); h.append(tr('¡Feliz cumpleaños,') + ' ', n, '!'); }
    else h.textContent = tr('¡Feliz cumpleaños!');
    p2.append(h, el('p', 'mcu-msg', tr('Gracias por un año más en Miraru. Que hoy veas algo que te encante.')));
    const rec = d.recuerdo;
    if (rec && rec.episodios > 0) {
      const a = el('div', 'mcu-anio');
      if (rec.top && rec.top.imagen) {
        const c = el('img'); c.alt = ''; c.loading = 'lazy';
        if (window.miraruPortada) window.miraruPortada(c, rec.top.imagen); else c.src = rec.top.imagen;
        c.onerror = () => c.remove();
        a.appendChild(c);
      }
      const t = el('div', '');
      t.append(el('div', 'tit', tr('Tu año en Miraru')));
      const cif = el('div', 'cif');
      const n1 = el('div'); n1.append(el('b', '', rec.episodios.toLocaleString(locale())), el('span', '', tr('episodios')));
      const n2 = el('div'); n2.append(el('b', '', rec.titulos.toLocaleString(locale())), el('span', '', tr('títulos')));
      cif.append(n1, n2); t.appendChild(cif);
      if (rec.top) {
        const f = el('div', 'fav'); f.append(tr('El que más has visto:') + ' ');
        const fb = el('b', '', rec.top.nombre); fb.setAttribute('data-no-i18n', ''); f.append(fb);
        t.appendChild(f);
      }
      a.appendChild(t);
      p2.appendChild(a);
    }
    const fila = el('div', 'mrg-fila');
    if (d.regalo_cumple && d.regalo_cumple.disponible) {
      const r = el('div', 'mcu-regalo');
      r.append(el('p', 'q', '🎁 ' + tr('Mi regalo para ti')), el('p', 'r', tr('Una semana de Miraru Plus')));
      const ok = el('button', 'mrg-b pri', tr('Abrir mi regalo')); ok.type = 'button';
      const no = el('button', 'mrg-b', tr('Ahora no')); no.type = 'button'; no.onclick = cerrar;
      ok.onclick = async () => {
        ok.disabled = true;
        const res = await activarCumple();
        const msg = el('p', 'mcu-ok', res && res.fin ? '✓ ' + tr('¡Listo! Tienes Plus hasta el') + ' ' + fecha(res.fin) + '.'
                                                    : tr('No se pudo activar. Prueba desde «Regalos».'));
        fila.replaceWith(msg);
        r.appendChild(el('div', 'mrg-fila')).appendChild(Object.assign(el('button', 'mrg-b', tr('Cerrar')), {type: 'button', onclick: cerrar}));
        if (res && res.fin && !parar) parar = confeti(cv);
      };
      fila.append(ok, no); r.appendChild(fila);
      p2.appendChild(r);
    } else {
      const ok = el('button', 'mrg-b pri', tr('¡Gracias!')); ok.type = 'button'; ok.onclick = cerrar;
      fila.appendChild(ok); p2.appendChild(fila);
    }

    const soplar = () => {
      if (box.classList.contains('sopladas')) return;
      box.classList.add('sopladas');
      h.id = 'mcu-t'; t1.removeAttribute('id');
      setTimeout(() => { parar = confeti(cv); }, quieto() ? 0 : 320);
      setTimeout(() => { const b = p2.querySelector('button'); try { b && b.focus({preventScroll: true}); } catch (_) {} }, 700);
    };
    sop.onclick = soplar;
    escena.addEventListener('click', soplar);

    box.append(escena, p1, p2);
    bg.append(cv, x, box);
    bg.addEventListener('click', e => { if (e.target === bg) cerrar(); });
    document.body.appendChild(bg);
    setTimeout(() => { try { sop.focus({preventScroll: true}); } catch (_) {} }, 60);
    return {box, cerrar, soplar};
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
    if (visto) return;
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

  window.MiraruRegalos = {abrir, invitar, felicitar, cerrar: () => _cerrar && _cerrar()};
  if (location.hash === '#regalos') setTimeout(abrir, 600);
  // v2.18.48: vista previa de la felicitación (para verla sin esperar al cumpleaños)
  if (location.hash === '#feliz-cumple') setTimeout(async () => {
    const d = await api('/api/regalos?prueba=1');
    let nombre = '';
    try { nombre = ((await (await fetch('/api/perfil', {cache: 'no-store'})).json()).nombre_usuario || '').trim(); } catch (_) {}
    if (d) turno(fin => cuandoLibre(() => felicitar(d, nombre, fin)));
  }, 900);
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', arrancar);
  else arrancar();
})();
