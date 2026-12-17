// Miraru — copia a Miraru, al momento, los episodios que ves en AnimeAV1,
// Netflix, Crunchyroll y AnimeFLV.
//
// AnimeFLV (v1.6): animeflv.js pone una pastilla «✓ Marcar visto» en la
// página del episodio (y lo apunta solo a los 15 min de reproductor), con
// «Deshacer». Va por el mismo camino que Netflix.
//
// Netflix y Crunchyroll (v1.5): streaming.js avisa al terminar un episodio
// (pasado el 80 %) con el nombre de la serie, la temporada y el episodio, y
// aquí se manda a Miraru (/api/streaming/evento), que mira en AniList qué
// anime es. Va por la misma cola: si Miraru está cerrado, se manda después.
//
// Cómo: la web de AnimeAV1, al pulsar «Marcar como visto», hace
//   POST https://animeav1.com/api/user/library  {"mediaId": 123, "episode": 5}
// La extensión solo OBSERVA esa petición (no la toca ni lee nada más) y, si
// AnimeAV1 contesta bien, se lo cuenta a Miraru en tu PC (127.0.0.1:8765).
// Si Miraru está cerrado, lo guarda y lo manda en cuanto vuelva a abrirse.

importScripts('i18n.js', 'reglas.js');          // v1.7: idiomas
const I18N = self.MiraruI18n;

const URL_LISTA = 'https://*.animeav1.com/api/user/library*';   // *. incluye animeav1.com
const PUERTO_POR_DEFECTO = 8765;
const pendientes = new Map();       // requestId → cuerpo, hasta saber si fue bien

async function puerto() {
  const {puerto} = await chrome.storage.local.get('puerto');
  return Number(puerto) || PUERTO_POR_DEFECTO;
}

function leerCuerpo(details) {
  const raw = details.requestBody && details.requestBody.raw;
  if (!raw || !raw.length) return null;
  try {
    const bytes = raw.map(p => new Uint8Array(p.bytes || []));
    const total = new Uint8Array(bytes.reduce((n, b) => n + b.length, 0));
    let i = 0;
    for (const b of bytes) { total.set(b, i); i += b.length; }
    const j = JSON.parse(new TextDecoder().decode(total));
    return j && typeof j === 'object' && Number(j.mediaId) > 0 ? j : null;
  } catch (_) { return null; }
}

// Chrome puede dormir la extensión entre que sale la petición y llega la
// respuesta: lo pendiente se guarda también en storage.session.
const clavePend = id => 'pend_' + id;

chrome.webRequest.onBeforeRequest.addListener(details => {
  if (details.method !== 'POST') return;
  const cuerpo = leerCuerpo(details);
  if (!cuerpo) return;
  const p = {cuerpo, tabId: details.tabId};
  pendientes.set(details.requestId, p);
  chrome.storage.session.set({[clavePend(details.requestId)]: p}).catch(() => {});
}, {urls: [URL_LISTA]}, ['requestBody']);

async function sacarPendiente(requestId) {
  let p = pendientes.get(requestId);
  pendientes.delete(requestId);
  const k = clavePend(requestId);
  if (!p) { try { p = (await chrome.storage.session.get(k))[k]; } catch (_) { /* nada */ } }
  chrome.storage.session.remove(k).catch(() => {});
  return p;
}

chrome.webRequest.onCompleted.addListener(async details => {
  const p = await sacarPendiente(details.requestId);
  if (!p || details.statusCode >= 400) return;
  const ev = {mediaId: Number(p.cuerpo.mediaId)};
  if ('episode' in p.cuerpo) ev.episode = p.cuerpo.episode == null ? 0 : Number(p.cuerpo.episode);
  if ('status' in p.cuerpo && p.cuerpo.status != null) ev.status = Number(p.cuerpo.status);
  if (!('episode' in ev) && !('status' in ev)) return;   // solo nota o puntuación
  try {
    const tab = p.tabId >= 0 ? await chrome.tabs.get(p.tabId) : null;
    const m = tab && tab.url ? tab.url.match(/animeav1\.com\/media\/([^/?#]+)(?:\/(\d+))?/) : null;
    if (m) ev.slug = decodeURIComponent(m[1]);
    // En la página del episodio N, «Marcar como visto» manda N y «Marcar como no
    // visto» manda el anterior. Así Miraru sabe si es marcar o desmarcar (y dos
    // clics que llegan desordenados no bajan el progreso).
    if (m && m[2] && 'episode' in ev) ev.accion = ev.episode >= Number(m[2]) ? 'marcar' : 'desmarcar';
    if (tab && tab.title) ev.titulo = tab.title.slice(0, 300);
  } catch (_) { /* la pestaña se cerró: Miraru lo resuelve por el id */ }
  await encolar(ev);
  await enviarCola();
}, {urls: [URL_LISTA]});

chrome.webRequest.onErrorOccurred.addListener(d => { sacarPendiente(d.requestId); }, {urls: [URL_LISTA]});

// ── Cola: nada se pierde si Miraru está cerrado ─────────────────────────────
// Cada evento lleva un id propio. Al enviar se relee la cola y solo se quitan
// los enviados: si marcas otro episodio mientras se envía el anterior, no se
// pierde (antes se sobrescribía la cola y ese segundo clic desaparecía).
const MAX_COLA = 1000;             // lo guardado mientras Miraru está cerrado
const CADUCA = 30 * 24 * 3600e3;   // 30 días esperando: se descarta

// Todos los cambios de la cola, de uno en uno: dos clics casi a la vez leían
// la cola vacía a la vez y el segundo pisaba al primero (o al revés).
let candado = Promise.resolve();
function enOrden(fn) {
  const r = candado.then(fn);
  candado = r.catch(() => {});
  return r;
}

function encolar(ev) { return enOrden(() => _encolar(ev)); }
// Netflix/Crunchyroll no tienen mediaId: cada episodio es un evento distinto.
function claveEv(e) {
  if (e.ruta === '/api/streaming/evento') return 'st|' + e.servicio + '|' + e.serie + '|' + e.temporada + '|' + e.episodio;
  if (e.ruta === '/api/extension/manga') return 'mg|' + e.titulo + '|' + e.capitulo;
  return 'av1|' + e.mediaId;
}
async function _encolar(ev) {
  const {cola = []} = await chrome.storage.local.get('cola');
  ev.id = Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
  ev.cuando = Date.now();
  ev.intentos = 0;
  const k = claveEv(ev);
  // Deshacer algo que aún no había llegado a Miraru (estaba cerrado): basta
  // con no mandarlo.
  if (ev.accion === 'desmarcar' && ev.ruta === '/api/streaming/evento' &&
      cola.some(e => claveEv(e) === k && e.accion !== 'desmarcar')) {
    await chrome.storage.local.set({cola: cola.filter(e => claveEv(e) !== k)});
    return;
  }
  // Del mismo anime solo importa lo último que hiciste.
  const nueva = cola.filter(e => claveEv(e) !== k || ('status' in e) !== ('status' in ev));
  nueva.push(ev);
  await chrome.storage.local.set({cola: nueva.slice(-MAX_COLA)});
}

// v1.7: lo que no se pudo mandar se queda guardado y se reintenta solo, sin
// límite de intentos (antes se tiraba a la hora), con esperas crecientes si
// Miraru contesta con error (30 s, 1 min, 2 min… hasta 30 min). Solo se
// descarta lo que nunca podrá apuntarse (no es anime, para adultos…) y lo
// que lleva más de 30 días esperando.
function quitarDeCola(hechos, reintentar = []) { return enOrden(() => _quitarDeCola(hechos, reintentar)); }
async function _quitarDeCola(hechos, reintentar) {
  const {cola = []} = await chrome.storage.local.get('cola');
  const r = new Set(reintentar);
  const ahora = Date.now();
  await chrome.storage.local.set({cola: cola
    .filter(e => !hechos.has(e.id) || r.has(e.id))
    .map(e => {
      if (!r.has(e.id)) return e;
      const intentos = (e.intentos || 0) + 1;
      return Object.assign(e, {intentos, siguiente: ahora + Math.min(30 * 60e3, 30e3 * 2 ** Math.min(intentos - 1, 6))});
    })
    .filter(e => ahora - (e.cuando || ahora) < CADUCA)});
}

async function apuntarFallo(ev, motivo) {
  const {fallos = []} = await chrome.storage.local.get('fallos');
  fallos.unshift({cuando: Date.now(), titulo: ev.titulo || ev.serie || ev.slug || ('#' + ev.mediaId),
                  episodio: ev.episode != null ? ev.episode : ev.episodio, motivo});
  await chrome.storage.local.set({fallos: fallos.slice(0, 5)});
}

let enviando = null;
function enviarCola(forzar = false) {
  // Si ya se está enviando, se encadena otra vuelta (no se descarta la petición).
  enviando = (enviando || Promise.resolve()).then(() => enviarUnaVez(forzar)).catch(() => {});
  return enviando;
}

// Icono mientras hay cosas guardadas: el número, en azul (no es un error).
async function marcarGuardados(n) {
  await I18N.cargar();
  if (n > 0) await marcar(n > 99 ? '99+' : String(n), '#2563eb', I18N.tr('Miraru está cerrado: {n} guardado(s), se subirán al abrirlo', {n}));
}

async function enviarUnaVez(forzar = false) {
  const {cola = []} = await chrome.storage.local.get('cola');
  if (!cola.length) return;
  const base = `http://127.0.0.1:${await puerto()}`;
  const hechos = new Set(), reintentar = [];
  const ahora = Date.now();
  await chrome.storage.session.set({enviando: ahora}).catch(() => {});
  try {
    for (const ev of cola) {
      if (!forzar && ev.siguiente && ev.siguiente > ahora) continue;     // esperando su turno
      const {id, cuando, intentos, siguiente, ruta, tabId, ...cuerpo} = ev;
      let r;
      try {
        r = await fetch(base + (ruta || '/api/animeav1/evento'), {
          method: 'POST',
          headers: {'Content-Type': 'application/json', 'X-Miraru-Extension': '1'},
          body: JSON.stringify(cuerpo),
        });
      } catch (_) {
        await marcarGuardados(cola.length - hechos.size + reintentar.length);
        break;                       // Miraru cerrado: todo sigue guardado
      }
      hechos.add(id);
      const d = await r.json().catch(() => ({}));
      if (r.ok || r.status === 409) {
        if (r.ok && d.nombre) {
          const media = d.seccion === 'media';     // v1.21: Series y pelis (el episodio es el de la serie)
          const ultimo = {cuando: Date.now(), nombre: d.nombre || '', episodio: media ? (Number(d.ep_serie) || null) : d.episodios_vistos,
            seccion: d.seccion || '', temporada: Number(d.temporada) || 0, id: Number(d.id) || 0,
            accion: d.accion || '', estado: d.estado || '', imagen: d.imagen || '', capitulos: d.capitulos || '',
            eps_emitidos: d.eps_emitidos || 0, servicio: ev.servicio || 'animeav1',
            marcado: Number(d.marcado) || 0};   // v1.9.1: el episodio que marcaste tú
          const {historial = []} = await chrome.storage.local.get('historial');
          await chrome.storage.local.set({ultimo, historial: [ultimo, ...historial.filter(h =>
            !(h.nombre === ultimo.nombre && h.episodio === ultimo.episodio))].slice(0, 8)});
          await I18N.cargar();
          await marcar('✓', '#16a34a', I18N.tr('Apuntado en Miraru: {n}', {n: d.nombre || ''}));
          // v1.22: el aviso también dentro del reproductor (si la pestaña sigue abierta).
          if (tabId) {
            const ep = media ? (ultimo.episodio ? `T${ultimo.temporada || 1}:E${ultimo.episodio}` : '')
                             : (ultimo.episodio ? I18N.tr('ep {e}', {e: ultimo.episodio}) : '');
            chrome.tabs.sendMessage(tabId, {tipo: 'miraru-apuntado', nombre: ultimo.nombre, ep,
              deshacer: !media && ultimo.episodio > 0 ? {nombre: ultimo.nombre, episodio: ultimo.episodio} : null,
              textos: {ok: I18N.tr('Apuntado en Miraru'), deshacer: I18N.tr('↩ Deshacer'), hecho: I18N.tr('↩ Deshecho')}})
              .catch(() => {});
          }
        }
      } else if (r.status >= 500 || r.status === 429 || r.status === 408) {
        reintentar.push(id);         // fallo pasajero (AnimeAV1 o AniList no contestan): se reintenta
      } else {
        // 4xx: no tiene arreglo reintentando. Se avisa en la ventana de la extensión.
        await apuntarFallo(ev, d.detail || ('Error ' + r.status));
        await I18N.cargar();
        await marcar('?', '#d97706', I18N.tr('No se pudo apuntar: {d}', {d: d.detail || r.status}));
      }
    }
  } finally {
    if (hechos.size) await quitarDeCola(hechos, reintentar);
    await chrome.storage.session.remove('enviando').catch(() => {});
  }
}

let ultimaMarca = 0;
async function marcar(texto, color, titulo) {
  const yo = ++ultimaMarca;
  try {
    await chrome.action.setBadgeBackgroundColor({color});
    await chrome.action.setBadgeText({text: texto});
    await chrome.action.setTitle({title: 'Miraru — ' + titulo});
    // El ✓ se borra solo; un aviso posterior (! o ?) no lo borra este temporizador.
    if (texto === '✓') setTimeout(() => { if (yo === ultimaMarca) chrome.action.setBadgeText({text: ''}); }, 4000);
  } catch (_) { /* nada */ }
}

// ── v1.4: tus listas de AnimeAV1 («Mis Listas») también van a Miraru ────────
// Se leen con la sesión de tu navegador (como al entrar en «Mis Listas») y se
// mandan a Miraru, que añade lo que falta sin repetir nada y nunca baja tu
// progreso. Solo si han cambiado desde la última vez.
const URL_MIS_LISTAS = 'https://animeav1.com/cuenta/listas/__data.json';

async function huella(texto) {
  const h = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(texto));
  return Array.from(new Uint8Array(h).slice(0, 12)).map(b => b.toString(16).padStart(2, '0')).join('');
}

async function sincronizarListas(forzar = false) {
  const guardar = estado => chrome.storage.local.set({listas: Object.assign({cuando: Date.now()}, estado)});
  let texto;
  try {
    const r = await fetch(URL_MIS_LISTAS, {credentials: 'include', cache: 'no-store'});
    if (r.status === 401 || r.status === 403) { await guardar({estado: 'sin-sesion'}); return 'sin-sesion'; }
    if (!r.ok) { await guardar({estado: 'error', detalle: 'AnimeAV1 ' + r.status}); return 'error'; }
    texto = await r.text();
    const j = JSON.parse(texto);
    const malo = j.type === 'error' || j.type === 'redirect' || (j.nodes || []).some(n => n && n.type === 'error');
    if (malo) { await guardar({estado: 'sin-sesion'}); return 'sin-sesion'; }
  } catch (_) { await guardar({estado: 'error', detalle: 'AnimeAV1 no responde'}); return 'error'; }
  // Si Miraru cambia cómo entiende las listas («reglas»), se vuelven a mandar.
  let reglas = '';
  try { reglas = String((await (await fetch(`http://127.0.0.1:${await puerto()}/api/animeav1/listas/estado`)).json()).reglas || ''); } catch (_) {}
  const h = await huella(texto + '|' + reglas);
  const {listasHuella} = await chrome.storage.local.get('listasHuella');
  if (!forzar && h === listasHuella) { await guardar({estado: 'al-dia'}); return 'al-dia'; }
  try {
    const r = await fetch(`http://127.0.0.1:${await puerto()}/api/animeav1/listas`, {
      method: 'POST',
      headers: {'Content-Type': 'application/json', 'X-Miraru-Extension': '1'},
      body: JSON.stringify({datos: JSON.parse(texto)}),
    });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) { await guardar({estado: 'error', detalle: d.detail || ('Miraru ' + r.status)}); return 'error'; }
    await chrome.storage.local.set({listasHuella: h});
    await guardar({estado: 'enviado', total: d.total || 0});
    return 'enviado';
  } catch (_) {
    await guardar({estado: 'miraru-cerrado'});      // se reintenta en la próxima vuelta
    return 'miraru-cerrado';
  }
}

chrome.alarms.create('reintentar', {periodInMinutes: 0.5});   // en cuanto Miraru vuelva, se sube lo guardado
chrome.alarms.create('listas', {periodInMinutes: 180, delayInMinutes: 1});

// Al instalarla: la guía de bienvenida (comprueba sola que todo está listo).
// v1.7: con dirección corta (127.0.0.1:8765/extension) si Miraru está abierto.
async function abrirGuia() {
  const base = `http://127.0.0.1:${await puerto()}`;
  let url = chrome.runtime.getURL('bienvenida.html');
  try {
    if ((await fetch(base + '/api/health', {cache: 'no-store'})).ok) { await saludar(); url = base + '/extension'; }
  } catch (_) { /* Miraru cerrado: la de la extensión */ }
  chrome.tabs.create({url});
}
chrome.runtime.onInstalled.addListener(({reason}) => {
  if (reason === 'install') abrirGuia();
  sincronizarListas();
  activarSiguienteAuto();
});
// v1.9: «Siguiente automático» pasa a estar encendido para todos (una sola vez:
// si luego lo apagas, se queda apagado).
async function activarSiguienteAuto() {
  try {
    const {av1Mig19, av1Reproductor = {}} = await chrome.storage.local.get(['av1Mig19', 'av1Reproductor']);
    if (av1Mig19) return;
    await chrome.storage.local.set({av1Mig19: true,
      av1Reproductor: Object.assign({}, av1Reproductor, {siguienteAuto: true, marcarAlPasar: true})});
  } catch (_) { /* nada */ }
}
chrome.alarms.onAlarm.addListener(a => {
  if (a.name === 'reintentar') enviarCola();
  if (a.name === 'listas') sincronizarListas();
});
chrome.runtime.onStartup.addListener(() => { enviarCola(); sincronizarListas(); });
// ── v1.5: Netflix y Crunchyroll (v1.6: y AnimeFLV) ─────────────────────────
const NOMBRE_SERVICIO = {netflix: 'Netflix', crunchyroll: 'Crunchyroll', animeflv: 'AnimeFLV', animefenix: 'AnimeFenix',
  primevideo: 'Prime Video', disneyplus: 'Disney+', max: 'Max', appletv: 'Apple TV+', skyshowtime: 'SkyShowtime',
  movistarplus: 'Movistar Plus+', filmin: 'Filmin', paramountplus: 'Paramount+'};

async function apuntarStreaming(d, accion, perfil, tabId) {
  if (!d || !d.serie) return;
  const ev = {ruta: '/api/streaming/evento', servicio: d.servicio, serie: String(d.serie).slice(0, 300)};
  if (tabId) ev.tabId = tabId;          // v1.22: para avisar dentro del reproductor al apuntarlo
  if (perfil) ev.perfil = String(perfil).slice(0, 60);       // v1.16: de quién es (Netflix)
  if (accion === 'desmarcar') ev.accion = 'desmarcar';
  if (d.temporada) ev.temporada = Number(d.temporada);
  if (d.episodio) ev.episodio = Number(d.episodio);
  if (d.temporada_nombre) ev.temporada_nombre = String(d.temporada_nombre).slice(0, 300);
  if (d.titulo_ep) ev.titulo_ep = String(d.titulo_ep).slice(0, 300);
  if (d.pistas) ev.pistas = String(d.pistas).slice(0, 1500);    // v1.21: por qué no se leyó el episodio
  ev.titulo = ev.serie + (ev.episodio ? ` · T${ev.temporada || 1}:E${ev.episodio}` : '');
  await encolar(ev);
  await enviarCola();
}

chrome.runtime.onMessage.addListener((msg, sender, responder) => {
  // v1.9: AnimeAV1 → «Siguiente automático» marca el episodio también aquí,
  // por si no tienes la sesión de AnimeAV1 abierta (si la tienes, llegan los dos
  // y Miraru se queda con uno: es el mismo anime y episodio).
  if (msg && msg.tipo === 'av1-visto' && Number(msg.mediaId) > 0 && Number(msg.episode) > 0) {
    encolar({mediaId: Number(msg.mediaId), episode: Number(msg.episode), accion: 'marcar',
             slug: String(msg.slug || '').slice(0, 200), titulo: String(msg.titulo || '').slice(0, 300)})
      .then(enviarCola).catch(() => {});
    return false;
  }
  if (msg && msg.tipo === 'streaming-visto') {
    // v1.16: en Netflix va con el nombre del perfil (lo de otra persona no toca tu lista).
    if (msg.datos && msg.datos.servicio === 'netflix' && sender.tab && chrome.scripting) {
      chrome.scripting.executeScript({target: {tabId: sender.tab.id}, world: 'MAIN', func: perfilNetflix})
        .then(r => apuntarStreaming(msg.datos, undefined, (r && r[0] && r[0].result) || '', sender.tab.id))
        .catch(() => apuntarStreaming(msg.datos, undefined, '', sender.tab.id));
    } else apuntarStreaming(msg.datos, undefined, '', sender.tab && sender.tab.id);
    return false;
  }
  // v1.12: un capítulo de manga leído en cualquier web (lector.js)
  if (msg && msg.tipo === 'manga-leido' && msg.titulo && Number(msg.capitulo) > 0) {
    // v1.13: primero directo (así la página puede decir «apuntado» con Deshacer); si Miraru
    // está cerrado, a la cola de siempre.
    // v1.20: con sus otros títulos (inglés, romaji) y, si la web lo da, la obra para avisar de capítulos nuevos.
    const alt = (Array.isArray(msg.alternativos) ? msg.alternativos : []).map(x => String(x).slice(0, 300)).slice(0, 8);
    mandarManga({titulo: String(msg.titulo).slice(0, 300), alternativos: alt, capitulo: Number(msg.capitulo),
                 url: String(msg.url || '').slice(0, 600)})
      .then(r => { seguirObra(msg.obra, r, Number(msg.capitulo)); responder(r); });
    return true;
  }
  if (msg && msg.tipo === 'manga-elegir' && msg.titulo && Number(msg.capitulo) > 0) {
    const alt = (Array.isArray(msg.alternativos) ? msg.alternativos : []).map(x => String(x).slice(0, 300)).slice(0, 8);
    elegirManga({titulo: String(msg.titulo).slice(0, 300), alternativos: alt, capitulo: Number(msg.capitulo),
                 anilist_id: Math.max(0, parseInt(msg.anilist_id, 10) || 0)})
      .then(r => { seguirObra(msg.obra, r, Number(msg.capitulo)); responder(r); });
    return true;
  }
  if (msg && msg.tipo === 'manga-deshacer' && msg.nombre) {
    deshacerManga(msg).then(responder);
    return true;
  }
  // v1.12: historial de Netflix (netflix-historial.js) → Miraru, de golpe
  if (msg && msg.tipo === 'netflix-csv' && sender.tab && chrome.scripting) {
    // En la página de verdad (world MAIN): pulsa «Descargar todo» y se queda con el
    // archivo en vez de descargarlo.
    chrome.scripting.executeScript({target: {tabId: sender.tab.id}, world: 'MAIN', func: capturarCsvNetflix})
      .then(r => responder({csv: (r && r[0] && r[0].result) || ''})).catch(() => responder({csv: ''}));
    return true;
  }
  if (msg && msg.tipo === 'netflix-historial' && Array.isArray(msg.entradas)) {
    importarNetflix(msg.entradas, msg.perfil, msg.mios).then(responder);
    return true;
  }
  // v1.14.2: el nombre del perfil de Netflix (para separar el historial por perfiles)
  if (msg && msg.tipo === 'netflix-perfil' && sender.tab && chrome.scripting) {
    chrome.scripting.executeScript({target: {tabId: sender.tab.id}, world: 'MAIN', func: perfilNetflix})
      .then(r => responder({perfil: (r && r[0] && r[0].result) || ''})).catch(() => responder({perfil: ''}));
    return true;
  }
  if (msg && msg.tipo === 'streaming-ahora') { guardarAhora(msg, sender); return false; }
  if (msg && msg.tipo === 'discord-quitar') {
    puerto().then(p => fetch(`http://127.0.0.1:${p}/api/presencia`, {method: 'DELETE'})).catch(() => {});
    return false;
  }
  if (msg && msg.tipo === 'streaming-desmarcar') { apuntarStreaming(msg.datos, 'desmarcar'); return false; }
  if (msg && msg.tipo === 'deshacer') { deshacer(msg.nombre, msg.episodio).then(responder); return true; }
  if (msg && msg.tipo === 'corregir') { corregirMedia(msg.datos).then(responder); return true; }
  if (msg && msg.tipo === 'semana') { semanaMiraru().then(responder); return true; }
  if (msg && msg.tipo === 'poner-ep') { deshacer(msg.nombre, msg.episodio, '/api/extension/poner').then(responder); return true; }
  if (msg && msg.tipo === 'streaming-visto-marco') {
    // El vídeo de Crunchyroll vive en un marco: el nombre lo tiene la página.
    const tab = sender.tab && sender.tab.id;
    if (tab != null) {
      chrome.tabs.sendMessage(tab, {tipo: 'streaming-datos'}, {frameId: 0})
        .then(apuntarStreaming)
        .catch(async () => { await I18N.cargar(); marcar('?', '#d97706', I18N.tr('No pude leer qué episodio era')); });
    }
    return false;
  }
  if (msg && msg.tipo === 'streaming-sin-datos') {
    I18N.cargar().then(() => apuntarFallo({titulo: NOMBRE_SERVICIO[msg.servicio] || 'Crunchyroll'},
                 I18N.tr('No pude leer el nombre del episodio en la página'))).then(() =>
      marcar('?', '#d97706', I18N.tr('No pude leer qué episodio era')));
    return false;
  }
  if (msg === 'reintentar') enviarCola(true).then(() => responder(true));
  else if (msg === 'listas') sincronizarListas(true).then(responder);
  return true;
});

// «Deshacer» en la ventana de la extensión: quita el último episodio apuntado
// (solo si en Miraru sigues justo en ese episodio).
// v1.9.1: con ruta '/api/extension/poner' es «Poner en el ep N».
// v1.22: «✎ Corregir» lo último apuntado en Series y pelis (nombre, serie o peli, episodio).
async function corregirMedia(c) {
  const {ultimo, historial = []} = await chrome.storage.local.get(['ultimo', 'historial']);
  if (!ultimo || !ultimo.id || !c) return {ok: false, detalle: 'Nada que corregir'};
  try {
    const r = await fetch(`http://127.0.0.1:${await puerto()}/api/extension/corregir`, {
      method: 'POST', headers: {'Content-Type': 'application/json', 'X-Miraru-Extension': '1'},
      body: JSON.stringify({id: ultimo.id, titulo: String(c.titulo || ultimo.nombre).slice(0, 300), tipo: c.tipo,
        temporada: Number(c.temporada) || 0, episodio: Number(c.episodio) || 0,
        antes_t: Number(ultimo.temporada) || 0, antes_e: Number(ultimo.episodio) || 0})});
    const d = await r.json().catch(() => ({}));
    if (!r.ok) return {ok: false, detalle: d.detail || ('Error ' + r.status)};
    const nuevo = Object.assign({}, ultimo, {nombre: d.nombre, accion: d.accion, imagen: d.imagen || '', seccion: 'media',
      temporada: Number(d.temporada) || 0, episodio: Number(d.ep_serie) || null, corregido: true, cuando: Date.now()});
    await chrome.storage.local.set({ultimo: nuevo,
      historial: [nuevo, ...historial.filter(h => !(h.nombre === ultimo.nombre && h.episodio === ultimo.episodio))].slice(0, 8)});
    return {ok: true};
  } catch (_) {
    return {ok: false, detalle: 'Miraru está cerrado'};
  }
}
async function semanaMiraru() {
  try {
    const r = await fetch(`http://127.0.0.1:${await puerto()}/api/extension/semana`,
                          {cache: 'no-store', headers: {'X-Miraru-Extension': '1'}});
    if (r.ok) { const d = await r.json(); await chrome.storage.local.set({semana: d}); return d; }
  } catch (_) { /* cerrado */ }
  const {semana} = await chrome.storage.local.get('semana');
  return semana || null;
}

async function deshacer(nombre, episodio, ruta) {
  if (!nombre || !(episodio > 0)) return {ok: false};
  try {
    const r = await fetch(`http://127.0.0.1:${await puerto()}${ruta || '/api/extension/deshacer'}`, {
      method: 'POST',
      headers: {'Content-Type': 'application/json', 'X-Miraru-Extension': '1'},
      body: JSON.stringify({nombre, episodio}),
    });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) return {ok: false, detalle: d.detail || ('Error ' + r.status)};
    const {ultimo, historial = []} = await chrome.storage.local.get(['ultimo', 'historial']);
    if (ultimo && ultimo.nombre === nombre) {
      const nuevo = Object.assign({}, ultimo, {accion: d.accion, episodio: d.episodios_vistos, estado: d.estado,
        eps_emitidos: d.eps_emitidos, cuando: Date.now(), marcado: Number(d.marcado) || 0});
      await chrome.storage.local.set({ultimo: nuevo,
        historial: historial.filter(h => !(h.nombre === nombre && h.episodio === episodio))});
    }
    return {ok: true, accion: d.accion};
  } catch (_) {
    return {ok: false, detalle: 'Miraru está cerrado'};
  }
}

// v1.6.1: «Ahora» en la ventana de la extensión: lo que suena en la pestaña
// (Netflix, Crunchyroll, AnimeFLV) y cuánto falta para que se apunte. En
// Crunchyroll el progreso llega del marco del vídeo y el nombre de la página.
async function guardarAhora(msg, sender) {
  const tab = sender.tab && sender.tab.id;
  if (tab == null) return;
  const {ahora} = await chrome.storage.session.get('ahora').catch(() => ({}));
  const antes = ahora && ahora.tab === tab ? ahora : {tab};
  const nuevo = Object.assign({}, antes, {cuando: Date.now()});
  if (msg.servicio) nuevo.servicio = msg.servicio;
  if ('datos' in msg) nuevo.datos = msg.datos;
  if (msg.progreso != null) nuevo.progreso = msg.progreso;
  if (msg.umbral) nuevo.umbral = msg.umbral;
  if (msg.duracion) nuevo.duracion = msg.duracion;
  if (msg.estado) nuevo.estado = msg.estado;
  await chrome.storage.session.set({ahora: nuevo}).catch(() => {});
  avisarDiscord(nuevo);
}

// v1.19: Discord Rich Presence. Mientras suena algo, cada 15 s se le cuenta a
// Miraru (que habla con la app de Discord del PC). Si dejan de llegar, Miraru
// lo quita solo a los 75 s.
let ultimoDiscord = 0;
async function avisarDiscord(ahora) {
  const d = ahora && ahora.datos;
  if (!d || !(d.serie || d.titulo) || Date.now() - ultimoDiscord < 15000) return;
  const {discord = true} = await chrome.storage.local.get('discord').catch(() => ({}));
  if (discord === false) return;
  ultimoDiscord = Date.now();
  try {
    await fetch(`http://127.0.0.1:${await puerto()}/api/presencia`, {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({servicio: ahora.servicio || d.servicio || '', serie: d.serie || '', titulo: d.titulo || '',
                            temporada: d.temporada || null, episodio: d.episodio || null}),
    });
  } catch (_) { /* Miraru cerrado: no pasa nada */ }
}

// ── v1.6.2: actualizarse desde la propia extensión ────────────────────────
// Miraru trae dentro la última versión. Si es más nueva que esta, la ventana
// lo avisa (y el icono enseña «↑»). Al pulsar «Actualizar», Miraru copia los
// archivos a la carpeta de la extensión y aquí se recarga (chrome.runtime.reload).
// Tras recargar se comprueba si de verdad cambió la versión: si no, es que la
// extensión está cargada desde otra carpeta y la ventana explica qué hacer.
function versionMayor(a, b) {
  const pa = String(a || '').split('.').map(Number), pb = String(b || '').split('.').map(Number);
  for (let i = 0; i < Math.max(pa.length, pb.length); i++) {
    const x = pa[i] || 0, y = pb[i] || 0;
    if (x !== y) return x > y;
  }
  return false;
}

// v1.11.1: instalada desde Edge Add-ons u Opera Add-ons (la tienda añade
// update_url al manifest) → se actualiza sola desde la tienda, no desde Miraru.
const DE_TIENDA = !!chrome.runtime.getManifest().update_url;

async function sinNadaAbierto() {
  try {
    const pestañas = await chrome.tabs.query({url: ['*://*.netflix.com/watch/*', '*://*.crunchyroll.com/*watch*', '*://animeav1.com/media/*']});
    return !pestañas.length;
  } catch (_) { return false; }
}

async function buscarActualizacion() {
  const mia = chrome.runtime.getManifest().version;
  try {
    const r = await fetch(`http://127.0.0.1:${await puerto()}/api/extension/version`, {cache: 'no-store'});
    if (!r.ok) return null;
    const d = await r.json();
    const hay = !DE_TIENDA && versionMayor(d.version, mia);
    saludar();
    await chrome.storage.local.set({actualizacion: hay ? {version: d.version, carpeta: d.carpeta, cuando: Date.now()} : null});
    if (hay) {
      await chrome.action.setBadgeBackgroundColor({color: '#2563eb'});
      await chrome.action.setBadgeText({text: '↑'});
      await I18N.cargar();
      await chrome.action.setTitle({title: 'Miraru — ' + I18N.tr('Versión {v} de la extensión lista para instalar', {v: d.version})});
    }
    // v1.13.1: se actualiza sola si no estás viendo nada (recargar corta el
    // seguimiento de la pestaña que tengas abierta en una web de anime).
    if (hay && await sinNadaAbierto()) {
      const r = await actualizarExtension();
      if (r && r.ok) return d.version;
    }
    return hay ? d.version : null;
  } catch (_) {
    return null;                       // Miraru cerrado: ya se mirará
  }
}

async function actualizarExtension() {
  const mia = chrome.runtime.getManifest().version;
  let d;
  try {
    const r = await fetch(`http://127.0.0.1:${await puerto()}/api/extension/actualizar`, {
      method: 'POST', headers: {'X-Miraru-Extension': '1'}});
    d = await r.json().catch(() => ({}));
    if (!r.ok) return {ok: false, detalle: d.detail || ('Error ' + r.status)};
  } catch (_) {
    return {ok: false, detalle: 'Miraru está cerrado: ábrelo y vuelve a intentarlo'};
  }
  await chrome.storage.local.set({actualizando: {de: mia, a: d.version, carpeta: d.carpeta, cuando: Date.now()}});
  setTimeout(() => chrome.runtime.reload(), 300);      // que la ventana reciba la respuesta
  return {ok: true, version: d.version};
}

// Al arrancar tras una recarga: ¿se actualizó de verdad?
async function comprobarActualizacion() {
  const {actualizando} = await chrome.storage.local.get('actualizando');
  if (!actualizando) return;
  const mia = chrome.runtime.getManifest().version;
  const ok = !versionMayor(actualizando.a, mia);
  await chrome.storage.local.set({actualizando: null,
    resultadoActualizacion: {ok, version: mia, esperada: actualizando.a, carpeta: actualizando.carpeta, cuando: Date.now()}});
  if (ok) {
    await chrome.storage.local.set({actualizacion: null});
    await I18N.cargar();
    await marcar('✓', '#16a34a', I18N.tr('Extensión actualizada a la versión {v}', {v: mia}));
  }
}
comprobarActualizacion().then(buscarActualizacion);
chrome.alarms.create('actualizacion', {periodInMinutes: 30, delayInMinutes: 2});   // v1.14.2: antes cada 3 h
chrome.alarms.onAlarm.addListener(a => { if (a.name === 'actualizacion') buscarActualizacion(); });
chrome.runtime.onMessage.addListener((msg, _s, responder) => {
  if (msg === 'buscar-actualizacion') { buscarActualizacion().then(responder); return true; }
  if (msg === 'actualizar-extension') { actualizarExtension().then(responder); return true; }
  return false;
});

// ── v1.7: Miraru conoce a su extensión (para la guía en 127.0.0.1:8765/extension)
// y la extensión usa el idioma de Miraru si no eliges otro.
async function saludar() {
  const base = `http://127.0.0.1:${await puerto()}`;
  try {
    await fetch(base + '/api/extension/hola', {method: 'POST',
      headers: {'Content-Type': 'application/json', 'X-Miraru-Extension': '1'},
      body: JSON.stringify({id: chrome.runtime.id, version: chrome.runtime.getManifest().version})});
    const l = await (await fetch(base + '/api/lang', {cache: 'no-store'})).json();
    if (l && l.lang) await chrome.storage.local.set({idiomaMiraru: l.lang});
  } catch (_) { /* Miraru cerrado */ }
}

// La guía servida por Miraru (http://127.0.0.1:<puerto>/extension) habla con la
// extensión por aquí: solo páginas de este PC (manifest: externally_connectable).
async function sesionAnimeAV1() {
  try {
    const r = await fetch('https://animeav1.com/cuenta/listas/__data.json', {credentials: 'include', cache: 'no-store'});
    if (r.status === 401 || r.status === 403) return 'no';
    const j = await r.json();
    const error = (j.nodes || []).some(n => n && n.type === 'error') || j.type === 'error' || j.type === 'redirect';
    return !r.ok || error ? 'no' : 'si';
  } catch (_) { return '?'; }
}
chrome.runtime.onMessageExternal.addListener((msg, sender, responder) => {
  if (!/^http:\/\/(127\.0\.0\.1|localhost|miraru\.localhost)(:\d+)?\//.test(sender.url || '')) return false;
  if (msg && msg.tipo === 'guia-estado') {
    chrome.storage.local.get(['ultimo', 'idioma', 'idiomaMiraru', 'cola']).then(d => responder({
      version: chrome.runtime.getManifest().version, ultimo: d.ultimo || null,
      idioma: d.idioma || '', idiomaMiraru: d.idiomaMiraru || '', guardados: (d.cola || []).length}));
    return true;
  }
  if (msg && msg.tipo === 'guia-sesion-av1') { sesionAnimeAV1().then(responder); return true; }
  if (msg && msg.tipo === 'guia-idioma') {
    chrome.storage.local.set({idioma: ['es', 'en', 'fr', 'de', 'pt'].includes(msg.idioma) ? msg.idioma : ''}).then(() => responder(true));
    return true;
  }
  return false;
});
chrome.runtime.onStartup.addListener(saludar);
saludar();

// ── v1.10: Miraru Plus ─────────────────────────────────────────────────────
// «Saltar opening» y «Siguiente automático» son de Miraru Plus. La extensión
// pregunta a Miraru (que es quien sabe si lo has comprado) y lo guarda en
// `miraruPlus` {plus, ts}: el reproductor y la ventanita lo leen de ahí. Si
// Miraru está cerrado se queda lo último que dijo, durante una semana.
const PLUS_GRACIA = 7 * 24 * 3600 * 1000;
async function comprobarPlus() {
  try {
    const r = await fetch(`http://127.0.0.1:${await puerto()}/api/extension/plus`,
                          {cache: 'no-store', headers: {'X-Miraru-Extension': '1'}});
    if (r.ok) {
      const plus = !!(await r.json()).plus;
      await chrome.storage.local.set({miraruPlus: {plus, ts: Date.now()}});
      return plus;
    }
    if (r.status === 404) {                     // Miraru anterior a 2.18: sin Plus
      await chrome.storage.local.set({miraruPlus: {plus: false, ts: Date.now()}});
      return false;
    }
  } catch (_) { /* Miraru cerrado */ }
  const {miraruPlus} = await chrome.storage.local.get('miraruPlus');
  if (miraruPlus && miraruPlus.plus && Date.now() - (miraruPlus.ts || 0) > PLUS_GRACIA) {
    await chrome.storage.local.set({miraruPlus: {plus: false, ts: miraruPlus.ts}});
    return false;
  }
  return !!(miraruPlus && miraruPlus.plus);
}
// v1.17: la apariencia de Miraru (solo Plus). Se guarda para pintarla al instante.
async function aparienciaMiraru() {
  try {
    const r = await fetch(`http://127.0.0.1:${await puerto()}/api/extension/apariencia`,
                          {cache: 'no-store', headers: {'X-Miraru-Extension': '1'}});
    if (r.ok) {
      const d = await r.json();
      await chrome.storage.local.set({miraruApariencia: d});
      return d;
    }
  } catch (_) { /* Miraru cerrado: la guardada */ }
  const {miraruApariencia} = await chrome.storage.local.get('miraruApariencia');
  const {miraruPlus} = await chrome.storage.local.get('miraruPlus');
  return miraruPlus && miraruPlus.plus ? miraruApariencia : {plus: false, theme: (miraruApariencia || {}).theme || ''};
}
async function abrirPlus(seccion) {
  chrome.tabs.create({url: `http://127.0.0.1:${await puerto()}/app#plus${seccion ? '=' + seccion : ''}`});
}
comprobarPlus();
chrome.alarms.create('plus', {periodInMinutes: 30, delayInMinutes: 1});
chrome.alarms.onAlarm.addListener(a => { if (a.name === 'plus') comprobarPlus(); });
chrome.runtime.onStartup.addListener(comprobarPlus);
chrome.runtime.onMessage.addListener((msg, _s, responder) => {
  if (msg && msg.tipo === 'plus?') { comprobarPlus().then(plus => responder({plus})); return true; }
  if (msg && msg.tipo === 'apariencia') { aparienciaMiraru().then(responder); return true; }
  if (msg && msg.tipo === 'abrir-plus') { abrirPlus(msg.seccion || 'saltar'); return false; }
  return false;
});

// ── v1.11: «Retomar por donde lo dejaste» ─────────────────────────────────
// El reproductor de AnimeAV1 dice por qué minuto vas; aquí se guarda el último
// y se manda a Miraru, que al volver a abrirlo (tras apagar el PC, por ejemplo)
// te ofrece seguir justo ahí. Si Miraru está cerrado, se manda cuando vuelva.
async function mandarProgreso(p) {
  if (p) await chrome.storage.local.set({av1Progreso: p});
  const {av1Progreso} = await chrome.storage.local.get('av1Progreso');
  if (!av1Progreso || av1Progreso.enviado) return;
  try {
    const r = await fetch(`http://127.0.0.1:${await puerto()}/api/extension/progreso`, {method: 'POST',
      headers: {'Content-Type': 'application/json', 'X-Miraru-Extension': '1'}, body: JSON.stringify(av1Progreso)});
    if (r.ok) await chrome.storage.local.set({av1Progreso: Object.assign({}, av1Progreso, {enviado: true})});
  } catch (_) { /* Miraru cerrado: se reintenta con la cola */ }
}
chrome.alarms.onAlarm.addListener(a => { if (a.name === 'reintentar') mandarProgreso(); });
chrome.runtime.onMessage.addListener((msg) => {
  if (msg && msg.tipo === 'av1-progreso' && msg.slug && Number(msg.episode) > 0) {
    mandarProgreso({mediaId: Number(msg.mediaId) || 0, slug: String(msg.slug).slice(0, 200),
      episode: Number(msg.episode), titulo: String(msg.titulo || '').slice(0, 200),
      t: Number(msg.t) || 0, d: Number(msg.d) || 0, url: String(msg.url || '').slice(0, 400), ts: Date.now()});
  }
  return false;
});


// ── v1.12: manga en cualquier web y tu historial de Netflix ─────────────────
// El lector de manga necesita leer las páginas que visitas: se pide permiso
// (opcional) desde la ventana de la extensión y solo entonces se activa.
const LECTOR_ID = 'miraru-lector-manga';
const NO_MANGA = ['*://*.netflix.com/*', '*://*.crunchyroll.com/*', '*://animeav1.com/*', '*://*.animeflv.net/*', '*://*.animefenix.vip/*',
  '*://*.youtube.com/*', '*://*.google.com/*', '*://*.twitch.tv/*', '*://127.0.0.1/*', '*://localhost/*',
  '*://miraru.localhost/*', '*://*.microsoft.com/*', '*://*.github.com/*'];

async function lectorActivo() {
  try { return await chrome.permissions.contains({origins: ['https://*/*']}); } catch (_) { return false; }
}
const JS_LECTOR = ['reglas.js', 'lector.js'];
async function registrarLector() {
  if (!chrome.scripting) return false;
  const activo = await lectorActivo();
  const ya = await chrome.scripting.getRegisteredContentScripts({ids: [LECTOR_ID]}).catch(() => []);
  if (!activo) {
    if (ya.length) await chrome.scripting.unregisterContentScripts({ids: [LECTOR_ID]}).catch(() => {});
    return false;
  }
  if (!ya.length) {
    await chrome.scripting.registerContentScripts([{id: LECTOR_ID, js: JS_LECTOR, matches: ['https://*/*'],
      excludeMatches: NO_MANGA, runAt: 'document_idle', allFrames: false, persistAcrossSessions: true}]).catch(() => {});
  } else if ((ya[0].js || []).join() !== JS_LECTOR.join()) {
    // v1.23: quien ya lo tenía registrado sin reglas.js lo recibe al actualizar.
    await chrome.scripting.updateContentScripts([{id: LECTOR_ID, js: JS_LECTOR}]).catch(() => {});
  }
  return true;
}
chrome.runtime.onInstalled.addListener(() => { registrarLector(); });
chrome.runtime.onStartup.addListener(() => { registrarLector(); });
if (chrome.permissions && chrome.permissions.onAdded) chrome.permissions.onAdded.addListener(() => registrarLector());
if (chrome.permissions && chrome.permissions.onRemoved) chrome.permissions.onRemoved.addListener(() => registrarLector());
chrome.runtime.onMessage.addListener((msg, _s, responder) => {
  if (msg && msg.tipo === 'lector-estado') { lectorActivo().then(a => responder({activo: a})); return true; }
  if (msg && msg.tipo === 'lector-activar') { registrarLector().then(a => responder({activo: a})); return true; }
  return false;
});

async function mandarManga(ev) {
  const base = `http://127.0.0.1:${await puerto()}`;
  try {
    const r = await fetch(base + '/api/extension/manga', {
      method: 'POST', headers: {'Content-Type': 'application/json', 'X-Miraru-Extension': '1'}, body: JSON.stringify(ev)});
    if (r.ok) return await r.json();
    if (r.status < 500) return {ok: false};
  } catch (_) {}
  await encolar({ruta: '/api/extension/manga', servicio: 'manga', ...ev});
  enviarCola();
  return {ok: false, guardado: true};
}

async function elegirManga(ev) {
  const base = `http://127.0.0.1:${await puerto()}`;
  try {
    const r = await fetch(base + '/api/extension/manga/elegir', {
      method: 'POST', headers: {'Content-Type': 'application/json', 'X-Miraru-Extension': '1'}, body: JSON.stringify(ev)});
    return r.ok ? await r.json() : {ok: false};
  } catch (_) { return {ok: false}; }
}

// ── v1.20: capítulos nuevos de lo que lees ─────────────────────────────────
// Las obras de ManhwaWeb que lees se guardan aquí (máx. 40). Cada 6 h se mira
// su lista de capítulos; si hay alguno por delante del que llevas, sale en el
// icono (número) y en la ventana de la extensión, con su enlace.
const SEGUIDAS_MAX = 40;
async function seguirObra(obra, r, cap) {
  if (!obra || !obra.id || !obra.sitio || !r || !r.ok || !r.nombre) return;
  if (!/^[a-z0-9-]+_\d+$/i.test(obra.id)) return;
  const {mangaSeguidas = {}} = await chrome.storage.local.get('mangaSeguidas');
  const leido = Math.max(Number(cap) || 0, Number(r.episodios_vistos) || 0, (mangaSeguidas[obra.id] || {}).leido || 0);
  mangaSeguidas[obra.id] = {sitio: obra.sitio, nombre: String(r.nombre).slice(0, 200), imagen: String(r.imagen || '').slice(0, 400),
                            url: String(obra.url || '').slice(0, 400), leido, ultimo: Math.max(Number(obra.ultimo) || 0, leido),
                            visto: Date.now()};
  const ids = Object.keys(mangaSeguidas).sort((a, b) => (mangaSeguidas[b].visto || 0) - (mangaSeguidas[a].visto || 0));
  for (const id of ids.slice(SEGUIDAS_MAX)) delete mangaSeguidas[id];
  await chrome.storage.local.set({mangaSeguidas});
  await pintarNuevos();
}
function nuevosDe(seguidas) {
  return Object.entries(seguidas || {}).filter(([, o]) => o.ultimo > o.leido)
    .map(([id, o]) => ({id, ...o, nuevos: Math.max(1, Math.floor(o.ultimo) - Math.floor(o.leido))}))
    .sort((a, b) => b.nuevos - a.nuevos);
}
async function pintarNuevos() {
  try {
    const {mangaSeguidas = {}} = await chrome.storage.local.get('mangaSeguidas');
    const n = nuevosDe(mangaSeguidas).length;
    const t = await chrome.action.getBadgeText({});
    const c = await chrome.action.getBadgeBackgroundColor({});
    const mio = Array.isArray(c) && c[0] === 225 && c[1] === 29 && c[2] === 72;   // #e11d48
    if (n && (!t || mio)) {                 // no tapa otra marca (guardados, actualización)
      await chrome.action.setBadgeBackgroundColor({color: '#e11d48'});
      await chrome.action.setBadgeText({text: String(Math.min(n, 99))});
    } else if (!n && mio && /^\d+$/.test(t)) {
      await chrome.action.setBadgeText({text: ''});
    }
  } catch (_) {}
}
async function buscarCapitulosNuevos() {
  if (!(await lectorActivo())) return;
  const {mangaSeguidas = {}} = await chrome.storage.local.get('mangaSeguidas');
  for (const [id, o] of Object.entries(mangaSeguidas)) {
    if (o.sitio !== 'manhwaweb') continue;
    try {
      const r = await fetch('https://api.manhwaweb.com/manhwa/see/' + encodeURIComponent(id), {credentials: 'omit'});
      if (!r.ok) continue;
      const d = await r.json();
      const caps = (Array.isArray(d.chapters) ? d.chapters : []).map(c => Number(c && c.chapter)).filter(x => x > 0);
      if (caps.length) o.ultimo = Math.max(...caps);
    } catch (_) {}
    await new Promise(res => setTimeout(res, 1500));   // sin prisas con su servidor
  }
  await chrome.storage.local.set({mangaSeguidas});
  await pintarNuevos();
}
chrome.alarms.create('capitulos-nuevos', {periodInMinutes: 360, delayInMinutes: 3});
chrome.alarms.onAlarm.addListener(a => { if (a.name === 'capitulos-nuevos') buscarCapitulosNuevos(); });
chrome.runtime.onMessage.addListener((msg, _s, responder) => {
  if (msg && msg.tipo === 'manga-nuevos') {
    chrome.storage.local.get('mangaSeguidas').then(({mangaSeguidas = {}}) => responder({nuevos: nuevosDe(mangaSeguidas)}));
    return true;
  }
  if (msg && msg.tipo === 'manga-nuevos-visto' && msg.id) {
    chrome.storage.local.get('mangaSeguidas').then(async ({mangaSeguidas = {}}) => {
      const o = mangaSeguidas[msg.id];
      if (o && msg.quitar) delete mangaSeguidas[msg.id];
      await chrome.storage.local.set({mangaSeguidas});
      await pintarNuevos();
      responder({ok: true});
    });
    return true;
  }
  return false;
});

async function deshacerManga(m) {
  const base = `http://127.0.0.1:${await puerto()}`;
  try {
    const r = await fetch(base + '/api/extension/manga/deshacer', {
      method: 'POST', headers: {'Content-Type': 'application/json', 'X-Miraru-Extension': '1'},
      body: JSON.stringify({nombre: String(m.nombre).slice(0, 300), capitulo: Number(m.capitulo) || 0,
                            anterior: Number(m.anterior) || 0, accion: String(m.accion || '').slice(0, 20)})});
    return r.ok ? await r.json() : {ok: false};
  } catch (_) { return {ok: false}; }
}

// Se ejecuta DENTRO de la página de Netflix (no puede usar nada de fuera).
async function capturarCsvNetflix() {
  const boton = [...document.querySelectorAll('button,a')].find(x => /descargar todo|download all|tout télécharger|alle herunterladen/i.test(x.textContent || ''));
  if (!boton) return '';
  let csv = '';
  const crear = URL.createObjectURL, clic = HTMLAnchorElement.prototype.click;
  URL.createObjectURL = function (b) { try { b.text().then(t => { csv = t; }); } catch (e) {} return crear.call(URL, b); };
  HTMLAnchorElement.prototype.click = function () { if (this.download || /^blob:/.test(this.href)) return; return clic.call(this); };
  try {
    boton.click();
    for (let i = 0; i < 60 && !csv; i++) await new Promise(r => setTimeout(r, 250));
  } finally {
    URL.createObjectURL = crear;
    HTMLAnchorElement.prototype.click = clic;
  }
  return /^Title,Date/i.test(csv) || /^\ufeff?"?[^\n]*,[^\n]*\n/.test(csv) ? csv : '';
}

// Se ejecuta DENTRO de la página de Netflix: el nombre del perfil que estás usando.
function perfilNetflix() {
  const limpio = t => String(t || '').replace(/\s+/g, ' ').trim().slice(0, 60);
  try {
    const m = window.netflix && window.netflix.reactContext && window.netflix.reactContext.models;
    const n = m && m.userInfo && m.userInfo.data && m.userInfo.data.name;
    if (n) return limpio(n);
  } catch (e) {}
  for (const sel of ['[data-uia="profile-name"]', '[data-uia*="profile-name"]', '.profile-name', '[data-uia="account-profile-name"]']) {
    const el = document.querySelector(sel);
    if (el && limpio(el.textContent)) return limpio(el.textContent);
  }
  const h = [...document.querySelectorAll('h1,h2,h3')].map(x => x.textContent || '').find(t => /\b(de|for|von|pour)\s+\S/i.test(t) && /activ|visionado|viewing|historial/i.test(t));
  const m2 = h && h.match(/\b(?:de|for|von|pour)\s+(.+)$/i);
  return m2 ? limpio(m2[1]) : '';
}

async function importarNetflix(entradas, perfil, mios) {
  const base = `http://127.0.0.1:${await puerto()}`;
  try {
    const r = await fetch(base + '/api/importar/netflix', {
      method: 'POST', headers: {'Content-Type': 'application/json', 'X-Miraru-Extension': '1'},
      body: JSON.stringify({entradas: entradas.slice(0, 20000).map(e => ({titulo: String(e.titulo || '').slice(0, 400),
                                                                          fecha: String(e.fecha || '').slice(0, 40)})),
                            perfil: String(perfil || '').slice(0, 60),
                            ...(Array.isArray(mios) ? {mios: mios.map(x => String(x).slice(0, 60))} : {})}),
    });
    const d = await r.json().catch(() => ({}));
    return r.ok ? {ok: true, trabajo: d.trabajo, base} : {ok: false, error: d.detail || ('Error ' + r.status)};
  } catch (_) {
    return {ok: false, error: 'cerrado'};
  }
}

chrome.runtime.onMessage.addListener((msg, _s, responder) => {
  if (msg && msg.tipo === 'trabajo-estado' && /^[a-f0-9]{6,32}$/.test(String(msg.id || ''))) {
    puerto().then(p => fetch(`http://127.0.0.1:${p}/api/trabajos/${msg.id}`))
      .then(r => r.ok ? r.json() : null).then(responder).catch(() => responder(null));
    return true;
  }
  if (msg && msg.tipo === 'abrir-miraru') {
    puerto().then(p => chrome.tabs.create({url: `http://127.0.0.1:${p}/app`}));
    return false;
  }
  return false;
});


// ── v1.16: más plataformas (Prime Video, Disney+, Max…) y perfiles de Netflix ──
// Se activan desde la ventana (permiso opcional: actualizar la extensión no la
// desactiva a nadie por pedir permisos nuevos).
const PLATAFORMAS_ID = 'miraru-plataformas';
const PLATAFORMAS = ['https://www.primevideo.com/*', 'https://*.primevideo.com/*', 'https://www.amazon.es/*', 'https://www.amazon.com/*',
  'https://www.disneyplus.com/*', 'https://play.max.com/*', 'https://*.max.com/*', 'https://play.hbomax.com/*', 'https://tv.apple.com/*',
  'https://www.skyshowtime.com/*', 'https://*.skyshowtime.com/*', 'https://ver.movistarplus.es/*', 'https://*.movistarplus.es/*',
  'https://www.filmin.es/*', 'https://*.filmin.es/*', 'https://www.paramountplus.com/*'];
// En Amazon solo el reproductor de vídeo, no la tienda.
const PLATAFORMAS_MATCHES = PLATAFORMAS.filter(u => !/amazon\./.test(u)).concat(
  ['https://www.amazon.es/gp/video/*', 'https://www.amazon.com/gp/video/*', 'https://www.amazon.es/*/dp/*', 'https://www.amazon.com/*/dp/*']);

async function plataformasActivas() {
  try { return await chrome.permissions.contains({origins: PLATAFORMAS}); } catch (_) { return false; }
}
async function registrarPlataformas() {
  if (!chrome.scripting) return false;
  const activo = await plataformasActivas();
  const ya = await chrome.scripting.getRegisteredContentScripts({ids: [PLATAFORMAS_ID]}).catch(() => []);
  if (!activo) {
    if (ya.length) await chrome.scripting.unregisterContentScripts({ids: [PLATAFORMAS_ID]}).catch(() => {});
    return false;
  }
  if (!ya.length) {
    await chrome.scripting.registerContentScripts([{id: PLATAFORMAS_ID, js: ['streaming.js'], matches: PLATAFORMAS_MATCHES,
      runAt: 'document_idle', allFrames: false, persistAcrossSessions: true}]).catch(() => {});
  }
  return true;
}
chrome.runtime.onInstalled.addListener(() => { registrarPlataformas(); });
chrome.runtime.onStartup.addListener(() => { registrarPlataformas(); });

// v1.21: al actualizarse, las pestañas de series ya abiertas se quedaban con el
// script viejo (que ya no puede hablar con la extensión) hasta recargarlas con F5.
// Ahora se les pone el nuevo solo: el episodio que estás viendo se sigue apuntando.
const RE_STREAMING = /^https:\/\/(www\.netflix\.com\/watch\/|([\w-]+\.)*(primevideo\.com|disneyplus\.com|max\.com|hbomax\.com|skyshowtime\.com|movistarplus\.es|filmin\.(es|pt)|paramountplus\.com)\/|tv\.apple\.com\/|www\.amazon\.(es|com)\/(gp\/video|.*\/dp\/))/;
async function reinyectarStreaming() {
  if (!chrome.scripting || !chrome.tabs) return 0;
  let n = 0;
  const pestañas = await chrome.tabs.query({}).catch(() => []);
  for (const t of pestañas) {
    if (!t.id || !RE_STREAMING.test(t.url || '')) continue;
    try { await chrome.scripting.executeScript({target: {tabId: t.id}, files: ['streaming.js']}); n++; } catch (_) { /* sin permiso: nada */ }
  }
  return n;
}
chrome.runtime.onInstalled.addListener(({reason}) => { if (reason === 'update') reinyectarStreaming(); });
if (chrome.permissions && chrome.permissions.onAdded) chrome.permissions.onAdded.addListener(() => registrarPlataformas());
if (chrome.permissions && chrome.permissions.onRemoved) chrome.permissions.onRemoved.addListener(() => registrarPlataformas());

async function perfilesMiraru(metodo, cuerpo) {
  try {
    const r = await fetch(`http://127.0.0.1:${await puerto()}/api/streaming/perfiles`, {
      method: metodo || 'GET', headers: {'Content-Type': 'application/json', 'X-Miraru-Extension': '1'},
      body: cuerpo ? JSON.stringify(cuerpo) : undefined});
    return r.ok ? await r.json() : null;
  } catch (_) { return null; }
}
chrome.runtime.onMessage.addListener((msg, sender, responder) => {
  if (msg && msg.tipo === 'plataformas-estado') { plataformasActivas().then(a => responder({activo: a, origenes: PLATAFORMAS})); return true; }
  if (msg && msg.tipo === 'plataformas-activar') { registrarPlataformas().then(a => responder({activo: a})); return true; }
  // ¿Este perfil de Netflix es tuyo? (lo pregunta streaming.js una vez por perfil)
  if (msg && msg.tipo === 'netflix-perfil-estado' && sender.tab && chrome.scripting) {
    chrome.scripting.executeScript({target: {tabId: sender.tab.id}, world: 'MAIN', func: perfilNetflix})
      .then(async r => {
        const perfil = (r && r[0] && r[0].result) || '';
        const d = perfil ? await perfilesMiraru() : null;
        responder({perfil, estado: d ? ((d.netflix || {})[perfil] || '') : 'sin-miraru'});
      }).catch(() => responder({perfil: '', estado: ''}));
    return true;
  }
  if (msg && msg.tipo === 'netflix-perfil-decidir' && msg.perfil) {
    perfilesMiraru('POST', {servicio: 'netflix', perfil: String(msg.perfil).slice(0, 60), mio: !!msg.mio}).then(responder);
    return true;
  }
  return false;
});

// ── v1.23: reglas de webs que se actualizan solas (reglas.json, solo datos) ──
// La copia que trae la extensión y, cada 12 h, la última de GitHub. Se guarda
// solo si pasa la validación y es más nueva que la que ya hay.
const REGLAS_URL = 'https://raw.githubusercontent.com/lucasusamentiaga/Miraru/main/static/extension-animeav1/reglas.json';
async function guardarReglas(datos, origen) {
  const limpias = self.MiraruReglas && self.MiraruReglas.validar(datos);
  if (!limpias) return false;
  const {reglas} = await chrome.storage.local.get('reglas');
  if (reglas && reglas.version >= limpias.version) return false;
  await chrome.storage.local.set({reglas: Object.assign(limpias, {origen, fecha: Date.now()})});
  return true;
}
async function actualizarReglas() {
  try {
    const local = await (await fetch(chrome.runtime.getURL('reglas.json'))).json();
    await guardarReglas(local, 'extension');
  } catch (_) { /* nada */ }
  try {
    const r = await fetch(REGLAS_URL, {cache: 'no-store', credentials: 'omit'});
    if (r.ok) await guardarReglas(await r.json(), 'remoto');
  } catch (_) { /* sin red: las que hay */ }
}
chrome.alarms.create('reglas', {periodInMinutes: 720, delayInMinutes: 1});
chrome.alarms.onAlarm.addListener(a => { if (a.name === 'reglas') actualizarReglas(); });
chrome.runtime.onInstalled.addListener(() => { actualizarReglas(); });
