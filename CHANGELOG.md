# Changelog

## v2.18.52 — La copia avisa si no llega a su carpeta

- **Copia en una unidad que no está** (Google Drive cerrado, un USB quitado): antes no se hacía, la ventana decía
  «Tu lista está a salvo» y el registro se llenaba de `WinError 3` cada 30 s. Ahora `copia_nube.disponible()`,
  `estado()["disponible"]`, aviso «No llego a la carpeta de la copia» (con «Abre Google Drive…» si es Google Drive),
  «Termina de preparar Miraru» la cuenta como pendiente y el registro avisa una vez por hora.
- **Google Drive reconocido** por «Mi unidad / My Drive» aunque no se detecte la app.
- **Registro**: el anterior se guarda como `anime_tracker.log.1` al arrancar (antes se vaciaba).

## v2.18.51 — Extensión 1.23: comparte tu semana y reglas que se actualizan solas

- **Reglas de webs remotas** (`reglas.json` + `reglas.js`): selectores de las plataformas (Prime Video, Disney+, Max…)
  y reglas del lector de manga por dominio, descargadas cada 12 h de GitHub (`main`). Solo datos: `validar()` tira
  campos desconocidos, limita tamaños, exige un grupo en los patrones y descarta cuantificadores anidados. Se guardan
  solo si la `version` es mayor. El lector se registra con `['reglas.js', 'lector.js']` (y se actualiza a quien lo
  tenía registrado sin `reglas.js`).
- **«Mi semana» para compartir** (`tarjeta.js`): botón «Compartir» en «Esta semana» de la ventana de la extensión;
  imagen 1080×1350 con el sello, las cifras de la semana y el pie de la Store; se copia al portapapeles o se descarga.
- **Nombre y descripción de la extensión** pensados para las búsquedas de las tiendas (anime, manga, series y pelis)
  en 5 idiomas. «No se pudo» traducido en la ventana.

## v2.18.50 — Trakt para todos y cobro de Plus a prueba de fallos

- **Trakt en Production**: Trakt concedió la app de Production (292289); su Client ID va en `trakt.CLIENT_ID` y la
  conexión se ofrece a todo el mundo (antes solo a quien tuviera `trakt_client_id` en la config).
- **Pago de Plus que tarda en confirmarse**: si la Store cobra pero la licencia aún no aparece, Miraru pregunta varias
  veces, responde «Pago hecho. Plus se activará en unos minutos» (antes salía «No se pudo abrir la compra») y la ventana
  sigue mirando cada 20 s durante 5 minutos.
- **Errores de red de la Store al comprar**: ya no se tratan como «cancelado»; se prueba la compra por el id del
  complemento (ids fijos en `plus.STORE_IDS`, sin búsqueda previa).
- **Oferta de bienvenida**: no se enseña (ni se gasta su ventana de 72 h) hasta que la Store confirme que el complemento
  `miraru_plus_bienvenida` está publicado (`plus.a_la_venta`, config `plus_en_store`; los ocultos se buscan por id).
- **Sin internet**: preguntar a la Store se intenta una vez cada 15 min, no un hilo por cada consulta de Plus.

## v2.18.49 — Ajustes del navegador en la dirección corta

- **Dirección corta**: al llegar desde `127.0.0.1:8765` a `miraru.localhost` se traían los ajustes de `127.0.0.1`
  (viejos) y no los de `miraru.localhost:8765` (los de verdad). Ahora la dirección corta, la primera vez, pasa una vez
  por la de siempre y se trae sus ajustes (tema, idioma, filtros). Comprobado en Chrome con los dos puertos.

## v2.18.48 — Inicio con racha y «lo que falta», cumpleaños, dirección corta

- **Inicio**: la racha en una tarjeta grande (llama, días de la semana, próxima meta y récord); **«Termina de preparar
  Miraru»** (`/api/inicio/pendientes`, `puesta_a_punto.py`): extensión, copia de seguridad, Telegram, TMDB, listas y
  Trakt, con enlace a cada sitio y «No mostrar esto»; el zorro saluda junto a «Bienvenido»; fuera «✓ N completados»;
  logo y título más pequeños para que todo quepa; «▶ Continuar» se pliega (se recuerda).
- **Cumpleaños**: escena a pantalla completa con tarta, velas que se soplan, confeti en canvas, zorro con gorro,
  «Tu año en Miraru» (`regalos.recuerdo`: episodios, títulos y el más visto) y el regalo; ahora la ve todo el mundo
  (antes no salía con Plus de pago y sin regalo). Vista previa: `/#feliz-cumple`.
- **Dirección corta** `http://miraru.localhost/` (puerto 80 si está libre, misma app y sin repetir el arranque; si no,
  sigue `miraru.localhost:8765`). Los ajustes del navegador se llevan a la dirección nueva.
- **Lista**: «Al final» en la barra de filtros; flecha grande «arriba del todo» junto a «?» pasada la mitad de la página;
  «▶ Continuar viendo» plegable; los trabajos largos («Subiendo a AniList…», «Buscando IDs…») se apilan en vez de pisarse.
- **Extensión**: guía visual paso a paso (con cómo se ve cada botón), detecta el navegador (Opera GX, Edge, Brave,
  Chrome) y se pone en verde sola; «Preparar» abre ahora Opera GX/Opera/Vivaldi (antes solo Chrome, Edge o Brave).

## v2.18.47 — Extensión 1.22: corregir, aviso en el reproductor, tu semana y tema claro

- **Corregir** (`/api/extension/corregir`, `lectura.corregir_media`, `db.cambiar_ficha_media`): desde la ventana de la
  extensión, lo último de Series y pelis: nombre (busca su ficha en TMDB), serie o película, temporada y episodio; quita
  el episodio que estaba mal; no pisa otra entrada con ese nombre.
- **Aviso en el reproductor** (`avisoApuntado` en `streaming.js`): «✓ Apuntado en Miraru · Serie · T3:E2» 7 s, en shadow
  DOM, también a pantalla completa; con «Deshacer» en el anime.
- **Cuánto falta**: «Se apunta en 18 min (al 80 %)» con la duración del vídeo.
- **Esta semana** (`/api/extension/semana`, `lectura.resumen_semana`): episodios, capítulos y series/pelis de 7 días.
- **Tema claro para todos** (`/api/extension/apariencia` devuelve `theme` sin Plus); colores fijos ajustados en claro.

## v2.18.46 — Extensión 1.21.1: depuración y ventana más clara

- **Depuración**: 4 claves repetidas en `i18n.js` (una traducción pisaba a otra), `_locales` en francés y alemán (antes
  salía en español) y descripción al día; tests que vigilan claves repetidas, textos sin traducir y `_locales`.
- **Series y pelis en la ventana**: portada (Miraru la manda ahora), «Temporada 3 · episodio 1» o «Película vista»,
  sin barra de progreso ni «Deshacer» (no aplican); historial con T:E. «Viendo ahora» sin número ya no dice «película»
  y explica cómo hacer que lea el episodio.
- **Reinyección**: al actualizarse, `streaming.js` se pone solo en las pestañas de Netflix, Prime Video, Disney+…
  abiertas (antes había que recargarlas).
- Cabecera con solo la versión (el subtítulo cabe en fr/de/pt); portada rota se esconde.

## v2.18.45 — Prime Video bien leído (extensión 1.21.0)

- **Extensión** (`streaming.js`): una lectura sin episodio (el título de la pestaña) ya no tapa una buena con episodio
  (`mejorLectura`); se quita el prefijo «Prime Video:» y similares; más selectores del reproductor de Prime; antes de
  dar un episodio por visto sin número se sacan los controles y se vuelve a leer; si aun así falta, manda `pistas`
  (lo que se veía) y Miraru lo escribe en `anime_tracker.log`.
- **Miraru** (`lectura.registrar_no_anime`): sin episodio, si TMDB lo tiene como serie y no como peli, va a «Viendo»
  como serie en vez de apuntarse como película vista. `limpiar_plataforma` también en el servidor.

## v2.18.44 — «Gratis y Plus» y precios en tu moneda

- **Tabla «Gratis y Plus»** (`comparar` en `static/plus.js`): sustituye la lista compacta en la ventana de compra; lo
  gratis (✓ ✓) y lo de Plus (— ✓) con su explicación en una línea. Durante la prueba sigue la lista con sus ajustes.
- **Precios en la moneda del país** (`plus.precios`, config `plus_precios_locales`): al preguntar a la Store se guarda
  `price.formatted_price` de cada complemento; sin Store, los de España. La unidad «/mes» «/año» se traduce y el
  «≈ 1,67 €/mes» solo sale en euros.
- Capturas de Plus para la ficha de la Store en 5 idiomas (`packaging/capturas-store/plus_*.png`), sin precios.
- Novedad de la 2.18.43 sin precio fijo en euros; francés de la oferta tuteando como el resto de la ventana.

## v2.18.43 — Oferta de bienvenida de Plus (60 días)

- **Oferta de bienvenida** (`plus.oferta`): complemento duradero `miraru_plus_bienvenida` (60 días, 1,09 €, oculto en
  la Store: solo se compra desde Miraru). Se ofrece una vez por PC, 72 h, al acabar la prueba gratis o una semana de
  regalo sin haber pagado nunca Plus; solo en la versión de la Store (fuera de ella no se gasta la ventana).
- **Compra**: `comprar("bienvenida")` se niega si la oferta terminó; al comprar (o al ver la licencia) se marca usada.
- **Aviso**: 7 días antes de acabar los 60 días (en Miraru y en el móvil), sin «cancelar» porque no se renueva.
- **Ventana de Plus**: tarjeta ancha «Bienvenida · 60 días» seleccionada por defecto mientras dura; «Tu suscripción»
  enseña «Termina» en vez de «Próxima renovación». Aviso «🎁 Oferta de bienvenida» una vez por sesión.

## v2.18.42 — Valoraciones, arranque fiable, ritmo de series y pelis

- **Arranque de la versión de la Store** (`bandeja.arrancado_con_windows`): «abierto al encender» se decide con la hora
  de inicio de sesión (WTSSessionInfo, < 3 min) en vez del contador del sistema, que con el inicio rápido de Windows no
  se reinicia; recién instalado (sin base de datos) se abre siempre.
- **Valoraciones** (`valorar.py`): también se pide a quien abre Miraru en ≥ 3 días con ≥ 5 títulos (los que importan
  su lista casi no pulsan +1); un 8+ cuenta como buen momento; «⭐ Valorar Miraru» en «Más» (ventana oficial de la
  Store; fuera de la Store, su ficha).
- **Fallos**: `fallos.log` en la carpeta de Miraru con los errores de hilos y los cierres duros (faulthandler); la Store
  solo daba «sin categorizar».
- **Ritmo de series y pelis** (`media_log`): episodios (hasta 12 de golpe) y pelis vistas cuentan en «∑ Total»; las
  importaciones no.
- `static/stats-total.js`: la pestaña «∑ Total» sale de `stats.html`.

## v2.18.41 — «∑ Total» mejorado, tutorial de TMDB y arreglos

- **«∑ Total»** (`_total_extra` en `/api/stats/total`): biblioteca por apartado, actividad de 12 meses y por día de la
  semana (ep_log), rachas, media mensual, día favorito, reparto de notas 1–10, géneros en barras, estados en total y
  «Dónde se va tu tiempo» (6 títulos con más horas). Gráficos de un solo color con tooltip y «Ver como tabla».
  Las repeticiones de series y pelis también cuentan.
- **Lo que más veces has visto**: «Episodios vistos» (si hay repeticiones) y «Veces que repetiste algo» en Total abren
  la lista de lo visto más de una vez, de más a menos.
- **Tutorial de TMDB** (`static/tmdb-tutorial.js`): 4 pasos con dibujos de la web de TMDB, botones a cada página y
  pista al pegar (clave corta ✓ / token largo ✗), en 5 idiomas; también plegado en los ajustes.
- **Atrás desde TMDB**: los ajustes son `#tmdb` en el historial; «Volver a mi colección» vuelve atrás.
- **Poner nota no sube la página** (`_renderQuieto`).
- **Recomendados de Series y pelis** sin lo que ya tienes: también por título, título original y equivalencias con tu
  lista de anime (salía Cyberpunk: Edgerunners).
- **Regalos de Plus** solo para quien no tiene Plus (comprado o la versión que lo trae); la prueba gratis sí suma.

## v2.18.40 — Temas y personalización, manga en cualquier web, regalos de Plus

- **Temas** (`static/customize.js`, `static/theme.css`): 9 temas (Noche, Claro, Negro puro, Alto contraste gratis;
  Grafito, Océano, Sumi, Niebla y Hanami con Plus) que fijan las capas de la app (fondo, tarjetas, bordes, texto);
  acento «Sello» nuevo y color propio (Plus) con paleta calculada para que el texto blanco se lea; tamaño del texto
  (zoom de la página), densidad amplia, tamaño de portadas y tipo de letra (Plus). Panel de Apariencia rediseñado con
  vista previa en vivo y sin cerrarse a cada cambio. El tema viaja a la extensión (`fondo` en `/api/apariencia`).
  Contraste del texto secundario ≥ 4,5:1 en todos los temas (test).
- **Extensión 1.20 — manga y manhwa en cualquier web** (`lector.js`): reglas para ManhwaWeb (otros títulos y lista de
  capítulos por su API) y WEBTOON; capítulos con decimales; se apunta al llegar al final (82 %) o a los 150 s;
  «¿Qué obra es?» cuando el título no casa entero (`/api/extension/manga/elegir`, recordado en `manga_alias`);
  un apodo de una palabra («Roshidere») ya no apunta un spin-off en la obra original; capítulos nuevos de lo que
  lees en ManhwaWeb (número en el icono y lista en la ventana).
- **Regalos** (`regalos.py`, `static/regalos.js`): cumpleaños (solo día y mes, borrable, solo en este PC) con una
  semana de Plus local que se activa ese día y una vez al año; semana de Plus por apoyar en Instagram, una vez por
  instalación. Felicitación por turno con las demás ventanas automáticas.

## v2.18.39 — Series y pelis en tu idioma

- **Recuadro de conexión de TMDB** (`peliculas.html`, `_KB`/`_KBM`): en portugués, francés y alemán salía en inglés
  (desde la 2.14.1 solo había español e inglés); ahora en los 5 idiomas, también los mensajes al pegar la clave.
- Depuración 2.18.33–2.18.38 en español y portugués: 15 pantallas sin errores de JavaScript.

## v2.18.38 — Trakt, calendario de series y pelis, «Títulos vistos» en lista

- **Trakt** (`trakt.py`, `routers/trakt.py`): conexión con el flujo de código de dispositivo en `auth.trakt.tv` (solo
  Client ID: Trakt pide no mandar el Client Secret desde el escritorio). Lo que se apunta por primera vez (`ep_log`,
  episodios de series y pelis de la extensión, marcar a mano en Series y pelis) va a `POST /sync/history` en cola
  persistente (`trakt_cola`) con reintentos; nada durante importaciones (`trakt.silencio()`). Anime → TMDB con la lista
  de equivalencias al revés; partes de una misma temporada solo si se sabe el desplazamiento; sin temporada, por
  número absoluto con las temporadas de Trakt. «Traer mi historial de Trakt» reutiliza el importador de Netflix (copia
  antes). Sección en «Sincronizar listas» (botón «AniList y Trakt»), oculta mientras no haya Client ID público: la app
  292074 está en Development y solo se activa con la config `trakt_client_id`. Aviso de marca en la app, el README y
  PRIVACY.md.
- **Calendario de series y pelis** (`GET /api/media/calendario`, `tmdb.proximo`): el enlace de Series y pelis abría el
  de anime. Ahora `/calendario?tipo=media` enseña el próximo episodio de las series que ves (o pendientes en emisión) y
  el estreno de las pelis pendientes (TMDB solo da el día); selector «Anime | Series y pelis» arriba.
- **«Títulos vistos» se abre en una lista** (`GET /api/stats/titulos-vistos?ambito=anime|total`): una fila por saga
  con las partes terminadas; en «Total» también manga, series y películas.
- **Recorrido** al día (orden de sagas, completar grupo, 4 pestañas de Estadísticas con listas, calendario doble,
  barra de Series y pelis, Trakt y Discord en «Más»).
- Discord: icono de sello en la app del Developer Portal; comprobado en un perfil real.

## v2.18.37 — Discord Rich Presence

- **Discord** (`discord_rpc.py`, `routers/discord.py`): la extensión 1.19.0 manda `POST /api/presencia` cada 15 s mientras
  suena algo (Netflix, Crunchyroll, AnimeFLV y demás plataformas) y Miraru se lo pasa a la app de Discord del PC por su
  tubería local (`\\.\pipe\discord-ipc-N`, protocolo IPC sin dependencias): «Viendo Frieren · T2 · Ep 5 / 28 ·
  Crunchyroll» con la portada de tu lista y el tiempo. Se quita a los 75 s sin avisos. Necesita el Application ID
  (`discord_rpc.CLIENT_ID` o config `discord_client_id` vía `POST /api/discord`); sin él no hace nada.
  Interruptor «Enseñarlo en Discord» en los ajustes de la extensión.
- Calendario: `::first-letter` en vez de `capitalize` («Sexta-feira», no «Sexta-Feira»).

## v2.18.36 — Portugués, noticias de cine y series, debugging

- **Portugués (Brasil)** en toda la app: `i18n_pt.py` (`T_PT` para `i18n.py`, `UI_PT` para lo que traduce `i18n-dom.js`,
  `PATTERNS_PT` alineado con `i18n_ui.PATTERNS`), géneros (`generos._G_PT` + `_ES_PT` para lo guardado de TMDB en español),
  bandeja, ventana de arranque, lista de saltos, bot de Telegram, TMDB en `pt-BR`/región BR, menú, ajustes, calendario,
  estadísticas y elección de navegador. Extensión 1.18.1: `PT` en `i18n.js`, `lector.js` y `_locales/pt_BR`.
- **Idioma la primera vez**: el de Windows si Miraru lo habla, si no inglés (`main._idioma_inicial`; antes siempre español).
- **`i18n-dom.js`**: no vuelve a traducir lo que ya tradujo (`_hecho`). Un patrón portugués que casaba con su propia salida
  («2 temp» → «2 temp.» → …) colgaba «Series y pelis».
- **Noticias de series y pelis**: `/noticias?tipo=media` → `GET /api/noticias?tipo=media` con `noticias.FUENTES_MEDIA` por
  idioma (SensaCine, Espinof; Variety, Deadline, /Film; AlloCiné, Écran Large; Filmstarts, Moviepilot, Serienjunkies;
  Pipoca Moderna, Observatório do Cinema, Cinema com Rapadura); caché por (tipo, idioma); «← Series y pelis».
- Imágenes de noticias con `&amp;` en la URL (404) → `html.unescape`.
- Inicio: «Bienvenido» se pintaba antes de saber el idioma (salía en español con la app en francés); las tarjetas
  admiten dos líneas en vez de cortar «467 titres · 24 en co…».

## v2.18.35 — Bienvenida con tu nombre, novedades y recomendados de series y pelis

- **Saludo en el inicio** (`menu.html` `pintarSaludo`): pregunta el nombre una vez (`/api/perfil`, `nombre_usuario`) y
  enseña «Bienvenido, nombre»; clic para cambiarlo; «Ahora no» lo deja en paz (`localStorage miraru_nombre_no`).
- **Series y pelis → Novedades** (`GET /api/media/novedades`): en cines, series con episodios nuevos (≥150 votos, sin
  tertulias/noticias/reality) y próximos estrenos, sin animación japonesa; **Recomendados** (`GET /api/media/recomendaciones`):
  TMDB `/recommendations` de tus 8 mejor valoradas/terminadas, agregadas, con «Porque viste…». Vista `#pl-vista` dentro de
  la pestaña con «← Mi colección», «✓ Ya la vi» y «+ Para ver» (`MediaAddRequest.estado_usuario`).
- Estadísticas desde Series y pelis → `/stats#media`. El ⚙ se llama «⚙️ TMDB».
- **Relleno**: si Jikan no responde, Anime Filler List (`relleno.episodios_afl`); el pie dice la fuente.
- **Extensión 1.18.0**: fuera el campo «Puerto de Miraru» (se sigue respetando el guardado); guía nueva (plataformas,
  perfiles e historial de Netflix, apariencia Plus, privacidad).
- **Valorar en la Store**: 10 episodios y 2 días (antes 20 y 3; 0 valoraciones con ~26 usuarios activos al mes).

## v2.18.34 — Series y pelis en orden, relleno, copia en cualquier nube

- **`reparar_media.py`**: lo de «Series y pelis» que es anime (TMDB: idioma `ja` + Animación, o sin TMDB y casa en
  AniList; se busca por el título inglés de TMDB, que AniList sí casa) pasa a Anime con su progreso (tope en el total)
  y se quita de aquí; lo que no tiene TMDB («Monster: Capítulo 1») se busca con el nombre limpio y se completa la ficha.
  Copia de la BD antes. Cada media se revisa una vez (`media_revisada`). En el ciclo de 30 min y `POST /api/media/reparar`.
- **Series y pelis**: accesos como en Anime, barra en una fila, ⚙ → «Volver» ya enseña la barra, `16/8 ep` nunca más
  (tope en el total), hueco para los botones flotantes.
- **Guía de relleno** (`relleno.py`, Jikan: `filler`/`recap` por episodio; 14 días de caché; `GET /api/relleno`).
- **Copia**: todas las nubes gratis siempre a la vista (Google Drive, MEGA, Dropbox, pCloud, Proton Drive, OneDrive),
  «Elegir carpeta…» con el selector de Windows (`POST /api/copia/elegir-carpeta`) y Telegram se conecta en la ventana.
- **Extensión 1.17.0**: apariencia de Miraru (solo Plus): `POST /api/apariencia` desde `customize.js`,
  `GET /api/extension/apariencia`, `apariencia.js` en la ventana y la bienvenida.
- «Lo nuevo de Miraru» en el inicio (`/api/novedades/ultimas`); «Ajustes» → «Apuntar en Excel» (es el asistente de
  Google Sheets); la vista tabla/portadas se recuerda.

## v2.18.33 — Extensión 1.16: más plataformas y perfiles de Netflix

- **Plataformas** (permiso opcional desde la ventana de la extensión, para no desactivarla a nadie al actualizar):
  Prime Video, Disney+, Max, Apple TV+, SkyShowtime, Movistar Plus+, Filmin y Paramount+ (`streaming.leerPlataforma`:
  selectores de cada web → `navigator.mediaSession` → título de la pestaña). Se registran con
  `chrome.scripting.registerContentScripts`.
- **Series y pelis no-anime** desde cualquier plataforma (antes solo Netflix); en AnimeFLV/AnimeFenix/Crunchyroll no.
- **Perfil de Netflix al ver**: cada episodio va con el perfil; `config.streaming_perfiles` ({servicio: {perfil: mio|otro}});
  lo de un perfil «otro» va a `netflix_aparte` sin tocar la lista. Pregunta en la página una vez por perfil; lo que
  eliges al importar el historial también cuenta. `GET/POST /api/streaming/perfiles`.
- Temporada/episodio: «Temporada 1, Ep. 3», «Season 1 Episode 3», «1x03».

## v2.18.32 — Sagas, nota 1–10, revisiones, Total y copia fuera del PC

- **Sagas completas** (`sagas.py`): se recorren las relaciones de AniList también por lo que NO tienes (S1 y S3 sin la
  S2 iban a cajas distintas) y cada anime recibe la raíz de su saga (`config.sagas_v1`); los que no tienen ID se buscan
  por nombre. `agrupar_franquicias(raiz_de=)` y relaciones extra. Una vez al día en el hilo de avisos.
- **Temporadas nuevas solas**: lo de «Temporadas nuevas de lo que viste» entra en la lista como «Para ver» y va a su
  grupo; si la quitas no vuelve (`temporadas_auto_hechas`); se apaga en `/api/temporadas-auto`.
- **Búsqueda de saga más robusta**: `anilist.franquicia` reintenta sin coletillas («… Arc TV» daba 0 resultados),
  acepta `desde_id` (desde lo que ya tienes) y `tipo="MANGA"`.
- **¿En qué orden lo leo?** para manga (`orden_visionado.ordenar(tipo_obra="manga")`); `/api/orden` con `tipo` y
  `anilist_id`; `/api/animes/por-id` con `tipo` y `estado`.
- **Ordenar por** funciona en todos los criterios (también con grupos: antes solo nombre y nota).
- **Completar** rellena episodios (película = 1), volúmenes del manga y la fecha de fin; nada «Sin estrenar» se puede
  completar (tampoco con el ✓ del grupo).
- **Nota 1–10** en tarjeta y ficha (0 = sin nota: antes no se podía quitar). **Ficha rediseñada**.
- **Revisiones**: «Veces que lo has visto» (1–25) multiplica los episodios en las estadísticas; películas aparte de
  episodios; «Títulos vistos» (saga = 1); pestaña **Total** (`/api/stats/total`); 15 logros nuevos y 5 emblemas.
- **Recomendaciones**: «Ya lo he visto / Para ver» al añadir; ranking de 100.
- **Copia fuera del PC**: semanal por Telegram (`avisos_telegram.mandar_copia`, `/copia`) y «Recuperar desde un
  archivo» (`/api/copia/recuperar-archivo`).
- Icono de la pestaña con URL nueva (Opera GX guardaba el viejo) y versión SVG.

## v2.18.31 — Depuración con los datos reales

- **Calendario vacío** (regresión de 2.18.26): era una búsqueda con alias por anime (25 de los 30 puntos/min de
  AniList); con el control de ritmo casi nunca cabía y devolvía `{"dias":{}}` → «esta semana no sale nada». Ahora
  `id_in` de 50 en 50 (1 punto), los sin ID por nombre (máx. 8), nombre de tu lista, y si falla `error` (la página lo
  dice y deja reintentar). De 12 s (y luego vacío) a 0,2 s.
- **Episodios de más**: `PATCH /api/animes` dejaba guardar 23/12 en un anime terminado (el +1 sí lo paraba) → 409.
  La ficha pone el tope en el campo.
- **IDs repetidos**: `database.id_ocupado`; `actualizar_anime` no asigna un ID que ya tiene otro anime del mismo tipo y
  `refrescar_metadata_anime` no aplica nada si casó con uno ocupado (las fichas viejas de Kitsu/AnimeFLV acababan con
  la ficha de otro: «Kimi no Na wa.» → un anuncio de Suntory).
- `launcher`: el registro ya no dice «abierto al encender el PC» en un reinicio a mano.

## v2.18.30 — ¿En qué orden lo veo?

- **Orden de visionado** (`orden_visionado.py`, `POST /api/orden`, `static/orden.js`): la saga de AniList ahora guarda
  relaciones y popularidad (`rel`, `popularidad`). Historia principal = cadena de secuelas/precuelas desde la serie más
  vista (series, películas y OVAs largas); extras (OVA, especial, spin-off) colgados de su origen; resúmenes (SUMMARY /
  COMPILATION) y otras versiones (ALTERNATIVE, la menos vista) se marcan como saltables. Orden de estreno.
- **Ventana**: raíl numerado, extras en rama, «Todo / Solo lo imprescindible» (se recuerda), horas, lo visto con ✓,
  «Vas por aquí / Empieza aquí», «+ Añadir» por ID y «Abrir» la ficha. Enlace `#orden=<nombre>`.
- **Dónde**: botón en la ficha de cada anime, brújula 🧭 en la cabecera de los grupos y «Ver orden» en la saga del buscador
  (y en «Completar saga»).

## v2.18.29 — AnimeFenix y la mascota en todas las pantallas (extensión 1.15.0)

- **AnimeFenix** (`ww1.animefenix.vip`, también `.tv`): `animeflv.js` lee `/ver/<anime>-<ep>-<código>` (nombre del `h1`,
  sin «episodio N Sub Español») con la misma pastilla «✓ Marcar visto» (15 min automático). `servicio: "animefenix"`
  aceptado en `/api/streaming/evento`; pegar un enlace de AnimeFenix (ficha o episodio) busca el anime en AniList.
  Popup, bienvenida, colores y traducciones de la extensión. Zip: `packaging/extension-tiendas/Miraru-extension-1.15.0.zip`.
- **Mascota viva** en Series y pelis (colección vacía y sin resultados), Calendario (semana sin nada), Recomendaciones
  (vacío y error), Novedades (sin nada), «Mi año» sin episodios e Importar (zorro contento al añadir).

## v2.18.28 — Completar un grupo entero y mascota viva

- **«Marcar todo el grupo como visto»** (botón ✓ verde en la cabecera del grupo; `POST /api/grupos/completar`):
  completa lo terminado (todos los episodios, `fecha_fin` si no había), pone al día lo que sigue en emisión
  (sin completarlo) y no toca lo que no se ha estrenado. No escribe en `ep_log`. Deshacer con
  `POST /api/grupos/completar/deshacer` (estado, episodios y fecha de antes). Sin preguntar, como «Deshacer grupo».
- **Mascota viva** (`static/mascota.js`): cada `img` de `/static/mascota*.svg` pasa a SVG en línea; ojos y cabeza
  siguen el cursor (un `pointermove` con rAF), parpadeo y oreja a intervalos irregulares, guiño con el «play» al pasar,
  contenta al pulsar. Quieta con «reducir movimiento». Si algo falla, se queda la imagen.

## v2.18.27 — Pantallas de pago pulidas

- **Planes**: indicador de elegido (círculo con ✓) y `role=radio`/`aria-checked`; el botón lleva el precio del plan.
- **Plus terminado**: botón «Volver a Plus · precio» con el plan que tenía preseleccionado.
- **Recordatorio de renovación**: sube a `bottom:80px` (ya no tapa el dock de la esquina) y en móvil ocupa el ancho.

## v2.18.26 — Recomendaciones que aciertan y ventana de Plus clara

- **«Empieza por aquí»**: dos IDs de AniList estaban mal (`A Silent Voice` → KINMOZA!, `Haikyu!!` → Rail Wars!), así
  que se recomendaba lo que ya tenías y al añadirlo volvía a salir. IDs comprobados y test que los fija.
- **Añadir por ID** (`POST /api/animes/por-id`): Recomendaciones ya no añade por el título visible; 409 si ya lo tienes.
  En la página, lo añadido no vuelve a salir al recargar la sección.
- **«Según tus gustos»**: `genre_in` de AniList exige todos los géneros a la vez (salían rarezas). Ahora una búsqueda
  por cada uno de tus 3 géneros (alias), mínimo de popularidad 4000, sin formatos raros, y orden por coincidencia.
  Exclusión también por `clave_nombre` (y por todos los títulos en el respaldo).
- **Ranking**: `_anilist_con_error` pasa por el control de ritmo de AniList (antes daba 429 si otra parte había gastado
  el cupo); se guarda el último ranking bueno (`reco_top_cache`) y se usa con aviso si falla; botón «Reintentar».
- **Aviso «menos datos de lo normal»**: con datos incompletos la caché dura 10 min (antes 12 h).
- **Ventana de Plus**: planes, precio en el botón y garantías arriba; ventajas en lista compacta debajo; enlace a Ko-fi;
  vista previa de compra para quien ejecuta el código (`#plus-compra`). La bienvenida ya no se pone encima de Plus.

## v2.18.25 — Bot de Telegram de mando a distancia, «lo que toca hoy», duplicados y Store

- **Bot de Telegram**: `/pendientes` (con botón por anime), `/queveo`, `/semana`, `/buscar X` (con «➕ Añadir a mi
  lista», callback `a|<anilist_id>`), `/calendario` (.ics por sendDocument), `/ayuda`; menú con `setMyCommands`.
  Funciones en `main._ordenes_telegram()`.
- **Respaldo ntfy**: con Telegram activo, ntfy ya no manda ni programa en cada pasada; solo al **apagar o suspender**
  (WM_QUERYENDSESSION / PBT_APMSUSPEND → `ventana_windows.antes_de_apagar` → `_respaldo_movil`) programa los
  próximos 3 días; Telegram no repite lo que llegó por ese respaldo.
- **Lo que toca hoy** (`que_veo.py`, GET `/api/que-veo/hoy`): integrado arriba de la ventana «¿Qué veo esta noche?»
  (la de ánimo/tiempo sigue debajo). Motivos: te quedan N, ya salió el siguiente, la estás viendo, hace N semanas.
- **Duplicados de Netflix** (`lectura.duplicados_anime`, `/api/netflix/duplicados` + `/quitar` con copia): aviso en
  «Series y pelis» y en /import tras importar.
- **Calendario .ics** (`calendario_ics.py`, GET `/api/calendario.ics`, botón en /calendario).
- **Historiales de otras plataformas**: el lector de CSV de /import reconoce columnas serie/temporada/episodio/fecha
  (Prime Video y otras).
- **Store**: protocolo `miraru` en el manifiesto y avisos modernos con la identidad del paquete (`toast_windows.aumid()`);
  el .exe atiende `miraru://…`. Primeros pasos: «Importar lo que he visto en Netflix» primero (/import#netflix) y
  aviso si Windows tiene las notificaciones apagadas.

## v2.18.24 — Avisos del móvil en Telegram (portada, progreso y botones)

- **Telegram** (`avisos_telegram.py`, Plus): bot propio del usuario (token de @BotFather; se conecta con
  `t.me/<bot>?start=<código de un solo uso>`). Cada episodio: `sendPhoto` con la portada, nombre en negrita,
  «Episodio N ya disponible», «Te quedan N», barra ▰▱ y «Llevas V de T»; botones «✅ Marcar ep N visto»
  (callback `v|<id>|<ep>`) y «▶️ Ver ahora». Escucha con `getUpdates` (long polling, sin abrir puertos); solo
  acepta el chat conectado. Al marcar, el botón pasa a «✅ Visto». Resumen del lunes por días.
- Lo que sale en la próxima media hora se manda **a su hora** (temporizador); de noche, en silencio
  (`disable_notification`). `telegram_enviados` evita repetir. Telegram no programa mensajes: con el PC apagado
  llega al encenderlo (ntfy sigue disponible para eso).
- **«Ver ahora» al episodio**: `animeav1_sync.url_ver()` con la dirección de AnimeAV1 (`animeav1_slugs`, se apunta
  al sincronizar y al ver con la extensión); si no se sabe, la búsqueda de antes.
- `_marcar_desde_aviso()` compartido por los avisos de Windows y Telegram (solo suma si vas justo por el anterior).
- Ventana de Plus: elegir Telegram (de primeras) o ntfy; asistente de 3 pasos con QR. Panel de Avisos lo enseña.

## v2.18.23 — Avisos modernos de Windows con «Marcar ep N como visto»

- **Avisos modernos** (`toast_windows.py`, solo versión de siempre; la Store sigue con globos): notificación de
  Windows 10/11 con la portada del anime (descargada a `cache/avisos`), logo y nombre «Miraru» (AUMID
  `Miraru.Avisos` en HKCU\Software\Classes\AppUserModelId) y botones «Marcar ep N como visto» / «Abrir su ficha».
  Se enseñan con PowerShell 5.1 + WinRT (sin dependencias, sin ventana). Si Windows no lo enseña, el globo de antes.
- **Botones** → `miraru://visto|abrir|ping?…&k=<clave>` (protocolo en HKCU) → `miraru_url.py` (o el .exe con `--url`)
  → POST `/api/toast/accion` (solo 127.0.0.1 y con `toast_clave`). «Visto» solo suma si vas justo por el episodio
  anterior (pulsar dos veces o un aviso viejo no suman); si Miraru estaba cerrado, lo abre en segundo plano.
- **Notificaciones de Windows apagadas**: `toast_windows.notificaciones_apagadas()` (PushNotifications\ToastEnabled y
  la de Miraru); el panel de Avisos lo dice arriba con «Encender ›» (abre ms-settings:notifications), la campana no
  cuenta Windows y «Probar un aviso» lo explica. En el PC de Lucas estaban apagadas para todo el sistema.
- **«Se abrió solo» fiable**: el acceso directo de Inicio lleva `--arranque-windows` (se rehace solo); `--segundo-plano`
  a mano ya no cuenta como arranque con Windows (`bandeja.en_segundo_plano()` para el lanzador).

## v2.18.22 — Importar el historial de Netflix en segundos

- **Netflix, de >5 min a segundos**: banco reproducible (`tests/banco_importar.py` + `tests/red_falsa.py`, 142 títulos,
  AniList 300 ms y 30 puntos/min con 429 + Retry-After, TMDB 150 ms): **514 s → 8 s** la primera vez y **0,4 s** la
  segunda; con los títulos reales de Lucas, 4 s. Dónde se iba el tiempo: 0,8 s fijos por serie (114 s), los 429 de
  AniList que urllib3 esperaba 60 s cada uno (~300 s), una búsqueda de AniList por título (161 puntos) y TMDB en serie (47 s).
- **Cómo**: TMDB primero y en paralelo (8 a la vez); lo que tiene título exacto y no es animación no se pregunta a
  AniList; la animación se une a AniList por la **lista de equivalencias** TMDB→AniList (`equivalencias.py`, la de Fribb,
  descargada una vez y reducida a ~140 KB) y se pide **por IDs** (`streaming.por_ids`, 50 por punto). Solo lo que TMDB
  no conoce se busca en AniList (3 a la vez, al ritmo). Series y pelis en **una transacción** (`guardar_media_lote`,
  `actualizar_media_lote`, `marcar_perfiles`) y el JSON de episodios vistos se escribe una vez. Caché de «no es anime»
  (`netflix_no_anime`) y de cadenas (hasta 2000).
- **Acierta más**: el anime con título traducido («Las Quintillizas», «Baki-Dou: El samurái invencible») va a tu lista;
  la animación occidental (Big Mouth, Arcane) no gasta consultas. Un fallo de red no se guarda como «no es anime».
- **Ritmo de AniList de verdad** (`scrapers.anilist.Ritmo`): cuenta los puntos del último minuto (medido: cada campo
  de primer nivel cuesta uno, también con alias), se fía de X-RateLimit-Remaining, ante 429 espera Retry-After. urllib3
  ya no reintenta los 429 de AniList. Las búsquedas de la persona no esperan más de 8 s (`SinCupo`).
- **Otros procesos masivos**: refresco de metadatos, enriquecer, relaciones y secuelas sin 2,1 s fijos (`esperar_cupo`);
  MAL XML sin 1,2 s por lote; AnimeAV1 pide las fichas de 3 en 3 y AniList por idMal de 50 en 50 (`buscar_por_mals`);
  importar por nombres busca 4 a la vez. `core.en_paralelo` usa el executor compartido con tope.
- /import enseña el título en curso y el tiempo estimado mientras importa.

## v2.18.21 — Avisos: horas sin avisos y sin duplicados en el móvil

- **Sin avisos de noche** (config `avisos_silencio`, de serie 0:00–8:00): en silencio el daemon no avisa ni marca
  nada como avisado (sale en la primera pasada al acabar); lo programado en ntfy que caería de madrugada se mueve
  al final («salió esta noche»); el resumen del lunes también. Interruptor y horas en el panel de Avisos.
  `MIRARU_SIN_SILENCIO=1` lo quita (tests: fixture autouse).
- **Sin duplicados en el móvil**: `sequence_id` por episodio (`avisos_movil.secuencia_ep`) en el aviso programado y en
  el del momento: si llegan los dos, el móvil enseña uno. (ntfy no cancela un mensaje programado con DELETE: se probó.)
- **Probar en el móvil** desde el panel de Avisos.

## v2.18.20 — Netflix por perfiles, géneros de series, la bandeja y el arranque

- **Netflix por perfiles**: tablas `perfil_origen` (tipo, clave, perfil) y `netflix_aparte`. POST /api/importar/netflix
  acepta `perfil` y `mios` (los perfiles tuyos van a tu lista con etiqueta; el resto se guarda aparte). El CSV de
  toda la cuenta («Profile Name») se separa solo. /import pregunta de quién es cada perfil, enseña «Perfiles de
  Netflix» (pasar a mi lista, borrar lo guardado y quitar de tu lista lo que solo vio otro perfil, con copia antes).
  Filtro «Todos los perfiles» en tu lista (#f-perfil) y en Series y pelis (#filter-perfil). Extensión 1.14.2: lee el
  nombre del perfil de la página (world MAIN) y pregunta «Es mío / Es de otra persona»; busca actualizaciones cada 30 min.
- **Géneros de series y pelis**: se guardan como JSON y se partían por comas («["Animación"», «[]»).
  `generos.separar()` en todos los sitios; los dobles de TMDB se traducen («Acción y aventura»…).
- **Bandeja**: con MIRARU_NO_BROWSER=1 (al reiniciar Miraru desde fuera) el menú no abría nada; ahora lo que pides
  desde el icono abre siempre (`_abrir_navegador(forzar=True)`). El menú apunta en el log lo elegido y los errores.
- **Abrir al encender el PC**: Windows no lanzaba la entrada Run de Miraru (Shell-Core no la ejecutaba nunca).
  Ahora es un acceso directo en la carpeta Inicio (se migra solo al arrancar) y el panel de Avisos dice cuándo
  se abrió solo la última vez.
- **Campana de Avisos**: tachada solo si no llega ningún aviso (Windows, móvil o navegador).
- **Logo y nombre** de la cabecera llevan al menú de inicio (/).

## v2.18.19 — Tu semana en el móvil y el zorro de Miraru

- **Resumen del lunes en el móvil**: `_semana_movil` programa en ntfy (lunes 9:00, hasta 3 días antes; si el PC se
  enciende tarde, vale hasta las 21:00) «📅 Esta semana salen N episodios» con los episodios por día. Proyecta
  el próximo episodio de AniList cada 7 días sin pasar del total. Semanas hechas en `movil_semana`; se apaga
  con `resumen_semanal=0`.
- **Mascota**: el zorro (D3) sin placa, en static/mascota.svg (guiño), mascota-feliz.svg y mascota-curioso.svg:
  lista vacía, manga vacío, «Sin resultados» y «Estás al día» en Avisos. El título de la lista vacía deja el
  texto degradado (color sólido).

## v2.18.18 — Logo sello carmesí y avisos que llegan siempre

- **Logo nuevo (B2, «Sello carmesí»)**: hanko carmesí con 見 (Noto Serif CJK JP Black, como trazado) sobre placa
  oscura; variante simplificada a ≤24 px para icon.ico. Cambiado en logo.svg/png, icon.ico, logo-mono,
  logo-lockup, logo-animated (el sello se estampa), iconos de la extensión y el anillo del menú (carmesí).
- **Móvil aunque el PC esté apagado**: cada pasada deja programado en ntfy (`delay`, máx. 3 días) el aviso del
  próximo episodio a su hora + 30 min (`avisos_movil_programados`); si luego sale con el PC encendido no se repite.
- **Reintentos**: si ntfy falla, el aviso va a `avisos_movil_cola` y se reenvía en la siguiente pasada (2 días).
- **Registro**: últimos 40 avisos (Windows y móvil) en `avisos_registro`; GET /api/notif/registro y «Últimos
  avisos enviados» en el panel de Avisos, con el estado del móvil.
- **De serie**: «Abrir al encender el PC» se enciende la primera vez (una vez; si lo apagas se respeta) y en la
  Store el StartupTask pasa a `Enabled="true"`. El daemon mira cada 30 min y la primera vez a los 90 s.

## v2.18.17 — Primeros pasos, marcar desde el aviso y tu año

- **Primeros pasos** (static/primeros.js): la primera vez ya no salta el recorrido de 9 pasos sobre una lista
  vacía; sale una ventana con «Traer mi lista» (a /import), «Empezar de cero» (al buscador) y, en Windows,
  «Avisarme de cada episodio nuevo» (activa avisos de Windows y abrir al encender el PC de un toque). El
  recorrido queda como «Ver el recorrido (1 min)».
- **Aviso de episodio → marcarlo**: el aviso de Windows lleva a /app#mas1=<nombre>: «¿Ya has visto el episodio
  N?» con «Sí, marcarlo como visto» (POST /plus1) o «Abrir su ficha». Los globos de la bandeja no admiten botones.
- **Mi año en anime**: tarjeta en /app del 10-12 al 10-01 (se cierra por año, localStorage) y aviso de Windows
  una vez desde el 15-12 (`ano_avisado`) → /stats#mi-ano.

## v2.18.16 — Logo nuevo, menú de la bandeja e idioma a la vista

- **Logo**: un ojo con el play como iris («Miraru» = mirar) sobre placa morada redondeada (static/logo.svg,
  logo.png, icon.ico, logo-mono/lockup/animated e iconos de la extensión). A 16 y 24 px, sin el triángulo.
  Las cabeceras ya no lo recortan en círculo (border-radius 23 %).
- **Menú de la bandeja**: «Abrir Miraru» en negrita (lo mismo que el clic), «Ver avisos» con cuántos hay
  (config `avisos_pendientes`), cada anime de «Seguir viendo» con submenú «Marcar ep N como visto» (POST
  /plus1 sin abrir el navegador, y aviso de confirmación) / «Abrir su ficha», «Ir a» (Estadísticas,
  Calendario, Novedades, Noticias, Recomendados), casillas «Avisos de Windows» y «Abrir al encender el PC».
- **Idioma**: el selector sale de «Más» y va en la cabecera, antes de los números.

## v2.18.15 — Arreglo del import de Netflix

- **Importar Netflix daba error 500** con filas: `model_dump()` no existe en Pydantic 1 (el que lleva el .exe
  por Smart App Control). Ahora `.dict()` si hace falta; test con filas.

## v2.18.14 — Netflix entero con un botón

- **Extensión 1.14.0**: el historial se lee del archivo de «Descargar todo» (`capturarCsvNetflix` con
  `chrome.scripting` world MAIN: pulsa el botón y se queda el blob, sin descargar nada); si falla, como antes.
  Con `#miraru-importar` (botón de Importar y de la extensión) empieza solo.
- **Agrupar el historial**: la temporada puede ir en cualquier trozo («Code Geass: Lelouch…: Temporada 2: …»);
  sin temporada ni comillas, la serie es el principio más largo que comparten 2 títulos («Stranger Things:
  Stranger Things 5»); lo que no se repite es una peli; fechas m/d/aa del archivo (se detecta el orden);
  sin nombre («: Episodio 3») se ignora.
- Importado el historial de Netflix de Lucas (1581 filas → 150 títulos).

## v2.18.13 — Tu semana, lo que tienes a medias, webs bloqueadas y más ligero

- **Tu semana** (resumen.py `semana`): tarjeta en /app de lunes a miércoles (o /app#semana) hasta que la
  cierras (`/api/resumen/semana`, `/cerrar`), y aviso de Windows una vez por semana (`_avisos_del_dia`).
- **A medias** (`resumen.a_medias`, 14 días sin tocar algo «viendo» que no está al día): sección en Avisos con
  «Pausar», y un aviso de Windows al día como mucho, cada anime una vez al mes (`a_medias_recordados`).
- **Seguridad** (seguridad.py): middleware `_guardian_de_origen`: POST/PUT/PATCH/DELETE a /api/ solo desde la
  propia Miraru (mismo host, 127.0.0.1, miraru.localhost, LAN), extensiones o la app del móvil; si no, 403,
  se apunta y avisa la primera vez (`/api/seguridad/bloqueados`, bloque en Avisos).
- **Copias**: `_limpiar_copias_viejas` borra las de más de un año (también las «antes de recuperar», que no
  se borraban nunca), guardando siempre las 3 más nuevas de cada tipo.
- **Búsqueda**: caché en disco 7 días (cache_busqueda.py, tabla `busqueda_cache`, clave sin tildes ni
  signos, máx. 400; lo no encontrado no se guarda).
- **Tabla**: portadas /cover/small/ (la vista se vuelve a pintar al cambiar).
- **Extensión 1.13.1**: si Miraru trae una versión más nueva y no hay ninguna pestaña viendo algo, se
  actualiza sola (antes había que pulsar «Actualizar»).

## v2.18.12 — Avisos con Miraru cerrado, Netflix que funciona y barra de filtros nueva

- **Bandeja de Windows** (bandeja.py): icono junto al reloj (abrir, avisos, seguir viendo, «Abrir al encender el
  PC», salir). Avisos de Windows (globo → centro de notificaciones) desde el servidor aunque no haya pestaña:
  canal nuevo en `_comprobar_nuevos_episodios` (máx. 3 + uno resumen; si avisa Windows no se manda Web Push ni
  avisa la página: `nativos`). La comprobación pasa de cada 2 h a cada hora.
- **Arranque con Windows**: HKCU Run con `--segundo-plano` (versión de siempre) o `desktop:StartupTask`
  apagada en el MSIX (se enciende en «Aplicaciones de arranque»; `GetTickCount64 < 4 min` = abierto al
  encender). En segundo plano ni navegador ni pantalla de arranque. `/api/sistema/segundo-plano` y
  `/api/sistema/aviso-prueba`; bloque «Avisos de Windows» en el panel de Avisos.
- **Netflix**: la página es ahora /settings/viewed (la extensión solo miraba /viewingactivity) y la fecha va
  pegada al título («3/12/26Fool…»: `\b` no casaba). Títulos «Serie: "Episodio"», fechas d/m/aa a ISO.
  Importar admite el CSV de «Descargar todo» sin extensión (cabecera `X-Miraru-App`).
- **Manga en cualquier web** (extensión 1.13.0): título también de og:title, h1 y el desplegable de capítulos;
  lectores con carga perezosa se reintentan al bajar; aviso en la página con «Deshacer» y «No apuntar en esta
  web» (`/api/extension/manga/deshacer`); no hace nada con la pestaña oculta.
- **Interfaz**: barra de filtros en grupos (estado, lista, favoritos · orden · portadas/tabla y sagas ·
  seleccionar y ¿qué veo?); Noticias con pestaña propia (/noticias); pantalla de arranque rediseñada.
- **Arreglos**: «Continuar viendo» se estiraba a todo el ancho con nombres largos (min-width:auto con
  nowrap); «Continuar viendo» de Windows fallaba con capítulos «9+»; Miraru.vbs decía «no pudo arrancar»
  cuando lo cerraba otro (ya había dicho «Servidor listo»).

## v2.18.11 — «Continuar viendo» en Windows

- **Lista de accesos** (jumplist.py, ctypes + ICustomDestinationList): clic derecho en Miraru → los 5 animes
  «viendo» con actividad más reciente (ep_log) y el episodio siguiente. Cada uno lanza `AnimeTracker.exe
  --abrir /app#anime=<nombre>` (launcher `_ruta_pedida`, solo rutas que empiezan por «/»). Se rehace al
  arrancar y 4 s después de marcar un episodio (`db.log_episode`). Si quitas un elemento a mano, van como
  «Tareas».
- Incluye todo lo de la 2.18.10 (la versión 2.18.10 no llegó a la Store).

## v2.18.10 — Prueba gratis de Plus, manga en cualquier web, Netflix y avisos al móvil fáciles

- **Plus**: venta abierta (`VENTA_ABIERTA`) y prueba gratis de 7 días dentro de la app (`plus.prueba`, clave
  `plus_prueba`; la Store no deja poner prueba en add-ons ya publicados). Insignia «Prueba gratis · N días»,
  planes visibles durante la prueba y tarjeta «Tu prueba de Plus termina pronto» a 2 días.
- **Avisos en el móvil**: asistente en 3 pasos (Instala ntfy / Suscríbete / Prueba) con QR, botón copiar,
  aviso «Deja «Use another server» apagado» y ayuda si no llega. Temas nuevos en grupos `miraru-xxxx-xxxx-…`.
- **Extensión 1.12.0**: `lector.js` (manga en cualquier web, permiso opcional `https://*/*` registrado con
  `chrome.scripting`) → `POST /api/extension/manga` (`lectura.registrar_capitulo`, solo título exacto de
  AniList o de tu lista, nunca baja el progreso). `netflix-historial.js` en /viewingactivity →
  `POST /api/importar/netflix` (trabajo en segundo plano; anime a la lista, resto a la tabla media).
  Lo que veas en Netflix que no es anime se apunta en «Series y pelis» (`extension_no_anime`).
- **Importar**: tarjeta «Desde tu historial de Netflix» con el resultado del último import.
- **Copias**: una copia por semana en `semanales/` (se guardan 4), visibles en la ventana de copias.
- **Buscar**: la vista previa usa `rapido: true` (8 s como mucho; lo no encontrado en rápido no se cachea).

## v2.18.9 — Recorrido completo, top 50, ritmo para terminar y miraru.localhost

- **Recorrido**: el «?» (ahora en /app, /manga, /stats, /novedades, /calendario, /recomendaciones y
  /peliculas) abre «¿Qué recorrido quieres?»: Rápido (el de siempre) o Completo, pantalla a pantalla
  (`EXT` y `PANTALLAS` en static/tour.js; progreso en sessionStorage `miraru_tour_ext`; /app#recorrido).
- **Recomendados**: «+ Ver más recomendaciones» (`/api/recomendaciones?pagina=N`, `sobrantes`, `hay_mas`) y
  «🏆 Animes mejor valorados» (`/api/recomendaciones/top`: 50 por SCORE_DESC con popularidad > 20 000,
  caché 12 h, `en_lista`), 10 a la vista y «Ver los 50».
- **Estadísticas**: «⏱ Ritmo para terminar» (antes «Tiempo hasta completar», que solo enseñaba animes
  ya terminados y parecía lo pendiente): `en_curso` con lo que queda y días estimados a tu ritmo de 30 días
  (`db.ep_log_ritmo`) + lo terminado con fecha.
- **Mi año en anime**: portadas vía `/api/portada` (misma web, solo URLs que son portada de un anime
  guardado; antes las webs sin CORS salían como una letra), «terminado» en vez de «vas por el ep N»,
  número en cada mes con actividad y meses futuros atenuados; `completados` también cuenta los
  terminados cuyo último episodio marcaste ese año.
- **miraru.localhost**: customize.js pasa de 127.0.0.1/localhost a miraru.localhost (comprueba antes que
  responde) llevándose el localStorage por el hash `#__migrar=`; da de baja el Web Push viejo y pide
  reactivar los avisos (`miraru_reactivar_avisos`). No toca /anilist, /m, /mobile ni /api.
- El número rojo de Avisos ya no se monta sobre la palabra (sus estilos se cargan al pintar el botón).

## v2.18.8 — Panel de Avisos y tu suscripción de Plus

- **Avisos** (static/avisos.js): la campana abre un panel con «Ya puedes ver» (+1 visto), «Próximos
  episodios» y «Te avisa de» (motivo: campanita o «lo estás viendo»; «Quitar» con deshacer). Interruptor de
  avisos en el escritorio con estados activado / desactivado / bloqueado (cómo desbloquear) / no soportado.
  El número rojo = animes con episodios por ver, siempre (antes solo con los avisos encendidos).
- **Arreglos**: guardar un anime con «Notificar nuevos eps» APAGABA los avisos si ya estaban encendidos
  (`pedirPermiso()` era un interruptor); tras recargar la página la comprobación cada 30 min no
  arrancaba; un anime terminado hace > 3 semanas y a medias salía como «episodio nuevo»
  (`_ultimo_emitido()` con `status`/`endDate` de AniList).
- `GET /api/notif/check` devuelve `pendientes` (+ `nuevos`), `proximos` y `vigilados`;
  `POST /api/notif/vigilar` y config `notif_silenciados` (quitar los automáticos).

### Plus (inactivo hasta abrir la venta)

- **Tu suscripción** en la ventana de Plus: plan, precio, fecha de la próxima renovación (en amarillo si
  faltan ≤ 7 días), «Gestionar o cancelar» (account.microsoft.com/services) y «Comprobar ahora».
- **Recordatorio antes de renovarse**: 7 días antes (anual) o 3 (mensual), una vez por fecha
  (`plus_recordado`). Tarjeta en la esquina que se aparta si hay otra ventana abierta. Si tienes
  los avisos en el móvil (ntfy), también llega allí, una vez (`plus_recordado_movil`), desde `refrescar()`.
  Sin correo: Miraru no tiene cuentas ni conoce el email del usuario.
- **Si Plus termina**: lo dice, recuerda el plan (`termino`) y lo deja preseleccionado para volver.
- Compra: aviso si se cancela («no se te ha cobrado nada») o si falla; el anual enseña ≈ 1,67 €/mes.
- `plus.venta_abierta()` + `MIRARU_VENTA=1` para probar la venta en desarrollo.

## v2.18.7 — Buscador principal más claro y vivo

- **Buscador para añadir** (`#bz`): 44 px de alto, lupa, botón borrar, tecla `N` visible; placeholder
  «Busca un anime para añadirlo o pega su enlace…». El de la lista pasa a «Filtrar mi lista…» con icono de filtro.
- **Estados del desplegable**: esqueleto «Buscando en internet…» (a los 7 s «Sigue buscando…»), «No he
  encontrado…» con consejo y botón «Ver más opciones» (antes se cerraba sin decir nada), pie con teclas.
- **Recientes**: hasta 6 por apartado en `localStorage` (`miraru_busquedas_<tipo>`), al entrar vacío.
- **Teclado**: ↓ entra en los resultados, ↑/↓ se mueven, Esc cierra y vuelve al campo. `role=combobox` + `aria-expanded`.
- **Arreglo**: una respuesta lenta ya no pisa la de lo último escrito (`_spSeq`); clic en borrar ya no cierra el desplegable.
- Entrada del desplegable y filas escalonadas; todo con `prefers-reduced-motion`.

## v2.18.6 — Añadir ya no se equivoca de anime con títulos largos

- **Arreglo**: al añadir «Tenkou-saki no Seiso Karen na Bishoujo ga, Mukashi Danshi to Omotte Issho ni
  Asonda Osananajimi Datta Ken» (copiado de AnimeAV1) se añadía «Saki»: AniList no lo encontraba y la
  primera fuente de reserva que contestó (Crunchyroll) devolvió «Saki», cuyo nombre está DENTRO del
  título. `_es_trozo()`: con búsquedas de 4+ palabras, un resultado que es solo un trozo del título
  (< 35 % de su largo) queda de reserva y se espera a otra fuente (Kitsu lo encuentra bien).
  `saga_casa_con()` pedía una sola palabra en común: ahora, con 4+ palabras, ≥ 2 y ≥ 30 %.

## v2.18.5 — Géneros en tu idioma y «Mi año en anime» más claro

- **Géneros traducidos** (`generos.py`): las fuentes los dan en inglés y se guardan así (filtros y
  recomendaciones no cambian); se traducen al enseñarlos en `/api/stats`, `/api/stats/biblioteca`
  (manga, series y pelis), `/api/stats/wrapped`, «Tus hábitos», Recomendados (`generos_base`) y, con
  el mapa `generos` de `/api/lang`, en las tarjetas de la lista y en Novedades.
- **«Mi año en anime»**: `vistos_anio[].vas_por` (episodios_vistos) → «7 episodios este año · vas por
  el ep 21» cuando lo anterior entró al importar (sin fecha); el aviso de «pocos datos» sale también
  si ese hueco suma ≥ 10 episodios. **Arreglo**: en la imagen, los títulos de 2 líneas se montaban con
  «N eps» (las líneas se medían otra vez con la letra pequeña).

## v2.18.4 — «Mi año en anime» para stories, valorar en la Store y extensión para tiendas (extensión 1.11.1)

- **«Mi año en anime» para stories**: botón «📱 Para stories» que baja la tarjeta en 1080×1920
  (#MiAñoEnAnime arriba, «Miraru: Anime Tracker · Gratis en la Microsoft Store» abajo). El pie de
  la imagen normal dice «Miraru: Anime Tracker · Microsoft Store» en vez de la web de GitHub.
- **Valorar en la Store** (`valorar.py`, `POST /api/valorar/quizas`): tras +1 o completar un anime,
  si no hay otra ventana abierta, la versión de la Store abre la ventana oficial de valorar
  (≥ 20 episodios, ≥ 3 días de uso, máximo 2 veces con 90 días entre ellas, nunca si ya valoraste).
- **Extensión 1.11.1, lista para Edge Add-ons y Opera Add-ons**: nombre y descripción traducidos
  (`_locales` es/en); instalada desde una tienda (`update_url` en el manifest) no ofrece
  actualizarse desde Miraru. Material de las fichas en `packaging/extension-tiendas/`.

## v2.18.3 — «Miraru: Anime Tracker» en la Store

- **Nombre en la Store «Miraru: Anime Tracker»** (`build_msix.py`, `NOMBRE_STORE` en
  `Package/Properties/DisplayName`; reservado en Partner Center): Miraru no salía en la Store
  al buscar «anime tracker», «anime list» ni «lista de anime», solo por su nombre. En el menú
  Inicio sigue siendo «Miraru» (`VisualElements`).
- **Móvil**: traducidos el estado de la conexión, la caducidad del código y «Añadir a pantalla
  de inicio».

## v2.18.2 — La ventanita de arranque se cierra siempre

- **La pantalla «Abriendo Miraru…» se cierra siempre**: (proceso aparte desde 2.18.1) se cierra sola en cuanto Miraru
  contesta o si Miraru se cierra, y arranca fuera de la carpeta del programa: con el Python de un
  venv, terminar el proceso lanzado no cerraba el que pinta, y al desinstalar la carpeta no se
  podía borrar (lo cazó la prueba de instalación en Windows).

## v2.18.1 — Retomar, estadísticas de todo y arreglo del arranque (extensión 1.11.0)

- **Arreglo: «Miraru no pudo arrancar (código -2147483645)»**: era Tcl abortando el proceso
  (tcl86t.dll, 0x80000003) porque la ventanita «Abriendo Miraru…» usaba tkinter en un hilo y a
  veces se liberaba desde otro. Ahora es un proceso aparte (`--miraru-splash`) que se termina al
  arrancar. El aviso de error del .vbs lee el log en UTF-8 (salían letras raras) y solo enseña las
  últimas líneas.
- **Retomar por donde lo dejaste**: el reproductor de AnimeAV1 manda el minuto cada 15 s
  (`/api/extension/progreso`, `retomar.py`); al abrir Miraru (inicio y lista) sale una tarjeta que
  abre el episodio con `#miraru-t=` y la extensión salta a ese minuto.
- **Estadísticas**: pestañas Anime / Manga / Series y pelis (`/api/stats/biblioteca`) y columna
  «Viendo actualmente» (lo tocado más recientemente primero).
- **Plus**: `VENTA_ABIERTA = False` → Plus de estreno gratis para todos hasta abrir la venta; avisos
  de ntfy con portada y enlace; «Tus hábitos» con este mes frente al anterior y género reciente.
- **Extensión**: ajustes rediseñados (grupos, interruptores; las casillas medían 84 px por un selector
  demasiado general). **Recorrido**: el progreso va en su línea y «Siguiente» ya no se sale.

## v2.18.0 — Miraru Plus (extensión 1.10.0)

- **Miraru Plus**: suscripción opcional (2,49 €/mes o 19,99 €/año) vendida como complementos de la
  Microsoft Store (tokens `miraru_plus_mensual` / `miraru_plus_anual`). `plus.py` pregunta la
  licencia con `Windows.Services.Store` (pywinrt), la guarda 6 h y aguanta 7 días sin internet; desde
  el código fuente Plus está siempre activo (`MIRARU_PLUS=0` para probar sin él). Ventana común
  `static/plus.js` (Más → Miraru Plus, `/app#plus`, menú de inicio), cargada por `customize.js` en
  todas las páginas. Lo que ya había sigue gratis.
- **Saltar opening y siguiente automático pasan a Plus**: la extensión pregunta a
  `/api/extension/plus` (cada 30 min, guardado en `miraruPlus`); sin Plus los interruptores salen con
  🔒 y abren la ventana de Plus, el botón «Saltar opening» se oculta y no pasa solo.
- **Avisos en el móvil** (`avisos_movil.py`): con ntfy.sh, tema aleatorio, código QR y «Probar»; el
  aviso de episodio nuevo se manda también ahí aunque no haya Web Push.
- **Sincronización entre PCs** (`sincro_pcs.py`): lee las copias de los otros PCs en la carpeta de la
  nube; añade lo que falta, nunca borra y aplica lo que cambió en el otro PC desde la última vez
  (fusión a tres bandas).
- **Estadísticas avanzadas** (`stats_plus.py`, `/api/stats/avanzadas`): hora y día favoritos, ritmo,
  maratón más largo, horas que faltan, tasa de completado; sin Plus, vista previa borrosa.
  **«Mi año» premium**: tus hábitos del año. **Temas exclusivos**: 6 colores de acento con ✨.
- **Arreglo: «¡Completado!» falso en la extensión**: un anime que entró como completado al importar
  una lista (sin episodios apuntados) y en el que marcas un episodio anterior ya se corrige a
  «viendo» en ese episodio; la ventana enseña «Corregido» o «Marcaste el ep N» con «Poner en el ep N»
  (`/api/extension/poner`). «pausa» ya cuenta en el orden de estados al fusionar.
- Términos y privacidad actualizados (Plus, ntfy, sincronización).

## v2.17.11 — Del ending al siguiente, solo (extensión 1.9.0)

- **Siguiente automático encendido por defecto** (y migración única en `onInstalled`): al empezar el
  ending, pulsa «Marcar como visto» en AnimeAV1 y además manda el episodio a Miraru por la cola de
  la extensión (`av1-visto` → `/api/animeav1/evento`), así se apunta aunque no haya sesión en AnimeAV1.
- **Saltar opening en más servidores**: `reproductor.js` entra también en Byse (n1mwq.org, marco
  anidado), VidHide, MP4Upload, YourUpload, UPNShare, Voe y StreamTape; habla con `window.top` y la
  página contesta a quien dice «hola». Solo actúa dentro de AnimeAV1 (`location.ancestorOrigins`).
- **Portadas de respaldo**: lo que AniList no identifica (o tiene portada de AnimeFLV) busca portada
  en Kitsu solo si el título coincide ≥ 88 % y sin empate (`fuentes_respaldo.portada_segura`).
- **Arreglos**: el calendario usa tantas columnas como días (salía un 8.º día en otra fila); en /m el
  aviso de «tirar para refrescar» asomaba siempre por arriba.
- Store: ficha en francés y alemán y capturas nuevas (calendario y móvil) en los 4 idiomas.

## v2.17.10 — Calendario nuevo, pantallas más claras y nuevo Ko-fi

- **Nueva dirección de Ko-fi**: «Apoyar Miraru» (menú «Más», menú de inicio, README y FUNDING) apunta a
  https://ko-fi.com/miraru.
- **Calendario semanal nuevo**: los 7 días en columnas (4+3 en pantallas medianas, lista por día en el
  móvil), hora y «en N h» para lo de hoy, días vacíos en gris, textos y fechas en el idioma de Miraru.
- **Importar y Móvil, más claros**: AniList/MyAnimeList primero con pasos numerados; «Pega una lista»
  plegado debajo; en Móvil, tres pasos y la frase de la WiFi traducida (la negrita la partía).
- **Debugging masivo**: rastreo de todas las páginas en 4 idiomas y móvil, todas las API, todos los
  botones de la app y de las fichas, y lint del JS. Arreglado: tooltip del calendario de actividad en
  español en todos los idiomas; menú de inicio 3–42 px más ancho que el móvil (rejilla sin
  `minmax(0,1fr)`); la barra flotante tapaba lo último de cada página (hueco de 76 px al final).
- **Segunda ronda**: 3.000+ peticiones con datos malos a todas las API (0 fallos), contraste de todo
  el texto en tema claro y oscuro, la web del móvil emparejada de verdad y Miraru vacío (usuario
  nuevo). Arreglado: **la web del móvil salía siempre en español** (no cargaba el traductor y
  `/api/i18n/ui` pedía token desde la WiFi; ahora es pública: solo son textos) y le faltaban textos;
  «Ep 8 en 0h» en Novedades (ahora minutos); en tema claro, la nota ⭐, el «⏰ Ep…» y el rango de
  Estadísticas no se leían; etiquetas de Crunchyroll y Amazon con poco contraste.

## v2.17.9 — Saltar openings en AnimeAV1 y cierre ordenado en Windows

- **«No responde» en la Store (hang rate 88,89 %, 19 de 19 equipos)**: Miraru no tenía ninguna
  ventana, así que no podía contestar cuando Windows pregunta a las apps si pueden cerrarse
  (apagar/reiniciar, cerrar sesión, o la Store actualizando la app, que siempre está abierta
  de fondo); Windows lo cerraba a la fuerza y lo contaba como «no responde». Nuevo
  `ventana_windows.py`: ventana oculta con bucle de mensajes en el hilo principal
  (WM_QUERYENDSESSION → sí; WM_ENDSESSION/WM_CLOSE → guarda la base de datos y se cierra) y
  ventanita «Abriendo Miraru…» mientras arranca (también da una señal al abrir desde Inicio).
- **Extensión 1.8.0 — AnimeAV1**: interruptores «⏭ Saltar opening» y «⏩ Siguiente episodio
  automático» debajo del vídeo (y en Ajustes de la extensión). Tiempos de AniSkip por el id de
  MyAnimeList que da la página; sin tiempos, el botón salta 85 s y el ending se toma como los
  últimos 90 s. Botones dentro del reproductor (también a pantalla completa). A los 2 s del
  ending: cuenta atrás con «Cancelar», marca el episodio como visto en AnimeAV1 (opcional) y pasa
  al siguiente. Reproductor «HLS» (player.zilla-networks.com).
- Botones de AnimeAV1 pulidos: visten como los de la web (8 px, 40 px, su gris), iconos en vez de
  emojis, a la derecha cuándo empiezan opening y ending; en el vídeo, «Ver opening» tras saltarlo
  solo y cuenta atrás con anillo y el número del episodio siguiente. Nunca dos avisos a la vez.
- Ventana de novedades más extensa: cada punto puede llevar «Dónde está» (Más › Navegador…) y
  «Cómo empezar» (pasos numerados); el camino no se repite si es el mismo que el del punto anterior.
- Privacidad: AniSkip.

## v2.17.8 — Arreglos

- **Avisos de uno en uno**: las novedades de la versión y «¿En qué navegador quieres usar
  Miraru?» se solapaban. Ahora comparten una cola (`window.__miraruCola`, función `turno()` en
  `novedades.js` y `navegador.js`): cada aviso espera a que se cierre el anterior y a que no haya
  otro modal, el recorrido o la recuperación de copia a la vista. **Regla para el futuro: todo
  aviso que salga solo al abrir Miraru pasa por esa cola.**
- Fuera «Aleatorio» del menú «Más» y de la paleta de comandos.

## v2.17.7 — Tu navegador, tus ideas y temporadas al día

- **Elegir navegador** (`navegadores.py`): detecta los navegadores instalados (rutas habituales y
  los que Windows tiene registrados) y, la primera vez que se abre esta versión en el PC, pregunta
  en cuál usar Miraru (`static/navegador.js`, en los cuatro idiomas). Si eliges otro, se abre allí
  al momento. El launcher lo usa al arrancar. Cambiable en «Más → Navegador».
- **Reportar un bug** («Más → Reportar un bug»): fallo, idea u otra cosa, correo opcional y datos
  técnicos opcionales; se envía con Web3Forms al correo del autor (y si no hay internet, a GitHub).
- **Temporadas nuevas, a fondo** (`secuelas.py`): parte de lo completado, viendo o en pausa;
  sigue la cadena de SECUELAS hasta 4 saltos con relaciones frescas de AniList (antes, solo las
  directas, guardadas una vez); enseña lo que se emite con episodios o terminó hace ≤ 120 días;
  nada que ya tengas (por id o por nombre). Caché de 12 h. En cuadrícula, con «En emisión» /
  «Completa» y episodios.
- **Continuar viendo**: con más de 5, en cuadrícula hacia abajo.
- **Fuera**: la «Carpeta vigilada» y el botón de tema del menú «Más» (ya está en 🎨).
- **Extensión 1.7.0**: español, inglés, francés y alemán (elige en Ajustes o en la guía; por
  defecto, el de Miraru). Lo que ves con Miraru cerrado se guarda (hasta 1000, 30 días) y se sube
  solo, en orden, en cuanto Miraru vuelve (cada 30 s), con reintentos crecientes si Miraru
  contesta con error; el icono enseña cuántos hay guardados y la ventana, la lista. Guía con
  dirección corta: `http://127.0.0.1:8765/extension` (habla con la extensión por
  `externally_connectable`; si no está puesta, ayuda a instalarla).
- Privacidad: el envío de reportes.

## v2.17.6 — La extensión se actualiza sola

- **Extensión 1.6.2 — actualizar desde su ventana**: pregunta a Miraru qué versión trae
  (`/api/extension/version`); si es más nueva, aviso «Versión X de la extensión» con «Actualizar»
  (y «↑» en el icono). Miraru copia los archivos a la carpeta de la extensión
  (`/api/extension/actualizar`, solo la extensión y solo desde el PC) y la extensión se recarga
  (`chrome.runtime.reload`). Si tras recargar sigue en la versión vieja (cargada desde otra
  carpeta), explica cómo instalarla bien con «Instalar bien». En Ajustes, «Buscar actualización».
- **animeflv.or.at**: páginas `/AAAA/MM/DD/<anime>-episodio-<n>/`, nombre del enlace a la ficha.
  El tiempo para el apunte automático cuenta desde que pulsas el reproductor (la imagen con ▶
  que luego se cambia por el vídeo) mientras la pestaña está a la vista.
- Las pestañas abiertas con la versión anterior del script ya no dan errores tras actualizar.
- **Guía de bienvenida (extensión 1.6.3)**: las cuatro webs arriba; el paso 2 es «Cómo se apunta en
  cada web» (AnimeAV1 con su comprobación de sesión, AnimeFLV, Netflix y Crunchyroll) y la prueba
  vale con cualquiera, con la web de donde vino y lo emitido si está en emisión.

## v2.17.5 — Arreglos

- **Continuar** (inicio y lista): lo que está al día con lo emitido va detrás de lo que tiene
  episodios por ver (`al_dia` en `/api/continuar`); en emisión, «Ep 3 · 6 emitidos» en vez de
  «Ep 3 / 6». En el móvil, nunca «6/5 emitidos».
- **Extensión 1.6.1**: «Viendo ahora» en la ventana (Netflix, Crunchyroll, AnimeFLV: nombre,
  episodio y cuánto falta para el 80 %), así se ve si ha leído bien el episodio antes del final;
  servicio de cada apunte (punto de color) y «↩ Deshacer» en línea. Netflix: si no lee el nombre
  sigue intentándolo hasta que lo consigue (antes se rendía al primer fallo). AnimeFLV: pastilla
  nueva con anillo de progreso hasta el apunte automático, plegable.

## v2.17.4 — Arreglos

- **Temporadas nuevas de lo que viste**: solo secuelas que ya se pueden ver (en emisión y con al
  menos un episodio emitido). Antes salían también las anunciadas («Próximamente»), como
  Date A Live F, que se estrena en 2027. La caché anterior se recalcula sola.

## v2.17.3 — Animes en emisión, bien contados

- **En emisión**: Miraru guarda cuántos episodios han salido ya (de AniList, al refrescar y al
  pulsar «+1»). Tarjeta «✓ 7/7 emitidos», «Continuar» con «✓ Al día», el «+1» se esconde al estar
  al día y no deja pasar de lo emitido. No se puede marcar como completado algo que aún se emite
  con episodios por salir (a mano da aviso; desde la extensión o AniList se queda en «Viendo»), y
  los que ya tenías así vuelven a «Viendo» al refrescar. Arregla «Ep 8 / 13» tras marcar el 7 de 7
  en AnimeAV1.
- **Desmarcar en AnimeAV1**: desmarcar el 1 vuelve a «pendiente», desmarcar algo que no tienes en
  Miraru ya no lo añade, desmarcar el último de un completado lo deja en «Viendo».
- **Extensión 1.6.0**: AnimeFLV (pastilla «✓ Marcar visto» en la página del episodio, se apunta
  sola a los 15 min de reproductor, con «Deshacer»); Netflix lee el episodio de la ficha del vídeo
  aunque los controles estén ocultos; «Deshacer» en la ventana de la extensión (Netflix,
  Crunchyroll, AnimeFLV); el progreso enseña lo emitido.

## v2.17.2 — Inicio nuevo

- **Pantalla de inicio**: tres tarjetas (Anime, Manga, Series y pelis) con lo que llevas en
  cada apartado, en vez de un «Entrar» y dos botones en una esquina. Las cifras ya no mezclan
  anime y manga. «Continuar» va en una cuadrícula con anime y manga, etiqueta y barra de progreso.
- **Colores del tema** también en el inicio (título, botones, idiomas, barras).
- **Apoyar Miraru** con Ko-fi: botón ☕ en la barra flotante, en «Más» y en el inicio.
- **Créditos** junto a la versión del inicio, con la atribución que pide TMDB (también al pie de
  «Series y pelis»).

## v2.17.1 — Arreglos

- **Recorrido**: el botón «Siguiente» salía con un doble borde (el anillo de foco) al pasar de
  paso. Ahora el anillo solo aparece si te mueves con el tabulador.
- Ficha de la Microsoft Store: palabras clave y capturas en inglés en orden.

## v2.17.0 — Manga aparte, el móvil con un toque y tu lista entra de golpe

- **El móvil con un toque**: en «Más → Móvil», «Conectar el móvil» abre Miraru a tu WiFi en el
  momento (un segundo servidor en la IP de la red, sin reiniciar) y enseña un QR que ya lleva un
  código de un solo uso: lo escaneas con la cámara y entras. A mano: la dirección y un código de 6
  cifras (caduca a los 10 min). El PIN de antes sigue valiendo. Las sesiones se guardan (solo su
  huella) y el móvil sigue conectado aunque reinicies el PC; si el PC está apagado ya no borra la
  sesión, ofrece «Reintentar». En el móvil se abre en «Viendo», el «+1» vuelve a salir en lo que
  está en emisión y se puede añadir a la pantalla de inicio.
- **Subir a AniList, mucho más rápido**: se lee tu lista de AniList una vez y solo se sube lo que
  es distinto, en lotes de 10 por petición (antes, un anime cada 2 s: 12 minutos para 330).
- **Extensión en dos clics**: «Preparar y abrir el navegador» deja la extensión en una carpeta
  fija, copia la ruta y abre las extensiones de Chrome o Edge; las actualizaciones llegan solas a
  esa carpeta. Extensión 1.5.1: la ventana ya no sale estrecha.
- La barra de progreso de las tareas largas va en una esquina y ya no tapa las ventanas.
- Términos de uso y política de privacidad actualizados (extensión en Netflix y Crunchyroll,
  acceso móvil, conexión con AniList, IMDb).
- **Apartado de manga** (`/manga`), como «No Anime»: la biblioteca ya no mezcla anime y manga ni
  tiene pestañas. Es la misma página en «modo manga»: solo enseña y añade manga, con su
  vocabulario (leyendo, capítulos) y sin lo que es solo de anime (calendario, avisos, AnimeAV1…).
  El enlace «Manga» de la cabecera dice cuántos tienes.
- **Manga en publicación**: las tarjetas sin total (One Piece, Berserk) no tenían «+1» ni
  progreso y decían «? caps». Ahora «En publicación · Cap 1050» y «+1».
- **Trae tu lista entera** (Importar): con el nombre de usuario de AniList (lista pública) o el
  .xml de MyAnimeList. Entra anime y manga con estado, nota y progreso, en lotes de 50 fichas.
  Los dos servicios existían en el servidor pero ninguna pantalla los usaba.
- **Temporadas nuevas de lo que viste**: si algo que completaste tiene una temporada nueva en
  emisión o anunciada (según las relaciones de saga de AniList), sale una franja arriba de la
  lista con «Añadir» y «No me interesa». Se calcula como mucho una vez al día.
- **Cabecera despejada**: a la vista solo las pantallas, Avisos y «⋯ Más». Importar, exportar,
  Sync, aleatorio, AniList, AnimeAV1, copia en la nube, carpeta, móvil, tema, idioma y ajustes van
  en el menú «Más» (el mismo en PC y móvil; sustituye al «☰»).
- **«No Anime» pasa a llamarse «Series y pelis».**
- **Primer arranque**: con la lista vacía, lo primero es «¿Ya llevas tu lista en AniList o
  MyAnimeList?» → Importar.
- **Ficha**: fechas, notas, temporada, lista y grupo, plegados en «Más opciones» (se abre solo si
  hay algo dentro o si lo dejaste abierto). Nuevo **contador de revisionados** (🔁×N en la
  tarjeta) y **fecha de cada episodio visto**, editable (cuenta para el mapa de actividad, la
  racha y «Mi año en anime»). La cabecera de cada saga dice la media de tus notas.
- **Extensión 1.5: Netflix y Crunchyroll.** Al llegar al 80 % de un episodio se apunta solo
  (añade el anime si no lo tenías y nunca baja tu progreso). Miraru busca la serie en AniList y
  solo vale si el título casa ENTERO (inglés, romaji, nativo o un sinónimo: «Ataque a los
  titanes» sirve), así que lo que no es anime no se apunta nunca. Las temporadas del servicio se
  reparten entre las entradas de AniList («Season 3» + «Season 3 Part 2»), también con
  numeración seguida. En Crunchyroll el vídeo va en un marco de otro dominio: el marco avisa y la
  página pone el nombre (JSON-LD). Probado de punta a punta con Chromium y la extensión cargada.
- **AniList con un botón**: con la app de Miraru registrada en AniList (id 56721), «Conectar»
  abre AniList, pulsas «Authorize» y listo (implicit grant, sin Client Secret). Lo de crear tu
  propia app queda plegado como «avanzado».
- **Cambiar de idioma recarga la página**: antes solo cambiaba parte del texto y el resto se
  quedaba en el idioma anterior hasta recargar. Más textos traducidos (extensión, copia en la
  nube, atajos, estadísticas, acceso móvil).
- Un anime y su manga con el mismo nombre ya no enseñan la coletilla «(Anime)»/«(Manga)».
- El historial de la ficha dice «Viendo», «Completado»… (salía en minúsculas y sin traducir).
- «Tiempo hasta completar» ya no cuenta capítulos de manga.
- **Limpieza**: fuera los avisos por correo y Discord (no había forma de configurarlos desde la
  app), 17 rutas de la API que nadie llamaba, funciones y traducciones sin uso
  (unas 1.100 líneas menos) y la dependencia `pypresence`.

## v2.16.4 — Mejor en tu idioma

- **«Mi año en anime»** en inglés, francés y alemán: meses (con `Intl`), frases y etiquetas de
  las cifras (antes salían en español siempre, también en la imagen descargable).
- Estadísticas: iniciales de los días del mapa de actividad en el idioma de la app, línea de
  mangas traducida y «1 día» en singular.
- Barra de la biblioteca: «Móvil», «Copia», «Carpeta» y «Ajustes» traducidos; el buscador dice
  «Search manga…» con la pestaña de manga.
- README: botón de Microsoft Store arriba, resumen en inglés y capturas nuevas.

## v2.16.3 — Menos repetidos, IMDb en casi todo y avisos claros

- **Repetidos**: se juntan nada más arrancar (antes esperaban al final del enriquecido, que
  con Jikan bloqueado tardaba horas y no llegaba). Ahora también los que no tenían anilist_id:
  si su nombre es un título de AniList de otro de tu lista, o si Kitsu sabe su ID de AniList
  (p. ej. «… Final Chapters Part 1» = «… THE FINAL CHAPTERS Special 1»). Una serie nunca acaba
  dentro de su película. Kitsu también pone ID a los que no lo tenían.
- **Jikan**: si no responde, se deja de llamar 30 min (antes ~32 s por anime en cada arranque)
  y los animes que no se pudieron identificar no se vuelven a buscar en 7 días.
- **IMDb abajo a la izquierda** (el estado, a la derecha) y en ~85 % de la lista: las fichas de
  temporada sin IMDb llevan la nota de su serie (Wikidata P179/P361). La página espera a que
  lleguen las notas y las pinta sin recargar.
- **Avisos**: el número rojo son episodios nuevos sin ver (antes, de cuántos animes avisaba).
- **Carpetas**: lo que AniList relaciona como resumen o versión alternativa (las películas de
  Attack on Titan) va en la carpeta de su saga, también si esa carpeta es una tuya.
- Calendario traducido (días, «Episodio», «HOY») y «1 título» en No Anime.
- **Temporadas de verdad** en las carpetas: «T3», «T3 P2», «Final», «Final P2», «Final Esp. 1»,
  «OVA» o el nombre del arco, en vez de numerar cada entrada (Attack on Titan salía con «T11»).
  La cabecera dice «4 temporadas · 3 extras · 3 películas» y todo va en orden de emisión.
  También en el resumen de saga del buscador.
- **Extensión de AnimeAV1 (Mis Listas)**: lo que ya viste entero entra como completado y lo que
  llevas a medias como «viendo», aunque en AnimeAV1 lo dejaras en «Por ver». Nunca baja lo que
  ya tienes en Miraru. La extensión vuelve a mandar las listas una vez para aplicarlo.
- La ficha ya no repite el bloque «Puntuaciones» al abrirla dos veces seguidas.
- **Recorrido guiado renovado**: se adapta a tu lista (vacía o no: «Ya tienes 343 títulos»),
  enseña lo nuevo (carpetas con temporadas reales, tarjeta con IMDb abriendo un momento la
  primera carpeta, avisos, anime/manga), dice «3/11», no salta al final de listas largas, en el
  móvil la tarjeta va abajo si no cabe y termina con algo que hacer («Añadir mi primer anime»,
  «Ir a mi lista», «Ver mis estadísticas»). Las temporadas se escriben «S1» fuera del español.

## v2.16.2 — Anime y manga, cada uno en su sitio

- **Pestañas Anime / Manga / Todo** encima de la lista (solo si tienes manga). Se empieza en
  Anime, se recuerda la elección y la cabecera, «Continuar viendo/leyendo» y el buscador de
  arriba siguen a la pestaña. Tras añadir algo, salta a su pestaña.
- **El buscador con «📖 Manga» busca y añade manga** (la búsqueda instantánea y la vista previa
  lo guardaban como anime). «En tu lista» solo enseña títulos del tipo que buscas.
- **Un anime y su manga pueden llamarse igual**: el segundo entra como «Nombre (Manga)» o
  «Nombre (Anime)». Bajar el manga de AniList ya no le pone sus capítulos al anime del mismo
  nombre, y los repetidos por nombre no mezclan tipos.
- **Vocabulario de manga**: «Leyendo», «Capítulos leídos», «Continuar leyendo», sin el aviso de
  nuevos episodios.
- **Horas, rango ninja y logros solo con anime**: los capítulos dan su propia XP (×1) y ya no
  suman 24 min cada uno. Aleatorio, «¿Qué veo?», el calendario y la nota de IMDb no incluyen manga.
- **Compartir biblioteca** con pestaña propia de Manga.
- **Las fuentes de datos ya no se ven**: Miraru elige por detrás de dónde saca cada anime. Fuera
  el selector «Buscar en», el filtro y la gráfica «Por fuente», el nombre de la web en tarjetas,
  ficha, vista previa, importación, avisos y mensajes de «añadido». Siguen los botones para
  conectar tu cuenta de AniList y la extensión de AnimeAV1, y la exportación a Sheets/CSV.

## v2.16.1 — Sin repetidos, nota de IMDb y logros renovados

- **Adiós a los animes repetidos**: si el mismo anime entró varias veces con nombres distintos
  (AniList, AnimeFLV, Kitsu…), Miraru los junta en uno, conservando grupo, nota, puntuación y
  episodios. Solo junta lo que AniList confirma (títulos y episodios), hace copia antes, y ya no
  deja añadir un anime que ya tienes.
- **Nota de IMDb** en una esquina de cada anime, en la lista y en la búsqueda (datos públicos de
  IMDb enlazados con Wikidata, guardados en local y renovados cada semana). Las temporadas sin
  ficha propia llevan la de su saga.
- **Extensión de AnimeAV1 1.4**: también trae lo que tienes en «Mis Listas», cada 3 horas o con
  «Traer ahora», sin duplicar.
- **Estadísticas**: «Completados», «Viendo ahora» y «Episodios este año» se pueden pulsar y
  enseñan la lista. Las cifras de anime ya no mezclan manga.
- **Niveles y logros renovados**: título por nivel (Novato → Leyenda), de dónde sale tu XP, el
  camino ninja como línea de rangos, logros por categorías con colores de bronce/plata/oro y
  cuánto te falta para cada uno. Tres logros nuevos.
- **«Mi año en anime»**: la imagen para compartir lleva las portadas de lo que más viste, tu
  anime del año y tu nivel.
- **Anime y manga, mejor separados**: las carpetas de saga ya no mezclan el manga con el anime,
  la actividad diaria y la racha solo cuentan episodios, y el manga dice «Cap» en vez de «Ep».
- **Actividad por día**: etiquetas de días correctas, fechas en tu idioma y se adapta al ancho.
- **Avisos**: avisan también de los animes que estás viendo en emisión aunque no activaras la
  campanita.
- «Pelis» pasa a llamarse **«No Anime»** en todos los idiomas.
- **Más rápida**: las carpetas cerradas no crean sus tarjetas hasta abrirlas (la lista pinta
  unas 4 veces menos elementos) y los menús desplegables usan menos oyentes. Fuera código viejo.

## v2.16.0 — Recorrido guiado, estadísticas renovadas y Miraru en el navegador del móvil

- **Recorrido guiado** para quien abre Miraru por primera vez: un foco va iluminando cada parte
  de la app y explica para qué sirve. Se puede saltar, volver atrás y repetir con el botón «?».
- **Ventana de novedades en cada actualización**, en el menú o en la app (donde abras primero),
  con lo que trae la versión y lo de las que te saltaste. Los scripts ya no se quedan una semana
  en la caché del navegador tras actualizar (por eso a algunos no les salía).
- **Estadísticas renovadas**: 8 cifras en un solo panel (nuevas: «Viendo ahora» y «Episodios este año», que abre tu resumen), las listas de
  «Mejor valorados» y «Añadidos recientemente» ya no se salen de su tarjeta y **«Mi año en
  anime»** es ahora un resumen completo (meses, racha, lo que más viste, años anteriores) con
  imagen vertical para compartir.
- **Compartir biblioteca** separa Anime de Series y películas, agrupa el anime en carpetas por
  franquicia (como la pantalla principal) y tiene buscador.
- **Google Sheets siempre al día**: cualquier cambio (también lo que llega de AniList, AnimeAV1,
  importaciones o fusiones) se sube solo a los pocos segundos; si no hay internet, lo reintenta.
- **Acceso móvil sin instalar nada**: escanea el QR (generado en tu PC) y Miraru se abre en el
  navegador del móvil pidiendo el PIN. Dice si falta reiniciar Miraru para que funcione.
- **Búsqueda con un solo menú**: arriba «En tu lista» y debajo lo que se puede añadir de internet
  (antes salían dos desplegables uno encima del otro).
- **Menús de filtros y orden más visuales**, con iconos, teclado completo y marca del elegido.
- **Extensión de AnimeAV1 con su propio botón** 🧩 en la cabecera y una guía de 3 pasos.
- **La lista ya no salta arriba** mientras la recorres cuando algo cambia en segundo plano.
- «Continuar viendo» no deja pasar del último episodio: al llegar dice «Al día» (también en el móvil).
- «Empieza por aquí» trae una sugerencia nueva al añadir una.
- Botones de GitHub, Instagram y X juntos (con el de apariencia 🎨) en todas las pantallas; la
  cabecera aprovecha toda la fila.
- Sin menú del botón derecho del navegador, salvo en campos de texto o con texto seleccionado.
- Copia en la nube: también MEGA, Proton Drive, pCloud, Box, Nextcloud y Sync.com.
- **Google Drive, de verdad**: Miraru encuentra la unidad de Google Drive para escritorio
  (G: u otra letra) con «Mi unidad» en cualquier idioma, el modo espejo y la app antigua;
  Dropbox también se encuentra aunque esté en otra carpeta. Si hay Google Drive y OneDrive
  no tiene la sesión iniciada, se usa Google Drive.
- **Sin ninguna nube**, la ventana ☁ ofrece instalar Google Drive, OneDrive o Dropbox con un
  clic (y Miraru la usa sola al volver).
- **Extensión «Miraru × AnimeAV1» 1.3**: tipografía de Miraru, pasos que se marcan con un
  check animado, animaciones suaves (y quietas si tu sistema pide menos movimiento), textos
  que caben de 320 px a pantallas grandes y ventana que nunca pasa del alto de Chrome.

## v2.15.0 — Copia en la nube, AnimeAV1 al instante y debugging a fondo

- **Tu lista sobrevive a formatear el PC.** Miraru guarda una copia en tu nube (OneDrive,
  Google Drive, Dropbox o iCloud Drive) al poco de cada cambio. Al instalar Miraru en un
  PC nuevo o recién restablecido, te ofrece recuperarla con un clic. Con OneDrive se
  activa sola; botón ☁ para ver el estado, elegir otra nube o apagarla. La copia no lleva
  contraseñas ni sesiones. Si OneDrive no tiene la sesión iniciada, Miraru te avisa (la
  copia no subiría a ningún sitio).
- **Extensión «Miraru × AnimeAV1» más clara**: al instalarla se abre una guía que comprueba
  sola cada paso (Miraru abierto, sesión en AnimeAV1, primera prueba) y lo celebra cuando
  funciona; su ventana enseña la portada y el progreso de lo último que marcaste.
- **Aviso de novedades** al abrir la versión nueva por primera vez, con el estado real de tu
  copia en la nube (y qué hacer si OneDrive no tiene la sesión iniciada).
- **Aviso de actualización más claro y para todos**: dice qué trae la versión nueva, tiene el
  botón adecuado a cómo instalaste Miraru (Microsoft Store, un clic o instalador) y, si no
  actualizas, te lo recuerda a los 3 días.
- Términos de uso (`TERMS.md`) y política de privacidad actualizada (copia en la nube,
  AnimeAV1 y la extensión).
- **AnimeAV1 → Miraru al instante.** Con la extensión «Miraru × AnimeAV1» (se descarga
  desde 🔗 Sincronizar listas), cada vez que pulsas «Marcar como visto» en un episodio de
  AnimeAV1 se apunta en Miraru en ese mismo momento; si no tenías el anime, se añade.
  Usa la sesión de tu navegador (no hace falta la cookie) y, si Miraru está cerrado, lo
  guarda y lo manda al abrirlo. Desmarcar el último episodio también se copia; marcar uno
  antiguo no baja tu progreso.
- **La lista se actualiza sola** cuando algo cambia desde fuera (la extensión, el móvil,
  otra pestaña), sin recargar.
- Los botones de la ventana «Sincronizar listas» (Conectar, Importar, Subir…) salían sin
  estilo: ya tienen el de la app.
- **«Deshacer» tras borrar devuelve el anime tal cual estaba**: antes se perdían tus
  notas, la sinopsis, el historial, los episodios vistos con fecha (estadísticas y mapa
  de actividad), las etiquetas y su sitio en la lista.
- **Borrar varios a la vez** ya no pregunta con la ventanita del navegador: se borran y
  puedes deshacerlo todo con un clic.
- **Adiós a las ventanas del navegador** («127.0.0.1 dice…»): guardar vista, cerrar
  Miraru, actualizar, borrar una película… usan ventanas propias, con el tema de la app
  y traducidas.
- **El +1 no pasa del total** (12/12 ya no se convierte en 13/12) y, si ya estabas en el
  último, te ofrece marcarlo como completado.
- **Deshacer un +1 lo quita también de las estadísticas** (mapa de actividad, racha y
  resumen del año contaban el episodio deshecho).
- **El +1 del móvil cuenta igual que el del PC**: ahora aparece en el mapa de actividad
  y la racha, y respeta el total.
- **El +1 se sube a AniList** si lo tienes conectado (antes solo al guardar la ficha).
- **«Todas las fuentes» ya no tarda más de un minuto** cuando una web está caída
  (Jikan, AnimeFLV): enseña lo que haya llegado en 15 segundos.
- Conectar AniList, sincronizar con Google Sheets o el email de prueba ya no congelan el
  resto de la app mientras esperan.
- Un +1 podía "desaparecer" si lo marcabas justo mientras la app leía la lista; lo mismo
  en Pelis y series y en las cajas de sagas.
- Errores que salían como «error del servidor» y no lo eran (datos mal formados al
  deshacer o conectar AniList, email sin configurar) ahora explican qué pasa.
- Guía para colaborar (`CONTRIBUTING.md`), `.editorconfig` y plantilla de pull request.

## v2.14.1 — Sin contenido para adultos y arreglos

- **Las búsquedas ya no muestran contenido para adultos.** Ni al buscar, ni en las sagas,
  Novedades, Recomendaciones, «similares» o al pegar un enlace: se descarta lo que cada
  fuente marca como solo adultos (AniList, Kitsu, Jikan/MyAnimeList). «Ecchi» no cuenta
  como adulto. Lo pidió la certificación de la Microsoft Store.
- **«Demon Slayer» ya encuentra Kimetsu no Yaiba** (antes añadía «Onigiri», una serie
  que tiene ese nombre como sinónimo). Lo mismo al buscar su saga.
- **Textos que se quedaban en español** con la app en inglés, francés o alemán:
  «Compactar», «▶ Sigue con …», el panel de Apariencia, las vistas guardadas, el botón
  +1 y la explicación de «¿Qué veo esta noche?».
- **«¿Qué veo esta noche?»**: los ánimos salen con tilde («Acción», «Épico», «Fantasía»)
  y traducidos.
- **Películas**: el recuadro para conectar TMDB tiene versión en inglés.
- **En el móvil** (abriendo Miraru desde el móvil en la red de casa) la cabecera y los
  filtros ya no ocupan media pantalla: lo secundario va tras «☰» y «⚙ Filtros», y los
  botones flotantes de redes ya no tapan la lista. La cabecera ya no se queda fija tapando
  un tercio de la pantalla (un toque en «+1» podía abrir «Pelis»), el aviso de «Deshacer»
  ocupa el ancho de la pantalla en vez de ir apretado en el centro, y el mapa de actividad
  de Estadísticas empieza por lo más reciente.

## v2.14.0 — Sagas con temporadas y episodios a la vista

- **Al buscar** (por ejemplo «attack on titans», aunque esté mal escrito) sale la saga con
  su resumen: cuántas temporadas, cuántos episodios en total, películas, OVAs y las horas
  aproximadas que se tarda en verla. Debajo, una ficha por temporada con sus episodios y
  su año («T1 · 25 eps · 2013»), en verde las que ya tienes.
- La saga se encuentra entera aunque la búsqueda acierte primero con una temporada del
  medio (antes se perdían las anteriores), y el resultado principal pasa a ser la 1.ª
  temporada.
- **Cajas de la lista más claras**: temporadas y películas se cuentan por separado, una
  barra de progreso de toda la saga, «▶ Sigue con …» con el siguiente episodio, y una
  pastilla por temporada con su progreso (verde completada, morada viendo…). Pulsar una
  pastilla abre esa temporada.
- **🧩 Completar saga** en cada caja: busca todas las temporadas y te deja añadir las que
  te faltan a esa misma caja.

## v2.13.0 — Sagas completas y grupos a tu gusto

- **Al buscar un anime para añadirlo sale toda su saga**: debajo del resultado aparece
  cuántas temporadas, películas y OVAs tiene y cuántas te faltan. Con «Ver todas» las
  marcas y las añades de golpe (las que ya tienes salen como «Ya en tu lista»). Se saca
  de las relaciones de AniList y, si AniList no responde, de Kitsu.
- **Las cajas de franquicia se agrupan mejor solas**: sagas con títulos distintos
  («Rascal Does Not Dream of Bunny Girl Senpai», «… of Santa Claus»), secuelas con una
  letra («Masamune-kun's Revenge R») y «Final Season» ya van juntas, y las secuelas
  que AniList conoce también.
- **Grupos a tu gusto**, sin escribir comandos:
  - **Arrastra** una tarjeta sobre una caja para meterla dentro, o sobre otra tarjeta
    para crear un grupo con las dos.
  - En cada caja, ✏️ la renombra y ⊘ la separa; en cada tarjeta de una caja, ⤴ la saca.
  - «Seleccionar» → «🗂 Agrupar» mete varios animes en una caja.
  - El nombre se elige en una ventana con las portadas de lo que agrupas y tus grupos
    existentes a un clic. En el editor de cada anime también eliges su grupo o lo dejas
    siempre suelto. Todo se puede deshacer desde el aviso.
- Si una fuente devolvía otro anime al buscar (p. ej. «Dreamland» al buscar «rascal does
  not dream»), el resultado principal pasa a ser el primero de la saga; y si ya lo tienes,
  lo dice en vez de ofrecer añadirlo.
- Añadir pegando un enlace de Kitsu (kitsu.io o kitsu.app) añade exactamente ese anime.

## v2.12.1 — Aviso de versión nueva en la versión de Microsoft Store

- Si instalaste Miraru desde **Microsoft Store**, cuando la Store publique una versión
  nueva aparece un aviso (una sola vez por versión) que explica que se instala sola y,
  si la quieres ya, abre la Store para pulsar «Actualizar». El aviso amarillo `⬆ vX`
  también aparece y vuelve a mostrarlo.
- Se compara con la versión que la Store ofrece de verdad (su catálogo público), no con
  GitHub: así nunca avisa de una versión que Microsoft aún está revisando.

## v2.12.0 — Sincronizar con AnimeAV1 y barras de progreso

- **Sincronizar con AnimeAV1** desde el mismo botón 🔗 que AniList: importa tus listas
  de AnimeAV1 (viendo, completados, por ver, en pausa, abandonados) y sube a ellas el
  estado y el último episodio visto de cada anime. Al importar nunca baja tu progreso.
  Se conecta una sola vez pegando la cookie de tu sesión (AnimeAV1 no permite iniciar
  sesión desde otras apps); se guarda solo en tu ordenador.
- **Barra de progreso** en las acciones largas: marcar varios o todos como completados
  (o cualquier otro estado, lista o favorito), eliminar varios, deshacer, importar o
  subir a AniList y AnimeAV1, resolver IDs y refrescar metadatos. Se puede cancelar.
- **Fechas con sentido**: la fecha de inicio no puede ser anterior al estreno del anime
  (o a 1917 si no se sabe) ni posterior a hoy, y la de fin no puede ser anterior a la de
  inicio. Lo comprueban la página y el servidor.
- **Pestaña abierta con Miraru cerrado** (p. ej. tras apagar el PC): ya no se rompen las
  franquicias ni se juntan todos los animes; avisa de que Miraru está cerrado y, al
  abrirlo, la página se pone al día sola sin abrir otra pestaña.
- Añadir desde **AnimeAV1** (buscar o pegar su enlace) vuelve a funcionar: la web cambió
  de dominio y de formato.
- Tras importar de AniList la lista se recarga al momento.
- Tests: ya no pueden tocar la base de datos real aunque se ejecuten en otro orden.

## v2.11.4 — Preparado para Microsoft Store

- Miraru ya se puede publicar en **Microsoft Store**: la Store lo firma, así que abrirá
  también en los PC con el Control inteligente de aplicaciones, y se actualizará solo.
  Cada versión genera y prueba el paquete (instalarlo, abrirlo, añadir un anime).
- Instalado desde la Store, guarda los datos en tu carpeta de usuario y la primera vez
  se trae la lista de la versión anterior con instalador.
- README: la instalación principal vuelve a ser **descargar e instalar**; el comando de
  PowerShell queda como alternativa para los PC que bloquean programas sin firma.

## v2.11.3 — Actualizar sin perder la pestaña

- Al pulsar **Actualizar**, la página muestra "Actualizando Miraru…" y **se recarga sola**
  con la versión nueva cuando termina. Ya no se abre una segunda pestaña (solo si
  cerraste la de antes). Si tarda más de 6 minutos, explica qué mirar.
- El instalador avisa claramente si Windows es de 32 bits (Miraru necesita 64 bits).

## v2.11.2 — Actualizar con un clic e instalador más claro

- **Actualizar desde la app**: si instalaste Miraru con el comando, el aviso amarillo
  `⬆ vX.Y.Z` ya no te manda a GitHub: lo pulsas, confirmas y se abre una ventana que
  descarga la versión nueva, cierra Miraru y lo vuelve a abrir. Tu lista no se toca.
- **Instalador en tu idioma** (español o inglés según Windows), con pasos numerados
  `[1/6]`…`[6/6]`, cuánto tarda cada uno y un recuadro final verde (o rojo si falla).
- **Errores que se entienden**: sin conexión, sin espacio en disco o descarga incompleta
  explican qué hacer. Reintenta las descargas y guarda un registro en
  `%TEMP%\miraru-instalacion.log` para poder pedir ayuda.
- Si GitHub limita las consultas, busca la última versión por otra vía.
- Avisa si sigue instalada la versión antigua (AnimeTracker) y cómo quitarla.
- README: pasos más sencillos para instalar, actualizar y desinstalar.

## v2.11.1 — Funciona con el Control inteligente de aplicaciones (probado)

Probado aplicando la política real de Windows (*SmartAppControl.xml*) en un equipo de
pruebas: los `.exe` sin firma se bloquean, pero **la instalación con un comando
funciona y Miraru abre y responde**. Para conseguirlo:

- **Python sin instalador**: se extraen los paquetes oficiales firmados de python.org
  (`msiexec /a`) en la carpeta de Miraru. El instalador `python-X.exe` se quedaba
  colgado porque Windows bloquea una DLL que extrae.
- **Núcleo de la app sin código nativo**: Pydantic 1 en Python puro y FastAPI 0.125.
  Pydantic 2 usa una DLL sin firma que Windows bloqueaba y la app no arrancaba.
- Menos dependencias con código nativo (sin lxml ni Pillow en la app).
- Si Windows bloquea una función opcional (avisos Web Push, Google Sheets), solo se
  desactiva esa función.
- **Desinstalar** ya borra la carpeta de Miraru (antes quedaba vacía).
- El instalador nunca se queda colgado: da un mensaje claro si algo tarda demasiado.
- Cada versión se publica solo si pasa esa prueba con la política de Windows.
- Preparado para firmar los `.exe` con SignPath cuando se apruebe la solicitud.

## v2.11.0 — Instalación con un comando (funciona con el Control inteligente de aplicaciones)

Windows 11 con el *Control inteligente de aplicaciones* bloquea los `.exe` sin firma digital
sin dejar abrirlos. Ahora Miraru se instala pegando una línea en PowerShell:

```powershell
irm https://raw.githubusercontent.com/lucasusamentiaga/Miraru/main/install.ps1 | iex
```

- No usa ningún `.exe` propio: instala Python oficial de python.org (firmado; comprueba la
  firma antes de usarlo) si no lo tienes, y el código de Miraru en `%LOCALAPPDATA%\Miraru`.
- Sin permisos de administrador. Crea accesos directos y aparece en *Aplicaciones instaladas*.
- Para actualizar, el mismo comando: tu lista y tu configuración se conservan.
- Si usabas el instalador `.exe`, se trae tu lista la primera vez.
- Probado en cada cambio en Windows real con PowerShell en modo restringido.
- Las dependencias de la app ya no incluyen herramientas de desarrollo (más rápida de instalar).

Los `.exe` siguen disponibles para quien los prefiera.

## v2.10.2

- **Windows 11 con Control inteligente de aplicaciones**: si Windows bloquea abrir Miraru
  después de instalarlo, el instalador ya no lo muestra como "Error de instalación" con el
  texto técnico de Windows: explica qué pasa y qué hacer (la instalación sí se completa).
- **Recomendaciones**: "Empieza por aquí" ya no te sugiere animes que ya tienes en tu lista.
- README con capturas reales.

## v2.10.1 — Revisión antes de publicar

### Miraru en inglés, francés y alemán de verdad
En EN/FR/DE quedaban unos 370 textos en español: estados de la lista, logros,
calendario, novedades, películas, importar, acceso móvil, avisos y ventanas de
confirmación. Ahora se traducen todos (los títulos de anime no se tocan).

### Arreglos
- **Autocompletado** al escribir un nombre: nunca había funcionado (un choque de
  nombres en el navegador lo rompía).
- **"En pausa"** en el editor daba error al guardar; ahora se guarda, y AniList
  sincroniza "PAUSED" como En pausa (antes lo convertía en Viendo).
- **Añadir por URL de AniList**: los animes en emisión salían con "?" episodios
  y sin enlace a AniList.
- La ventana de puntuaciones y "Tiempo hasta completar" mostraban la clave
  interna en vez del texto.
- La versión del menú y de la lista estaba escrita a mano (v2.4.0 / v2.6.2).
- **Python 3.10 o superior** es obligatorio (las dependencias no instalan en 3.8/3.9;
  antes daba un error engañoso de "comprueba tu conexión").
- El instalador y el portable se vuelven a generar solos en cada versión.

## v2.10.0 — Avisos con la pestaña cerrada, modo sin conexión real y un .exe que arranca

### Avisos de nuevos episodios aunque cierres la pestaña (Web Push)
Con Miraru abierto en segundo plano, los avisos de la campanita llegan como
notificación del sistema aunque no tengas la pestaña abierta. Se activa con el
botón **Avisos**; para comprobarlo, en la paleta de comandos está *Probar
notificación push*. Lo ya avisado se recuerda entre reinicios (antes cada
reinicio repetía los avisos).

### El Service Worker nunca había funcionado
Se registraba en `/static/sw.js` y, sin la cabecera que lo permite, solo
controlaba `/static/`: ninguna página de la app. Ahora controla toda la app:
- **Sin conexión** Miraru abre con tu lista y los textos.
- Las actualizaciones se ven al momento (las páginas van primero a la red).

### El .exe fallaba al arrancar
`build.py` enumeraba los módulos a mano y `anilist_sync.py`, `watch_folder.py`
y `metadatos.py` se habían quedado fuera: la versión empaquetada daba
ImportError. Ahora se descubren solos y un test lo vigila.

### La carpeta vigilada marcaba episodios en el anime equivocado
Con una biblioteca real, la mitad de los archivos típicos iban mal:
"Naruto Shippuden - 100" → Naruto, "Spy x Family S02E05" → una campaña de la
película. Ahora tiene en cuenta la temporada, descarta películas/OVAs y nunca
marca animes completados ni pasa del total de capítulos.

### Más arreglos
- "Refrescar metadatos" ya no cambia tus sinopsis en español por las de AniList.
- Los completados importados tenían 0 episodios vistos (fichas en 0/12).
- AniList: un anime en pausa se importaba con un estado que no existía, y el
  callback de conexión se rompía con ciertos códigos.
- Pool de conexiones a la BD que podía devolver una conexión a otro fichero.
- `MIRARU_NO_BROWSER=1` arranca Miraru sin abrir el navegador.

## v2.9.0 — Datos que ya no se estropean solos, y todo lo nuevo desde la 2.8.4

### Novedades desde la 2.8.4
- **Manga**: tipo anime/manga, volúmenes leídos/totales con barra de progreso.
- **Sync bidireccional con AniList** (conectar, bajar, subir, resolver IDs).
- **Carpeta vigilada**: detecta episodios descargados y los marca.
- Notas por episodio, puntuaciones externas (AniList/MAL/Kitsu), motor
  "¿Qué veo?" y franquicias agrupadas.
- **Notificaciones del navegador** vía Service Worker (funcionan en Chrome
  Android) que comprueban al abrir la app; clic en el aviso → abre Miraru.

### Refrescos que empeoraban los datos
El refresco automático de series en emisión (cada 12 h) y el botón "Refrescar
metadatos" re-consultaban la fuente original y **sobrescribían** lo bueno con lo
malo: "1179+" de One Piece pasaba a "?", y las portadas de AniList se cambiaban
por las de anime-planet, cuyo scraper coge la primera tarjeta del listado aunque
no coincida (Naruto acababa con la de *Road of Naruto*). Ahora hay un único
juego de reglas (`metadatos.py`) que nunca empeora un dato, y se consulta AniList
por ID en lotes de 50. El refresco manual corre en segundo plano con progreso,
en vez de una petición que tardaba muchos minutos y chocaba con el límite de
AniList (30 peticiones/min).

### Notificaciones que no llegaban nunca
La consulta de nuevos episodios pedía todos los títulos en una sola query a
AniList; si **uno** no casaba, AniList devolvía 404 para todos. Bastaba un
nombre estilo AnimeFLV con la campanita activada para que no llegase ningún
aviso, ni por email ni en el navegador. Ahora se consulta por ID.

### Episodios en "?" y portadas rotas
Los 342 animes tenían `anilist_id = 0` y los nombres heredados de AnimeFLV
("Black Clover (TV)", "Baki (2018)") no se encontraban. Ahora la búsqueda prueba
variantes del título y, si no, pasa por MyAnimeList. El arranque resuelve IDs
poco a poco (40 por arranque) y repara portadas de AnimeFLV/anime-planet.

### Duplicados
"One Punch Man" y "One-Punch Man", o "Spy x Family" y "SPY x FAMILY", entraban
como animes distintos. La comprobación ahora ignora mayúsculas y signos (las
temporadas siguen siendo distintas) y los pares existentes se fusionaron sin
perder progreso, notas ni historial.

### Más arreglos
- Openings y personajes: con la API caída la ficha esperaba ~53 s y cacheaba el
  fallo hasta reiniciar. Ahora 8 s como mucho y los errores no se cachean.
- Emails de notificación con los datos escapados.
- Etiquetas con "/" que luego no se podían borrar.
- `/api/sync` sin `credentials.json`: aviso claro en vez de error 500.

## v2.8.4 — Nada fuera de la carpeta, y datos que no se corrompen solos

### Miraru ya no toca el escritorio
- Se retiró la creación del acceso directo. Todo lo de Miraru vive en la carpeta
  del proyecto. Para abrirlo de un clic: clic derecho en `Miraru.vbs` → *Anclar
  a la barra de tareas*.

### La versión estaba escrita en cuatro sitios y los cuatro discrepaban
main.py decía 2.8.0, core.py 2.7.0, el instalador **2.4.0** y el manifest de la
PWA 2.7.0. No era cosmético: el instalador escribía esa versión falsa en el
registro de Windows, y el cliente móvil compara la versión del servidor para
decidir si le sirve. Ahora `core.VERSION` es la única declaración, el instalador
la recibe por sustitución al compilar, y `tests/test_version.py` falla si alguien
vuelve a escribirla a mano.

### Datos que se corrompían en silencio
El PATCH de un anime no validaba nada:
- `puntuacion: 999` y `episodios_vistos: -50` se guardaban tal cual y dejaban la
  nota media, las horas vistas y el heatmap **en negativo**;
- un `estado_usuario` inventado se guardaba pero luego no casaba con ninguna
  consulta de estadísticas: el anime desaparecía de los recuentos sin avisar.

Ahora los rangos están en el modelo (0-10, ≥0, 0/1) y los estados se validan y
se normalizan —`watching` → `viendo`—, que antes convivían en la misma columna.

### La búsqueda podía colgarse para siempre
- `_buscar_con_fallback` esperaba a las 8 fuentes **sin plazo**. Si una web se
  quedaba colgada, "Añadir anime" giraba indefinidamente. Ahora hay un plazo
  global de 30 s.
- La fuente preferida se esperaba **sin timeout y sin `try`**: una fuente lenta
  bloqueaba toda la búsqueda, y una que lanzara excepción devolvía un 500 en vez
  de caer a las demás. Ambos cubiertos por tests.
- **Un solo pool de hilos.** Había dos de 6 (uno en `main`, otro en `core`) que
  se ignoraban: uno podía saturarse con el otro ocioso. Unificado en `core` y
  subido a 12, porque cancelar un Future no detiene el hilo que hay debajo y con
  el pool justo una fuente lenta congelaba la app entera.

### Seguridad
- `/docs`, `/redoc` y `/openapi.json` quedaban fuera del guard de LAN, que solo
  miraba rutas `/api/`. Con el modo móvil activo, cualquiera en el mismo WiFi
  podía abrir la documentación interactiva y llevarse el mapa completo de la API.
  Ahora son solo de loopback (404 desde fuera, para no confirmar que existen).

### Rendimiento
- Las portadas del modo principiante se cachean 12 h: **2,9 s → 2 ms**. Son una
  lista fija, lo único que cambia con el usuario es el orden. La caché admite
  ahora un TTL por entrada.

### Verificación
- **253 tests** (19 nuevos de validación, 13 de LAN, 7 de versión, 5 de plazos).
- Ruff **no estaba instalado en el venv**: las comprobaciones anteriores no
  revisaban nada y devolvían vacío. Instalado; encontró 4 avisos, corregidos.

## v2.8.3 — Sin consola, y con logo en todas las pestañas

- **Se acabó la ventana de cmd.** `Miraru.vbs` es el nuevo punto de entrada:
  lanza el `.bat` de siempre con la ventana oculta, así que no aparece ninguna
  consola. El acceso directo del escritorio apunta ya al `.vbs`. Si el arranque
  falla, en vez de no pasar nada sale un cuadro de diálogo con el detalle.
- **Botón «⏻ Salir» en el menú** + `POST /api/apagar`. Sin consola que cerrar
  hacía falta una forma clara de apagar el servidor; si no, se quedaría
  corriendo de fondo indefinidamente. Solo funciona **desde este ordenador**:
  en modo red el móvil también alcanza el servidor, y no debe poder apagar el PC.
- **El logo desaparecía al salir del menú.** Solo 2 de las 10 páginas traían
  `<link rel="icon">`, y `/favicon.ico` — que el navegador pide por su cuenta
  cuando la página no declara ninguno — daba **404**. Ahora lo declaran las diez
  *y* existe la ruta, para que una página futura que se despiste siga bien.
- `--sin-consola` en el `.bat`: en modo oculto no puede haber ningún `pause`,
  esperaría eternamente una tecla que nadie puede pulsar. Ahora sale con código
  de error y deja que el `.vbs` muestre el aviso.
- 15 tests nuevos (permisos del apagado, favicon en las 10 rutas). **209 en total.**

## v2.8.2 — AniList se cayó y la app se quedó muda

### La causa de fondo
La API de AniList empezó a responder **403 "The AniList API has been temporarily
disabled due to severe stability issues"**. Como `_anilist()` se tragaba el error
devolviendo `{}`, tres pantallas se vaciaron sin decir por qué —  y encima
culpando al usuario ("comprueba tu conexión").

- **Respaldo sobre Kitsu** (`fuentes_respaldo.py`): Novedades, Recomendaciones y
  las portadas del modo principiante siguen funcionando con AniList caído. Kitsu
  entrega los enlaces de streaming en la misma petición, así que **el filtro por
  plataforma sigue vivo** (Netflix, Crunchyroll…). La caché caduca a los 5 min,
  de modo que cuando AniList vuelva la app se reengancha sola.
- **`_anilist_con_error()`**: los fallos dejan de ser silenciosos. Ahora quien
  llama distingue "no hay resultados" de "la fuente está caída", y la interfaz
  dice cuál es la fuente real en vez de insinuar que falla tu internet.
- Las portadas del modo principiante se rellenan buscando por título: los ids de
  `gateway_anime.py` son de AniList y Kitsu no los entiende.

### Bugs de interfaz
- **El botón "Cerrar" de Estadísticas descargaba un HTML.** `querySelector('.back-btn')`
  devuelve el *primero* con esa clase, y desde que existe "Compartir biblioteca"
  ese es el de compartir. Le reescribía la etiqueta a "← Cerrar" dejando intacto
  el `href` de descarga. Ahora se selecciona por id.
- **Noticias mostraba el filtro de plataformas.** Condición de carrera: `init()`
  lanza `cargar('all')` al abrir la página y esa petición tarda; si pulsabas
  Noticias mientras seguía en vuelo, la respuesta tardía machacaba las noticias
  con su "Sin resultados". Cada carga toma ahora un número y solo la más reciente
  puede pintar.
- **`img.src = ''` en 10 sitios.** La cadena vacía se resuelve contra la URL
  actual, así que el navegador se descargaba **la propia página como imagen** por
  cada portada ausente. Nuevo `miraruPortada()` en `customize.js` (el único
  script presente en las 10 páginas) con marcador de posición real.
- Retirado el botón flotante **⌘K** sobre el buscador. El atajo Ctrl+K sigue
  abriendo la paleta igual.
- `querySelector('.plat-btn')` → `[data-p="all"]`: reordenar la barra ya no
  rompería qué botón se marca como activo.

### Verificación
- 14 tests nuevos del respaldo (parseo de un payload JSON:API real, filtrado por
  plataforma, conversión de escala de puntuación). **194 en total**, Ruff limpio,
  110 rutas sin duplicados.

## v2.8.1 — Abrir la app con un doble clic

- **`Miraru.bat`**: doble clic y la app arranca. Busca Python (prioriza el
  `venv/` del proyecto), instala las dependencias que falten la primera vez,
  crea un acceso directo en el escritorio con el icono de la app y lanza el
  servidor abriendo el navegador. Si no hay Python, lo dice y enlaza la descarga
  en lugar de cerrarse de golpe. Se acabó escribir comandos.
- **Fallo de codificación en el lanzador, corregido durante las pruebas.** La
  primera versión llevaba `chcp 65001` y caracteres de recuadro en los
  comentarios. `cmd.exe` lee el `.bat` por desplazamiento de bytes *mientras* lo
  ejecuta, así que cambiar la página de códigos a mitad de archivo le hace
  perder la posición: ejecutaba trozos sueltos de línea (`ot`, `-m`, `el`...) y
  nunca llegaba a arrancar el servidor. El archivo es ahora ASCII puro y sin
  `chcp`, con un comentario que explica por qué debe seguir así.
- Eliminados `miraru_probe.db` y su journal, restos de pruebas anteriores.

## v2.8.0 — Profesionalización: routers, linting, reintentos y offline real

### Bug importante corregido
- **Las rachas se rompían solas.** `ep_log` e `historial` guardaban las fechas en
  UTC, pero las rachas, el heatmap y el Wrapped las comparan con la fecha
  **local**: ver un episodio de noche lo contaba como del día anterior y
  cortaba la racha sin motivo. Ahora todo usa hora local.
- **Bug latente en el parser RSS** (detectado por Ruff): una función anidada
  capturaba la variable del bucle por referencia.

### Arquitectura
- `main.py` deja de ser un monolito: los endpoints se reparten en `routers/`
  (`media`, `gamificacion`, `noticias`) con `APIRouter`, y la infraestructura
  compartida vive en `core.py`. Cada archivo cabe ya en una sesión de trabajo.

### Fiabilidad
- **Reintentos automáticos con backoff** en los 8 scrapers (`scrapers/net.py`).
  Un 503 o un 429 puntual ya no arruina una importación masiva. Sin dependencias
  nuevas: usa el `Retry` de urllib3 que `requests` ya incluye.
- **Fichas huecas de scrapers rotos, corregidas** (`scrapers/calidad.py`). Los
  scrapers que leen HTML no fallan de forma limpia cuando la web cambia el CSS:
  devuelven una ficha con el nombre pero sin episodios, imagen, sinopsis ni
  géneros. Como era "verdadera", la búsqueda la daba por buena y se guardaba una
  entrada vacía. Ahora se detecta y se completa con una fuente de API
  estructurada, conservando el nombre y la fuente que eligió el usuario. Si la
  ficha ya venía completa, no se hace ninguna consulta extra.

### Calidad y seguridad
- **Ruff** configurado (`pyproject.toml`) y en CI. Reglas elegidas para cazar
  bugs, no para imponer estilo; se documenta por qué se ignora `UP045` (Pydantic
  evalúa anotaciones en runtime y el objetivo incluye Python 3.9).
- **gitleaks** en CI: evita que `credentials.json` o claves de TMDB/Gmail acaben
  en el historial, donde una filtración sería irreversible.
- El chequeo de rutas duplicadas del CI ahora cubre también los routers.

### Offline real
- **Tipografías auto-alojadas**: Inter y Space Grotesk se sirven desde
  `/static/fonts` (~190 KB, subset latin). Se eliminaron los 34 enlaces a Google
  Fonts: la app es offline-first y sin internet perdía su tipografía.

### Nuevo
- **Noticias de anime**: pestaña «📰 Noticias» en Novedades que agrega Kudasai,
  Crunchyroll y Anime News Network vía RSS, con caché de 1 hora, imagen
  destacada y antigüedad ("hace 2 h"). Sin dependencias nuevas.
- **Openings y endings** en la ficha del anime (AnimeThemes.moe): botones por
  tema con reproductor integrado. Se carga aparte del resto de la ficha, así que
  si esa API falla no te quedas sin tráiler ni similares.
- **Personajes y seiyuus** en la ficha (Jikan): tira de personajes principales
  con su actor de voz. Al pasar el ratón sobre un personaje se ve la cara de
  quien lo dobla. Prioriza el doblaje japonés, que es el relevante en anime.

### Mantenimiento
- **`on_event` → `lifespan`**: se migró el arranque al mecanismo actual de
  FastAPI (el anterior estaba marcado como obsoleto). De paso se ganó un
  apagado limpio: al cerrar la app se borra el estado de Discord, que antes
  quedaba colgado mostrando "viendo X".
- **Firma del ejecutable preparada**: `release.yml` incluye un paso que firma y
  **verifica** los `.exe`, y que se salta solo mientras no haya certificado. Para
  activarlo basta con añadir dos secretos al repositorio; el proceso, las
  opciones y sus costes están en `packaging/README.md`.
- **Discord Rich Presence** opcional: muestra qué estás viendo. Si Discord no
  está abierto o falta `pypresence`, se desactiva solo sin romper nada.

## v2.7.0 — Miraru: personalización, gamificación y revisión completa

### Identidad
- La app pasa a llamarse **Miraru** (anime + series + películas). Nuevo logo
  (disco con play y arco de progreso) y variantes: `logo.svg`, `logo-lockup.svg`,
  `logo-mono.svg`, `logo-animated.svg`. Favicon y logo PNG regenerados.
- Set de iconos SVG coherente en `static/icons.svg` (trazo uniforme, heredan color).

### Personalización (nuevo)
- Panel de **Apariencia** (botón 🎨 en la cabecera y flotante en el resto de
  páginas): tema claro/oscuro, **8 colores de acento**, densidad (cómoda/compacta),
  esquinas (suaves/medias/rectas), fondo ambiental y animaciones.
- Se aplica antes del primer pintado (sin parpadeo) y persiste en el navegador.
- Todo el sistema visual consume tokens, así que el acento repinta la app entera,
  incluidas las partículas y el brillo del menú de inicio.

### Gamificación
- **Racha de apertura diaria** (+1 por día consecutivo, idempotente).
- **Niveles y XP** derivados de tu actividad, con barra de progreso.
- **16 logros** con emblemas forjados; nuevos: Enamorado (favoritos) y Maestro.
- Celebración animada al subir de nivel y distintivo NUEVO en emblemas recientes.

### Bugs corregidos
- **Búsqueda con fallback rota**: `asyncio.create_task` sobre un Future lanzaba
  `TypeError`, así que si la fuente preferida no tenía el anime la búsqueda
  fallaba (500) en vez de probar las demás fuentes.
- **Conmutador de tema**: requería dos clics tras unificar el sistema de temas.
- **PWA servía la interfaz antigua**: caché del service worker sin invalidar.
- **Desinstalación**: tras el rebrand se creaban accesos "Miraru.lnk" pero se
  borraban "Anime Tracker.lnk" → quedaban huérfanos. Ahora limpia ambos.
- **Cliente móvil**: rechazaba servidores de versiones futuras (comprobaba "2.")
  y no reconocía el nuevo identificador de la app.
- **Modo claro** forzaba índigo fijo e ignoraba el acento elegido.

### Limpieza y optimización
- Eliminadas dos secciones de código muertas en `main.py` y un comentario CSS
  huérfano; `.gitignore` cubre ahora la app móvil.
- Lectura de configuración en lote (`get_config_many`): la pantalla de inicio
  pasa de ~8 conexiones SQLite a 2.
- Branding y paleta actualizados en el cliente móvil y en Capacitor.

## v2.6.2 — BUG GRAVE corregido: cap=200 fantasma

### El bug
Todos los scrapers (anilist, mal, jikan, kitsu, crunchyroll, animeplanet, animeflv, animeav1)
tenian un clamp absurdo `min(episodes, 200)` heredado de version vieja. Resultado:
- One Piece (1100 eps) -> guardado como 200
- Detective Conan (1100 eps) -> guardado como 200
- Naruto Shippuden (500 eps) -> guardado como 200
- Cualquier anime con eps desconocidos -> tambien 200 en algunos casos
- Las estadisticas estaban distorsionadas en consecuencia

### Solucion
- Eliminado el cap de 200 en TODOS los scrapers (8 archivos + 2 sitios en main.py)
- Nueva logica: usar el numero real de episodios; "pelicula" solo cuando la fuente
  marca format=MOVIE (no por episodes=0 como antes); "?" si no se conoce
- Anilist y main.py: query GraphQL ahora pide tambien `format` para deteccion correcta
- Endpoint nuevo `POST /api/animes/refrescar`: re-consulta cada anime para refrescar
  capitulos/imagen/sinopsis/generos SIN tocar tu progreso (estado, puntuacion,
  episodios_vistos, notas, listas, favoritos)
- Funcion `db.refrescar_metadata_anime()` con whitelist separada para campos de fuente
- Boton "🔧 Refrescar metadatos" en la paleta de comandos (Ctrl+K)
- 3 tests nuevos que validan: 1100 eps no se clampan, format=MOVIE -> pelicula,
  episodes=null sin format -> "?" en lugar de "pelicula"

### Como usarlo
Si tienes animes con cap=200 erroneo del bug viejo: Ctrl+K -> "Refrescar metadatos"
o ejecuta `POST /api/animes/refrescar {"solo_cap_200":true}`.


## v2.6.1 — Estadisticas correctas + glow en sub-paginas

### Arreglos
- 🔴 BUG estadisticas: anime marcado como "completado" SIN incrementar episodios manualmente ahora cuenta todos sus capitulos (antes daba 0 episodios y 0 horas)
- Nuevo campo total_hours en /api/stats con calculo exacto (incluye peliculas, 95min)
- Peliculas: si estan completadas, suman 1 episodio + 95 min como pelicula
- 🔴 BUG CSS pre-existente en stats.html: 2 bloques huerfanos sin selector que rompian parte del estilo

### Visual
- Efecto neon (glow violeta-magenta pulsante) en los titulos de las sub-paginas: Estadisticas, Novedades, Calendario, Recomendaciones, Importar y Pelis/Series
- Mismo efecto en el titulo "Anime Tracker" del header de la app, usando drop-shadow (compatible con texto-degradado)
- Respeta prefers-reduced-motion


## v2.6.0 — Descubrimiento, progreso y pulido de Pelis/Series

### Nuevas features (basadas en research de Yamtrack y Watcharr)
- 🔥 **Tendencias / descubrimiento**: boton que trae pelis y series en tendencia de TMDB (resuelve el estado vacio, ayuda a descubrir que ver)
- 📺 **Progreso de episodios por serie**: barra de progreso en la tarjeta + editor de episodios vistos
- 🔁 **Contador de re-visionados** (rewatches), como Yamtrack
- 🔎 **Buscar / ordenar / filtrar tu coleccion**: por titulo, año, nota TMDB, mi puntuacion, estado y favoritos
- ⬇ **Export de pelis/series** a CSV y JSON
- 🎬 **Stats de cine en el menu principal** (contador incluye pelis y series)

### Arreglos
- Bug del boton ⚙️: ya no machaca tu coleccion al abrir ajustes si ya hay clave; muestra panel de gestion (reemplazar / desconectar)
- Idioma de TMDB: ahora sigue el idioma de la app (es/en/fr/de) en vez de español fijo
- Migracion BD v7: columnas rewatches/fechas en media (no rompe BDs existentes)

## v2.5.0 — Pelis/Series + validacion de clave

- Seccion de peliculas y series (no-anime) via TMDB con tabla `media` propia
- Scraper TMDB (busqueda, detalle, validacion de clave, tendencias)
- Validacion de la API key contra TMDB antes de guardar (+ tutorial in-app con los nombres exactos de los campos)
- Boton abajo-izquierda en el menu + acceso desde el header de la app
- 11 tests nuevos de media

### Visual (v2.5.0)
- Refresh: malla de fondo, tipografia Inter, acentos violeta->magenta
- Titulo del menu con efecto neon pulsante
- Boton de Instagram con micro-animacion al hover
- Bug del multi-select arreglado (wiring corria antes de existir el DOM)
- Bug del ESC en el modal de atajos
- Busqueda multi-fuente ("Todas las fuentes")

## Caracteristicas base

- App de escritorio Python + FastAPI + SQLite
- 8 fuentes de busqueda de anime + pelis/series via TMDB
- Estadisticas, heatmap, streaks, calendario, auth PIN, auto-update, backups
- 4 idiomas (ES/EN/FR/DE), modo claro/oscuro, instalador Windows (.exe)
- 74 tests automatizados
