// Miraru — primeros pasos (v2.18.17).
//
// Antes, quien abría Miraru por primera vez se encontraba un recorrido de 9
// pasos tapando la pantalla antes de tener nada en la lista. Ahora: una sola
// ventana con lo que de verdad hace falta para empezar (traer la lista o
// buscar el primer anime) y, en Windows, un interruptor para que avise de
// cada episodio aunque Miraru esté cerrado. El recorrido queda como opción.
(function () {
  'use strict';
  if (window.miraruPrimerosPasos) return;
  const tr = t => (window.miraruTraducir ? window.miraruTraducir(t) : t);
  const CSS = `
.mpp-fondo{position:fixed;inset:0;z-index:9000;background:rgba(6,4,14,.66);backdrop-filter:blur(3px);display:grid;place-items:center;padding:16px;
  animation:mppF .25s ease-out}
.mpp{width:min(520px,100%);background:var(--card,#16131f);color:var(--fg,#edecf4);border:1px solid var(--border,#2b2542);border-radius:16px;
  padding:24px 22px 18px;animation:mppE .4s cubic-bezier(.16,1,.3,1)}
@keyframes mppF{from{opacity:0}}@keyframes mppE{from{opacity:0;transform:translateY(10px) scale(.98)}}
@media (prefers-reduced-motion:reduce){.mpp-fondo,.mpp{animation:none}}
.mpp h2{margin:0;font-size:21px;text-wrap:balance}
.mpp > p{margin:6px 0 18px;color:var(--muted,#a49dc0);font-size:14px;line-height:1.5}
.mpp-op{display:flex;gap:14px;align-items:center;width:100%;text-align:left;padding:14px;border-radius:12px;cursor:pointer;
  border:1px solid var(--border,#2b2542);background:var(--card2,#110e1c);color:inherit;font:inherit;margin-bottom:10px;
  transition:border-color .18s cubic-bezier(.22,1,.36,1),background .18s}
.mpp-op:hover,.mpp-op:focus-visible{border-color:var(--accent,#7c3aed);background:rgba(124,58,237,.08);outline:none}
.mpp-op.prim{border-color:rgba(124,58,237,.6);background:rgba(124,58,237,.12)}
.mpp-op .i{width:40px;height:40px;border-radius:10px;display:grid;place-items:center;font-size:20px;background:rgba(124,58,237,.18);flex:none}
.mpp-op b{display:block;font-size:15px}
.mpp-op small{display:block;color:var(--muted,#a49dc0);font-size:12.5px;margin-top:2px}
.mpp-op .fl{margin-left:auto;color:var(--muted,#a49dc0);font-size:18px}
.mpp-av{display:flex;gap:12px;align-items:center;margin:6px 0 4px;padding:12px 14px;border-radius:12px;border:1px dashed var(--border,#2b2542)}
.mpp-av .t{flex:1;min-width:0}.mpp-av b{display:block;font-size:13.5px}.mpp-av small{color:var(--muted,#a49dc0);font-size:12px}
.mpp-av button{flex:none;height:32px;padding:0 14px;border-radius:9px;border:0;background:var(--accent,#7c3aed);color:#fff;font:700 13px inherit;cursor:pointer}
.mpp-av button[disabled]{background:#059669;cursor:default}
.mpp-pie{display:flex;justify-content:space-between;align-items:center;margin-top:14px}
.mpp-pie button{border:0;background:none;color:var(--muted,#a49dc0);font:600 13px inherit;cursor:pointer;padding:6px 4px;border-radius:6px}
.mpp-pie button:hover{color:var(--fg,#edecf4)}`;

  function el(tag, cls, txt) { const e = document.createElement(tag); if (cls) e.className = cls; if (txt != null) e.textContent = tr(txt); return e; }
  function opcion(icono, titulo, texto, fn, prim) {
    const b = el('button', 'mpp-op' + (prim ? ' prim' : '')); b.type = 'button';
    const i = el('span', 'i'); i.textContent = icono; i.setAttribute('aria-hidden', 'true');
    const t = el('span'); t.append(el('b', '', titulo), el('small', '', texto));
    const f = el('span', 'fl'); f.textContent = '→'; f.setAttribute('aria-hidden', 'true');
    b.append(i, t, f); b.onclick = fn;
    return b;
  }

  async function abrir() {
    if (document.querySelector('.mpp-fondo')) return;
    const st = document.createElement('style'); st.textContent = CSS; document.head.appendChild(st);
    const fondo = el('div', 'mpp-fondo');
    const caja = el('div', 'mpp'); caja.setAttribute('role', 'dialog'); caja.setAttribute('aria-modal', 'true'); caja.setAttribute('aria-labelledby', 'mpp-t');
    const h = el('h2', '', '¡Bienvenido a Miraru!'); h.id = 'mpp-t';
    caja.append(h, el('p', '', 'Lleva la cuenta de todo lo que ves y te avisa de cada episodio nuevo. Para empezar:'));
    const cerrar = () => {
      fondo.remove();
      document.removeEventListener('keydown', esc, true);
      fetch('/api/recorrido/visto', {method: 'POST'}).catch(() => {});
    };
    const esc = e => { if (e.key === 'Escape') { e.preventDefault(); cerrar(); } };
    caja.append(
      // v2.18.25: Netflix va primero: en segundos tienes tu lista con lo que ya viste.
      opcion('🎬', 'Importar lo que he visto en Netflix', 'En segundos: el anime va a tu lista y lo demás a «Series y pelis».', () => { cerrar(); location.href = '/import#netflix'; }, true),
      opcion('📥', 'Traer mi lista de AniList o MyAnimeList', 'Si ya llevabas la cuenta en otra web.', () => { cerrar(); location.href = '/import'; }),
      opcion('🔍', 'Empezar de cero', 'Busca el primer anime que estás viendo y añádelo.', () => {
        cerrar();
        const q = document.getElementById('inp-nombre');
        if (q) { q.focus(); q.scrollIntoView({block: 'center'}); }
      }));
    // En Windows: que avise aunque cierres el navegador.
    try {
      const s = await fetch('/api/sistema/segundo-plano').then(r => (r.ok ? r.json() : null));
      if (s && s.windows && s.bandeja) {
        const av = el('div', 'mpp-av');
        const t = el('div', 't');
        t.append(el('b', '', 'Avisarme de cada episodio nuevo'), el('small', '', 'Aunque cierres el navegador. Miraru se abre solo al encender el PC, sin ventanas.'));
        const b = el('button', '', 'Activar'); b.type = 'button';
        const ya = s.avisos_windows && s.arranque === true;
        if (ya) { b.textContent = '✓ ' + tr('Activado'); b.disabled = true; }
        if (s.notif_windows_apagadas) {   // v2.18.25: sin esto, ningún aviso se ve
          t.querySelector('small').textContent = tr('Windows tiene los avisos apagados: enciéndelos para verlos.');
          b.textContent = tr('Encender'); b.disabled = false;
          b.onclick = async () => {
            try { await fetch('/api/sistema/segundo-plano', {method: 'POST', headers: {'Content-Type': 'application/json'},
                                                             body: JSON.stringify({avisos_windows: true, arranque: true})}); } catch (e) {}
            try { await fetch('/api/sistema/abrir-ajustes-notificaciones', {method: 'POST'}); } catch (e) {}
            b.textContent = '✓ ' + tr('Activado'); b.disabled = true;
          };
        }
        b.onclick = async () => {
          b.disabled = true;
          try {
            await fetch('/api/sistema/segundo-plano', {method: 'POST', headers: {'Content-Type': 'application/json'},
                                                      body: JSON.stringify({avisos_windows: true, arranque: true})});
          } catch (e) {}
          b.textContent = '✓ ' + tr('Activado');
        };
        av.append(t, b);
        caja.append(av);
      }
    } catch (e) {}
    const pie = el('div', 'mpp-pie');
    const rec = el('button', '', 'Ver el recorrido (1 min)'); rec.type = 'button';
    rec.onclick = () => { fondo.remove(); document.removeEventListener('keydown', esc, true); if (window.miraruTour) window.miraruTour.empezar(true); };
    const no = el('button', '', 'Ahora no'); no.type = 'button'; no.onclick = cerrar;
    pie.append(rec, no);
    caja.append(pie);
    fondo.append(caja);
    fondo.addEventListener('mousedown', e => { if (e.target === fondo) cerrar(); });
    document.addEventListener('keydown', esc, true);
    document.body.append(fondo);
    caja.querySelector('.mpp-op').focus();
  }
  window.miraruPrimerosPasos = abrir;
})();
