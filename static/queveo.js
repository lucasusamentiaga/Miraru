/* «¿Qué veo esta noche?» → lo que toca hoy (v2.18.25)
 *
 * Arriba de la ventana de siempre (🎲 de la barra), sin tener que elegir nada:
 * de lo que estás viendo y tiene episodios por ver, Miraru elige uno y dice
 * por qué («te quedan 2 para acabarla», «ya salió el episodio 8», «hace 4
 * semanas que no la ves»…). Debajo sigue la recomendación por ánimo y tiempo.
 *
 *   MiraruQueVeo.pintarEn(elemento)
 */
(function () {
  'use strict';
  const tr = s => (window._tr ? window._tr(s) : (window.miraruTraducir ? window.miraruTraducir(s) : s));
  let recs = [], i = 0, caja = null;

  function css() {
    if (document.getElementById('mqv-css')) return;
    const st = document.createElement('style');
    st.id = 'mqv-css';
    st.textContent = `
#qv-hoy:empty{display:none}
.mqv{margin:2px 0 14px;padding:12px;border-radius:14px;background:var(--card2,#110e1c);border:1px solid var(--border,#2b2542)}
.mqv-tit{margin:0 0 10px;font-size:11.5px;font-weight:700;color:var(--muted,#a49dc0)}
.mqv-pick{display:grid;grid-template-columns:72px 1fr;gap:12px;align-items:start}
.mqv-pick img,.mqv-pick .ph{width:72px;height:102px;border-radius:9px;object-fit:cover;background:var(--card,#181426)}
.mqv-nom{margin:0 0 2px;font-size:15.5px;font-weight:800;letter-spacing:-.01em;line-height:1.25;text-wrap:balance}
.mqv-ep{margin:0 0 7px;color:var(--muted,#a49dc0);font-size:12.5px;font-variant-numeric:tabular-nums}
.mqv-mot{list-style:none;margin:0;padding:0;display:grid;gap:4px}
.mqv-mot li{display:flex;gap:7px;align-items:baseline;font-size:12.5px;line-height:1.4}
.mqv-mot li::before{content:'';flex:none;width:6px;height:6px;border-radius:50%;background:var(--accent,#7c3aed);transform:translateY(-1px)}
.mqv-acc{display:flex;gap:6px;flex-wrap:wrap;margin-top:12px}
.mqv-b{display:inline-flex;align-items:center;gap:6px;height:32px;padding:0 12px;border-radius:9px;font-family:inherit;font-size:12.5px;font-weight:600;line-height:1;cursor:pointer;
  border:1px solid var(--border,#2b2542);background:var(--card,#181426);color:var(--fg,#fff);text-decoration:none}
.mqv-b:hover{border-color:var(--accent,#7c3aed)}
.mqv-b.p{background:var(--grad-accent,#7c3aed);border-color:transparent;color:#fff}
.mqv-b:disabled{opacity:.6;cursor:default}
.mqv-b:focus-visible,.mqv-alt button:focus-visible{outline:2px solid var(--accent,#7c3aed);outline-offset:2px}
.mqv-alt{display:flex;gap:6px;flex-wrap:wrap;margin-top:10px}
.mqv-alt button{display:inline-flex;align-items:center;gap:7px;max-width:100%;padding:3px 10px 3px 3px;border-radius:99px;
  border:1px solid var(--border,#2b2542);background:transparent;color:inherit;font-family:inherit;font-size:12px;cursor:pointer}
.mqv-alt button:hover{border-color:var(--accent,#7c3aed)}
.mqv-alt img,.mqv-alt .ph{width:20px;height:28px;border-radius:4px;object-fit:cover;flex:none;background:var(--card,#181426)}
.mqv-alt .n{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:150px}
.mqv-vacio{display:flex;gap:12px;align-items:center;font-size:12.5px;color:var(--muted,#a49dc0)}
.mqv-vacio img{width:44px;height:44px;flex:none}
.qv-o{margin:0 0 8px;font-size:12px;font-weight:700;color:var(--muted,#a49dc0)}`;
    document.head.appendChild(st);
  }

  function el(tag, cls, txt) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (txt != null) e.textContent = tr(txt);
    return e;
  }

  function portada(src) {
    if (!src) { const d = el('div', 'ph'); d.setAttribute('aria-hidden', 'true'); return d; }
    const im = el('img'); im.alt = ''; im.loading = 'lazy';
    if (typeof window.miraruPortada === 'function') window.miraruPortada(im, src); else im.src = src;
    im.onerror = () => { const d = el('div', 'ph'); d.setAttribute('aria-hidden', 'true'); im.replaceWith(d); };
    return im;
  }

  function pintar() {
    if (!caja) return;
    caja.innerHTML = '';
    const o = document.getElementById('qv-o');
    if (!recs.length) {
      const v = el('div', 'mqv mqv-vacio');
      const z = el('img'); z.src = '/static/mascota.svg'; z.alt = '';
      v.append(z, el('span', '', 'Estás al día con lo que estás viendo. ¿Empiezas algo nuevo?'));
      caja.append(v);
      if (o) o.textContent = tr('Elige por ánimo o por tiempo');
      return;
    }
    if (o) o.textContent = tr('¿O te apetece algo concreto?');
    const x = recs[i];
    const box = el('div', 'mqv');
    box.append(el('p', 'mqv-tit', 'Lo que toca hoy'));
    const pick = el('div', 'mqv-pick');
    const info = el('div');
    const nom = el('p', 'mqv-nom'); nom.textContent = x.nombre; nom.setAttribute('data-no-i18n', '');
    const ep = el('p', 'mqv-ep'); ep.textContent = tr('Episodio') + ' ' + x.ep + (x.total ? ' ' + tr('de') + ' ' + x.total : '');
    const mot = el('ul', 'mqv-mot');
    (x.motivos || []).forEach(m => mot.append(el('li', '', m)));
    info.append(nom, ep, mot);
    pick.append(portada(x.imagen), info);
    const acc = el('div', 'mqv-acc');
    const ver = el('a', 'mqv-b p', '▶ Ver ahora'); ver.href = x.url_ver || '#'; ver.target = '_blank'; ver.rel = 'noopener';
    const visto = el('button', 'mqv-b', '✓ Ya lo he visto'); visto.type = 'button';
    visto.onclick = async () => {
      visto.disabled = true;
      try {
        const r = await fetch('/api/animes/' + encodeURIComponent(x.nombre) + '/plus1', {method: 'POST'});
        if (!r.ok) throw new Error();
        if (window.toast) window.toast('✓ ' + x.nombre + ' · ep ' + x.ep, 'ok');
        if (typeof window.cargar === 'function') window.cargar();
        await cargar();
      } catch (e) { visto.disabled = false; if (window.toast) window.toast(tr('No se pudo guardar'), 'err'); }
    };
    acc.append(ver, visto);
    box.append(pick, acc);
    const resto = recs.filter((_, k) => k !== i);
    if (resto.length) {
      const alt = el('div', 'mqv-alt');
      resto.forEach(r => {
        const b = el('button'); b.type = 'button'; b.title = tr('Mejor esta');
        const n = el('span', 'n'); n.textContent = r.nombre; n.setAttribute('data-no-i18n', '');
        b.append(portada(r.imagen), n);
        b.onclick = () => { i = recs.indexOf(r); pintar(); caja.querySelector('.mqv-b.p')?.focus(); };
        alt.append(b);
      });
      box.append(alt);
    }
    caja.append(box);
  }

  async function cargar() {
    try { recs = ((await (await fetch('/api/que-veo/hoy')).json()).recomendaciones) || []; } catch (e) { recs = []; }
    i = 0;
    pintar();
  }

  function pintarEn(elemento) {
    if (!elemento) return;
    css();
    caja = elemento;
    caja.innerHTML = '';
    cargar();
  }

  window.MiraruQueVeo = {pintarEn};
})();
