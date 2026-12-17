/* ============================================================================
   Miraru — Personalización de apariencia (compartida por todas las páginas)

   - Aplica las preferencias ANTES del primer pintado (sin parpadeo).
   - Persiste en localStorage; no necesita backend.
   - Expone window.MiraruTheme = { open, apply, get, set }.
   - Los componentes ya consumen los tokens CSS (--accent, --light…), así que
     cambiar el acento repinta toda la app sin tocar cada regla.
   ============================================================================ */
(function () {
  "use strict";

  // ── Dirección con nombre (v2.18.9) y corta (v2.18.48) ─────────────────────
  // «127.0.0.1:8765/…» → «miraru.localhost/…» (puerto 80, sin «:8765») si
  // Miraru escucha ahí; si no, «miraru.localhost:8765/…». El navegador lleva
  // *.localhost a tu propio PC. Cada dirección guarda sus propios ajustes, así
  // que al pasar se llevan con ella (tema, idioma, filtros…). Si la dirección
  // nueva no responde, se queda donde está.
  try {
    var NOMBRE = "miraru.localhost";
    var h = location.hostname, puerto = location.port;
    var CORTA = location.protocol + "//" + NOMBRE;
    var LARGA = location.protocol + "//" + NOMBRE + ":" + (puerto && h !== NOMBRE ? puerto : "8765");
    var ss = function (k, v) { try { if (v === undefined) return sessionStorage.getItem(k); sessionStorage.setItem(k, v); } catch (e) {} return null; };
    var noApp = /^\/(anilist|m\b|mobile|api|extension)/.test(location.pathname);
    var saltar = function (destino, extra) {
      var copia = {__hash: location.hash || ""};
      for (var i = 0; i < localStorage.length; i++) {
        var k = localStorage.key(i);
        copia[k] = localStorage.getItem(k);
      }
      if (extra) copia.__corta = "1";
      var salto = function () {
        location.replace(destino + location.pathname + location.search + "#__migrar=" +
                         btoa(unescape(encodeURIComponent(JSON.stringify(copia)))));
      };
      // Los avisos con la pestaña cerrada (Web Push) se dan de baja aquí: si no,
      // al reactivarlos en la dirección nueva llegarían dos veces.
      if (copia.push_ok === "1" && navigator.serviceWorker) {
        navigator.serviceWorker.getRegistration("/").then(function (reg) {
          return reg && reg.pushManager.getSubscription();
        }).then(function (sub) {
          if (!sub) return;
          return fetch("/api/push/unsubscribe", {method: "POST", headers: {"Content-Type": "application/json"},
                                                 body: JSON.stringify({endpoint: sub.endpoint})})
            .then(function () { return sub.unsubscribe(); });
        }).catch(function () {}).then(salto);
      } else salto();
    };
    // ¿Responde Miraru en esa dirección? (cb(true|false), como mucho 1,5 s)
    var responde = function (base, cb) {
      var ctl = window.AbortController ? new AbortController() : null;
      var corte = setTimeout(function () { if (ctl) ctl.abort(); }, 1500);
      fetch(base + "/api/version", {cache: "no-store", signal: ctl ? ctl.signal : undefined})
        .then(function (r) { return r.json(); })
        .then(function (d) { clearTimeout(corte); cb(!!(d && d.name === "Miraru")); })
        .catch(function () { clearTimeout(corte); cb(false); });
    };
    if (h === NOMBRE && location.hash.indexOf("#__migrar=") === 0) {
      var datos = JSON.parse(decodeURIComponent(escape(atob(location.hash.slice(10)))));
      Object.keys(datos || {}).forEach(function (k) {
        if (k.indexOf("__") !== 0 && localStorage.getItem(k) === null) localStorage.setItem(k, String(datos[k]));
      });
      if (datos.notif_enabled === "1") {
        // El permiso de avisos es de cada dirección: hay que darlo otra vez.
        localStorage.setItem("notif_enabled", "0");
        localStorage.setItem("miraru_reactivar_avisos", "1");
      }
      // En la corta: los ajustes buenos son los de «miraru.localhost:8765».
      if (!puerto && datos.__corta === "1") localStorage.setItem("miraru_ajustes_corta", "1");
      history.replaceState(null, "", location.pathname + location.search + (datos.__hash || ""));
    }
    if (h === NOMBRE && !puerto && !noApp && localStorage.getItem("miraru_ajustes_corta") !== "1" &&
        ss("miraru_pidio_ajustes") !== "1") {
      // Primera vez en la dirección corta: se traen los ajustes de la de siempre.
      ss("miraru_pidio_ajustes", "1");
      location.replace(LARGA + location.pathname + location.search + "#__a_corta" + (location.hash ? "=" + encodeURIComponent(location.hash) : ""));
    } else if (h === NOMBRE && puerto && !noApp && window.fetch && ss("miraru_sin_corta") !== "1" &&
               location.hash.indexOf("#__migrar=") !== 0) {
      if (location.hash.indexOf("#__a_corta") === 0) {
        var vuelta = location.hash.indexOf("=") > 0 ? decodeURIComponent(location.hash.slice(location.hash.indexOf("=") + 1)) : "";
        history.replaceState(null, "", location.pathname + location.search + vuelta);
      }
      responde(CORTA, function (ok) {
        if (ok) saltar(CORTA, true);
        else ss("miraru_sin_corta", "1");
      });
    } else if ((h === "127.0.0.1" || h === "localhost") && !noApp && window.fetch && ss("miraru_sin_nombre") !== "1") {
      responde(CORTA, function (ok) {
        if (ok) { saltar(CORTA, false); return; }
        responde(LARGA, function (ok2) {
          if (ok2) saltar(LARGA, false);
          else ss("miraru_sin_nombre", "1");
        });
      });
    }
  } catch (e) {}

  // Evitar que el navegador envíe el header Referer al cargar imágenes externas.
  // Sin esto, sitios como animeflv bloquean las portadas con 403 porque detectan
  // que la petición viene de un dominio distinto (hotlinking protection).
  // Se añade aquí (ejecutado en <head>) para cubrir todas las páginas de Miraru.
  if (document.head && !document.querySelector('meta[name="referrer"]')) {
    var _m = document.createElement("meta");
    _m.name = "referrer";
    _m.content = "no-referrer";
    document.head.appendChild(_m);
  }

  var KEY = "miraru_prefs";

  // ── Paletas de acento ─────────────────────────────────────────────────────
  // light = tono claro para texto/realces sobre fondo oscuro
  // ink   = tono oscuro legible para el modo claro (contraste AA)
  var ACCENTS = {
    violeta:   { nombre: "Violeta",   a: "#7c3aed", b: "#a855f7", c: "#d946ef", light: "#c4b1ff", ink: "#5b34d6" },
    indigo:    { nombre: "Índigo",    a: "#4f46e5", b: "#6366f1", c: "#818cf8", light: "#c7d2fe", ink: "#4338ca" },
    cian:      { nombre: "Cian",      a: "#0891b2", b: "#06b6d4", c: "#22d3ee", light: "#a5f3fc", ink: "#0e7490" },
    esmeralda: { nombre: "Esmeralda", a: "#059669", b: "#10b981", c: "#34d399", light: "#a7f3d0", ink: "#047857" },
    ambar:     { nombre: "Ámbar",     a: "#d97706", b: "#f59e0b", c: "#fbbf24", light: "#fde68a", ink: "#b45309" },
    rosa:      { nombre: "Rosa",      a: "#db2777", b: "#ec4899", c: "#f472b6", light: "#fbcfe8", ink: "#be185d" },
    carmesi:   { nombre: "Carmesí",   a: "#dc2626", b: "#ef4444", c: "#f87171", light: "#fecaca", ink: "#b91c1c" },
    // v2.18.40: el rojo del sello del logo, para quien quiera la app «de marca».
    sello:     { nombre: "Sello",     a: "#e11d48", b: "#f43f5e", c: "#fb7185", light: "#fecdd3", ink: "#be123c" },
    pizarra:   { nombre: "Pizarra",   a: "#475569", b: "#64748b", c: "#94a3b8", light: "#cbd5e1", ink: "#334155" },
    // v2.18: temas exclusivos de Miraru Plus (degradados de dos tonos).
    sakura:    { nombre: "Sakura",     a: "#e8508f", b: "#f07ab0", c: "#b794f6", light: "#fbcfe8", ink: "#be185d", plus: true },
    aurora:    { nombre: "Aurora",     a: "#0d9488", b: "#14b8a6", c: "#a78bfa", light: "#99f6e4", ink: "#0f766e", plus: true },
    atardecer: { nombre: "Atardecer",  a: "#ea580c", b: "#f97316", c: "#ec4899", light: "#fed7aa", ink: "#c2410c", plus: true },
    medianoche:{ nombre: "Medianoche", a: "#1d4ed8", b: "#3b82f6", c: "#22d3ee", light: "#bfdbfe", ink: "#1e40af", plus: true },
    oro:       { nombre: "Oro",        a: "#b7791f", b: "#d69e2e", c: "#f6e05e", light: "#fef3c7", ink: "#92400e", plus: true },
    neon:      { nombre: "Neón",       a: "#9333ea", b: "#c026d3", c: "#22d3ee", light: "#e9d5ff", ink: "#7e22ce", plus: true }
  };

  // ── Temas (fondo, tarjetas, texto) ────────────────────────────────────────
  // v2.18.40: antes solo había «oscuro» y «claro». Cada tema fija las capas de
  // la app; el acento va aparte y combina con cualquiera. Contraste del texto
  // secundario (muted) sobre card2 comprobado ≥ 4,5:1 en todos.
  var SURFACES = {
    noche:     { nombre: "Noche",          modo: "dark",  bg: "#0a0812", elev: "#100d1c", card: "#181426", card2: "#110e1c", border: "#2b2542", soft: "#1e1930", fg: "#edecf4", muted: "#a49dc0" },
    claro:     { nombre: "Claro",          modo: "light", bg: "#f5f4fb", elev: "#ffffff", card: "#ffffff", card2: "#f0eef8", border: "#e1deef", soft: "#ecebf6", fg: "#1b1830", muted: "#5a5676" },
    negro:     { nombre: "Negro puro",     modo: "dark",  bg: "#000000", elev: "#0a0a0a", card: "#121212", card2: "#0a0a0a", border: "#2a2a2a", soft: "#1c1c1c", fg: "#f2f2f2", muted: "#a8a8a8" },
    contraste: { nombre: "Alto contraste", modo: "dark",  bg: "#000000", elev: "#000000", card: "#0f0f0f", card2: "#000000", border: "#9a9a9a", soft: "#5e5e5e", fg: "#ffffff", muted: "#dedede" },
    grafito:   { nombre: "Grafito",        modo: "dark",  bg: "#111113", elev: "#17171a", card: "#1f1f23", card2: "#18181b", border: "#35353c", soft: "#27272c", fg: "#ececef", muted: "#a5a5ae", plus: true },
    oceano:    { nombre: "Océano",         modo: "dark",  bg: "#06101f", elev: "#0a1628", card: "#111f36", card2: "#0c182b", border: "#233656", soft: "#182945", fg: "#e6eefb", muted: "#99acca", plus: true },
    sumi:      { nombre: "Sumi",           modo: "dark",  bg: "#100b0c", elev: "#171012", card: "#21181a", card2: "#191214", border: "#3d2c30", soft: "#2b1f22", fg: "#f3eaeb", muted: "#b9a5a8", plus: true },
    niebla:    { nombre: "Niebla",         modo: "light", bg: "#eef1f5", elev: "#ffffff", card: "#ffffff", card2: "#e7ebf1", border: "#d3d9e2", soft: "#e1e6ed", fg: "#151b26", muted: "#4d5869", plus: true },
    hanami:    { nombre: "Hanami",         modo: "light", bg: "#fbf2f5", elev: "#ffffff", card: "#ffffff", card2: "#f7e8ee", border: "#ecd5df", soft: "#f3e3ea", fg: "#2a1520", muted: "#6b4757", plus: true }
  };

  var FONTS = {
    inter:   { nombre: "Inter",   css: '"Inter","Segoe UI Variable","Segoe UI",system-ui,-apple-system,sans-serif' },
    grotesk: { nombre: "Moderna", css: '"Space Grotesk","Inter","Segoe UI",system-ui,sans-serif', plus: true },
    sistema: { nombre: "Windows", css: '"Segoe UI Variable Text","Segoe UI",system-ui,-apple-system,sans-serif', plus: true }
  };

  function esPlus() {
    try { return localStorage.getItem("miraru_plus") === "1"; } catch (e) { return false; }
  }

  var DEFAULTS = {
    surface:  "noche",     // clave de SURFACES
    theme:    "dark",      // dark | light (se deduce del tema; lo leen otras partes)
    accent:   "violeta",   // clave de ACCENTS o «propio»
    custom:   "#e11d48",   // color propio (Plus)
    density:  "comodo",    // compacto | comodo | amplio
    radius:   "medio",     // suave | medio | recto
    covers:   "medianas",  // pequenas | medianas | grandes
    text:     "normal",    // pequeno | normal | grande | enorme
    font:     "inter",     // clave de FONTS
    glow:     "on",        // on | off  (fondo ambiental + brillos)
    motion:   "full"       // full | reducido
  };
  var OPCIONES = {
    density: ["compacto", "comodo", "amplio"], radius: ["suave", "medio", "recto"],
    covers: ["pequenas", "medianas", "grandes"], text: ["pequeno", "normal", "grande", "enorme"],
    glow: ["on", "off"], motion: ["full", "reducido"]
  };
  var HEX = /^#[0-9a-f]{6}$/i;

  function read() {
    var p = {};
    try { p = JSON.parse(localStorage.getItem(KEY) || "{}") || {}; } catch (e) { p = {}; }
    // Compatibilidad con la clave antigua 'theme' suelta
    try {
      var legacy = localStorage.getItem("theme");
      if (legacy && !p.theme) p.theme = legacy === "light" ? "light" : "dark";
    } catch (e) {}
    var out = {};
    for (var k in DEFAULTS) out[k] = p[k] || DEFAULTS[k];
    // Antes de la 2.18.40 no había temas: «oscuro» = Noche y «claro» = Claro.
    if (!p.surface) out.surface = out.theme === "light" ? "claro" : "noche";
    if (!SURFACES[out.surface]) out.surface = DEFAULTS.surface;
    for (var o in OPCIONES) if (OPCIONES[o].indexOf(out[o]) < 0) out[o] = DEFAULTS[o];
    if (!HEX.test(out.custom)) out.custom = DEFAULTS.custom;
    if (out.accent !== "propio" && !ACCENTS[out.accent]) out.accent = DEFAULTS.accent;
    if (!FONTS[out.font]) out.font = DEFAULTS.font;
    // Sin Plus, lo exclusivo vuelve a lo de siempre (y vuelve solo si lo compras).
    var plus = esPlus();
    if (!plus) {
      if (SURFACES[out.surface].plus) out.surface = SURFACES[out.surface].modo === "light" ? "claro" : "noche";
      if (out.accent === "propio" || ACCENTS[out.accent].plus) out.accent = DEFAULTS.accent;
      if (FONTS[out.font].plus) out.font = DEFAULTS.font;
    }
    out.theme = SURFACES[out.surface].modo;
    if (SURFACES[p.lastLight]) out.lastLight = p.lastLight;
    if (SURFACES[p.lastDark]) out.lastDark = p.lastDark;
    return out;
  }

  function write(p) {
    try {
      localStorage.setItem(KEY, JSON.stringify(p));
      localStorage.setItem("theme", SURFACES[p.surface] ? SURFACES[p.surface].modo : p.theme);   // compatibilidad
    } catch (e) {}
    compartir(p);
  }

  // ── Color propio: de un solo color sale la paleta entera ─────────────────
  function hexToRgb(h) {
    var m = /^#?([a-f\d]{2})([a-f\d]{2})([a-f\d]{2})$/i.exec(h || "");
    return m ? [parseInt(m[1], 16), parseInt(m[2], 16), parseInt(m[3], 16)] : [124, 58, 237];
  }
  function rgbToHex(c) {
    return "#" + c.map(function (v) { v = Math.max(0, Math.min(255, Math.round(v))); return (v < 16 ? "0" : "") + v.toString(16); }).join("");
  }
  function rgba(hex, alpha) {
    var c = hexToRgb(hex);
    return "rgba(" + c[0] + "," + c[1] + "," + c[2] + "," + alpha + ")";
  }
  function mezcla(hex, con, t) {
    var a = hexToRgb(hex), b = hexToRgb(con);
    return rgbToHex([a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t]);
  }
  function luminancia(hex) {
    return hexToRgb(hex).map(function (v) { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); })
      .reduce(function (s, v, i) { return s + v * [0.2126, 0.7152, 0.0722][i]; }, 0);
  }
  function contraste(x, y) {
    var a = luminancia(x), b = luminancia(y);
    return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
  }
  function paletaPropia(hex) {
    var a = hex;
    // El botón lleva texto blanco: si el color es muy claro, se oscurece hasta leerse.
    for (var i = 0; i < 12 && contraste(a, "#ffffff") < 3; i++) a = mezcla(a, "#000000", 0.12);
    var ink = a;
    for (var j = 0; j < 14 && contraste(ink, "#ffffff") < 4.6; j++) ink = mezcla(ink, "#000000", 0.1);
    var light = mezcla(hex, "#ffffff", 0.55);
    for (var k = 0; k < 10 && contraste(light, "#181426") < 7; k++) light = mezcla(light, "#ffffff", 0.2);
    return { nombre: "Tu color", a: a, b: mezcla(a, "#ffffff", 0.18), c: mezcla(a, "#ffffff", 0.4), light: light, ink: ink };
  }
  function acento(p) { return p.accent === "propio" ? paletaPropia(p.custom) : (ACCENTS[p.accent] || ACCENTS.violeta); }

  // v2.18.34: la extensión (Plus) se viste igual que Miraru: se le cuenta aquí.
  var _compT = 0;
  function compartir(p) {
    clearTimeout(_compT);
    _compT = setTimeout(function () {
      try {
        var A = acento(p), S = SURFACES[p.surface] || SURFACES.noche;
        fetch("/api/apariencia", {method: "POST", headers: {"Content-Type": "application/json"},
          body: JSON.stringify({theme: S.modo, accent: p.accent, a: A.a, b: A.b, c: A.c, light: A.light, ink: A.ink,
                                fondo: {bg: S.bg, elev: S.elev, card: S.card, card2: S.card2, border: S.border, fg: S.fg, muted: S.muted}})})
          .catch(function () {});
      } catch (e) {}
    }, 400);
  }

  // ── Aplicar ───────────────────────────────────────────────────────────────
  function apply(p) {
    p = p || read();
    var root = document.documentElement;
    var A = acento(p);
    var S = SURFACES[p.surface] || SURFACES.noche;
    var isLight = S.modo === "light";

    root.setAttribute("data-theme", isLight ? "light" : "dark");
    root.setAttribute("data-surface", p.surface);
    root.setAttribute("data-density", p.density);
    root.setAttribute("data-radius", p.radius);
    root.setAttribute("data-covers", p.covers);
    root.setAttribute("data-text", p.text);
    root.setAttribute("data-glow", p.glow);
    root.setAttribute("data-motion", p.motion);

    var s = root.style;
    // Capas del tema (inline en :root: ganan a los tokens de cada plantilla)
    s.setProperty("--bg", S.bg);
    s.setProperty("--bg-elev", S.elev);
    s.setProperty("--card", S.card);
    s.setProperty("--card2", S.card2);
    s.setProperty("--border", S.border);
    s.setProperty("--border-soft", S.soft);
    s.setProperty("--fg", S.fg);
    s.setProperty("--muted", S.muted);
    s.setProperty("--header-a", isLight ? rgba(S.elev, 0.88) : rgba(S.card, 0.84));
    s.setProperty("--header-b", isLight ? rgba(S.bg, 0.94) : rgba(S.card2, 0.94));
    s.setProperty("--font-ui", (FONTS[p.font] || FONTS.inter).css);

    s.setProperty("--accent",  isLight ? A.ink : A.a);
    s.setProperty("--accent2", isLight ? A.a   : A.b);
    s.setProperty("--accent3", A.c);
    s.setProperty("--light",   isLight ? A.ink : A.light);
    s.setProperty("--glow",    rgba(A.b, isLight ? 0.16 : 0.32));
    s.setProperty("--ring",    "0 0 0 3px " + rgba(A.a, isLight ? 0.30 : 0.45));
    s.setProperty("--grad-accent",
      "linear-gradient(135deg," + A.a + " 0%," + A.b + " 50%," + A.c + " 100%)");
    s.setProperty("--grad-accent-soft",
      "linear-gradient(135deg," + rgba(A.a, 0.18) + "," + rgba(A.c, 0.10) + ")");
    s.setProperty("--shadow-accent", "0 10px 34px " + rgba(A.a, isLight ? 0.18 : 0.28));
    s.setProperty("--accent-rgb", hexToRgb(A.a).join(","));
    // Flecha de los <select> teñida con el acento
    var arrow = isLight ? A.ink : A.light;
    s.setProperty("--select-arrow",
      "url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='8' viewBox='0 0 12 8'%3E%3Cpath d='M1 1l5 5 5-5' stroke='" +
      encodeURIComponent(arrow) + "' stroke-width='1.5' fill='none' stroke-linecap='round'/%3E%3C/svg%3E\")");

    // theme-color del navegador / PWA
    var meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute("content", isLight ? S.elev : S.bg);
  }

  // Aplicar YA (evita el flash de tema incorrecto)
  apply();
  try { if (!sessionStorage.getItem("miraru_apariencia_ok")) { sessionStorage.setItem("miraru_apariencia_ok", "1"); compartir(read()); } } catch (e) {}

  // ── Panel de apariencia (v2.18.40: rediseñado, con vista previa en vivo) ─
  var CSS_PANEL =
    "#miraru-prefs{position:fixed;inset:0;z-index:var(--z-aviso,1100);background:rgba(4,2,10,.6);display:flex;align-items:center;justify-content:center;padding:16px;animation:mapFade .18s ease}" +
    "#miraru-prefs .map{background:var(--card);color:var(--fg);border:1px solid var(--border);border-radius:var(--r-lg,18px);width:100%;max-width:620px;max-height:90vh;display:flex;flex-direction:column;box-shadow:var(--shadow-lg);animation:mapPop .26s cubic-bezier(.16,1,.3,1)}" +
    "#miraru-prefs .map-h{display:flex;align-items:center;gap:10px;padding:18px 20px 12px}" +
    "#miraru-prefs .map-h h3{flex:1;margin:0;font-size:18px;font-weight:800;color:var(--fg)}" +
    "#miraru-prefs .map-x{background:none;border:0;color:var(--muted);font-size:22px;line-height:1;width:34px;height:34px;border-radius:10px;cursor:pointer}" +
    "#miraru-prefs .map-x:hover{background:var(--card2);color:var(--fg)}" +
    "#miraru-prefs .map-b{overflow-y:auto;padding:4px 20px 8px}" +
    "#miraru-prefs .map-f{display:flex;gap:8px;padding:12px 20px 18px;border-top:1px solid var(--border-soft)}" +
    "#miraru-prefs .map-sec{padding:14px 0;border-top:1px solid var(--border-soft)}" +
    "#miraru-prefs .map-sec:first-child{border-top:0;padding-top:4px}" +
    "#miraru-prefs .map-t{display:flex;align-items:baseline;gap:8px;margin:0 0 10px;font-size:14px;font-weight:700;color:var(--fg)}" +
    "#miraru-prefs .map-t small{font-size:12px;font-weight:500;color:var(--muted)}" +
    "#miraru-prefs .map-fila{display:grid;grid-template-columns:120px 1fr;gap:10px;align-items:center;margin-top:10px}" +
    "#miraru-prefs .map-fila>span{font-size:13px;color:var(--muted)}" +
    "#miraru-prefs .map-seg{display:flex;gap:4px;padding:3px;border-radius:12px;background:var(--card2);border:1px solid var(--border-soft)}" +
    "#miraru-prefs .map-seg button{flex:1;min-width:0;padding:8px 6px;border:0;border-radius:9px;background:none;color:var(--muted);font:inherit;font-size:12.5px;font-weight:600;cursor:pointer;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;transition:background .16s,color .16s}" +
    "#miraru-prefs .map-seg button:hover{color:var(--fg)}" +
    "#miraru-prefs .map-seg button[aria-pressed=true]{background:var(--card);color:var(--fg);box-shadow:0 1px 3px rgba(0,0,0,.22),inset 0 0 0 1px var(--border)}" +
    "#miraru-prefs .map-temas{display:grid;grid-template-columns:repeat(auto-fill,minmax(104px,1fr));gap:8px}" +
    "#miraru-prefs .map-tema{position:relative;padding:0;border:2px solid transparent;border-radius:12px;background:none;cursor:pointer;text-align:left;font:inherit;color:var(--fg)}" +
    "#miraru-prefs .map-tema .mt-v{display:block;height:58px;border-radius:9px;padding:8px;box-shadow:inset 0 0 0 1px rgba(127,127,127,.25)}" +
    "#miraru-prefs .map-tema .mt-c{display:block;height:100%;width:62%;border-radius:5px;padding:6px}" +
    "#miraru-prefs .map-tema .mt-l{display:block;height:5px;border-radius:3px;margin-bottom:5px}" +
    "#miraru-prefs .map-tema .mt-n{display:flex;align-items:center;gap:5px;padding:6px 2px 2px;font-size:12.5px;font-weight:600}" +
    "#miraru-prefs .map-tema[aria-pressed=true]{border-color:var(--accent2)}" +
    "#miraru-prefs .map-tema:hover .mt-v{box-shadow:inset 0 0 0 1px rgba(127,127,127,.5)}" +
    "#miraru-prefs .map-plus{font-size:10px;font-weight:700;padding:1px 6px;border-radius:99px;background:var(--grad-accent-soft);color:var(--light);border:1px solid rgba(var(--accent-rgb),.3)}" +
    "#miraru-prefs .map-acc{display:flex;flex-wrap:wrap;gap:8px}" +
    "#miraru-prefs .map-sw{position:relative;width:38px;height:38px;border-radius:50%;border:0;cursor:pointer;padding:0;box-shadow:0 0 0 2px var(--card),0 0 0 3px transparent;transition:box-shadow .16s,transform .16s}" +
    "#miraru-prefs .map-sw:hover{transform:translateY(-1px)}" +
    "#miraru-prefs .map-sw[aria-pressed=true]{box-shadow:0 0 0 2px var(--card),0 0 0 4px var(--fg)}" +
    "#miraru-prefs .map-sw .mk{position:absolute;top:-3px;right:-3px;width:16px;height:16px;border-radius:50%;background:var(--card);color:var(--fg);font-size:9px;display:grid;place-items:center;box-shadow:0 0 0 1px var(--border)}" +
    "#miraru-prefs .map-propio{display:flex;align-items:center;gap:10px;margin-top:12px;font-size:13px;color:var(--muted)}" +
    "#miraru-prefs .map-propio input[type=color]{width:38px;height:38px;border:1px solid var(--border);border-radius:10px;background:var(--card2);padding:3px;cursor:pointer}" +
    "#miraru-prefs .map-prev{display:flex;gap:12px;align-items:stretch;padding:12px;border-radius:var(--r-md,13px);background:var(--bg);border:1px solid var(--border-soft);margin-bottom:4px}" +
    "#miraru-prefs .mp-c{width:calc(var(--mp-w,92px));flex:none;border-radius:var(--r-md,13px);overflow:hidden;background:var(--card);border:1px solid var(--border)}" +
    "#miraru-prefs .mp-img{height:calc(var(--mp-w,92px)*1.35);background:var(--grad-accent)}" +
    "#miraru-prefs .mp-img.b{background:linear-gradient(160deg,var(--card2),rgba(var(--accent-rgb),.45))}" +
    "#miraru-prefs .mp-i{padding:7px 8px 9px;font-size:12px;font-weight:600;color:var(--fg)}" +
    "#miraru-prefs .mp-bar{height:4px;border-radius:2px;background:var(--border);margin-top:6px;overflow:hidden}" +
    "#miraru-prefs .mp-bar i{display:block;height:100%;width:62%;background:var(--grad-accent)}" +
    "#miraru-prefs .mp-txt{flex:1;min-width:0;display:flex;flex-direction:column;justify-content:center;gap:6px}" +
    "#miraru-prefs .mp-txt b{font-family:var(--font-display);font-size:16px;color:var(--fg)}" +
    "#miraru-prefs .mp-txt p{margin:0;font-size:13px;color:var(--muted);line-height:1.45}" +
    "#miraru-prefs .mp-btn{align-self:flex-start;padding:7px 14px;border-radius:var(--r-sm,9px);background:var(--grad-accent);color:#fff;font-size:12.5px;font-weight:700}" +
    "#miraru-prefs .map-boton{padding:10px 14px;border-radius:10px;border:1px solid var(--border);background:var(--card2);color:var(--fg);font:inherit;font-size:13px;font-weight:600;cursor:pointer}" +
    "#miraru-prefs .map-boton.pri{margin-left:auto;background:var(--grad-accent);color:#fff;border-color:transparent}" +
    "#miraru-prefs .map-nota{font-size:12px;color:var(--muted);margin:10px 0 0}" +
    "@keyframes mapFade{from{opacity:0}to{opacity:1}}@keyframes mapPop{from{opacity:0;transform:translateY(8px) scale(.98)}to{opacity:1;transform:none}}" +
    "@media (max-width:560px){#miraru-prefs{padding:0;align-items:flex-end}#miraru-prefs .map{max-height:94vh;border-radius:18px 18px 0 0}" +
    "#miraru-prefs .map-fila{grid-template-columns:1fr;gap:6px}#miraru-prefs .map-prev .mp-c.b2{display:none}}" +
    "@media (prefers-reduced-motion:reduce){#miraru-prefs,#miraru-prefs .map{animation:none}}" +
    "[data-motion=reducido] #miraru-prefs,[data-motion=reducido] #miraru-prefs .map{animation:none}";

  function el(tag, cls, txt) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (txt != null) e.textContent = txt;
    return e;
  }

  function seg(label, valor, opciones, onPick) {
    var fila = el("div", "map-fila");
    fila.appendChild(el("span", "", label));
    var row = el("div", "map-seg");
    row.setAttribute("role", "group");
    row.setAttribute("aria-label", label);
    opciones.forEach(function (o) {
      var b = el("button", "", o.label);
      b.type = "button";
      b.title = o.label;
      b.setAttribute("aria-pressed", o.v === valor ? "true" : "false");
      b.addEventListener("click", function () { onPick(o.v); });
      row.appendChild(b);
    });
    fila.appendChild(row);
    return fila;
  }

  function seccion(titulo, nota) {
    var s = el("section", "map-sec");
    var t = el("h4", "map-t", titulo);
    if (nota) t.appendChild(el("small", "", nota));
    s.appendChild(t);
    return s;
  }

  function insignia() { return el("span", "map-plus", "Plus"); }

  function irAPlus() {
    close();
    if (window.MiraruPlus) window.MiraruPlus.abrir("temas");
  }

  var _p = null;   // preferencias mientras el panel está abierto

  function pintar(cuerpo) {
    var p = _p, plus = esPlus();
    var scroll = cuerpo.scrollTop;
    cuerpo.textContent = "";
    function cambia(k, v) { p[k] = v; write(p); apply(p); _p = read(); pintar(cuerpo); }

    // Vista previa en vivo: dos portadas, un título y un botón con tus ajustes.
    var prev = el("div", "map-prev");
    prev.setAttribute("aria-hidden", "true");
    prev.style.setProperty("--mp-w", {pequenas: "76px", medianas: "92px", grandes: "112px"}[p.covers]);
    [["mp-c", "mp-img", "Frieren"], ["mp-c b2", "mp-img b", "Dandadan"]].forEach(function (c) {
      var card = el("div", c[0]);
      var inf = el("div", "mp-i");
      inf.appendChild(el("span", "", c[2])).setAttribute("data-no-i18n", "");
      var bar = el("div", "mp-bar"); bar.appendChild(el("i", ""));
      inf.appendChild(bar);
      card.appendChild(el("div", c[1])); card.appendChild(inf);
      prev.appendChild(card);
    });
    var txt = el("div", "mp-txt");
    txt.appendChild(el("b", "", "Así se verá Miraru"));
    txt.appendChild(el("p", "", "Los cambios se aplican al momento en todas las pantallas."));
    txt.appendChild(el("span", "mp-btn", "Seguir viendo"));
    prev.appendChild(txt);
    cuerpo.appendChild(prev);

    // Tema
    var sT = seccion("Tema");
    var temas = el("div", "map-temas");
    Object.keys(SURFACES).forEach(function (k) {
      var S = SURFACES[k], A = acento(p), bloq = S.plus && !plus;
      var b = el("button", "map-tema");
      b.type = "button";
      b.setAttribute("aria-pressed", k === p.surface ? "true" : "false");
      b.title = S.nombre;
      var v = el("span", "mt-v"); v.style.background = S.bg;
      var c = el("span", "mt-c"); c.style.background = S.card; c.style.boxShadow = "inset 0 0 0 1px " + S.border;
      var l1 = el("span", "mt-l"); l1.style.background = S.fg; l1.style.width = "80%";
      var l2 = el("span", "mt-l"); l2.style.background = S.muted; l2.style.width = "55%";
      var l3 = el("span", "mt-l"); l3.style.background = S.modo === "light" ? A.ink : A.a; l3.style.width = "40%";
      c.appendChild(l1); c.appendChild(l2); c.appendChild(l3); v.appendChild(c);
      var n = el("span", "mt-n", S.nombre);
      if (S.plus) n.appendChild(insignia());
      b.appendChild(v); b.appendChild(n);
      b.addEventListener("click", function () { if (bloq) return irAPlus(); cambia("surface", k); });
      temas.appendChild(b);
    });
    sT.appendChild(temas);
    cuerpo.appendChild(sT);

    // Acento
    var sA = seccion("Color de acento", p.accent === "propio" ? "Tu color" : (ACCENTS[p.accent] || {}).nombre);
    var acc = el("div", "map-acc");
    Object.keys(ACCENTS).forEach(function (k) {
      var A = ACCENTS[k], bloq = A.plus && !plus;
      var b = el("button", "map-sw");
      b.type = "button";
      b.title = A.nombre;
      b.setAttribute("aria-label", b.title);
      b.setAttribute("aria-pressed", k === p.accent ? "true" : "false");
      b.style.background = "linear-gradient(135deg," + A.a + "," + A.c + ")";
      if (A.plus) b.appendChild(el("span", "mk", bloq ? "🔒" : "✦"));
      b.addEventListener("click", function () { if (bloq) return irAPlus(); cambia("accent", k); });
      acc.appendChild(b);
    });
    sA.appendChild(acc);
    var propio = el("label", "map-propio");
    var inp = document.createElement("input");
    inp.type = "color";
    inp.value = p.custom;
    inp.setAttribute("aria-label", "Elige tu propio color");
    if (!plus) {
      inp.addEventListener("click", function (e) { e.preventDefault(); irAPlus(); });
    } else {
      inp.addEventListener("input", function () { p.custom = inp.value; p.accent = "propio"; write(p); apply(p); });
      inp.addEventListener("change", function () { cambia("custom", inp.value); });
    }
    propio.appendChild(inp);
    propio.appendChild(el("span", "", "Elige tu propio color"));
    if (!plus) propio.appendChild(insignia());
    sA.appendChild(propio);
    cuerpo.appendChild(sA);

    // Texto
    var sX = seccion("Texto");
    sX.appendChild(seg("Tamaño", p.text, [
      { v: "pequeno", label: "Pequeño" }, { v: "normal", label: "Normal" },
      { v: "grande", label: "Grande" }, { v: "enorme", label: "Muy grande" }
    ], function (v) { cambia("text", v); }));
    var fFila = seg("Tipo de letra", p.font, Object.keys(FONTS).map(function (k) {
      return { v: k, label: FONTS[k].nombre };
    }), function (v) { if (FONTS[v].plus && !plus) return irAPlus(); cambia("font", v); });
    if (!plus) fFila.firstChild.appendChild(document.createTextNode(" ")), fFila.firstChild.appendChild(insignia());
    sX.appendChild(fFila);
    cuerpo.appendChild(sX);

    // Diseño
    var sD = seccion("Diseño");
    sD.appendChild(seg("Densidad", p.density, [
      { v: "compacto", label: "Compacta" }, { v: "comodo", label: "Cómoda" }, { v: "amplio", label: "Amplia" }
    ], function (v) { cambia("density", v); }));
    sD.appendChild(seg("Portadas", p.covers, [
      { v: "pequenas", label: "Pequeñas" }, { v: "medianas", label: "Medianas" }, { v: "grandes", label: "Grandes" }
    ], function (v) { cambia("covers", v); }));
    sD.appendChild(seg("Esquinas", p.radius, [
      { v: "recto", label: "Rectas" }, { v: "medio", label: "Medias" }, { v: "suave", label: "Suaves" }
    ], function (v) { cambia("radius", v); }));
    cuerpo.appendChild(sD);

    // Efectos
    var sE = seccion("Efectos");
    sE.appendChild(seg("Fondo ambiental", p.glow, [
      { v: "on", label: "Con brillo" }, { v: "off", label: "Plano" }
    ], function (v) { cambia("glow", v); }));
    sE.appendChild(seg("Animaciones", p.motion, [
      { v: "full", label: "Completas" }, { v: "reducido", label: "Reducidas" }
    ], function (v) { cambia("motion", v); }));
    if (!plus) sE.appendChild(el("p", "map-nota", "Con Miraru Plus: 5 temas más, 6 acentos, tu propio color y dos tipos de letra."));
    cuerpo.appendChild(sE);

    cuerpo.scrollTop = scroll;
  }

  function open() {
    if (document.getElementById("miraru-prefs")) return close();
    if (!document.getElementById("miraru-prefs-css")) {
      var st = document.createElement("style");
      st.id = "miraru-prefs-css";
      st.textContent = CSS_PANEL;
      document.head.appendChild(st);
    }
    _p = read();
    var bg = el("div", "");
    bg.id = "miraru-prefs";
    bg.addEventListener("click", function (e) { if (e.target === bg) close(); });
    var box = el("div", "map");
    box.setAttribute("role", "dialog");
    box.setAttribute("aria-modal", "true");
    box.setAttribute("aria-labelledby", "map-titulo");
    var head = el("div", "map-h");
    var h = el("h3", "", "Apariencia");
    h.id = "map-titulo";
    head.appendChild(h);
    var x = el("button", "map-x", "×");
    x.type = "button";
    x.setAttribute("aria-label", "Cerrar");
    x.addEventListener("click", close);
    head.appendChild(x);
    var cuerpo = el("div", "map-b");
    var pie = el("div", "map-f");
    var reset = el("button", "map-boton", "Restablecer");
    reset.type = "button";
    var _resetT = 0;
    // Doble clic para confirmar (nada de confirm()): el primero avisa.
    reset.addEventListener("click", function () {
      if (!_resetT) {
        reset.textContent = "Pulsa otra vez para restablecer";
        _resetT = setTimeout(function () { _resetT = 0; reset.textContent = "Restablecer"; }, 3000);
        return;
      }
      clearTimeout(_resetT); _resetT = 0; reset.textContent = "Restablecer";
      var limpio = {};
      for (var k in DEFAULTS) limpio[k] = DEFAULTS[k];
      write(limpio); apply(limpio); _p = read(); pintar(cuerpo);
    });
    var listo = el("button", "map-boton pri", "Listo");
    listo.type = "button";
    listo.addEventListener("click", close);
    pie.appendChild(reset); pie.appendChild(listo);
    box.appendChild(head); box.appendChild(cuerpo); box.appendChild(pie);
    bg.appendChild(box);
    document.body.appendChild(bg);
    pintar(cuerpo);
    document.addEventListener("keydown", esc);
    box.tabIndex = -1;
    box.style.outline = "none";
    setTimeout(function () { try { box.focus(); } catch (e) {} }, 0);
  }

  function esc(e) { if (e.key === "Escape") close(); }

  function close() {
    var n = document.getElementById("miraru-prefs");
    if (n) n.remove();
    _p = null;
    document.removeEventListener("keydown", esc);
  }

  window.MiraruTheme = {
    open: open,
    close: close,
    apply: apply,
    get: read,
    set: function (patch) {
      var p = read();
      for (var k in (patch || {})) p[k] = patch[k];
      if (patch && patch.theme && !patch.surface) p.surface = patch.theme === "light" ? (p.lastLight || "claro") : (p.lastDark || "noche");
      write(p); apply(p);
    },
    accents: ACCENTS,
    surfaces: SURFACES,
    contraste: contraste,
    paletaPropia: paletaPropia
  };

  // Alternar tema rápido (lo usan los botones 🌙/☀️ existentes): recuerda el
  // último tema claro y el último oscuro que elegiste.
  window.miraruToggleTheme = function () {
    var p = read();
    if (SURFACES[p.surface].modo === "light") { p.lastLight = p.surface; p.surface = p.lastDark || "noche"; }
    else { p.lastDark = p.surface; p.surface = p.lastLight || "claro"; }
    if (SURFACES[p.surface].plus && !esPlus()) p.surface = SURFACES[p.surface].modo === "light" ? "claro" : "noche";
    p.theme = SURFACES[p.surface].modo;
    write(p); apply(p);
    return p.theme;
  };

  // ── Portadas sin roturas ──────────────────────────────────────────────────
  // `img.src = ""` NO deja la imagen vacía: la cadena vacía se resuelve contra
  // la URL actual, así que el navegador se descarga LA PROPIA PÁGINA como si
  // fuese una imagen (petición inútil de decenas de KB) y pinta el icono de
  // imagen rota. Pasaba en todas las cuadrículas de la app cada vez que un
  // anime no traía portada — y con AniList caído, eso era siempre.
  // Vive aquí porque customize.js es el único script cargado en las 10 páginas.
  var SIN_PORTADA =
    "data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 2 3'>" +
    "<rect fill='%231a1a24' width='2' height='3'/></svg>";

  window.miraruPortada = function (img, url) {
    if (!img) return img;
    img.referrerPolicy = "no-referrer";
    // Usar resolución media para rendimiento (230px vs 460px, ~75% menos bytes)
    var thumb = url ? url.replace('/cover/large/', '/cover/medium/') : '';
    img.src = thumb || SIN_PORTADA;
    if (!img.alt) img.alt = "";
    img.loading = "lazy";
    img.onerror = function () { img.onerror = null; img.src = SIN_PORTADA; };
    return img;
  };
  window.MIRARU_SIN_PORTADA = SIN_PORTADA;

  // ── Barra flotante: apariencia + redes del autor ──────────────────────────
  // Una sola barra en todas las páginas (antes cada plantilla llevaba sus
  // propios botones de X e Instagram y la de inicio un 🎨 en la cabecera).
  // v2.17.3: animes en emisión (mismas reglas que emision.py en el servidor).
  // tope = hasta qué episodio se puede ver hoy; alDia = visto todo lo emitido;
  // puedeCompletar = solo si ya terminó o has visto todos los previstos.
  window.miraruEmision = function (a) {
    a = a || {};
    var vistos = +a.episodios_vistos || 0;
    var caps = String(a.capitulos || "").trim();
    var total = /^\d+$/.test(caps) ? +caps : 0;
    var manga = (a.tipo || "anime") === "manga";
    var enEmision = !manga && /emisi|releasing|airing/i.test(a.estado_anime || "");
    var emitidos = 0;
    if (enEmision && +a.eps_emitidos > 0) emitidos = Math.max(+a.eps_emitidos, vistos);   // visto = ya ha salido
    else if (enEmision && /^\d+\+$/.test(caps)) emitidos = parseInt(caps, 10);
    var tope = emitidos || total;
    // v2.18.32: lo que aún no se ha estrenado no se puede dar por visto
    var sinEstrenar = !manga && /^(sin estrenar|pr[oó]ximamente|not.?yet|upcoming)/i.test(String(a.estado_anime || "").trim());
    return {vistos: vistos, total: total, emitidos: emitidos, enEmision: enEmision, tope: tope, sinEstrenar: sinEstrenar,
            alDia: tope > 0 && vistos >= tope,
            puedeCompletar: !sinEstrenar && (!enEmision || (total > 0 && vistos >= total))};
  };

  // v2.17.2: Ko-fi (apoyar Miraru). Primero de la fila y también en el móvil.
  var KOFI = "https://ko-fi.com/miraru";
  window.MIRARU_KOFI = KOFI;
  var REDES = [
    {id: "kofi", t: "Apoya Miraru en Ko-fi", url: KOFI, bg: "#ff5e5b", siempre: true,
     svg: '<path d="M3 7h13.5a4 4 0 0 1 0 8H16a6 6 0 0 1-6 5H8a5 5 0 0 1-5-5V7zm13 2v4h.5a2 2 0 0 0 0-4H16zM9.6 15.6l3-2.9a1.7 1.7 0 0 0-2.4-2.4l-.6.6-.6-.6a1.7 1.7 0 0 0-2.4 2.4l3 2.9z"/>'},
    {id: "gh", t: "GitHub de Miraru", url: "https://github.com/lucasusamentiaga/Miraru", bg: "#24292f",
     svg: '<path d="M12 .5a11.5 11.5 0 0 0-3.64 22.41c.58.1.79-.25.79-.56v-2c-3.2.7-3.88-1.37-3.88-1.37-.52-1.33-1.28-1.69-1.28-1.69-1.04-.71.08-.7.08-.7 1.15.08 1.76 1.19 1.76 1.19 1.03 1.76 2.69 1.25 3.35.96.1-.75.4-1.25.73-1.54-2.55-.29-5.24-1.28-5.24-5.68 0-1.26.45-2.28 1.19-3.09-.12-.29-.52-1.46.11-3.05 0 0 .97-.31 3.17 1.18a11 11 0 0 1 5.77 0c2.2-1.49 3.17-1.18 3.17-1.18.63 1.59.23 2.76.11 3.05.74.81 1.19 1.83 1.19 3.09 0 4.41-2.69 5.39-5.25 5.67.41.36.78 1.06.78 2.14v3.17c0 .31.21.67.8.56A11.5 11.5 0 0 0 12 .5z"/>'},
    {id: "ig", t: "@lucasuazz_ en Instagram", url: "https://www.instagram.com/lucasuazz_/",
     bg: "linear-gradient(135deg,#f09433,#e6683c,#dc2743,#cc2366,#bc1888)",
     svg: '<path d="M12 2.16c3.2 0 3.58.01 4.85.07 3.25.15 4.77 1.69 4.92 4.92.06 1.27.07 1.65.07 4.85s-.01 3.58-.07 4.85c-.15 3.23-1.66 4.77-4.92 4.92-1.27.06-1.64.07-4.85.07s-3.58-.01-4.85-.07c-3.26-.15-4.77-1.7-4.92-4.92-.06-1.27-.07-1.64-.07-4.85s.01-3.58.07-4.85C2.38 3.92 3.9 2.38 7.15 2.23 8.42 2.17 8.8 2.16 12 2.16zM12 0C8.74 0 8.33.01 7.05.07 2.7.27.27 2.69.07 7.05.01 8.33 0 8.74 0 12s.01 3.67.07 4.95c.2 4.36 2.62 6.78 6.98 6.98 1.28.06 1.69.07 4.95.07s3.67-.01 4.95-.07c4.35-.2 6.78-2.62 6.98-6.98.06-1.28.07-1.69.07-4.95s-.01-3.67-.07-4.95c-.2-4.35-2.62-6.78-6.98-6.98C15.67.01 15.26 0 12 0zm0 5.84a6.16 6.16 0 1 0 0 12.32 6.16 6.16 0 0 0 0-12.32zM12 16a4 4 0 1 1 0-8 4 4 0 0 1 0 8zm6.4-11.85a1.44 1.44 0 1 0 0 2.88 1.44 1.44 0 0 0 0-2.88z"/>'},
    {id: "x", t: "@T0ff3_x en X", url: "https://x.com/T0ff3_x", bg: "#000",
     svg: '<path d="M18.24 2.25h3.31l-7.23 8.26 8.5 11.24H16.17l-4.71-6.23-5.4 6.23H2.75l7.73-8.84L1.25 2.25H8.08l4.25 5.62zm-1.16 17.52h1.83L7.08 4.13H5.12z"/>'}
  ];

  function injectDock() {
    if (document.getElementById("miraru-dock")) return;
    var css = document.createElement("style");
    css.textContent =
      "#miraru-dock{position:fixed;right:20px;bottom:20px;z-index:60;display:flex;gap:8px;align-items:center}" +
      "#miraru-dock .md-b{width:40px;height:40px;border-radius:50%;display:grid;place-items:center;color:#fff;" +
      "border:1px solid rgba(255,255,255,.08);cursor:pointer;text-decoration:none;opacity:.88;font-size:17px;" +
      "box-shadow:0 2px 10px rgba(0,0,0,.35);transition:transform .25s cubic-bezier(.16,1,.3,1),opacity .2s}" +
      "#miraru-dock .md-b:hover,#miraru-dock .md-b:focus-visible{transform:translateY(-3px);opacity:1}" +
      "#miraru-dock .md-b svg{width:17px;height:17px;fill:currentColor}" +
      "#miraru-dock .md-ap{background:var(--card,#181426);color:var(--fg,#edecf4);border-color:var(--border,#2b2542)}" +
      // v2.18.48: «Arriba del todo», más grande y con el color de acento; sale pasada la mitad.
      "#miraru-dock .md-arriba{width:52px;height:52px;margin-right:4px;background:var(--accent,#e11d48);border-color:transparent;opacity:1;" +
      "box-shadow:0 6px 22px rgba(var(--accent-rgb,225,29,72),.5);transform:scale(.4);visibility:hidden;pointer-events:none;" +
      "transition:transform .35s cubic-bezier(.16,1,.3,1),visibility 0s .35s,box-shadow .2s}" +
      "#miraru-dock .md-arriba svg{width:24px;height:24px;fill:none;stroke:currentColor;stroke-width:2.6;stroke-linecap:round;stroke-linejoin:round}" +
      "#miraru-dock .md-arriba.on{transform:scale(1);visibility:visible;pointer-events:auto;transition:transform .35s cubic-bezier(.16,1,.3,1),visibility 0s,box-shadow .2s}" +
      "#miraru-dock .md-arriba.on:hover,#miraru-dock .md-arriba.on:focus-visible{transform:translateY(-3px) scale(1.04);box-shadow:0 10px 28px rgba(var(--accent-rgb,225,29,72),.65)}" +
      "#miraru-dock .md-arriba:not(.on){width:0;margin-right:0;border-width:0}" +
      "@media (max-width:640px){#miraru-dock .md-red{display:none}#miraru-dock{right:14px;bottom:14px}}" +
      "@media (prefers-reduced-motion:reduce){#miraru-dock .md-b,#miraru-dock .md-arriba,#miraru-dock .md-arriba.on{transition:none}}" +
      // v2.17.10: hueco al final de la página para que la barra no tape lo último
      // (p. ej. el «+ Añadir» de la última portada). El menú de inicio no se desplaza.
      (location.pathname === "/" || location.pathname === "/m" ? "" :
        "body::after{content:'';display:block;height:76px;pointer-events:none}");
    document.head.appendChild(css);
    var d = document.createElement("div");
    d.id = "miraru-dock";
    if (location.pathname !== "/" && location.pathname !== "/m") {
      var up = document.createElement("button");
      up.type = "button";
      up.className = "md-b md-arriba";
      up.id = "miraru-arriba";
      up.title = "Volver arriba del todo";
      up.setAttribute("aria-label", "Volver arriba del todo");
      up.tabIndex = -1;
      up.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 19V6M6 11.5l6-6 6 6"/></svg>';
      up.addEventListener("click", function () {
        var quieto = document.documentElement.getAttribute("data-motion") === "reducido" ||
                     (window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches);
        window.scrollTo({top: 0, behavior: quieto ? "auto" : "smooth"});
      });
      var mirar = function () {
        var alto = document.documentElement.scrollHeight - window.innerHeight;
        var on = alto > window.innerHeight * 0.6 && window.scrollY > alto / 2;
        if (on !== up.classList.contains("on")) {
          up.classList.toggle("on", on);
          up.tabIndex = on ? 0 : -1;
        }
      };
      window.addEventListener("scroll", mirar, {passive: true});
      window.addEventListener("resize", mirar, {passive: true});
      setTimeout(mirar, 300);
      d.appendChild(up);
    }
    var ap = document.createElement("button");
    ap.type = "button";
    ap.className = "md-b md-ap";
    ap.id = "miraru-fab";
    ap.title = "Apariencia (tema, color, densidad)";
    ap.setAttribute("aria-label", "Apariencia");
    ap.textContent = "🎨";
    ap.addEventListener("click", open);
    // v2.16: en la app, «?» repite el recorrido guiado cuando quieras.
    // v2.18.9: en todas las pantallas con recorrido; abre la elección rápido / completo.
    if (/^\/(app|manga|stats|novedades|calendario|recomendaciones|peliculas)\/?$/.test(location.pathname)) {
      var ay = document.createElement("button");
      ay.type = "button";
      ay.className = "md-b md-ap";
      ay.id = "miraru-ayuda";
      ay.title = "Recorrido por la app";
      ay.setAttribute("aria-label", "Recorrido por la app");
      ay.textContent = "?";
      ay.style.fontWeight = "800";
      ay.addEventListener("click", function () {
        if (window.miraruTour) { (window.miraruTour.elegir || window.miraruTour.empezar)(true); return; }
        // Sin el recorrido cargado (no debería pasar): a la lista, que lo tiene.
        location.href = "/app#recorrido";
      });
      d.appendChild(ay);
    }
    d.appendChild(ap);
    REDES.forEach(function (r) {
      var a = document.createElement("a");
      a.className = "md-b" + (r.siempre ? "" : " md-red");
      a.id = r.id + "-btn";
      a.href = r.url; a.target = "_blank"; a.rel = "noopener";
      a.title = r.t; a.setAttribute("aria-label", r.t);
      a.style.background = r.bg;
      a.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true">' + r.svg + "</svg>";
      d.appendChild(a);
    });
    document.body.appendChild(d);
  }

  // ── Sin menú del botón derecho ────────────────────────────────────────────
  // Miraru es una app: el menú del navegador («Inspeccionar», «Ver código»…)
  // no pinta nada. Se deja donde sí hace falta: campos de texto (pegar) y
  // cuando hay texto seleccionado (copiar).
  document.addEventListener("contextmenu", function (e) {
    var t = e.target;
    if (t && t.closest && t.closest("input, textarea, [contenteditable=''], [contenteditable='true']")) return;
    var sel = window.getSelection && window.getSelection();
    if (sel && String(sel).trim()) return;
    e.preventDefault();
  });

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", injectDock);
  } else {
    injectDock();
  }

  // ── Miraru Plus (v2.18): la ventana de Plus en todas las páginas ─────────
  // Si cambia (compra, caduca), el tema se vuelve a aplicar: un tema exclusivo
  // aparece al comprar Plus y se quita si deja de estar activo.
  window.addEventListener("miraru-plus", function () { apply(); });
  if (!window.MiraruPlus && !document.querySelector('script[src^="/static/plus.js"]')) {
    var sp = document.createElement("script");
    sp.src = "/static/plus.js";
    sp.defer = true;
    document.head.appendChild(sp);
  }
})();
