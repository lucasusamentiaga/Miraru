/* Miraru Plus (v2.18) — la ventana de Plus, en cualquier página.
 *
 *   MiraruPlus.es()            → true/false al momento (último estado conocido)
 *   MiraruPlus.estado()        → promesa con /api/plus (y actualiza lo guardado)
 *   MiraruPlus.abrir('movil')  → abre la ventana (opcional: sección a resaltar)
 *   MiraruPlus.candado(el, id) → si no hay Plus, añade 🔒 y al pulsar abre Plus
 *
 * Al cambiar el estado se lanza el evento `miraru-plus` en window.
 * Los textos van en español: i18n-dom.js los traduce.
 */
(function () {
  'use strict';
  if (window.MiraruPlus) return;
  const KEY = 'miraru_plus';
  const tr = s => (window.miraruTraducir ? window.miraruTraducir(s) : s);
  let _datos = null, _promesa = null;

  function es() {
    try { return localStorage.getItem(KEY) === '1'; } catch (e) { return false; }
  }

  function _guardar(d) {
    const antes = es();
    try { localStorage.setItem(KEY, d.plus ? '1' : '0'); } catch (e) {}
    _datos = d;
    if (antes !== !!d.plus) window.dispatchEvent(new CustomEvent('miraru-plus', {detail: d}));
  }

  function estado(forzar) {
    if (_promesa && !forzar) return _promesa;
    _promesa = fetch('/api/plus').then(r => r.ok ? r.json() : null).then(d => {
      if (d) _guardar(d);
      return d;
    }).catch(() => null);
    return _promesa;
  }

  // ── Estilos ───────────────────────────────────────────────────────────────
  function css() {
    if (document.getElementById('mplus-css')) return;
    const st = document.createElement('style');
    st.id = 'mplus-css';
    st.textContent = `
.mplus-fondo{position:fixed;inset:0;z-index:9000;background:rgba(4,2,10,.66);backdrop-filter:blur(6px);
  -webkit-backdrop-filter:blur(6px);display:flex;align-items:center;justify-content:center;padding:16px;
  animation:mplusIn .18s ease}
.mplus{background:var(--card,#181426);color:var(--fg,#edecf4);border:1px solid var(--border,#2b2542);border-radius:20px;
  width:100%;max-width:560px;max-height:90vh;overflow-y:auto;box-shadow:0 28px 70px rgba(0,0,0,.5);
  font:14px/1.5 Inter,system-ui,sans-serif;animation:mplusPop .28s cubic-bezier(.16,1,.3,1)}
.mplus-cab{position:relative;padding:26px 24px 20px;background:var(--grad-accent-soft,rgba(124,58,237,.15));
  border-bottom:1px solid var(--border,#2b2542);border-radius:20px 20px 0 0}
.mplus-cab h2{margin:0;font-size:24px;font-weight:800;letter-spacing:-.03em}
.mplus-cab h2 span{color:var(--light,#c4b1ff)}
.mplus-cab p{margin:6px 0 0;color:var(--muted,#a49dc0);font-size:13.5px;max-width:42ch}
.mplus-x{position:absolute;top:14px;right:14px;background:none;border:none;color:var(--muted,#a49dc0);font-size:24px;
  line-height:1;cursor:pointer;padding:4px 8px;border-radius:8px}
.mplus-x:hover{background:var(--card2,#110e1c);color:var(--fg,#fff)}
.mplus-cuerpo{padding:18px 24px 24px}
.mplus-insignia{display:inline-flex;align-items:center;gap:6px;margin-top:12px;padding:5px 11px;border-radius:999px;
  font-size:12px;font-weight:700;background:rgba(16,185,129,.16);color:#34d399;border:1px solid rgba(16,185,129,.35)}
[data-theme="light"] .mplus-insignia{color:#047857}
.mplus-ventajas{list-style:none;margin:0 0 18px;padding:0;display:grid;gap:2px}
.mplus-v{display:grid;grid-template-columns:34px 1fr;gap:4px 12px;padding:10px 10px;border-radius:12px}
.mplus-v.foco{background:var(--card2,#110e1c);box-shadow:inset 0 0 0 1px var(--accent,#7c3aed)}
.mplus-v .i{font-size:20px;line-height:1.4;text-align:center}
.mplus-v b{display:block;font-size:14px}
.mplus-v small{display:block;color:var(--muted,#a49dc0);font-size:12.5px;line-height:1.45}
.mplus-v .ajuste{grid-column:2;margin-top:8px}
.mplus-planes{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin:4px 0 12px}
.mplus-plan{position:relative;text-align:left;padding:14px 14px 12px;border-radius:14px;cursor:pointer;
  background:var(--card2,#110e1c);color:inherit;border:1.5px solid var(--border,#2b2542);font:inherit;
  transition:border-color .15s,transform .15s}
.mplus-plan:hover{transform:translateY(-1px)}
.mplus-plan[aria-pressed="true"]{border-color:var(--accent,#7c3aed);box-shadow:var(--ring,0 0 0 3px rgba(124,58,237,.4))}
.mplus-plan::after{content:'';position:absolute;right:14px;bottom:14px;width:18px;height:18px;border-radius:50%;
  border:2px solid var(--border,#3a3256);transition:background-color .2s,border-color .2s}
.mplus-plan[aria-pressed="true"]::after{border-color:var(--accent,#7c3aed);background:var(--accent,#7c3aed)
  url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'%3E%3Cpath d='M4 8.5l2.5 2.5L12 5.5' fill='none' stroke='white' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E") center/12px no-repeat}
.mplus-plan .m{padding-right:24px}
.mplus-plan.ancha{grid-column:1/-1;background:color-mix(in srgb,var(--accent,#7c3aed) 9%,var(--card2,#110e1c))}
.mplus-plan.ancha .e{background:#e11d48}
.mplus-plan .n{font-size:12px;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:var(--muted,#a49dc0)}
.mplus-plan .p{display:block;font-size:20px;font-weight:800;letter-spacing:-.02em;margin-top:2px}
.mplus-plan .e{position:absolute;top:-9px;right:10px;padding:2px 8px;border-radius:999px;font-size:11px;font-weight:800;
  background:var(--grad-accent,#7c3aed);color:#fff}
.mplus-comprar{width:100%;padding:13px;border:none;border-radius:12px;font:inherit;font-size:15px;font-weight:800;
  cursor:pointer;color:#fff;background:var(--grad-accent,#7c3aed);box-shadow:var(--shadow-accent,none)}
.mplus-comprar:disabled{opacity:.6;cursor:default}
.mplus-nota{margin:10px 0 0;font-size:12px;color:var(--muted,#a49dc0);text-align:center}
.mplus-aviso{margin:0 0 12px;padding:11px 13px;border-radius:12px;font-size:13px;background:rgba(245,158,11,.12);
  border:1px solid rgba(245,158,11,.35)}
.mplus-btn{padding:7px 12px;border-radius:9px;border:1px solid var(--border,#2b2542);background:var(--card,#181426);
  color:var(--fg,#fff);font:inherit;font-size:12.5px;font-weight:600;cursor:pointer;margin:0 6px 6px 0}
.mplus-btn.p{background:var(--grad-accent,#7c3aed);color:#fff;border-color:transparent}
.mplus-qr{display:flex;gap:14px;align-items:center;margin:4px 0 8px}
.mplus-qr .qr{background:#fff;padding:8px;border-radius:12px;line-height:0;flex:none}
.mplus-qr .qr svg{width:118px;height:118px;display:block}
.mplus-qr ol{margin:0;padding-left:18px;font-size:12.5px;color:var(--muted,#a49dc0)}
.mplus-qr code{font-size:11.5px;word-break:break-all;color:var(--fg,#fff)}
.mplus-candado{margin-left:6px;font-size:.85em;opacity:.85}
.mmv{display:grid;gap:10px;justify-items:start}
.mmv>.mplus-btn{margin:0}
.mmv-pasos{list-style:none;margin:0;padding:0;display:flex;gap:6px;flex-wrap:wrap;counter-reset:p}
.mmv-pasos li{counter-increment:p;font-size:12px;font-weight:600;color:var(--muted,#a49dc0);padding:4px 10px 4px 6px;border-radius:99px;
  background:var(--card,#181426);border:1px solid var(--border,#2b2542);display:flex;align-items:center;gap:6px}
.mmv-pasos li::before{content:counter(p);display:grid;place-items:center;width:18px;height:18px;border-radius:50%;font-size:11px;background:var(--border,#2b2542);color:var(--fg,#fff)}
.mmv-pasos li.on{color:var(--fg,#fff);border-color:var(--accent,#7c3aed)}
.mmv-pasos li.on::before{background:var(--accent,#7c3aed)}
.mmv-pasos li.ok::before{content:'✓';background:#059669}
.mmv-t{margin:0;font-size:13px;line-height:1.5;color:var(--fg,#edecf4);max-width:52ch}
.mmv-so{display:flex;gap:8px}
.mmv-sob{padding:8px 14px;border-radius:10px;border:1px solid var(--border,#2b2542);background:var(--card,#181426);color:var(--fg,#fff);font:inherit;font-size:13px;font-weight:600;cursor:pointer}
.mmv-sob.on{border-color:var(--accent,#7c3aed);background:rgba(124,58,237,.16)}
.mmv-lista{margin:0;padding-left:20px;display:grid;gap:8px;font-size:13px;line-height:1.5;color:var(--fg,#edecf4)}
.mmv-tema{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-top:6px}
.mmv-tema code{font-size:14px;font-weight:700;letter-spacing:.02em;padding:7px 10px;border-radius:8px;background:var(--card,#181426);border:1px solid var(--border,#2b2542);color:var(--fg,#fff);user-select:all}
.mmv-tema .mplus-btn{margin:0}
.mmv-ojo{color:#fbbf24}
.mmv-nota{margin:0;font-size:12px;color:var(--muted,#a49dc0)}
.mmv-res{display:grid;gap:8px;justify-items:start}
.mmv-res .mplus-btn{margin:0}
.mmv-mal{margin:0;font-size:13px;color:#fbbf24}
.mmv-fila{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.mmv-fila .mplus-btn{margin:0}
.mmv-okp{margin:0;font-size:14px;font-weight:700;color:#34d399}
.mmv-canal{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:0 0 12px}
.mmv-canal-b{display:grid;gap:2px;text-align:left;padding:10px 12px;border-radius:12px;cursor:pointer;font:inherit;color:inherit;
  background:var(--card,#181426);border:1.5px solid var(--border,#2b2542);transition:border-color .15s,background-color .15s}
.mmv-canal-b:hover{border-color:color-mix(in srgb,var(--accent,#7c3aed) 55%,var(--border,#2b2542))}
.mmv-canal-b.on{border-color:var(--accent,#7c3aed);background:rgba(124,58,237,.12)}
.mmv-canal-b b{display:flex;align-items:center;gap:6px;font-size:13.5px}
.mmv-canal-b small{font-size:11.5px;color:var(--muted,#a49dc0);line-height:1.35}
.mmv-punto{width:7px;height:7px;border-radius:50%;background:#34d399;flex:none}
.mmv-token{display:flex;gap:8px;width:100%;max-width:460px}
.mmv-token input{flex:1;min-width:0;padding:9px 11px;border-radius:10px;border:1px solid var(--border,#2b2542);background:var(--card,#181426);
  color:var(--fg,#fff);font:13px ui-monospace,SFMono-Regular,Consolas,monospace}
.mmv-token input:focus-visible{outline:2px solid var(--accent,#7c3aed);outline-offset:1px}
.mmv-token .mplus-btn{margin:0}
.mmv-lista a{color:var(--accent-light,#a78bfa);font-weight:600}
.mmv-espera{margin:0;font-size:12.5px;color:var(--muted,#a49dc0)}
.mmv-espera::before{content:'';display:inline-block;width:8px;height:8px;margin-right:7px;border-radius:50%;background:var(--accent,#7c3aed);
  vertical-align:1px;animation:mmvLatido 1.4s ease-in-out infinite}
@keyframes mmvLatido{50%{opacity:.25}}
@media (prefers-reduced-motion:reduce){.mmv-espera::before{animation:none}}
.mmv-enlace{border:0;background:none;padding:0;color:var(--accent-light,#a78bfa);font-family:inherit;font-size:inherit;font-weight:600;cursor:pointer;text-decoration:underline}
.mplus-sub{margin:0 0 16px;padding:14px 16px;border-radius:14px;background:var(--card2,#110e1c);border:1px solid var(--border,#2b2542)}
.mplus-sub h3{margin:0 0 10px;font-size:13px;font-weight:700;color:var(--muted,#a49dc0)}
.mplus-sub dl{margin:0 0 12px;display:grid;grid-template-columns:auto 1fr;gap:6px 14px;font-size:13.5px}
.mplus-sub dt{color:var(--muted,#a49dc0)}
.mplus-sub dd{margin:0;font-weight:600}
.mplus-sub .pronto{color:#fbbf24}
.mplus-sub p{margin:0 0 12px;font-size:12.5px;color:var(--muted,#a49dc0);line-height:1.5}
.mplus-plan .m{display:block;font-size:11.5px;color:var(--muted,#a49dc0);margin-top:2px}
.mplus-plan:focus-visible,.mplus-comprar:focus-visible,.mplus-kofi:focus-visible{outline:2px solid var(--accent,#7c3aed);outline-offset:2px}
.mplus-compra{margin:0 0 22px}
.mplus-comprar{transition:transform .2s cubic-bezier(.22,1,.36,1),filter .2s}
.mplus-comprar:hover:not(:disabled){filter:brightness(1.08);transform:translateY(-1px)}
.mplus-garantias{list-style:none;margin:12px 0 0;padding:0;display:flex;flex-wrap:wrap;justify-content:center;gap:4px 16px;
  font-size:12px;color:var(--muted,#a49dc0)}
.mplus-garantias li::before{content:'✓';color:#34d399;font-weight:800;margin-right:5px}
.mplus-tit{margin:0 0 6px;font-size:13px;font-weight:700;color:var(--muted,#a49dc0)}
.mplus-ventajas.compacta{grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:4px 14px}
.mplus-ventajas.compacta .mplus-v{grid-template-columns:26px 1fr;padding:8px 4px;gap:2px 8px}
.mplus-ventajas.compacta .i{font-size:17px}
.mplus-ventajas.compacta b{font-size:13px}
.mplus-ventajas.compacta small{font-size:12px;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.mplus-cmp{width:100%;border-collapse:collapse;margin:0 0 18px;font-size:13px}
.mplus-cmp th{font-size:12px;font-weight:700;color:var(--muted,#a49dc0);text-align:center;padding:0 0 8px;width:64px}
.mplus-cmp th:first-child{text-align:left;width:auto}
.mplus-cmp th.plus{color:var(--accent-light,#a78bfa)}
[data-theme="light"] .mplus-cmp th.plus{color:var(--accent,#7c3aed)}
.mplus-cmp td{padding:7px 0;border-top:1px solid var(--border,#2b2542);vertical-align:middle}
.mplus-cmp td.si,.mplus-cmp td.no{text-align:center;font-weight:800}
.mplus-cmp td.si{color:#34d399}
.mplus-cmp td.no{color:var(--muted,#a49dc0);opacity:.7}
.mplus-cmp td.si.plus{background:color-mix(in srgb,var(--accent,#7c3aed) 9%,transparent)}
.mplus-cmp tr.solo-plus td:first-child{font-weight:650}
.mplus-cmp tr.solo-plus.foco td{background:color-mix(in srgb,var(--accent,#7c3aed) 12%,transparent)}
.mplus-cmp .f{display:flex;align-items:flex-start;gap:8px;padding-right:8px}
.mplus-cmp thead th:first-child{font-size:13px;color:var(--fg,#edecf4)}
.mplus-cmp .i{flex:none;width:22px;text-align:center;line-height:1.35}
.mplus-cmp .c{min-width:0;line-height:1.35}
.mplus-cmp small{display:block;font-size:11.5px;font-weight:400;color:var(--muted,#a49dc0);margin-top:1px;
  display:-webkit-box;-webkit-line-clamp:1;-webkit-box-orient:vertical;overflow:hidden}
.mplus-cmp tr.sep td{border-top:1px solid var(--border,#2b2542)}
[data-theme="light"] .mplus-cmp td.si{color:#047857}
.mplus-pie{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px;margin-top:6px;
  padding-top:14px;border-top:1px solid var(--border,#2b2542)}
.mplus-pie .mplus-btn{margin:0}
.mplus-kofi{font-size:12.5px;font-weight:600;color:var(--accent-light,#a78bfa);text-decoration:none;border-radius:6px}
.mplus-kofi:hover{text-decoration:underline}
.mplus-vista{margin:0 0 14px;padding:10px 12px;border-radius:12px;font-size:12.5px;border:1px dashed var(--accent,#7c3aed);
  background:rgba(124,58,237,.08)}
.mplus-ver{margin:0 0 14px !important}
@media (max-width:520px){.mplus-planes{grid-template-columns:1fr}.mplus-pie{justify-content:center}.mplus-recuerda{left:16px;right:16px;width:auto}}
.mplus-recuerda{position:fixed;right:18px;bottom:80px;z-index:8500;width:min(360px,calc(100vw - 32px));padding:16px 16px 12px;
  border-radius:16px;background:var(--card,#181426);color:var(--fg,#edecf4);border:1px solid var(--border,#2b2542);
  box-shadow:0 18px 50px rgba(0,0,0,.45);font:13.5px/1.5 Inter,system-ui,sans-serif;animation:mplusPop .3s cubic-bezier(.16,1,.3,1)}
.mplus-recuerda[hidden]{display:none}
.mplus-recuerda b{display:block;font-size:14.5px;margin-bottom:4px}
.mplus-recuerda p{margin:0 0 12px;color:var(--muted,#a49dc0)}
.mplus-recuerda .mplus-btn{margin-bottom:0}
@keyframes mplusIn{from{opacity:0}to{opacity:1}}
@keyframes mplusPop{from{opacity:0;transform:translateY(10px) scale(.98)}to{opacity:1;transform:none}}
[data-motion="reducido"] .mplus,[data-motion="reducido"] .mplus-fondo,[data-motion="reducido"] .mplus-recuerda{animation:none}
@media (prefers-reduced-motion:reduce){.mplus,.mplus-fondo,.mplus-recuerda{animation:none}}`;
    document.head.appendChild(st);
  }

  function el(tag, clase, txt) {
    const e = document.createElement(tag);
    if (clase) e.className = clase;
    if (txt != null) e.textContent = tr(txt);
    return e;
  }

  function boton(txt, clase, fn) {
    const b = el('button', 'mplus-btn' + (clase ? ' ' + clase : ''), txt);
    b.type = 'button';
    b.onclick = fn;
    return b;
  }

  function aviso(msg, tipo) {
    if (window.toast) window.toast(tr(msg), tipo || 'ok');
  }

  // v2.18.8: fechas en tu idioma («3 de enero de 2027»)
  function fecha(ts) {
    let lang = 'es';
    try { lang = localStorage.getItem('lang') || document.documentElement.lang || 'es'; } catch (e) {}
    try { return new Date(ts * 1000).toLocaleDateString(lang, {day: 'numeric', month: 'long', year: 'numeric'}); }
    catch (e) { return new Date(ts * 1000).toLocaleDateString(); }
  }
  // Los precios vienen en español («2,49 €/mes»): la unidad se traduce.
  function precio(p) { return String(p || '').replace(/\/(mes|año)$/, (m, u) => '/' + tr(u)); }
  function nombrePlan(p) { return tr(p === 'anual' ? 'Anual' : p === 'mensual' ? 'Mensual' : p === 'bienvenida' ? '60 días' : 'Plus'); }
  function abrirGestion(d) { window.open((d && d.gestionar) || 'https://account.microsoft.com/services', '_blank', 'noopener'); }

  async function post(url, body) {
    let r;
    try {
      r = await fetch(url, {method: 'POST', headers: {'Content-Type': 'application/json'},
                            body: JSON.stringify(body || {})});
    } catch (e) { return {ok: false, d: null}; }
    let d = null;
    try { d = await r.json(); } catch (e) {}
    return {ok: r.ok, d};
  }

  // v2.18.50: tras pagar, la licencia de la Store puede tardar: se pregunta cada 20 s
  // durante 5 minutos y, en cuanto llega, se da la bienvenida.
  function _esperarLicencia() {
    let veces = 0;
    clearInterval(window._miraruPlusLicInterval);
    window._miraruPlusLicInterval = setInterval(async () => {
      veces += 1;
      const r = await post('/api/plus/refrescar');
      if (r.ok && r.d && r.d.plus) {
        clearInterval(window._miraruPlusLicInterval);
        _guardar(r.d);
        aviso('✨ ¡Bienvenido a Miraru Plus!');
      } else if (veces >= 15) {
        clearInterval(window._miraruPlusLicInterval);
      }
    }, 20000);
  }

  function _qr(cont, url) {
    const pintar = () => {
      try {
        const q = window.qrcode(0, 'M');
        q.addData(url); q.make();
        cont.innerHTML = q.createSvgTag({cellSize: 4, margin: 0, scalable: true});
      } catch (e) { cont.textContent = url; }
    };
    if (window.qrcode) return pintar();
    const s = document.createElement('script');
    s.src = '/static/vendor/qrcode.js';
    s.onload = pintar;
    document.head.appendChild(s);
  }

  // ── Ajustes de cada ventaja (solo con Plus) ───────────────────────────────
  // v2.18.10: avisos en el móvil, paso a paso. Antes era una lista con un QR
  // a la web de ntfy y el tema para escribir; en el iPhone se acababa poniendo
  // el tema como «servidor» («Use another server») y daba error.
  const NTFY_IOS = 'https://apps.apple.com/app/ntfy/id1625396347';
  const NTFY_ANDROID = 'https://play.google.com/store/apps/details?id=io.heckel.ntfy';
  const _ls = (k, v) => { try { if (v === undefined) return localStorage.getItem(k); if (v === null) localStorage.removeItem(k); else localStorage.setItem(k, v); } catch (e) {} return null; };
  function _copiar(txt, btn) {
    const ok = () => { const t = btn.textContent; btn.textContent = '✓ ' + tr('Copiado'); setTimeout(() => { btn.textContent = t; }, 1600); };
    if (navigator.clipboard) navigator.clipboard.writeText(txt).then(ok, () => {}); else ok();
  }
  // v2.18.24: el móvil por Telegram (portada grande y botón «Marcar visto») o por ntfy.
  async function ajusteMovil(caja) {
    caja.innerHTML = '';
    const [tg, nt] = await Promise.all([
      fetch('/api/plus/telegram').then(r => r.json()).catch(() => null),
      fetch('/api/plus/movil').then(r => r.json()).catch(() => null)]);
    // Telegram de primeras (se ve mejor); ntfy solo si lo eliges tú.
    const canal = _ls('mplus_movil_canal') === 'ntfy' ? 'ntfy' : 'telegram';
    const sel = el('div', 'mmv-canal');
    sel.setAttribute('role', 'tablist'); sel.setAttribute('aria-label', tr('Dónde te llegan los avisos'));
    [['telegram', 'Telegram', 'Portada grande y botón para marcarlo', tg && tg.conectado],
     ['ntfy', 'ntfy', 'Llega aunque el PC esté apagado', nt && nt.activo]].forEach(([id, nom, sub, on]) => {
      const b = el('button', 'mmv-canal-b' + (canal === id ? ' on' : ''));
      b.type = 'button'; b.setAttribute('role', 'tab'); b.setAttribute('aria-selected', String(canal === id));
      const n = el('b'); n.textContent = nom; n.setAttribute('data-no-i18n', '');
      if (on) { const p = el('span', 'mmv-punto'); p.setAttribute('aria-label', tr('conectado')); n.append(p); }
      b.append(n, el('small', '', sub));
      b.onclick = () => { _ls('mplus_movil_canal', id); ajusteMovil(caja); };
      sel.append(b);
    });
    caja.append(sel);
    const sub = el('div');
    caja.append(sub);
    if (canal === 'telegram') ajusteTelegram(sub, nt); else ajusteNtfy(sub);
  }

  const BOTFATHER = 'https://t.me/BotFather';
  async function ajusteTelegram(caja, nt) {
    clearTimeout(window._mplusTgT);
    caja.innerHTML = '';
    const d = await fetch('/api/plus/telegram').then(r => r.json()).catch(() => null);
    if (!d) return;
    const w = el('div', 'mmv');
    const paso = d.conectado ? 3 : d.tiene_token ? 2 : 1;
    if (paso < 3) {
      const pasos = el('ol', 'mmv-pasos');
      ['Crea tu bot', 'Conéctalo', 'Listo'].forEach((t, k) => pasos.append(el('li', k + 1 === paso ? 'on' : k + 1 < paso ? 'ok' : '', t)));
      w.append(pasos);
    }
    if (d.error) w.append(el('p', 'mmv-mal', d.error));
    if (paso === 1) {
      w.append(el('p', 'mmv-t', 'Los avisos te llegan de tu propio bot de Telegram: con la portada del anime y un botón para marcar el episodio como visto. Se crea en un minuto:'));
      const fila = el('div', 'mplus-qr');
      const qr = el('div', 'qr'); qr.setAttribute('role', 'img'); qr.setAttribute('aria-label', tr('Código QR para abrir @BotFather'));
      _qr(qr, BOTFATHER);
      const ol = el('ol', 'mmv-lista');
      const li1 = el('li', '', 'Abre @BotFather en Telegram (escanea el código o ');
      const a = el('a', '', 'ábrelo aquí'); a.href = BOTFATHER; a.target = '_blank'; a.rel = 'noopener';
      li1.append(a, document.createTextNode(').'));
      ol.append(li1,
        el('li', '', 'Escríbele /newbot. De nombre pon Miraru; de usuario, uno que acabe en «bot» (por ejemplo, miraru_avisos_bot).'),
        el('li', '', 'Te contesta con un token, algo como 123456789:AAH… Cópialo y pégalo aquí:'));
      fila.append(qr, ol);
      const form = el('form', 'mmv-token');
      const inp = el('input'); inp.type = 'text'; inp.autocomplete = 'off'; inp.spellcheck = false;
      inp.placeholder = '123456789:AAH…'; inp.setAttribute('aria-label', tr('Token de tu bot'));
      const env = el('button', 'mplus-btn p', 'Conectar'); env.type = 'submit';
      const err = el('p', 'mmv-mal'); err.hidden = true;
      form.append(inp, env);
      form.onsubmit = async (ev) => {
        ev.preventDefault();
        env.disabled = true; err.hidden = true;
        const r = await post('/api/plus/telegram/token', {token: inp.value});
        env.disabled = false;
        if (!r.ok) { err.textContent = tr((r.d && r.d.detail) || 'No se pudo conectar'); err.hidden = false; inp.focus(); return; }
        ajusteTelegram(caja, nt);
      };
      w.append(fila, form, err,
               el('p', 'mmv-nota', 'El token es la llave de tu bot: no lo compartas. Miraru solo lo guarda en este PC.'));
    } else if (paso === 2) {
      w.append(el('p', 'mmv-t', 'Ahora abre el chat con tu bot y pulsa «Iniciar». Miraru lo detecta solo.'));
      const fila = el('div', 'mplus-qr');
      const qr = el('div', 'qr'); qr.setAttribute('role', 'img'); qr.setAttribute('aria-label', tr('Código QR para abrir tu bot'));
      _qr(qr, d.enlace);
      const der = el('div', 'mmv');
      const ab = boton('Abrir @' + d.bot + ' en Telegram', 'p', () => window.open(d.enlace, '_blank', 'noopener'));
      ab.setAttribute('data-no-i18n', ''); ab.textContent = tr('Abrir en Telegram') + ' · @' + d.bot;
      der.append(el('p', 'mmv-nota', 'En el móvil: escanea el código con la cámara.'), ab,
                 el('p', 'mmv-espera', 'Esperando a que pulses «Iniciar»…'));
      fila.append(qr, der);
      w.append(fila, boton('Usar otro bot', '', async () => { await post('/api/plus/telegram/desconectar'); ajusteTelegram(caja, nt); }));
      const vigilar = async (n) => {
        if (!caja.isConnected) return;
        const e = await fetch('/api/plus/telegram').then(r => r.json()).catch(() => null);
        if (e && e.conectado) { aviso('✈️ Telegram conectado'); _ls('mplus_movil_canal', 'telegram'); ajusteTelegram(caja, nt); return; }
        if (n < 120) window._mplusTgT = setTimeout(() => vigilar(n + 1), 2000);
      };
      window._mplusTgT = setTimeout(() => vigilar(0), 2000);
    } else {
      const ok = el('p', 'mmv-okp'); ok.textContent = '✓ ' + tr('Conectado a') + ' @' + d.bot; ok.setAttribute('data-no-i18n', '');
      w.append(ok, el('p', 'mmv-t', 'Cada episodio nuevo te llega a Telegram con su portada, cuánto llevas y dos botones: «Marcar visto» y «Ver ahora».'));
      if (nt && nt.activo) {
        const doble = el('p', 'mmv-nota', 'Los avisos de ntfy siguen encendidos: te llegarán los dos. ');
        const ap = el('button', 'mmv-enlace', 'Apagar ntfy'); ap.type = 'button';
        ap.onclick = async () => { await post('/api/plus/movil/desactivar'); aviso('ntfy apagado'); ajusteTelegram(caja, {activo: false}); };
        doble.append(ap);
        w.append(doble);
      }
      const fila = el('div', 'mmv-fila');
      fila.append(boton('✈️ Enviar un aviso de prueba', 'p', async () => {
        const r = await post('/api/plus/telegram/probar');
        aviso(r.ok ? 'Mira Telegram' : ((r.d && r.d.detail) || 'No se pudo enviar el aviso'), r.ok ? 'ok' : 'err');
      }), boton('Desconectar', '', async () => { await post('/api/plus/telegram/desconectar'); ajusteTelegram(caja, nt); }));
      w.append(fila, el('p', 'mmv-nota', 'Telegram solo avisa con Miraru abierto (en segundo plano vale). Si el PC estaba apagado, te llega al encenderlo.'));
    }
    caja.append(w);
  }

  async function ajusteNtfy(caja) {
    caja.innerHTML = '';
    const d = await fetch('/api/plus/movil').then(r => r.json()).catch(() => null);
    if (!d) return;
    if (!d.activo) {
      caja.append(boton('📲 Activar avisos en el móvil', 'p', async () => {
        await post('/api/plus/movil/activar'); _ls('mplus_movil_paso', '1'); _ls('mplus_movil_ok', null); ajusteNtfy(caja);
      }));
      return;
    }
    const so = _ls('mplus_movil_so') || 'ios';
    let paso = Number(_ls('mplus_movil_paso') || (_ls('mplus_movil_ok') === '1' ? 4 : 1));
    const ir = n => { _ls('mplus_movil_paso', String(n)); ajusteNtfy(caja); };
    const w = el('div', 'mmv');
    // Cabecera de pasos (1 Instala · 2 Suscríbete · 3 Prueba)
    if (paso < 4) {
      const pasos = el('ol', 'mmv-pasos');
      ['Instala ntfy', 'Suscríbete', 'Prueba'].forEach((t, k) => {
        const li = el('li', k + 1 === paso ? 'on' : k + 1 < paso ? 'ok' : '', t);
        pasos.append(li);
      });
      w.append(pasos);
    }
    const elegirSO = () => {
      const g = el('div', 'mmv-so');
      [['ios', '📱 iPhone'], ['android', '🤖 Android']].forEach(([id, txt]) => {
        const b = el('button', 'mmv-sob' + (so === id ? ' on' : ''), txt); b.type = 'button';
        b.setAttribute('aria-pressed', String(so === id)); b.setAttribute('data-no-i18n', '');
        b.onclick = () => { _ls('mplus_movil_so', id); ajusteNtfy(caja); };
        g.append(b);
      });
      return g;
    };
    if (paso === 1) {
      w.append(el('p', 'mmv-t', 'Los avisos llegan con «ntfy», una app gratuita. ¿Qué móvil tienes?'), elegirSO());
      const fila = el('div', 'mplus-qr');
      const qr = el('div', 'qr'); qr.setAttribute('role', 'img'); qr.setAttribute('aria-label', tr('Código QR para instalar ntfy'));
      fila.append(qr, el('p', 'mmv-t', so === 'ios' ? 'Escanéalo con la cámara del iPhone para abrir ntfy en la App Store e instálala.'
                                                     : 'Escanéalo con la cámara del móvil para abrir ntfy en Google Play e instálala.'));
      _qr(qr, so === 'ios' ? NTFY_IOS : NTFY_ANDROID);
      w.append(fila, boton('Ya la tengo →', 'p', () => ir(2)));
    } else if (paso === 2) {
      w.append(elegirSO());
      if (so === 'android') {
        const fila = el('div', 'mplus-qr');
        const qr = el('div', 'qr'); qr.setAttribute('role', 'img'); qr.setAttribute('aria-label', tr('Código QR para suscribirte en ntfy'));
        fila.append(qr, el('p', 'mmv-t', 'Escanéalo con la cámara: se abre ntfy con tu tema ya puesto. Pulsa «Subscribe».'));
        _qr(qr, d.url_app);
        w.append(fila);
      }
      const ol = el('ol', 'mmv-lista');
      ol.append(el('li', '', so === 'android' ? 'Si no se abre solo: en ntfy pulsa «+».' : 'Abre ntfy y pulsa «+» (arriba a la derecha).'));
      const li2 = el('li', '', 'En el primer campo («Topic name») pega esto:');
      const cp = el('div', 'mmv-tema');
      const code = el('code'); code.textContent = d.tema; code.setAttribute('data-no-i18n', '');
      const bc = el('button', 'mplus-btn', 'Copiar'); bc.type = 'button'; bc.onclick = () => _copiar(d.tema, bc);
      cp.append(code, bc); li2.append(cp);
      ol.append(li2);
      const li3 = el('li');
      li3.append(el('b', 'mmv-ojo', 'Deja «Use another server» apagado.'), document.createTextNode(' ' + tr('Si lo activas, ntfy busca un servidor con ese nombre y da error.')));
      ol.append(li3, el('li', '', 'Pulsa «Subscribe».'));
      const fila = el('div', 'mmv-fila'); fila.append(boton('← Atrás', '', () => ir(1)), boton('Ya estoy suscrito →', 'p', () => ir(3)));
      w.append(ol, fila);
      w.append(el('p', 'mmv-nota', 'El tema hace de contraseña: solo lo sabes tú. Si se lo has pasado a alguien, pulsa «Código nuevo».'));
    } else if (paso === 3) {
      w.append(el('p', 'mmv-t', 'Envía un aviso de prueba y mira el móvil.'));
      const res = el('div', 'mmv-res');
      const env = boton('📲 Enviar aviso de prueba', 'p', async () => {
        env.disabled = true;
        const r = await post('/api/plus/movil/probar');
        env.disabled = false;
        res.innerHTML = '';
        if (!r.ok) { res.append(el('p', 'mmv-mal', (r.d && r.d.detail) || 'No se pudo enviar. Revisa la conexión a internet del PC.')); return; }
        res.append(el('p', 'mmv-t', '¿Te ha llegado?'),
          boton('Sí, me ha llegado', 'p', () => { _ls('mplus_movil_ok', '1'); ir(4); aviso('📲 Avisos en el móvil conectados'); }),
          boton('No', '', () => {
            res.innerHTML = '';
            const ul = el('ul', 'mmv-lista');
            ul.append(el('li', '', 'Abre la suscripción en ntfy y comprueba que el nombre es exactamente el de arriba.'),
                      el('li', '', 'Si pusiste el nombre en «Use another server», borra la suscripción y créala de nuevo con ese interruptor apagado.'),
                      el('li', '', 'Permite las notificaciones de ntfy en los ajustes del móvil (y quita «No molestar» si lo tienes).'));
            res.append(el('p', 'mmv-mal', 'Casi siempre es una de estas tres cosas:'), ul, boton('← Volver a suscribirme', '', () => ir(2)));
          }));
      });
      w.append(env, res, boton('← Atrás', '', () => ir(2)));
    } else {
      const ok = el('p', 'mmv-okp'); ok.textContent = '✓ ' + tr('Avisos en el móvil conectados');
      w.append(ok, el('p', 'mmv-t', 'Cuando salga un episodio de lo que sigues, te llega a ntfy aunque no estés en casa.'));
      w.append(boton('Probar', '', async () => {
        const r = await post('/api/plus/movil/probar');
        aviso(r.ok ? '📲 Aviso enviado' : ((r.d && r.d.detail) || 'No se pudo enviar el aviso'), r.ok ? 'ok' : 'err');
      }), boton('Volver a configurarlo', '', () => ir(1)));
    }
    const fila2 = el('div', 'mmv-fila');
    fila2.append(boton('Código nuevo', '', async () => { await post('/api/plus/movil/nuevo'); _ls('mplus_movil_ok', null); ir(2); }),
             boton('Apagar', '', async () => { await post('/api/plus/movil/desactivar'); _ls('mplus_movil_ok', null); ajusteNtfy(caja); }));
    w.append(fila2);
    caja.append(w);
  }

  function _hace(ts) {
    if (!ts) return '';
    const min = Math.max(0, Math.round((Date.now() / 1000 - ts) / 60));
    if (min < 1) return tr('ahora mismo');
    if (min < 60) return tr('hace ' + min + ' min');
    const h = Math.round(min / 60);
    return h < 48 ? tr('hace ' + h + ' h') : tr('hace ' + Math.round(h / 24) + ' d');
  }

  async function ajusteSync(caja) {
    caja.innerHTML = '';
    const d = await fetch('/api/plus/sync').then(r => r.json()).catch(() => null);
    if (!d) return;
    if (!d.carpeta) {
      caja.append(el('small', '', 'Primero activa la copia en la nube (botón ☁ de la lista): la sincronización usa esa misma carpeta.'));
      return;
    }
    const otros = d.equipos || [];
    const txt = otros.length
      ? tr('Otros PCs con Miraru en tu nube') + ': ' + otros.map(o => o.equipo).join(', ')
      : tr('Aún no hay otro PC con Miraru en tu nube. Instálalo en el otro PC con la misma nube y aparecerá aquí.');
    const info = el('small'); info.textContent = txt; info.setAttribute('data-no-i18n', '');
    caja.append(info);
    const u = d.ultima || {};
    if (d.activa && u.ts) {
      const l = el('small');
      l.setAttribute('data-no-i18n', '');
      l.textContent = tr('Última sincronización') + ': ' + _hace(u.ts) + ' · ' + (u.anadidos || 0) + ' ' + tr('añadidos') +
                      ', ' + (u.actualizados || 0) + ' ' + tr('actualizados');
      caja.append(l);
    }
    const fila = el('div'); fila.style.marginTop = '8px';
    if (d.activa) {
      fila.append(boton('🔄 Sincronizar ahora', 'p', async (e) => {
        e.target.disabled = true;
        const r = await post('/api/plus/sync/ahora');
        aviso(r.ok ? '🔄 Lista sincronizada' : 'No se pudo sincronizar', r.ok ? 'ok' : 'err');
        ajusteSync(caja);
      }), boton('Apagar', '', async () => { await post('/api/plus/sync', {activa: false}); ajusteSync(caja); }));
    } else {
      fila.append(boton('🔄 Activar la sincronización', 'p', async () => {
        await post('/api/plus/sync', {activa: true}); ajusteSync(caja);
      }));
    }
    caja.append(fila);
  }

  const ENLACES = {
    stats: ['Ver mis estadísticas', '/stats#avanzadas'],
    wrapped: ['Ver «Mi año en anime»', '/stats#mi-ano'],
    temas: ['Elegir un tema', null],
    saltar: ['Cómo se activa', '/app#extension'],
  };

  // ── Ventana ───────────────────────────────────────────────────────────────
  async function abrir(foco, opciones) {
    if (document.getElementById('mplus')) return;
    css();
    let d = (await estado(true)) || _datos;
    if (!d) { aviso('No se pudo cargar Miraru Plus', 'err'); return; }
    // v2.18.26: «vista previa» = la ventana tal como la ve quien no tiene Plus en la
    // Store. Para quien desarrolla (con el código siempre hay Plus y nunca la vería).
    const vista = !!(opciones && opciones.vista);
    if (vista) d = Object.assign({}, d, {plus: false, fuente: '', plan: '', se_puede_comprar: true, prueba: null, termino: null});
    const fondo = el('div', 'mplus-fondo');
    fondo.id = 'mplus';
    const caja = el('div', 'mplus');
    caja.setAttribute('role', 'dialog');
    caja.setAttribute('aria-modal', 'true');
    caja.setAttribute('aria-labelledby', 'mplus-t');
    const cerrar = () => { fondo.remove(); document.removeEventListener('keydown', esc); };
    const esc = e => { if (e.key === 'Escape') cerrar(); };
    fondo.addEventListener('click', e => { if (e.target === fondo) cerrar(); });
    document.addEventListener('keydown', esc);

    const cab = el('div', 'mplus-cab');
    const h = el('h2'); h.id = 'mplus-t';
    h.append(document.createTextNode('Miraru '), el('span', '', 'Plus'), document.createTextNode(' ✨'));
    h.setAttribute('data-no-i18n', '');
    const x = el('button', 'mplus-x', '×'); x.type = 'button'; x.setAttribute('aria-label', tr('Cerrar')); x.onclick = cerrar;
    const lanzamiento = d.fuente === 'lanzamiento';
    // v2.18.40: una semana de regalo (cumpleaños, Instagram) se ve como la prueba gratis
    const enRegalo = d.fuente === 'regalo';
    if (enRegalo) d = Object.assign({}, d, {prueba: {activa: true, fin: d.caduca,
      dias: Math.max(1, Math.ceil((d.caduca * 1000 - Date.now()) / 86400000))}});
    const enPrueba = d.fuente === 'prueba' || enRegalo;
    const pruebaAcabada = !d.plus && d.prueba && !d.prueba.activa;
    const sub = el('p');
    if (enRegalo) {
      sub.textContent = tr('Tienes Plus de regalo.') + ' ' + tr('Te quedan') + ' ' + d.prueba.dias + ' ' +
        tr(d.prueba.dias === 1 ? 'día' : 'días') + '. ' + tr('Si te gusta, elige un plan abajo; si no, no pasa nada: lo de siempre sigue gratis.');
      sub.setAttribute('data-no-i18n', '');
    } else if (enPrueba) {
      sub.textContent = tr('Estás probando Plus gratis.') + ' ' + tr('Te quedan') + ' ' + d.prueba.dias + ' ' +
        tr(d.prueba.dias === 1 ? 'día' : 'días') + '. ' + tr('Si te gusta, elige un plan abajo; si no, no pasa nada: lo de siempre sigue gratis.');
      sub.setAttribute('data-no-i18n', '');
    }
    cab.append(h, enPrueba ? sub : el('p', '', lanzamiento
      ? 'De estreno: mientras se abre la venta en la Microsoft Store, todo esto es gratis para ti.'
      : pruebaAcabada ? 'Tu prueba gratis de Plus terminó. Tu lista y todo lo gratis siguen igual; si lo echas de menos, elige un plan.'
      : d.plus ? 'Gracias por apoyar Miraru. Esto es lo que tienes:'
      : d.termino ? 'Tu Plus terminó. Tu lista y todo lo gratis siguen igual; si quieres, puedes volver cuando quieras.'
               : 'Lo de siempre sigue gratis. Plus añade esto y ayuda a que Miraru siga creciendo.'), x);
    if (d.plus) {
      const ins = el('span', 'mplus-insignia');
      ins.textContent = '✓ ' + (enPrueba ? tr(enRegalo ? 'Regalo' : 'Prueba gratis') + ' · ' + d.prueba.dias + ' ' + tr(d.prueba.dias === 1 ? 'día' : 'días') : '') + (enPrueba ? '' : tr(lanzamiento ? 'Plus de estreno, gratis por ahora'
        : d.fuente === 'desarrollo' ? 'Plus activo (versión de desarrollo)'
        : d.plan === 'anual' ? 'Plus activo · plan anual' : d.plan === 'mensual' ? 'Plus activo · plan mensual' : d.plan === 'bienvenida' ? 'Plus activo · 60 días' : 'Plus activo'));
      ins.setAttribute('data-no-i18n', '');
      cab.append(ins);
    }
    const cuerpo = el('div', 'mplus-cuerpo');
    const comprando = !d.plus || enPrueba;
    if (vista) cuerpo.append(el('div', 'mplus-vista', 'Vista previa: así ve esta ventana quien tiene Miraru de la Store y no tiene Plus. Aquí «Hazte Plus» no cobra nada.'));
    if (d.fuente === 'desarrollo') {
      const v = boton('Ver la ventana de compra (vista previa)', '', () => { cerrar(); abrir(null, {vista: true}); });
      v.classList.add('mplus-ver');
      cuerpo.append(v);
    }
    if (d.plus && d.fuente === 'store') cuerpo.append(tuSuscripcion(d, cerrar));

    // Lo que trae Plus. Comprando: lista compacta debajo del precio (antes había que
    // bajar por 6 ventajas para ver cuánto cuesta y el botón). Con Plus: sus ajustes.
    const lista = el('ul', 'mplus-ventajas' + (comprando && !enPrueba ? ' compacta' : ''));
    (d.ventajas || []).forEach(v => {
      const li = el('li', 'mplus-v' + (v.id === foco ? ' foco' : ''));
      li.dataset.id = v.id;
      const t = el('div');
      t.append(el('b', '', v.titulo), el('small', '', v.texto));
      li.append(el('span', 'i', v.icono), t);
      if (d.plus) {          // también en la prueba: se pueden usar y configurar
        const aj = el('div', 'ajuste');
        if (v.id === 'movil') ajusteMovil(aj);
        else if (v.id === 'sync') ajusteSync(aj);
        else if (ENLACES[v.id]) {
          const [txt, url] = ENLACES[v.id];
          aj.append(boton(txt, '', () => {
            if (url) { cerrar(); location.href = url; }
            else { cerrar(); window.MiraruTheme && window.MiraruTheme.open(); }
          }));
        }
        li.append(aj);
      }
      lista.append(li);
    });

    if (lanzamiento) {
      const n = el('p', 'mplus-nota');
      n.textContent = tr('Cuando abra la venta costará') + ' ' + precio(d.precios.mensual) + ' · ' + precio(d.precios.anual) + '. ' +
                      tr('Lo de siempre seguirá gratis.');
      n.setAttribute('data-no-i18n', '');
      cuerpo.append(lista, n);
    }
    if (comprando) {
      const conOferta = !!(d.oferta && !enPrueba && d.se_puede_comprar);
      let plan = conOferta ? 'bienvenida' : ((d.termino && ['mensual', 'anual'].includes(d.termino.plan)) ? d.termino.plan : 'anual');
      const compra = el('section', 'mplus-compra');
      compra.setAttribute('aria-label', tr('Elige tu plan'));
      const planes = el('div', 'mplus-planes');
      planes.setAttribute('role', 'radiogroup');
      const tarjeta = (id, nombre, precio, extra) => {
        const b = el('button', 'mplus-plan' + (id === 'bienvenida' ? ' ancha' : '')); b.type = 'button';
        b.setAttribute('role', 'radio');
        b.setAttribute('aria-checked', String(id === plan));
        b.setAttribute('aria-pressed', String(id === plan));
        b.append(el('span', 'n', nombre));
        const p = el('span', 'p'); p.textContent = precio; p.setAttribute('data-no-i18n', '');
        b.append(p);
        const m = el('span', 'm');
        m.textContent = id === 'anual' ? (d.precios.eur ? '≈ 1,67 €/' + tr('mes') + ' · ' : '') + tr('un solo pago al año')
          : id === 'bienvenida' ? tr('Un solo pago. No se renueva: al acabar sigues gratis.') : tr('Cancelas cuando quieras');
        m.setAttribute('data-no-i18n', '');
        b.append(m);
        if (extra) { const e = el('span', 'e', extra); e.setAttribute('data-no-i18n', ''); b.append(e); }
        b.onclick = () => {
          plan = id;
          planes.querySelectorAll('.mplus-plan').forEach(x => {
            x.setAttribute('aria-pressed', String(x === b)); x.setAttribute('aria-checked', String(x === b));
          });
          comprar.textContent = textoComprar();
        };
        return b;
      };
      if (conOferta) {
        const hrs = d.oferta.horas;
        planes.append(tarjeta('bienvenida', 'Bienvenida · 60 días', d.oferta.precio,
          hrs > 24 ? tr('Solo') + ' ' + Math.ceil(hrs / 24) + ' ' + tr('días') : tr('Solo') + ' ' + hrs + ' h'));
      }
      planes.append(tarjeta('mensual', 'Mensual', precio(d.precios.mensual)),
                    tarjeta('anual', 'Anual', precio(d.precios.anual), tr('Ahorras un 33 %')));
      if (!d.se_puede_comprar) {
        compra.append(el('div', 'mplus-aviso',
          'Plus se compra en la Microsoft Store. Este Miraru no está instalado desde la Store: instálalo desde allí (tu lista se queda) y podrás activarlo.'));
      }
      const textoComprar = () => tr(enPrueba ? 'Seguir con Plus' : !d.se_puede_comprar ? 'Abrir Miraru en la Microsoft Store'
                                    : plan === 'bienvenida' ? 'Empezar mis 60 días'
                                    : (d.termino || pruebaAcabada) ? 'Volver a Plus' : 'Hazte Plus') +
        (d.se_puede_comprar ? ' · ' + precio(d.precios[plan] || d.precios.anual) : '');
      const comprar = el('button', 'mplus-comprar');
      comprar.setAttribute('data-no-i18n', '');
      comprar.textContent = textoComprar();
      comprar.type = 'button';
      comprar.onclick = async () => {
        if (vista) { aviso('Vista previa: aquí se abriría el pago de la Microsoft Store.'); return; }
        comprar.disabled = true;
        const r = await post('/api/plus/comprar', {plan});
        comprar.disabled = false;
        if (r.ok && r.d && r.d.estado && r.d.estado.plus) {
          _guardar(r.d.estado);
          aviso('✨ ¡Bienvenido a Miraru Plus!');
          cerrar(); abrir();
        } else if (r.ok && r.d && r.d.comprado) {
          // Pagado, pero la Store aún no ha dado la licencia: se vuelve a mirar en un rato.
          aviso('Pago hecho. Plus se activará en unos minutos.');
          _esperarLicencia();
        } else if (r.ok && r.d && r.d.modo !== 'store') {
          aviso('Se ha abierto la Microsoft Store');
        } else if (r.d && r.d.motivo === 'oferta terminada') {
          aviso('La oferta de bienvenida ya terminó.', 'err');
          cerrar(); abrir();
        } else if (r.d && r.d.motivo === 'cancelado') {
          aviso('Compra cancelada: no se te ha cobrado nada.', 'err');
        } else {
          aviso('No se pudo abrir la compra. Prueba otra vez en un momento.', 'err');
        }
      };
      const garantias = el('ul', 'mplus-garantias');
      ['Pago seguro con tu cuenta de Microsoft', 'Te avisamos antes de cada renovación', 'Cancelas en dos clics desde tu cuenta']
        .forEach(t => garantias.append(el('li', '', t)));
      compra.append(planes, comprar, garantias);
      cuerpo.append(compra);
      if (!lanzamiento && enPrueba) {
        cuerpo.append(el('h3', 'mplus-tit', 'Lo que estás probando'), lista);
      } else if (!lanzamiento) {
        cuerpo.append(comparar(d, foco));
      }
      const pie = el('div', 'mplus-pie');
      if (d.se_puede_comprar) {
        pie.append(boton('Ya lo compré: comprobar', '', async () => {
          if (vista) { aviso('Vista previa: aquí se comprobaría la compra.'); return; }
          const r = await post('/api/plus/refrescar');
          if (r.d) _guardar(r.d);
          if (r.d && r.d.plus) { cerrar(); abrir(); } else aviso('Aún no aparece la compra. Prueba en un minuto.', 'err');
        }));
      }
      const kofi = el('a', 'mplus-kofi');
      kofi.href = 'https://ko-fi.com/miraru'; kofi.target = '_blank'; kofi.rel = 'noopener';
      kofi.textContent = tr('¿Prefieres un apoyo puntual? Invita a un café en Ko-fi') + ' ↗';
      kofi.setAttribute('data-no-i18n', '');
      pie.append(kofi);
      cuerpo.append(pie);
    } else if (!lanzamiento) {
      cuerpo.append(lista);
    }
    caja.append(cab, cuerpo);
    fondo.append(caja);
    document.body.append(fondo);
    x.focus();
    const f = foco && lista.querySelector('.foco');
    if (f) f.scrollIntoView({block: 'nearest'});
  }

  // v2.18.44: «Gratis y Plus»: lo que ya tienes gratis y lo que añade Plus, en una tabla.
  const GRATIS = [
    ['📚', 'Tu lista de anime, manga, series y pelis'],
    ['📅', 'Calendario de estrenos y avisos en Windows'],
    ['🧩', 'Extensión que apunta lo que ves'],
    ['📊', 'Estadísticas, logros y «¿Qué veo?»'],
    ['📥', 'Importar de AniList, MyAnimeList y Netflix'],
    ['☁️', 'Copia de seguridad en tu nube'],
  ];
  function comparar(d, foco) {
    const t = el('table', 'mplus-cmp');
    const cab = el('tr');
    const th0 = el('th', '', 'Gratis y Plus'); th0.scope = 'col';
    const th1 = el('th', '', 'Gratis'); th1.scope = 'col';
    const th2 = el('th', 'plus', 'Plus'); th2.scope = 'col'; th2.setAttribute('data-no-i18n', '');
    cab.append(th0, th1, th2);
    const thead = el('thead'); thead.append(cab);
    const tb = el('tbody');
    const fila = (icono, txt, gratis, extra) => {
      const tr = el('tr', gratis ? '' : 'solo-plus' + (extra && extra.foco ? ' foco' : ''));
      const td = el('td');
      const i = el('span', 'i', icono); i.setAttribute('aria-hidden', 'true');
      const c = el('div', 'c'); c.append(el('span', 't', txt));
      if (extra && extra.texto) c.append(el('small', '', extra.texto));
      const f = el('div', 'f'); f.append(i, c); td.append(f);
      const g = el('td', gratis ? 'si' : 'no', gratis ? '✓' : '—');
      g.setAttribute('aria-label', tr2(gratis ? 'Incluido' : 'No incluido'));
      const p = el('td', 'si plus', '✓'); p.setAttribute('aria-label', tr2('Incluido'));
      tr.append(td, g, p);
      tb.append(tr);
    };
    GRATIS.forEach(([i, txt]) => fila(i, txt, true));
    (d.ventajas || []).forEach((v, n) => {
      fila(v.icono, v.titulo, false, {texto: v.texto, foco: v.id === foco});
      if (n === 0) tb.lastChild.classList.add('sep');
    });
    t.append(thead, tb);
    return t;
  }
  function tr2(s) { return tr(s); }

  // v2.18.8: «Tu suscripción»: plan, cuándo se renueva y dónde gestionarla.
  function tuSuscripcion(d, cerrar) {
    const caja = el('section', 'mplus-sub');
    caja.append(el('h3', '', 'Tu suscripción'));
    const dl = el('dl');
    const fila = (k, v, clase) => { const dd = el('dd', clase || ''); dd.textContent = v; dd.setAttribute('data-no-i18n', ''); dl.append(el('dt', '', k), dd); };
    fila('Plan', nombrePlan(d.plan) + (d.plan ? ' · ' + precio(d.precios[d.plan]) : ''));
    const unaVez = d.plan === 'bienvenida';
    if (d.caduca) {
      const dias = Math.ceil((d.caduca * 1000 - Date.now()) / 86400000);
      fila(unaVez ? 'Termina' : 'Próxima renovación', fecha(d.caduca) + (dias > 0 && dias <= 7 ? ' (' + tr('en') + ' ' + dias + ' ' + tr(dias === 1 ? 'día' : 'días') + ')' : ''),
           dias > 0 && dias <= 7 ? 'pronto' : '');
    }
    caja.append(dl,
      el('p', '', unaVez
        ? 'Lo pagaste una vez: no se renueva y no hay nada que cancelar. Una semana antes de que termine te avisamos por si quieres seguir con un plan.'
        : 'Se renueva sola en esa fecha con el mismo precio. Si la cancelas, sigues teniendo Plus hasta entonces. Unos días antes te avisamos aquí y, si tienes los avisos en el móvil, también allí.'));
    if (!unaVez) caja.append(boton('Gestionar o cancelar', 'p', () => abrirGestion(d)));
    caja.append(
      boton('Comprobar ahora', '', async () => {
        const r = await post('/api/plus/refrescar');
        if (r.d) _guardar(r.d);
        aviso(r.d && r.d.plus ? 'Tu Plus está al día' : 'No se encontró una suscripción activa', r.d && r.d.plus ? 'ok' : 'err');
        cerrar(); abrir();
      }));
    return caja;
  }

  // v2.18.8: «Tu Plus se renueva pronto»: unos días antes (7 el anual, 3 el mensual),
  // una sola vez por fecha, y sin taparse con otra ventana de Miraru.
  function recordar(d) {
    // v2.18.10: la prueba gratis avisa los 2 últimos días (como el de renovar).
    if (d && d.fuente === 'regalo' && d.caduca && !d.recordatorio) {
      const dias = Math.max(1, Math.ceil((d.caduca * 1000 - Date.now()) / 86400000));
      if (dias <= 2) d = Object.assign({}, d, {recordatorio: {dias, fecha: d.caduca, plan: 'prueba'}});
    }
    if (d && d.fuente === 'prueba' && d.prueba && d.prueba.dias <= 2 && !d.recordatorio) {
      d = Object.assign({}, d, {recordatorio: {dias: d.prueba.dias, fecha: d.prueba.fin, plan: 'prueba'}});
    }
    // v2.18.43: la oferta de bienvenida se enseña una vez (por sesión) mientras dura.
    if (d && !d.plus && d.oferta && d.se_puede_comprar && !d.recordatorio) {
      d = Object.assign({}, d, {recordatorio: {dias: 0, horas: d.oferta.horas, fecha: d.oferta.fin, plan: 'oferta'}});
    }
    if (!d || !d.recordatorio || document.querySelector('.mplus-recuerda')) return;
    let visto = false;
    try { visto = sessionStorage.getItem('mplus_recuerda') === '1'; } catch (e) {}
    if (visto) return;
    const ocupado = () => document.querySelector('.modal-bg.open, .mnv-bg, .mnav-bg, .mdlg-fondo, .mrg-bg, #mplus, #wrap-fondo, #mav') ||
                          document.body.classList.contains('mtour-on');
    if (ocupado()) { setTimeout(() => recordar(d), 15000); return; }
    css();
    const r = d.recordatorio;
    const caja = el('div', 'mplus-recuerda');
    caja.setAttribute('role', 'status');
    const esOferta = r.plan === 'oferta', esFin = r.plan === 'bienvenida';
    const esPrueba = r.plan === 'prueba' || esOferta;
    const t = el('b');
    t.textContent = esOferta ? '🎁 ' + tr('Oferta de bienvenida') : '✨ ' + tr(r.plan === 'prueba' ? 'Tu prueba de Plus termina pronto'
      : esFin ? 'Tus 60 días de Plus terminan pronto' : 'Tu Miraru Plus se renueva pronto');
    t.setAttribute('data-no-i18n', '');
    const p = el('p');
    p.textContent = esOferta
      ? tr('60 días de Plus por') + ' ' + d.precios.bienvenida + '. ' + tr('Un solo pago, sin renovación.') + ' ' +
        tr('Solo durante') + ' ' + (r.horas > 24 ? Math.ceil(r.horas / 24) + ' ' + tr('días') : r.horas + ' h') + '.'
      : esFin
      ? tr('Terminan el') + ' ' + fecha(r.fecha) + ' (' + tr('en') + ' ' + r.dias + ' ' + tr(r.dias === 1 ? 'día' : 'días') + '). ' +
        tr('No se renuevan solos: si quieres seguir, elige un plan.')
      : esPrueba
      ? tr('Te quedan') + ' ' + r.dias + ' ' + tr(r.dias === 1 ? 'día' : 'días') + ' ' + tr('de prueba gratis. Si quieres seguir con Saltar opening, los avisos en el móvil y lo demás, elige un plan.')
      : tr('Tu plan') + ' ' + nombrePlan(r.plan).toLowerCase() + ' ' + tr('se renueva el') + ' ' + fecha(r.fecha) +
        ' (' + tr('en') + ' ' + r.dias + ' ' + tr(r.dias === 1 ? 'día' : 'días') + '). ' +
        tr('Si no quieres renovarlo, cancélalo antes desde tu cuenta de Microsoft.');
    p.setAttribute('data-no-i18n', '');
    const listo = () => { caja.remove(); try { sessionStorage.setItem('mplus_recuerda', '1'); } catch (e) {} if (!esPrueba) post('/api/plus/recordatorio/visto'); };
    caja.append(t, p, esOferta ? boton('Ver la oferta', 'p', () => { listo(); abrir(); })
                    : (esPrueba || esFin) ? boton('Ver planes', 'p', () => { listo(); abrir(); })
                                : boton('Gestionar suscripción', 'p', () => { abrirGestion(d); listo(); }), boton('Entendido', '', listo));
    document.body.append(caja);
    // Si luego se abre otra ventana (el recorrido, Novedades…), se aparta hasta que se cierre.
    const vigila = setInterval(() => {
      if (!caja.isConnected) { clearInterval(vigila); return; }
      caja.hidden = !!ocupado();
    }, 800);
  }

  function candado(nodo, id) {
    if (!nodo || es()) return false;
    if (!nodo.querySelector('.mplus-candado')) {
      const c = el('span', 'mplus-candado', '🔒');
      c.title = tr('Miraru Plus');
      nodo.append(c);
    }
    nodo.addEventListener('click', e => { if (!es()) { e.preventDefault(); e.stopPropagation(); abrir(id); } }, true);
    return true;
  }

  window.MiraruPlus = {es, estado, abrir, candado};
  // Estado al día al cargar la página (barato: no pregunta a la Store cada vez).
  estado().then(d => setTimeout(() => recordar(d), 3000));
  function porHash() {
    if (location.hash === '#plus-compra') {
      history.replaceState(null, '', location.pathname + location.search);
      setTimeout(() => abrir(null, {vista: true}), 400);
      return;
    }
    if (location.hash !== '#plus' && !location.hash.startsWith('#plus=')) return;
    const foco = location.hash.split('=')[1];
    history.replaceState(null, '', location.pathname + location.search);
    setTimeout(() => abrir(foco), 400);
  }
  window.addEventListener('hashchange', porHash);
  porHash();
})();
