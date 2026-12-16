/* Miraru — recorrido guiado para quien abre la app por primera vez (v2.16).
   Un foco (todo oscuro menos la pieza que se explica) viaja por la pantalla
   y una tarjeta cuenta para qué sirve cada cosa. Se puede saltar, ir atrás y
   repetir cuando se quiera (botón «?» abajo a la derecha, Ctrl+K o /app#recorrido). */
(function () {
  'use strict';
  if (window.miraruTour) return;

  // sel: un selector o varios (el foco abarca todos los que se vean).
  // txt puede ser una función: el texto se adapta a lo que ya tienes.
  // si: condición extra para enseñar el paso.
  // v2.16.3: recorrido renovado — se adapta a tu lista (vacía o no), enseña
  // lo nuevo (carpetas con temporadas reales, IMDb, avisos, anime/manga) y
  // termina con algo que hacer, no con un «listo».
  // ANIMES y FRANQUICIAS son `let` de la página: no cuelgan de window.
  function nAnimes() { try { return ANIMES.length; } catch (_) { return 0; } }  // eslint-disable-line no-undef
  function nCarpetas() {
    try { return FRANQUICIAS.filter(function (f) { return f.count > 1; }).length; } catch (_) { return 0; }  // eslint-disable-line no-undef
  }

  // Para enseñar una tarjeta sin bajar hasta el final de la lista: se abre un
  // momento la primera carpeta (y se cierra al pasar de paso).
  var carpetaAbierta = null;
  function enPantalla(n) { var r = n.getBoundingClientRect(); return r.top >= 70 && r.bottom <= innerHeight - 20; }
  function abrirPrimeraCarpeta() {
    var ya = [].slice.call(document.querySelectorAll('#lista .ac')).some(function (n) { return visible(n) && enPantalla(n); });
    if (ya) return;
    var g = document.querySelector('#lista .fq-group');
    var grid = g && g.querySelector('.fq-grid.collapsed');
    if (!grid) return;
    if (grid._llenar) grid._llenar();
    grid.classList.remove('collapsed');
    carpetaAbierta = grid;
  }
  function cerrarCarpeta() {
    if (carpetaAbierta) { carpetaAbierta.classList.add('collapsed'); carpetaAbierta = null; }
  }

  var PASOS = [
    {sel: null, ico: '👋', tit: '¡Bienvenido a Miraru!',
     txt: function () {
       return nAnimes()
         ? ['Ya tienes ' + nAnimes() + ' títulos aquí.', 'Te enseño en un minuto dónde está cada cosa.']
         : 'Tu lista de anime, en tu PC y sin cuentas. Te enseño lo importante en un minuto.';
     }, nota: 'Usa ← y → para moverte y Esc para salir.'},
    {sel: '#inp-nombre', ico: '🔎', tit: 'Añade un anime',
     txt: 'Escribe el nombre (o pega un enlace) y pulsa «+ Añadir». Si tiene más temporadas, te ofrece añadir la saga entera de una vez.'},
    {sel: '#nav-manga', ico: '📖', tit: 'El manga, en su apartado',
     txt: 'Pulsa «Manga» para ver y añadir tus mangas. Van aparte del anime, con sus capítulos leídos.'},
    {sel: '#lista .fq-header', ico: '📁', tit: 'Cada saga, en su carpeta',
     txt: function () {
       return (nCarpetas() > 1 ? ['Tienes ' + nCarpetas() + ' sagas agrupadas.'] : []).concat(
         ['Las etiquetas dicen la temporada de verdad (T1, T3 P2, Final, OVA) y su color, cómo vas. Con 🧭 ves en qué orden verla y con ✓ la marcas entera.']);
     }},
    {sel: '#lista .ac', ico: '🃏', tit: 'Cada anime', antes: abrirPrimeraCarpeta, despues: cerrarCarpeta,
     txt: 'Pulsa la portada para ver su ficha (nota del 1 al 10, veces que lo has visto, dónde verlo) o «+1» para apuntar un episodio.', lado: 'lado'},
    {sel: '#continuar-wrap', ico: '▶️', tit: 'Continuar viendo',
     txt: 'Lo que tienes a medias, con el siguiente episodio a un clic.'},
    {sel: '#tb2', ico: '🎛️', tit: 'Busca, filtra y ordena',
     txt: 'Encuentra algo en tu lista, filtra por estado, ordena como quieras o pulsa «¿Qué veo?» si no te decides.'},
    {sel: '.header-nav', ico: '🧭', tit: 'Las otras pantallas',
     txt: 'Estadísticas (con tu nivel, tus logros y «Mi año en anime»), estrenos y noticias, calendario, recomendaciones y «Series y pelis» para lo que no es anime.'},
    {sel: '#btn-notif-perm', ico: '🔔', tit: 'Que no se te escape un episodio',
     txt: 'Activa los avisos y Miraru te dice cuándo sale un episodio nuevo de lo que estás viendo. El número rojo son los que tienes por ver.'},
    {sel: '#btn-mas', ico: '⋯', tit: 'Todo lo demás, en «Más»',
     txt: 'Importar (también tu historial de Netflix), sincronizar con AniList y Trakt, la extensión del navegador (con Discord), la copia en la nube, los avisos en el móvil, el tema y los ajustes viven aquí.'},
    {sel: ['#miraru-ayuda', '#miraru-fab'], ico: '🎨', tit: 'Hazla tuya',
     txt: 'Con 🎨 cambias el color, el tema y la densidad. Con «?» repites este recorrido cuando quieras.', lado: 'arriba'},
    {sel: null, ico: '🎉', tit: '¡Listo!', fin: true,
     txt: function () {
       return nAnimes() ? '¿Qué quieres hacer ahora?' : 'Empieza añadiendo un anime que estés viendo.';
     }}
  ];

  // ── v2.18.9: recorrido completo, pantalla a pantalla ──────────────────────
  // El «?» deja elegir: el rápido de siempre (tu lista, un minuto) o el
  // completo, que va por cada pantalla de Miraru. Entre pantallas se recuerda
  // por dónde vas (sessionStorage), así que se puede saltar en cualquier momento.
  var CLAVE_EXT = 'miraru_tour_ext';
  var PANTALLAS = [
    {ruta: '/app', nombre: 'Tu lista', ico: '📚'},
    {ruta: '/manga', nombre: 'Manga', ico: '📖'},
    {ruta: '/stats', nombre: 'Estadísticas', ico: '📊'},
    {ruta: '/novedades', nombre: 'Novedades', ico: '🎬'},
    {ruta: '/calendario', nombre: 'Calendario', ico: '📅'},
    {ruta: '/recomendaciones', nombre: 'Recomendados', ico: '💡'},
    {ruta: '/peliculas', nombre: 'Series y pelis', ico: '🎞️'}
  ];
  var EXT = {
    '/app': [
      {sel: '#inp-nombre', ico: '🔎', tit: 'Añade un anime',
       txt: 'Escribe el nombre o pega el enlace de la página donde lo ves. Mientras escribes salen resultados; con ↑ ↓ te mueves y Enter abre todas las opciones. Si tiene más temporadas, puedes añadir la saga entera.'},
      {sel: '#lista .fq-header', ico: '📁', tit: 'Cada saga, en su carpeta',
       txt: 'Las temporadas de un mismo anime van juntas y las nuevas entran solas. Las etiquetas dicen la temporada real (T1, T3 P2, Final, OVA). Con 🧭 ves en qué orden verla y con ✓ la marcas entera de un clic (y se puede deshacer).'},
      {sel: '#lista .ac', ico: '🃏', tit: 'Cada anime', antes: abrirPrimeraCarpeta, despues: cerrarCarpeta, lado: 'lado',
       txt: 'Pulsa la portada para ver su ficha y editarlo: estado, nota del 1 al 10, veces que lo has visto, fechas, notas y «Notificar nuevos eps». Con «+1» apuntas un episodio.'},
      {sel: '#continuar-wrap', ico: '▶️', tit: 'Continuar viendo',
       txt: 'Lo que tienes a medias, ordenado por lo último que viste, con el siguiente episodio a un clic.'},
      {sel: '#tb2', ico: '🎛️', tit: 'Filtra y ordena tu lista',
       txt: 'Busca dentro de tu lista, filtra por estado o por tus listas, ordena como quieras, cambia entre tarjetas y tabla, selecciona varios a la vez o pulsa «¿Qué veo?» si no te decides.'},
      {sel: '#btn-notif-perm', ico: '🔔', tit: 'Avisos',
       txt: 'Ábrelo para ver qué episodios ya puedes ver, cuándo sale el siguiente y de qué animes te avisa. Desde ahí enciendes los avisos en el escritorio.'},
      {sel: '#btn-mas', ico: '⋯', tit: 'Más',
       txt: 'Importar tu lista de AniList, MyAnimeList o tu historial de Netflix; sincronizar con AniList, AnimeAV1 y Trakt; la extensión para el navegador (apunta solo lo que ves y lo enseña en Discord); la copia en la nube; Miraru en el móvil; Miraru Plus y los ajustes.'}
    ],
    '/manga': [
      {sel: '#inp-nombre', ico: '📖', tit: 'Tu manga, aparte',
       txt: 'Funciona igual que el anime: busca un manga y añádelo. Aquí se cuentan capítulos y volúmenes leídos, y no se mezclan con tus horas de anime.'}
    ],
    '/stats': [
      {sel: '.st-tabs', ico: '🗂️', tit: 'Cuatro apartados',
       txt: 'Anime, manga, series y pelis por separado, y «Total» con todo junto: tus horas repartidas y lo mejor de todo.'},
      {sel: '#kpis', ico: '📈', tit: 'Tus números',
       txt: 'Episodios y horas vistas, títulos vistos (una saga cuenta como uno), tu nota media y tu género favorito. Pulsa «Títulos vistos», «Completados» o «Viendo ahora» para ver la lista.'},
      {sel: '.wrap-abrir', ico: '✨', tit: 'Mi año en anime',
       txt: 'Tu resumen del año: el anime que más viste, tus meses fuertes y tus rachas. Se descarga como imagen, también en formato para stories.'},
      {sel: '#heatmap', ico: '🟩', tit: 'Tu actividad',
       txt: 'Cada cuadrito es un día: cuanto más intenso, más episodios viste. Debajo, tu racha actual y la mejor.'},
      {sel: '#gami-section', ico: '🏅', tit: 'Nivel y logros',
       txt: 'Ver anime te da experiencia: subes de nivel y desbloqueas logros.'},
      {sel: '#completion-section', ico: '⏱', tit: 'Ritmo para terminar',
       txt: 'Lo que te queda de lo que estás viendo (y cuánto tardarías a tu ritmo) y en cuántos días terminaste lo último.'},
      {sel: '#btn-compartir', ico: '🔗', tit: 'Compartir tu biblioteca',
       txt: 'Descarga una página con toda tu lista para enseñársela a quien quieras.'}
    ],
    '/novedades': [
      {sel: '.plat-bar', ico: '🎬', tit: 'Lo nuevo, por plataforma',
       txt: 'Los estrenos de anime en Crunchyroll, Netflix, Amazon y Disney+. Desde cada tarjeta lo añades a tu lista, y en «Noticias» tienes lo último del anime.'}
    ],
    '/calendario': [
      {sel: '#container', ico: '📅', tit: 'La semana, día a día',
       txt: 'Qué episodios salen cada día de lo que estás viendo y a qué hora (en tu hora). Con «Añadir a mi calendario» te los llevas al móvil, Google u Outlook.'},
      {sel: '.cal-tipo', ico: '🎬', tit: 'Anime o series y pelis',
       txt: 'Cambia aquí al calendario de tus series (el próximo episodio) y los estrenos de las películas que tienes pendientes.'}
    ],
    '/recomendaciones': [
      {sel: '#beginner', ico: '🌱', tit: 'Para empezar',
       txt: 'Si eres nuevo en el anime, títulos accesibles y muy queridos, ordenados según tus gustos.'},
      {sel: '#container', ico: '✨', tit: 'Según tus gustos',
       txt: 'Recomendaciones a partir de los géneros que más ves. Si no te convencen, pulsa «Ver más» al final.'},
      {sel: '#top-sec', ico: '🏆', tit: 'Los mejor valorados',
       txt: 'Los 50 animes con mejor nota de la comunidad. Los que ya tienes salen marcados.'}
    ],
    '/peliculas': [
      {sel: '#search', ico: '🎞️', tit: 'Series y películas',
       txt: 'Para lo que no es anime: busca series y pelis y llévalas igual que tu anime, con su estado, nota y episodios.'},
      {sel: '#content', ico: '🗃️', tit: 'Tu colección',
       txt: 'Filtra por series o películas, por estado o por favoritas, y ordénalas como quieras.'},
      {sel: '.pl-nav', ico: '🧭', tit: 'Todo lo de series y pelis',
       txt: 'Sus estadísticas, novedades de cine y series, noticias, su propio calendario y recomendaciones según lo que has visto.'}
    ]
  };

  function leerExt() {
    try { var v = JSON.parse(sessionStorage.getItem(CLAVE_EXT) || 'null'); return v && typeof v.i === 'number' ? v : null; }
    catch (_) { return null; }
  }
  function guardarExt(v) { try { if (v) sessionStorage.setItem(CLAVE_EXT, JSON.stringify(v)); else sessionStorage.removeItem(CLAVE_EXT); } catch (_) {} }
  function rutaActual() { var r = location.pathname.replace(/\/$/, ''); return r || '/'; }

  // Los pasos de la pantalla en la que estás, con su portada y su salida.
  function pasosExtensos(i) {
    var pt = PANTALLAS[i], total = PANTALLAS.length, sig = PANTALLAS[i + 1];
    var intro = {sel: null, ico: pt.ico, tit: pt.nombre,
                 txt: i === 0 ? ['Vamos pantalla por pantalla.', 'Empezamos por tu lista.']
                              : EXT_INTRO[pt.ruta] || '',
                 nota: 'Pantalla ' + (i + 1) + ' de ' + total + ' · ← → para moverte, Esc para salir.'};
    var lista = [intro].concat(EXT[pt.ruta] || []);
    lista.push(sig ? {sel: null, ico: sig.ico, tit: 'Siguiente: ' + sig.nombre, siguiente: i + 1,
                      txt: EXT_ANTES[sig.ruta] || ''}
                   : {sel: null, ico: '🎉', tit: '¡Ya conoces todo Miraru!', fin: true, finExt: true,
                      txt: 'Puedes repetir cualquiera de los dos recorridos con el botón «?» de abajo a la derecha.'});
    return lista;
  }
  var EXT_INTRO = {
    '/manga': 'El apartado de manga: la misma lista, pero para lo que lees.',
    '/stats': 'Todo lo que has visto, en números.',
    '/novedades': 'Lo que se está estrenando ahora.',
    '/calendario': 'Cuándo sale cada episodio esta semana.',
    '/recomendaciones': 'Qué ver después.',
    '/peliculas': 'Lo que no es anime, también tiene su sitio.'
  };
  var EXT_ANTES = {
    '/manga': 'Ahora, tu manga.',
    '/stats': 'Tus estadísticas, tu nivel y «Mi año en anime».',
    '/novedades': 'Los estrenos de cada plataforma.',
    '/calendario': 'El calendario de la semana.',
    '/recomendaciones': 'Qué ver después.',
    '/peliculas': 'Series y películas.'
  };

  function irAPantalla(i) {
    if (i >= PANTALLAS.length) { guardarExt(null); return; }
    guardarExt({i: i});
    var pt = PANTALLAS[i];
    if (rutaActual() === pt.ruta) { setTimeout(function () { empezar(true, pasosExtensos(i)); }, 50); }
    else location.href = pt.ruta;
  }

  // El «?»: elegir recorrido.
  function elegir() {
    if (estado) return;
    var pasoElegir = {sel: null, ico: '🧭', tit: '¿Qué recorrido quieres?', elegir: true,
                      txt: 'Elige cuánto quieres ver. Puedes salir en cualquier momento con Esc.'};
    empezar(true, [pasoElegir]);
  }

  var CSS = [
    '.mtour-capa{position:fixed;inset:0;z-index:var(--z-recorrido,1200);cursor:default}',
    // Se mueve con `translate` (lo hace la GPU); solo el tamaño cambia de ancho/alto.
    '.mtour-foco{position:fixed;top:0;left:0;z-index:calc(var(--z-recorrido,1200) + 1);border-radius:14px;pointer-events:none;',
    ' box-shadow:0 0 0 2px rgba(var(--accent-rgb,124,58,237),.95),0 0 0 100vmax rgba(6,4,12,.74);',
    ' transition:translate .5s cubic-bezier(.16,1,.3,1),width .5s cubic-bezier(.16,1,.3,1),height .5s cubic-bezier(.16,1,.3,1),border-radius .5s}',
    '.mtour-foco::after{content:"";position:absolute;inset:-6px;border-radius:inherit;border:2px solid rgba(var(--accent-rgb,124,58,237),.55);',
    ' animation:mtour-latido 1.8s cubic-bezier(.22,1,.36,1) infinite}',
    '.mtour-foco.centro{box-shadow:0 0 0 100vmax rgba(6,4,12,.74)}',
    '.mtour-foco.centro::after{display:none}',
    '.mtour-tarjeta{position:fixed;top:0;left:0;z-index:calc(var(--z-recorrido,1200) + 2);width:min(360px,calc(100vw - 24px));padding:18px 18px 14px;border-radius:16px;',
    ' background:var(--card,#181426);color:var(--fg,#edecf4);border:1px solid var(--border,#2b2542);font-family:Inter,system-ui,sans-serif;',
    ' transition:translate .5s cubic-bezier(.16,1,.3,1),opacity .25s}',
    '.mtour-tarjeta.grande{width:min(420px,calc(100vw - 24px));padding:26px 24px 18px;text-align:center}',
    '.mtour-cab{display:flex;align-items:center;gap:12px}',
    '.mtour-tarjeta.grande .mtour-cab{flex-direction:column;gap:10px}',
    '.mtour-ico{width:42px;height:42px;flex-shrink:0;display:grid;place-items:center;font-size:22px;border-radius:12px;',
    ' background:rgba(var(--accent-rgb,124,58,237),.16);border:1px solid rgba(var(--accent-rgb,124,58,237),.32)}',
    '.mtour-tarjeta.grande .mtour-ico{width:64px;height:64px;font-size:34px;border-radius:16px}',
    '.mtour-tarjeta h3{margin:0;font:700 17px/1.25 "Space Grotesk",Inter,sans-serif;text-wrap:balance}',
    '.mtour-tarjeta.grande h3{font-size:23px}',
    '.mtour-tarjeta p{margin:10px 0 0;font-size:14px;line-height:1.55;color:var(--muted,#a49dc0);text-wrap:pretty}',
    // v2.18.1: el progreso va en su propia línea y los botones debajo: con 12
    // pasos, puntos + «Saltar» + «←» + «Siguiente» no cabían y «Siguiente» se salía.
    '.mtour-pie{display:flex;align-items:center;flex-wrap:wrap;gap:8px;margin-top:16px}',
    '.mtour-pie>.mtour-puntos{flex:1 0 100%;margin:0 0 2px}',
    '.mtour-pie>.mtour-btn.txt:first-of-type{margin-right:auto;padding-left:0}',
    '.mtour-btn{white-space:nowrap}',
    '.mtour-tarjeta.grande .mtour-pie{justify-content:center;flex-wrap:wrap}',
    '.mtour-puntos{display:flex;align-items:center;gap:5px;margin-right:auto}',
    '.mtour-num{font-size:11.5px;color:var(--muted,#a49dc0);font-variant-numeric:tabular-nums;margin-left:4px}',
    '.mtour-nota{margin:12px 0 0;font-size:12px;color:var(--muted,#a49dc0);opacity:.85}',
    '.mtour-acciones{display:flex;flex-direction:column;gap:8px;margin-top:16px}',
    '@media (max-width:480px){.mtour-num{margin-left:0}.mtour-btn{padding:9px 12px}}',
    '.mtour-acciones .mtour-btn{width:100%;padding:11px 16px}',
    '.mtour-tarjeta.grande .mtour-puntos{width:100%;justify-content:center;margin:0 0 8px}',
    '.mtour-puntos i{width:6px;height:6px;border-radius:99px;background:var(--border,#2b2542);transition:width .3s cubic-bezier(.22,1,.36,1),background .3s}',
    '.mtour-puntos i.on{width:18px;background:var(--accent,#7c3aed)}',
    '.mtour-btn{border:0;cursor:pointer;padding:9px 16px;border-radius:10px;font:700 13.5px Inter,system-ui,sans-serif;color:#fff;',
    ' background:var(--accent,#7c3aed);transition:filter .2s,transform .2s cubic-bezier(.22,1,.36,1)}',
    '.mtour-btn:hover{filter:brightness(1.1);transform:translateY(-1px)}',
    '.mtour-btn.sec{background:transparent;color:var(--fg,#edecf4);border:1px solid var(--border,#2b2542)}',
    '.mtour-btn.txt{background:transparent;color:var(--muted,#a49dc0);padding:9px 8px}',
    '.mtour-btn.txt:hover{color:var(--fg,#edecf4);transform:none}',
    '.mtour-btn:focus-visible{outline:2px solid var(--light,#c4b1ff);outline-offset:2px}',
    // v2.17.1: el botón principal recibe el foco solo al cambiar de paso; sin
    // Tab no se enseña el anillo (salía un doble borde en «Siguiente»).
    '.mtour-tarjeta:not(.con-tab) .mtour-btn:focus-visible{outline:none}',
    '.mtour-entra{animation:mtour-entra .45s cubic-bezier(.16,1,.3,1) both}',
    '@keyframes mtour-entra{from{opacity:0;transform:translateY(8px) scale(.98)}}',
    '@keyframes mtour-latido{0%{opacity:.9;transform:scale(1)}70%,100%{opacity:0;transform:scale(1.06)}}',
    '.mtour-opciones{display:grid;gap:10px;margin-top:18px;text-align:left}',
    '.mtour-op{display:grid;grid-template-columns:44px 1fr;gap:4px 12px;align-items:center;padding:14px 16px;border-radius:14px;cursor:pointer;',
    ' border:1px solid var(--border,#2b2542);background:var(--card2,#110e1c);color:var(--fg,#edecf4);font:inherit;text-align:left;',
    ' transition:border-color .2s,background .2s,transform .2s cubic-bezier(.22,1,.36,1)}',
    '.mtour-op:hover{border-color:var(--accent,#7c3aed);background:rgba(var(--accent-rgb,124,58,237),.1);transform:translateY(-1px)}',
    '.mtour-op:focus-visible{outline:2px solid var(--light,#c4b1ff);outline-offset:2px}',
    '.mtour-op .i{grid-row:span 2;width:44px;height:44px;display:grid;place-items:center;border-radius:12px;font-size:22px;background:rgba(var(--accent-rgb,124,58,237),.16)}',
    '.mtour-op b{font:700 15px/1.2 "Space Grotesk",Inter,sans-serif}',
    '.mtour-op small{font-size:12.5px;line-height:1.45;color:var(--muted,#a49dc0)}',
    '.mtour-op .dur{display:inline-block;margin-left:6px;padding:1px 7px;border-radius:99px;font:600 11px Inter,sans-serif;color:var(--light,#c4b1ff);background:rgba(var(--accent-rgb,124,58,237),.18);vertical-align:2px}',
    '.mtour-pantallas{grid-column:2;display:flex;flex-wrap:wrap;gap:4px;margin-top:6px}',
    '.mtour-pantallas span{font-size:11px;padding:1px 6px;border-radius:6px;background:rgba(255,255,255,.06);color:var(--muted,#a49dc0)}',
    '@media (prefers-reduced-motion:reduce){.mtour-foco,.mtour-tarjeta{transition:none}.mtour-foco::after{animation:none}.mtour-entra{animation:none}.mtour-op{transition:none}}'
  ].join('\n');

  function t(s) {
    if (typeof window._tr === 'function') return window._tr(s);
    return window.miraruTraducir ? window.miraruTraducir(s) : s;
  }
  function el(tag, cls, txt) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (txt != null) e.textContent = t(txt);
    return e;
  }

  function visible(n) {
    if (!n) return false;
    var r = n.getBoundingClientRect();
    if (r.width < 4 || r.height < 4) return false;
    var cs = getComputedStyle(n);
    if (cs.visibility === 'hidden' || cs.display === 'none') return false;
    return n.offsetParent !== null || cs.position === 'fixed';
  }

  var estado = null;

  function nodos(p) {
    if (!p.sel) return [];
    // El primero que se VEA de cada selector (la primera tarjeta puede estar
    // dentro de una carpeta cerrada).
    // Mejor uno que ya esté en pantalla (si no, el primero): así el recorrido
    // no salta al final de una lista larga.
    return [].concat(p.sel).map(function (q) {
      var todos = document.querySelectorAll(q), primero = null;
      for (var k = 0; k < todos.length && k < 400; k++) {
        if (!visible(todos[k])) continue;
        if (enPantalla(todos[k])) return todos[k];
        if (!primero) primero = todos[k];
      }
      return primero;
    }).filter(Boolean);
  }

  // Rectángulo que abarca todos los elementos del paso.
  function rect(ns) {
    var r = {top: Infinity, left: Infinity, right: -Infinity, bottom: -Infinity};
    ns.forEach(function (n) {
      var b = n.getBoundingClientRect();
      r.top = Math.min(r.top, b.top); r.left = Math.min(r.left, b.left);
      r.right = Math.max(r.right, b.right); r.bottom = Math.max(r.bottom, b.bottom);
    });
    r.width = r.right - r.left; r.height = r.bottom - r.top;
    return r;
  }

  function pasosValidos() {
    return PASOS.filter(function (p) {
      if (p.si && !p.si()) return false;
      if (!p.sel) return true;
      if (p.antes === abrirPrimeraCarpeta && document.querySelector('#lista .fq-group')) return true;
      return nodos(p).length > 0;
    });
  }

  function empezar(forzar, lista) {
    if (estado) return;
    if (!document.getElementById('mtour-css')) {
      var st = document.createElement('style'); st.id = 'mtour-css'; st.textContent = CSS;
      document.head.appendChild(st);
    }
    var pasos = lista ? lista.filter(function (p) { return !p.sel || nodos(p).length || p.antes; }) : pasosValidos();
    var capa = el('div', 'mtour-capa');
    var foco = el('div', 'mtour-foco centro');
    var tarjeta = el('div', 'mtour-tarjeta');
    tarjeta.setAttribute('role', 'dialog');
    tarjeta.setAttribute('aria-modal', 'true');
    tarjeta.setAttribute('aria-live', 'polite');
    capa.addEventListener('click', function (e) { e.stopPropagation(); });
    document.body.append(capa, foco, tarjeta);
    document.body.classList.add('mtour-on');
    estado = {pasos: pasos, i: 0, capa: capa, foco: foco, tarjeta: tarjeta, forzado: !!forzar, extenso: !!lista};
    document.addEventListener('keydown', tecla, true);
    window.addEventListener('resize', recolocar);
    window.addEventListener('scroll', recolocar, true);
    // El primer paso aparece en su sitio (sin viajar desde la esquina).
    foco.style.transition = tarjeta.style.transition = 'none';
    ir(0);
    requestAnimationFrame(function () { requestAnimationFrame(function () { foco.style.transition = tarjeta.style.transition = ''; }); });
  }

  function ir(i) {
    var e = estado; if (!e) return;
    var antes = e.pasos[e.i];
    if (antes && antes.despues && i !== e.i) antes.despues();
    e.i = Math.max(0, Math.min(i, e.pasos.length - 1));
    var p = e.pasos[e.i];
    if (p.antes) p.antes();
    var ns = nodos(p);
    if (p.sel && !ns.length) {      // desapareció (p. ej. «Continuar viendo» vacío): siguiente
      e.pasos.splice(e.i, 1);
      return ir(e.i);
    }
    pintarTarjeta(p);
    if (ns.length) {
      var r = rect(ns);
      if (r.top < 70 || r.bottom > innerHeight - 40) {
        ns[0].scrollIntoView({block: 'center', behavior: matchMedia('(prefers-reduced-motion:reduce)').matches ? 'auto' : 'smooth'});
        setTimeout(function () { pintar(p, nodos(p)); }, 380);
        return;
      }
    }
    pintar(p, ns);
  }

  function pintarTarjeta(p) {
    var e = estado, tj = e.tarjeta;
    var conTab = tj.classList.contains('con-tab');
    tj.className = 'mtour-tarjeta mtour-entra' + (p.sel ? '' : ' grande') + (conTab ? ' con-tab' : '');
    tj.innerHTML = '';
    var cab = el('div', 'mtour-cab');
    var ico = el('span', 'mtour-ico', p.ico); ico.setAttribute('aria-hidden', 'true');
    var h = el('h3', null, p.tit); h.id = 'mtour-tit';
    tj.setAttribute('aria-labelledby', 'mtour-tit');
    cab.append(ico, h);
    // Frase a frase: así cada una se traduce por separado.
    var txt = el('p');
    [].concat(typeof p.txt === 'function' ? p.txt() : p.txt).forEach(function (f, k) {
      if (k) txt.appendChild(document.createTextNode(' '));
      txt.appendChild(document.createTextNode(t(f)));
    });
    var pie = el('div', 'mtour-pie');
    var puntos = el('div', 'mtour-puntos');
    puntos.setAttribute('aria-label', t('Paso') + ' ' + (e.i + 1) + ' / ' + e.pasos.length);
    e.pasos.forEach(function (_, k) { var d = el('i'); if (k === e.i) d.className = 'on'; puntos.appendChild(d); });
    var num = document.createElement('span'); num.className = 'mtour-num'; num.textContent = (e.i + 1) + '/' + e.pasos.length;
    puntos.appendChild(num);
    pie.appendChild(puntos);
    var principal;
    if (p.elegir) {
      // Elegir recorrido: dos opciones grandes.
      var ops = el('div', 'mtour-opciones');
      var op = function (ico, titulo, dur, texto, fn, extra) {
        var b = el('button', 'mtour-op'); b.type = 'button';
        var i = el('span', 'i', ico); i.setAttribute('aria-hidden', 'true');
        var tt = el('b', null, titulo); var d = el('span', 'dur', dur); tt.appendChild(d);
        var sm = el('small', null, texto);
        b.append(i, tt, sm);
        if (extra) b.appendChild(extra);
        b.onclick = fn;
        return b;
      };
      var chips = el('div', 'mtour-pantallas');
      PANTALLAS.forEach(function (pt) { chips.appendChild(el('span', null, pt.nombre)); });
      var rapido = op('⚡', 'Rápido', '1 min', 'Lo esencial de tu lista: añadir, carpetas, avisos y dónde está cada cosa.',
        function () { terminar(true); if (rutaActual() === '/app') empezar(true); else location.href = '/app#recorrido'; });
      var completo = op('🗺️', 'Completo', '≈ 5 min', 'Pantalla por pantalla, con todo lo que puedes hacer en cada una.',
        function () { terminar(true); irAPantalla(0); });
      completo.lastChild.after(chips);
      ops.append(rapido, completo);
      var cancelar = el('button', 'mtour-btn txt', 'Ahora no'); cancelar.type = 'button'; cancelar.onclick = function () { terminar(); }; cancelar.style.margin = '0 auto';
      var pieE = el('div', 'mtour-pie'); pieE.style.justifyContent = 'center'; pieE.appendChild(cancelar);
      tj.append(cab, txt, ops, pieE);
      setTimeout(function () { try { rapido.focus({preventScroll: true}); } catch (_) {} }, 30);
      return;
    }
    if (p.siguiente != null) {
      // Fin de esta pantalla: a la siguiente.
      principal = el('button', 'mtour-btn', t('Ir a') + ' ' + t(PANTALLAS[p.siguiente].nombre) + ' →');
      principal.type = 'button';
      principal.onclick = function () { var n = p.siguiente; terminar(true, true); irAPantalla(n); };
      var salirX = el('button', 'mtour-btn txt', 'Terminar aquí'); salirX.type = 'button'; salirX.onclick = function () { terminar(); };
      var atrasX = el('button', 'mtour-btn sec', '←'); atrasX.type = 'button'; atrasX.setAttribute('aria-label', t('Atrás'));
      atrasX.onclick = function () { ir(e.i - 1); };
      pie.append(salirX, atrasX, principal);
      tj.append(cab, txt);
      if (p.nota) tj.appendChild(el('p', 'mtour-nota', p.nota));
      tj.append(pie);
      setTimeout(function () { try { principal.focus({preventScroll: true}); } catch (_) {} }, 30);
      return;
    }
    if (e.i === 0 && !e.extenso) {
      var saltar = el('button', 'mtour-btn txt', 'Ahora no'); saltar.type = 'button'; saltar.onclick = function () { terminar(); };
      principal = el('button', 'mtour-btn', 'Empezar →');
      pie.append(saltar, principal);
    } else if (p.fin) {
      // Termina con algo que hacer: añadir el primero, o ir a lo tuyo.
      var acc = el('div', 'mtour-acciones');
      var vacia = !nAnimes();
      if (p.finExt) {
        principal = el('button', 'mtour-btn', 'Volver a mi lista');
        principal.type = 'button';
        principal.onclick = function () { terminar(true); location.href = '/app'; };
        acc.appendChild(principal);
        var otra = el('button', 'mtour-btn sec', 'Quedarme aquí'); otra.type = 'button';
        otra.onclick = function () { terminar(true); };
        acc.appendChild(otra);
        tj.append(cab, txt, acc);
        setTimeout(function () { try { principal.focus({preventScroll: true}); } catch (_) {} }, 30);
        return;
      }
      principal = el('button', 'mtour-btn', vacia ? 'Añadir mi primer anime' : 'Ir a mi lista');
      principal.type = 'button';
      principal.onclick = function () {
        terminar(true);
        var inp = document.getElementById('inp-nombre');
        if (vacia && inp) { inp.scrollIntoView({block: 'center'}); try { inp.focus(); } catch (_) {} }
      };
      acc.appendChild(principal);
      if (!vacia) {
        var st = el('button', 'mtour-btn sec', 'Ver mis estadísticas'); st.type = 'button';
        st.onclick = function () { terminar(true); location.href = '/stats'; };
        acc.appendChild(st);
      }
      var atras0 = el('button', 'mtour-btn txt', '← Atrás'); atras0.type = 'button';
      atras0.onclick = function () { ir(e.i - 1); };
      pie.append(atras0);
      tj.append(cab, txt, acc, pie);
      setTimeout(function () { try { principal.focus({preventScroll: true}); } catch (_) {} }, 30);
      return;
    } else {
      var salir = el('button', 'mtour-btn txt', 'Saltar'); salir.type = 'button'; salir.onclick = function () { terminar(); };
      var atras = el('button', 'mtour-btn sec', '←'); atras.type = 'button'; atras.setAttribute('aria-label', t('Atrás'));
      atras.onclick = function () { ir(e.i - 1); };
      principal = el('button', 'mtour-btn', 'Siguiente');
      pie.append(salir, atras, principal);
    }
    principal.type = 'button';
    principal.onclick = function () { ir(e.i + 1); };
    tj.append(cab, txt);
    if (p.nota) tj.appendChild(el('p', 'mtour-nota', p.nota));
    tj.append(pie);
    setTimeout(function () { try { principal.focus({preventScroll: true}); } catch (_) {} }, 30);
  }

  function pintar(p, ns) {
    var e = estado; if (!e) return;
    var f = e.foco, tj = e.tarjeta;
    if (!ns || !ns.length) {
      f.classList.add('centro');
      f.style.translate = (innerWidth / 2) + 'px ' + (innerHeight / 2) + 'px';
      f.style.width = '0px'; f.style.height = '0px';
      var tw = tj.offsetWidth, th = tj.offsetHeight;
      tj.style.translate = Math.max(12, (innerWidth - tw) / 2) + 'px ' + Math.max(12, (innerHeight - th) / 2) + 'px';
      return;
    }
    f.classList.remove('centro');
    var r = rect(ns), pad = 8;
    var top = Math.max(4, r.top - pad), left = Math.max(4, r.left - pad);
    var w = Math.min(innerWidth - 8 - left, r.width + pad * 2), h = Math.min(innerHeight - 8 - top, r.height + pad * 2);
    f.style.translate = left + 'px ' + top + 'px';
    f.style.width = w + 'px'; f.style.height = h + 'px';
    f.style.borderRadius = (h < 60 ? 12 : 16) + 'px';
    // Tarjeta: debajo si cabe; si no, encima; si tampoco, al lado.
    var tw2 = tj.offsetWidth, th2 = tj.offsetHeight, gap = 14;
    var y, x = Math.min(Math.max(12, r.left + r.width / 2 - tw2 / 2), innerWidth - tw2 - 12);
    var abajo = top + h + gap, arriba = top - gap - th2;
    var alLado = p.lado === 'lado' && (innerWidth - (left + w) > tw2 + gap + 12 || left > tw2 + gap + 12);
    if (alLado) {
      y = Math.min(Math.max(12, r.top), innerHeight - th2 - 12);
      x = (innerWidth - (left + w) > tw2 + gap + 12) ? left + w + gap : left - tw2 - gap;
    } else if (p.lado === 'arriba' && arriba >= 12) y = arriba;
    else if (abajo + th2 <= innerHeight - 12) y = abajo;
    else if (arriba >= 12) y = arriba;
    else if (innerWidth < 600) {
      // Móvil sin hueco arriba ni abajo: la tarjeta, abajo del todo (como una hoja).
      y = innerHeight - th2 - 12; x = Math.max(12, (innerWidth - tw2) / 2);
    } else {
      y = Math.min(Math.max(12, r.top), innerHeight - th2 - 12);
      x = (r.left > innerWidth / 2) ? Math.max(12, left - tw2 - gap) : Math.min(innerWidth - tw2 - 12, left + w + gap);
    }
    tj.style.translate = x + 'px ' + y + 'px';
  }

  var raf = 0;
  function recolocar() {
    if (!estado) return;
    cancelAnimationFrame(raf);
    raf = requestAnimationFrame(function () {
      var p = estado.pasos[estado.i];
      pintar(p, nodos(p));
    });
  }

  function tecla(ev) {
    if (!estado) return;
    if (ev.key === 'Escape') { ev.preventDefault(); ev.stopPropagation(); terminar(); }
    else if (ev.key === 'ArrowRight') { ev.preventDefault(); ev.stopPropagation(); var p = estado.pasos[estado.i]; if (!p.fin) ir(estado.i + 1); }
    else if (ev.key === 'ArrowLeft') { ev.preventDefault(); ev.stopPropagation(); ir(estado.i - 1); }
    else if (ev.key === 'Tab') {
      estado.tarjeta.classList.add('con-tab');   // ahora sí: anillo de foco visible
      // El foco se queda en la tarjeta.
      var f = estado.tarjeta.querySelectorAll('button');
      if (!f.length) return;
      var a = f[0], z = f[f.length - 1];
      if (ev.shiftKey && document.activeElement === a) { ev.preventDefault(); z.focus(); }
      else if (!ev.shiftKey && document.activeElement === z) { ev.preventDefault(); a.focus(); }
      else if (!estado.tarjeta.contains(document.activeElement)) { ev.preventDefault(); a.focus(); }
    }
    else {
      // Que los atajos de la página (Ctrl+K, Enter en una ficha…) no se
      // disparen por detrás; los botones de la tarjeta funcionan igual.
      ev.stopPropagation();
    }
  }

  function terminar(sinFoco, sigue) {
    var e = estado; if (!e) return;
    if (!sigue) guardarExt(null);
    cerrarCarpeta();
    estado = null;
    document.removeEventListener('keydown', tecla, true);
    window.removeEventListener('resize', recolocar);
    window.removeEventListener('scroll', recolocar, true);
    e.capa.remove(); e.foco.remove(); e.tarjeta.remove();
    document.body.classList.remove('mtour-on');
    fetch('/api/recorrido/visto', {method: 'POST'}).catch(function () {});
    var inp = document.getElementById('inp-nombre');
    if (inp && !e.forzado && sinFoco !== true) { try { inp.focus({preventScroll: true}); } catch (_) {} }
  }

  // ¿Es la primera vez? Lo decide el servidor (instalación nueva).
  function arrancar() {
    // v2.18.9: ¿un recorrido completo a medias? Sigue en esta pantalla.
    var ext = leerExt();
    if (ext) {
      var pt = PANTALLAS[ext.i];
      if (pt && rutaActual() === pt.ruta) { empezar(true, pasosExtensos(ext.i)); return; }
      guardarExt(null);
    }
    if (location.hash === '#recorrido' && rutaActual() === '/app') {
      history.replaceState(null, '', location.pathname + location.search);
      empezar(true);
      return;
    }
    if (rutaActual() !== '/app' && rutaActual() !== '/manga') return;
    // El recorrido enseña la biblioteca de anime: en /manga no salta solo.
    if (document.documentElement.classList.contains('modo-manga')) return;
    fetch('/api/recorrido', {cache: 'no-store'})
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) {
        if (!d || !d.mostrar) return;
        var intentos = 0;
        (function esperar() {
          // Que no se pise con otra ventana (copia encontrada, novedades…).
          if (document.querySelector('.modal-bg.open, .mnv-bg, .mdlg-fondo, .mplus-fondo, .mpp-fondo') ||
              (document.getElementById('copia-aviso') || {style: {}}).style.display === 'flex') {
            if (++intentos < 60) setTimeout(esperar, 1500);
            return;
          }
          // Se vuelve a preguntar: mientras esperaba pudo recuperar su lista.
          fetch('/api/recorrido', {cache: 'no-store'})
            .then(function (r) { return r.ok ? r.json() : null; })
            .then(function (d2) {
              if (!d2 || !d2.mostrar) return;
              // v2.18.17: primero «Primeros pasos» (traer la lista / buscar); el recorrido, si lo pide.
              if (window.miraruPrimerosPasos) window.miraruPrimerosPasos(); else empezar(false);
            })
            .catch(function () {});
        })();
      })
      .catch(function () {});
  }

  window.miraruTour = {empezar: empezar, terminar: terminar, elegir: elegir};
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', function () { setTimeout(arrancar, 1200); });
  else setTimeout(arrancar, 1200);
})();
