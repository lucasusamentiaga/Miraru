/* Miraru — la mascota, viva (v2.18.28).
 *
 * Cada <img src="/static/mascota*.svg"> se cambia por el mismo dibujo en línea,
 * con partes que se mueven:
 *   - los ojos siguen al cursor (las pupilas y el brillo, con algo de paralaje);
 *   - la cabeza se inclina un poco hacia donde está el cursor;
 *   - parpadea de vez en cuando y mueve una oreja;
 *   - al pasar el ratón guiña el ojo del «play» (el gesto de la marca);
 *   - al pulsarla se pone contenta un momento.
 * «mascota-feliz» tiene los ojos cerrados de contenta: no sigue el cursor, pero
 * respira y mueve las orejas.
 *
 * Sin animaciones con «reducir movimiento» (del sistema o de Miraru): queda quieta,
 * igual que la imagen de siempre. Si algo falla, se queda la imagen tal cual.
 */
(function () {
  'use strict';
  if (window.MiraruMascota) return;

  const NS = 'http://www.w3.org/2000/svg';
  const quieta = () => {
    try {
      return matchMedia('(prefers-reduced-motion: reduce)').matches ||
             document.documentElement.getAttribute('data-motion') === 'reducido';
    } catch (e) { return false; }
  };

  const CSS = `
.mzv{display:inline-block;overflow:visible;cursor:pointer;-webkit-tap-highlight-color:transparent}
.mascota-pant{display:block;margin:0 auto 14px;animation:mzEntra .55s cubic-bezier(.22,1,.36,1) both}
.mascota-mini{float:left;margin:-3px 10px 0 -2px}
@keyframes mzEntra{from{opacity:0;transform:translateY(8px) scale(.94)}}
@media (prefers-reduced-motion:reduce){.mascota-pant{animation:none}}
.mzv .mz-todo{transform-box:view-box;transform-origin:256px 430px;transition:transform .5s cubic-bezier(.22,1,.36,1)}
.mzv .mz-resp{transform-box:view-box;transform-origin:256px 436px;animation:mzResp 4.2s ease-in-out infinite}
.mzv .mz-oreja{transform-box:fill-box;transform-origin:60% 100%}
.mzv .mz-oreja.mueve{animation:mzOreja .62s cubic-bezier(.22,1,.36,1)}
.mzv .mz-ojo{transform-box:fill-box;transform-origin:center}
.mzv.parpadea .mz-ojo{animation:mzParpado .17s ease-in-out}
.mzv .mz-pup{transition:transform .18s cubic-bezier(.22,1,.36,1)}
.mzv .mz-cerrado{opacity:0;transition:opacity .12s}
.mzv .mz-abierto{transition:opacity .12s}
.mzv.guina .mz-ojo-i .mz-abierto{opacity:0}
.mzv.guina .mz-ojo-i .mz-cerrado{opacity:1}
.mzv.feliz .mz-abierto{opacity:0}
.mzv.feliz .mz-cerrado{opacity:1}
.mzv.feliz .mz-todo{transform:translateY(-6px) rotate(0deg)}
.mzv .mz-play{opacity:0;transition:opacity .2s}
.mzv.guina .mz-play{opacity:1}
.mzv.guina .mz-ojo-d .mz-brillo{opacity:0}
@keyframes mzResp{0%,100%{transform:scale(1,1)}50%{transform:scale(1.012,.988)}}
@keyframes mzOreja{0%,100%{transform:rotate(0)}30%{transform:rotate(-9deg)}60%{transform:rotate(4deg)}}
@keyframes mzParpado{50%{transform:scaleY(.08)}}
.mzv.mz-quieta .mz-resp,.mzv.mz-quieta .mz-oreja,.mzv.mz-quieta .mz-ojo,.mzv.mz-quieta .mz-todo,.mzv.mz-quieta .mz-pup{animation:none!important;transition:none!important}
@media (prefers-reduced-motion:reduce){.mzv .mz-resp,.mzv .mz-oreja,.mzv .mz-ojo{animation:none!important}.mzv .mz-todo,.mzv .mz-pup{transition:none!important}}`;

  // Piezas del dibujo (las mismas coordenadas que static/mascota*.svg).
  const OREJA = '<path d="M150 232 C132 168 134 108 150 82 C186 98 222 140 240 178 Z" fill="#f97316"/>' +
                '<path d="M162 206 C152 164 154 126 162 108 C186 124 208 150 220 176 Z" fill="#fed7aa"/>';
  const MEJILLA = '<ellipse cx="150" cy="342" rx="22" ry="13" fill="#f472b6" opacity=".5"/>';
  function ojo(cx, lado) {
    // El ojo derecho lleva además el «play» del logo, que solo se ve al guiñar.
    const play = lado === 'd'
      ? '<path class="mz-play" d="M312 270 L312 296 L332 283 Z" fill="#fff" stroke="#fff" stroke-width="5" stroke-linejoin="round"/>' : '';
    return `<g class="mz-ojo mz-ojo-${lado}">` +
      `<g class="mz-abierto"><g class="mz-pup">` +
        `<ellipse cx="${cx}" cy="288" rx="30" ry="36" fill="#1e1033"/>` +
        `<circle class="mz-brillo" cx="${cx + 10}" cy="276" r="8" fill="#fff"/>` + play +
      `</g></g>` +
      `<path class="mz-cerrado" d="M${cx - 28} 292 Q${cx} 262 ${cx + 28} 292" fill="none" stroke="#1e1033" stroke-width="13" stroke-linecap="round"/>` +
      `</g>`;
  }
  function dibujo() {
    return `<g class="mz-todo"><g class="mz-resp">` +
      `<g class="mz-oreja mz-oreja-i">${OREJA}</g>` +
      `<g transform="translate(512 0) scale(-1 1)"><g class="mz-oreja mz-oreja-d">${OREJA}</g></g>` +
      `<path d="M256 150 C360 150 428 214 428 294 C428 330 414 360 390 378 L410 394 C362 424 312 436 256 436 C200 436 150 424 102 394 L122 378 C98 360 84 330 84 294 C84 214 152 150 256 150 Z" fill="#fb923c"/>` +
      `<path d="M256 266 C206 266 170 300 150 352 C190 408 228 424 256 424 C284 424 322 408 362 352 C342 300 306 266 256 266 Z" fill="#fff7ed"/>` +
      `${MEJILLA}<g transform="translate(512 0) scale(-1 1)">${MEJILLA}</g>` +
      ojo(190, 'i') + ojo(322, 'd') +
      `<path d="M240 342 Q256 334 272 342 Q266 356 256 360 Q246 356 240 342 Z" fill="#1e1033"/>` +
      `<path d="M234 370 Q245 382 256 370 Q267 382 278 370" fill="none" stroke="#1e1033" stroke-width="7" stroke-linecap="round"/>` +
      `</g></g>`;
  }

  const vivas = new Set();
  let raton = null, pendiente = false;

  function css() {
    if (document.getElementById('mzv-css')) return;
    const st = document.createElement('style'); st.id = 'mzv-css'; st.textContent = CSS;
    document.head.appendChild(st);
  }

  function modoDe(src) {
    return /mascota-feliz/.test(src) ? 'feliz' : /mascota-curioso/.test(src) ? 'curioso' : 'normal';
  }

  function vivir(img) {
    if (!img || img.dataset.mzv || !img.isConnected) return;
    img.dataset.mzv = '1';
    try {
      css();
      const modo = modoDe(img.getAttribute('src') || '');
      const svg = document.createElementNS(NS, 'svg');
      svg.setAttribute('viewBox', '70 70 372 376');
      svg.setAttribute('class', ('mzv ' + (img.className || '')).trim());
      svg.setAttribute('role', 'img');
      svg.setAttribute('aria-label', img.alt || 'Zorro de Miraru');
      if (!img.alt) svg.setAttribute('aria-hidden', 'true');
      const w = img.getAttribute('width'), h = img.getAttribute('height');
      if (w) svg.setAttribute('width', w);
      if (h) svg.setAttribute('height', h);
      if (img.style.cssText) svg.style.cssText = img.style.cssText;
      svg.innerHTML = dibujo();
      if (modo === 'feliz') svg.classList.add('feliz');
      if (quieta()) svg.classList.add('mz-quieta');
      svg._mz = {modo, pups: [...svg.querySelectorAll('.mz-pup')], todo: svg.querySelector('.mz-todo'),
                 brillos: [...svg.querySelectorAll('.mz-brillo')], timers: []};
      img.replaceWith(svg);
      vivas.add(svg);
      eventos(svg);
      programar(svg);
      if (raton) mirar(svg);
    } catch (e) {
      // Si algo falla, la imagen de siempre se queda donde estaba.
    }
  }

  function eventos(svg) {
    const m = svg._mz;
    svg.addEventListener('pointerenter', () => { if (m.modo !== 'feliz') svg.classList.add('guina'); });
    svg.addEventListener('pointerleave', () => svg.classList.remove('guina'));
    svg.addEventListener('click', () => {
      if (m.modo === 'feliz') { orejas(svg); return; }
      svg.classList.remove('guina');
      svg.classList.add('feliz');
      clearTimeout(m.contenta);
      m.contenta = setTimeout(() => svg.classList.remove('feliz'), 900);
      orejas(svg);
    });
  }

  function orejas(svg) {
    if (quieta()) return;
    const o = svg.querySelectorAll('.mz-oreja')[Math.random() < 0.5 ? 0 : 1];
    if (!o) return;
    o.classList.remove('mueve'); void o.getBoundingClientRect(); o.classList.add('mueve');
    setTimeout(() => o.classList.remove('mueve'), 700);
  }

  // Parpadeo y oreja, cada uno a su aire (intervalos irregulares, como un animal).
  function programar(svg) {
    const m = svg._mz;
    const parpadeo = () => {
      if (!svg.isConnected) return limpiar(svg);
      if (!quieta() && m.modo !== 'feliz' && !svg.classList.contains('feliz') && !document.hidden) {
        svg.classList.add('parpadea');
        setTimeout(() => svg.classList.remove('parpadea'), 180);
        // A veces, doble parpadeo.
        if (Math.random() < 0.22) setTimeout(() => { svg.classList.add('parpadea'); setTimeout(() => svg.classList.remove('parpadea'), 180); }, 320);
      }
      m.timers[0] = setTimeout(parpadeo, 2600 + Math.random() * 3800);
    };
    const oreja = () => {
      if (!svg.isConnected) return limpiar(svg);
      if (!document.hidden) orejas(svg);
      m.timers[1] = setTimeout(oreja, 5200 + Math.random() * 6000);
    };
    m.timers[0] = setTimeout(parpadeo, 1200 + Math.random() * 1800);
    m.timers[1] = setTimeout(oreja, 2400 + Math.random() * 3000);
  }

  function limpiar(svg) {
    (svg._mz && svg._mz.timers || []).forEach(clearTimeout);
    vivas.delete(svg);
  }

  // Ojos y cabeza hacia el cursor.
  function mirar(svg) {
    const m = svg._mz;
    if (!raton || quieta()) return;
    const r = svg.getBoundingClientRect();
    if (!r.width || r.bottom < 0 || r.top > innerHeight) return;
    const cx = r.left + r.width / 2, cy = r.top + r.height * 0.55;
    const dx = raton.x - cx, dy = raton.y - cy;
    const dist = Math.hypot(dx, dy) || 1;
    // Cuanto más lejos, más se va al borde del ojo (con un tope suave).
    const fuerza = Math.min(1, dist / 260);
    const ux = dx / dist * fuerza, uy = dy / dist * fuerza;
    if (m.modo !== 'feliz') {
      m.pups.forEach(p => p.setAttribute('transform', `translate(${(ux * 10).toFixed(2)} ${(uy * 9).toFixed(2)})`));
      m.brillos.forEach(b => b.setAttribute('transform', `translate(${(ux * 3).toFixed(2)} ${(uy * 3).toFixed(2)})`));
    }
    if (!svg.classList.contains('feliz') || m.modo === 'feliz') {
      m.todo.style.transform = `rotate(${(ux * 5).toFixed(2)}deg) translateY(${(Math.max(0, -uy) * -3).toFixed(2)}px)`;
    }
  }

  function alMover(e) {
    raton = {x: e.clientX, y: e.clientY};
    if (pendiente) return;
    pendiente = true;
    requestAnimationFrame(() => {
      pendiente = false;
      vivas.forEach(svg => { if (svg.isConnected) mirar(svg); else limpiar(svg); });
    });
  }

  function buscar(raiz) {
    (raiz.querySelectorAll ? raiz.querySelectorAll('img[src*="/static/mascota"]') : []).forEach(vivir);
    if (raiz.matches && raiz.matches('img[src*="/static/mascota"]')) vivir(raiz);
  }

  function arrancar() {
    buscar(document);
    new MutationObserver(lista => lista.forEach(m => m.addedNodes.forEach(n => { if (n.nodeType === 1) buscar(n); })))
      .observe(document.body, {childList: true, subtree: true});
    addEventListener('pointermove', alMover, {passive: true});
    // Si cambia «reducir movimiento», se aplica al momento.
    try {
      matchMedia('(prefers-reduced-motion: reduce)').addEventListener('change', () =>
        vivas.forEach(s => s.classList.toggle('mz-quieta', quieta())));
    } catch (e) {}
  }

  window.MiraruMascota = {vivir};
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', arrancar);
  else arrancar();
})();
