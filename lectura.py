"""La extensión más allá del anime (v2.18.10).

1. **Manga en cualquier web.** Lucas lee en muchas webs distintas: la extensión
   no conoce cada lector, así que mira lo que dice la página («One Piece
   Capítulo 1100», «Chainsaw Man - Chapter 150 - …») y, cuando de verdad lo
   estás leyendo (has bajado buena parte o llevas un rato), manda el título y
   el número de capítulo. Aquí se decide qué manga es:
     - primero tu lista de manga (por nombre);
     - si no, AniList, pero solo si un título casa ENTERO (como en Netflix):
       así un blog o una tienda con «capítulo 3» en el título no añaden nada.
   El progreso solo sube (leer un capítulo viejo no te hace retroceder).

2. **Series y películas que no son anime** (Netflix). Lo que no es anime iba
   a la basura; ahora va a «Series y pelis». Con clave de TMDB se guarda con
   su ficha; sin ella, solo con el título (se puede completar luego).

3. **Tu historial de Netflix.** La extensión lee «Actividad de visionado» y
   manda la lista (título y fecha). Se agrupa por serie y se reparte: anime a
   tu lista, el resto a «Series y pelis».
"""
from __future__ import annotations

import json
import logging
import re
import threading
from collections import OrderedDict
from collections.abc import Callable
from typing import Optional

import core
import database as db
import equivalencias
import streaming
from scrapers import adulto
from scrapers import anilist as al

log = logging.getLogger("miraru.lectura")

# ── 1. Manga ─────────────────────────────────────────────────────────────────
QUERY_MANGA = """
query ($search: String) {
  Page(perPage: 8) {
    media(search: $search, type: MANGA, sort: SEARCH_MATCH, isAdult: false) {
      id isAdult popularity format status chapters volumes
      title { romaji english native } synonyms
      coverImage { large } genres description(asHtml: false)
    }
  }
}
"""

_RUIDO = re.compile(r"\b(manga|manhwa|manhua|leer|read|online|gratis|free|raw|scan|scans|español|espanol|"
                    r"english|sub|vf|fr|lectura|webtoon|comic)\b", re.I)


def limpiar_titulo(t: str) -> str:
    """«Leer One Piece Manga Online» → «One Piece»."""
    t = re.sub(r"\s+", " ", _RUIDO.sub(" ", t or "")).strip(" -|–—:·,")
    return t[:200]


def _locales_manga() -> dict:
    return {db.clave_nombre(a["nombre"]): a for a in db.listar_animes() if (a.get("tipo") or "") == "manga"}


def _buscar_manga(titulo: str, post: Callable) -> Optional[dict]:
    data = post(QUERY_MANGA, {"search": titulo}, timeout=15) or {}
    medias = [m for m in ((data.get("Page") or {}).get("media") or []) if m and not m.get("isAdult")]
    casan = [m for m in medias if streaming.casa_entero(titulo, m)]
    return max(casan, key=lambda m: m.get("popularity") or 0) if casan else None


QUERY_MANGA_ID = """
query ($id: Int) {
  Media(id: $id, type: MANGA) {
    id isAdult popularity format status chapters volumes
    title { romaji english native } synonyms
    coverImage { large } genres description(asHtml: false)
  }
}
"""

# v2.18.40: títulos de webs (a menudo traducidos: «La heroína Alya…») → manga de
# AniList que elegiste o que casó. 0 = «no es ninguno, no lo apuntes».
CLAVE_ALIAS = "manga_alias"
_ALIAS_MAX = 600


def _alias() -> dict:
    try:
        d = json.loads(db.get_config(CLAVE_ALIAS) or "{}")
        return d if isinstance(d, dict) else {}
    except ValueError:
        return {}


def recordar_alias(titulos: list[str], anilist_id: int) -> None:
    d = _alias()
    for t in titulos:
        k = db.clave_nombre(t)
        if k:
            d.pop(k, None)
            d[k] = int(anilist_id)
    while len(d) > _ALIAS_MAX:                       # los más viejos fuera
        d.pop(next(iter(d)))
    db.set_config(CLAVE_ALIAS, json.dumps(d, ensure_ascii=False))


def _titulos_web(titulo: str, alternativos: Optional[list[str]]) -> list[str]:
    out, vistos = [], set()
    for t in [titulo, *(alternativos or [])]:
        t = limpiar_titulo(str(t or ""))
        k = db.clave_nombre(t)
        if t and len(t) >= 2 and k and k not in vistos:
            vistos.add(k)
            out.append(t)
    return out[:6]


_VACIAS = {"the", "of", "and", "del", "los", "las", "una", "uno", "que", "con", "por", "para", "sus", "des", "les",
           "der", "die", "das", "und", "dos", "com", "non", "wa", "ga"}


def _palabras(t: str) -> set[str]:
    import unicodedata
    n = "".join(c for c in unicodedata.normalize("NFKD", t or "") if not unicodedata.combining(c)).casefold()
    return {w for w in re.findall(r"[^\W_]+", n) if len(w) >= 3 and w not in _VACIAS}


def _se_parece(titulos: list[str], m: dict) -> bool:
    """Para «¿Cuál es?»: solo se ofrece una obra si comparte la mayoría de las
    palabras con alguno de los títulos de la web (un blog con «capítulo 3» no)."""
    suyos = [_palabras(x) for x in streaming._titulos(m)]
    for t in titulos:
        mias = _palabras(t)
        if mias and any(len(mias & s) / len(mias) >= 0.6 for s in suyos if s):
            return True
    return False


def _opcion(m: dict) -> dict:
    t = m.get("title") or {}
    return {"id": int(m.get("id") or 0), "titulo": t.get("english") or t.get("romaji") or t.get("native") or "",
            "original": t.get("romaji") or "", "imagen": ((m.get("coverImage") or {}).get("large")) or "",
            "formato": m.get("format") or "", "capitulos": m.get("chapters") or 0}


def registrar_capitulo(titulo: str, capitulo: float, post: Callable = al._post,
                       alternativos: Optional[list[str]] = None) -> dict:
    """Apunta que has leído `capitulo` de `titulo`. Nunca baja el progreso.

    v2.18.40: la web puede dar más títulos (inglés, romaji…): vale cualquiera.
    Si ninguno casa entero pero AniList sugiere obras, se devuelven para que
    elijas (accion «elegir»); lo que elijas se recuerda para la próxima vez.
    El capítulo puede llevar decimales (12.5 = has leído hasta el 12)."""
    titulos = _titulos_web(titulo, alternativos)
    try:
        cap = int(float(capitulo or 0))
    except (TypeError, ValueError):
        cap = 0
    if not titulos or cap <= 0:
        return {"ok": False, "accion": "nada", "motivo": "sin título o capítulo"}
    titulo = titulos[0]
    alias = _alias()
    aid = next((alias[db.clave_nombre(t)] for t in titulos if db.clave_nombre(t) in alias), None)
    if aid == 0:
        return {"ok": False, "accion": "ignorado", "motivo": "dijiste que no es ninguno"}
    locales = _locales_manga()
    local = next((locales[db.clave_nombre(t)] for t in titulos if db.clave_nombre(t) in locales), None)
    if local is None and aid:
        local = next((a for a in locales.values() if int(a.get("anilist_id") or 0) == int(aid)), None)
    media = None
    if local is None:
        opciones: list[dict] = []
        try:
            if aid:
                media = (post(QUERY_MANGA_ID, {"id": int(aid)}, timeout=15) or {}).get("Media")
            else:
                # Un apodo de una palabra («Roshidere») es de toda la saga: si casa
                # solo por él, no se apunta sin preguntar (podría ser un spin-off).
                fuertes = [t for t in titulos if t == titulo or len(_palabras(t)) >= 2]
                for t in titulos:
                    data = post(QUERY_MANGA, {"search": t}, timeout=15) or {}
                    medias = [m for m in ((data.get("Page") or {}).get("media") or []) if m and not m.get("isAdult")]
                    casan = [m for m in medias if any(streaming.casa_entero(x, m) for x in fuertes)]
                    if casan:
                        media = max(casan, key=lambda m: m.get("popularity") or 0)
                        break
                    opciones += [m for m in medias if _se_parece(titulos, m)
                                 and all(o.get("id") != m.get("id") for o in opciones)]
        except Exception as e:  # noqa: BLE001
            log.warning("Manga (extensión): %s", e)
            return {"ok": False, "accion": "reintentar", "motivo": "AniList no responde"}
        if media is None:
            if opciones:
                return {"ok": False, "accion": "elegir", "titulo": titulo, "capitulo": cap,
                        "opciones": [_opcion(m) for m in opciones[:5]]}
            return {"ok": False, "accion": "nada", "motivo": f"«{titulo}» no parece un manga de AniList"}
        # ¿Lo tienes guardado con otro de sus títulos o con el mismo ID?
        for t in streaming._titulos(media):
            if db.clave_nombre(t) in locales:
                local = locales[db.clave_nombre(t)]
                break
        if local is None:
            local = next((a for a in locales.values() if int(a.get("anilist_id") or 0) == int(media.get("id") or -1)), None)
        if not aid and media.get("id"):
            recordar_alias(titulos[:1], int(media["id"]))   # la próxima vez, sin preguntar a AniList
    if local is None:
        ficha = al._parse_media(media, "", "anilist", "MANGA")
        if not ficha or adulto.es_adulto(ficha):
            return {"ok": False, "accion": "nada", "motivo": "contenido para adultos"}
        datos = dict(ficha.__dict__)
        datos.pop("adulto", None)
        datos.update({"tipo": "manga", "estado_usuario": "viendo", "episodios_vistos": cap})
        ok, msg = db.guardar_anime(datos)
        if not ok:
            return {"ok": False, "accion": "nada", "motivo": msg}
        db.log_episode(datos["nombre"], cap)
        return {"ok": True, "accion": "añadido", "nombre": datos["nombre"], "capitulo": cap, "anterior": 0,
                "episodios_vistos": cap, "imagen": datos.get("imagen") or ""}
    nombre = local["nombre"]
    actual = int(local.get("episodios_vistos") or 0)
    if cap <= actual:
        return {"ok": True, "accion": "ya estaba", "nombre": nombre, "capitulo": actual,
                "imagen": local.get("imagen") or ""}
    cambios = {"episodios_vistos": cap}
    if local.get("estado_usuario") in ("pendiente", "planned", "pausa", "", None):
        cambios["estado_usuario"] = "viendo"
    total = str(local.get("capitulos") or "")
    if total.isdigit() and int(total) and cap >= int(total) and (local.get("estado_anime") or "") != "En emisión":
        cambios["estado_usuario"] = "completado"
    db.actualizar_anime(nombre, cambios)
    db.log_episode(nombre, cap)
    return {"ok": True, "accion": "actualizado", "nombre": nombre, "capitulo": cap, "anterior": actual,
            "estado_anterior": local.get("estado_usuario") or "", "episodios_vistos": cap,
            "imagen": local.get("imagen") or ""}


def elegir_obra(titulo: str, capitulo: float, anilist_id: int, alternativos: Optional[list[str]] = None,
                post: Callable = al._post) -> dict:
    """«¿Cuál es?» en la web de manga: recuerda tu elección y apunta el capítulo.
    anilist_id 0 = ninguna (no se vuelve a preguntar por ese título)."""
    titulos = _titulos_web(titulo, alternativos)
    if not titulos:
        return {"ok": False, "accion": "nada", "motivo": "sin título"}
    recordar_alias(titulos, int(anilist_id))
    if not anilist_id:
        return {"ok": True, "accion": "ignorado"}
    return registrar_capitulo(titulos[0], capitulo, post=post, alternativos=titulos[1:])


def deshacer_capitulo(nombre: str, capitulo: int, anterior: int, accion: str) -> dict:
    """«Deshacer» del aviso en la web de manga. Solo si sigue en ese capítulo
    (si has seguido leyendo, no se toca nada)."""
    local = db.obtener_anime(nombre)
    if local is None or local.get("tipo") != "manga":
        return {"ok": False, "motivo": "no está en tu manga"}
    if int(local.get("episodios_vistos") or 0) != int(capitulo):
        return {"ok": False, "motivo": "ya has seguido leyendo"}
    if accion == "añadido":
        db.eliminar_anime(nombre)
        return {"ok": True, "accion": "quitado"}
    cambios = {"episodios_vistos": max(0, int(anterior))}
    if local.get("estado_usuario") == "completado":
        cambios["estado_usuario"] = "viendo"
    db.actualizar_anime(nombre, cambios)
    return {"ok": True, "accion": "deshecho", "capitulo": cambios["episodios_vistos"]}


# ── 2. Series y películas (no anime) ─────────────────────────────────────────
CLAVE_VISTOS_MEDIA = "media_eps_vistos"       # {media_id: ["1x5", ...]}


def _tmdb_key() -> str:
    return db.get_config("tmdb_api_key") or ""


def _buscar_media_local(titulo: str, tipo: str) -> Optional[dict]:
    k = db.clave_nombre(titulo)
    for m in db.listar_media():
        if m.get("tipo") == tipo and db.clave_nombre(m.get("titulo") or "") == k:
            return m
    return None


def _guardar_media(titulo: str, tipo: str) -> Optional[dict]:
    """Con TMDB (si hay clave) la ficha completa; si no, solo el título."""
    datos = None
    key = _tmdb_key()
    if key:
        try:
            from scrapers import tmdb
            res = [r for r in tmdb.buscar(titulo, key, 10) if getattr(r, "tipo", "") == tipo]
            igual = [r for r in res if db.clave_nombre(r.titulo) == db.clave_nombre(titulo)] or res[:1]
            if igual:
                det = tmdb.detalle(igual[0].tmdb_id, tipo, key)
                datos = det.__dict__ if det else igual[0].__dict__
        except Exception as e:  # noqa: BLE001
            log.warning("TMDB: %s", e)
    datos = dict(datos or {"titulo": titulo, "tipo": tipo})
    datos["tipo"] = tipo
    ok, msg = db.guardar_media(datos)
    if not ok and msg != "duplicado":
        return None
    return _buscar_media_local(datos.get("titulo") or titulo, tipo) or _buscar_media_local(titulo, tipo)


_PREFIJO_PLAT = re.compile(r"^\s*(?:Amazon Prime Video|Prime Video|Amazon\.?\w*|Disney\+?|HBO Max|Max|Apple TV\+?|"
                           r"SkyShowtime|Movistar Plus\+?|Filmin|Paramount\+?|Netflix)\s*[:|\-–—]\s*", re.I)


def limpiar_plataforma(t: str) -> str:
    """«Prime Video: Beast Games» → «Beast Games» (el nombre de la web delante)."""
    t = (t or "").strip()
    limpio = _PREFIJO_PLAT.sub("", t).strip()
    return limpio or t


def _es_serie_tmdb(titulo: str) -> bool:
    """¿TMDB tiene una serie con este nombre exacto y ninguna peli con él?"""
    key = _tmdb_key()
    if not key:
        return False
    try:
        from scrapers import tmdb
        k = db.clave_nombre(titulo)
        res = [r for r in tmdb.buscar(titulo, key, 10) if db.clave_nombre(getattr(r, "titulo", "")) == k]
    except Exception as e:  # noqa: BLE001
        log.warning("TMDB: %s", e)
        return False
    tipos = {getattr(r, "tipo", "") for r in res}
    return "serie" in tipos and "pelicula" not in tipos


def corregir_media(media_id: int, titulo: str, tipo: str, temporada: int = 0, episodio: int = 0,
                   antes_t: int = 0, antes_e: int = 0) -> dict:
    """v2.18.47: «Corregir» en la ventana de la extensión. Cambia el nombre, si es
    serie o película y el episodio de lo último apuntado en Series y pelis."""
    m = db.obtener_media(int(media_id))
    if not m:
        return {"ok": False, "detalle": "Ya no está en Series y pelis"}
    titulo = limpiar_plataforma(titulo) or m["titulo"]
    tipo = tipo if tipo in ("serie", "pelicula") else m.get("tipo") or "serie"
    otro = _buscar_media_local(titulo, tipo)
    if otro and int(otro["id"]) != int(m["id"]):
        return {"ok": False, "detalle": f"«{otro['titulo']}» ya está en Series y pelis"}
    if db.clave_nombre(titulo) != db.clave_nombre(m["titulo"]) or tipo != m.get("tipo"):
        datos = {"titulo": titulo, "tipo": tipo, "tmdb_id": 0, "imagen": "", "temporadas": 0}
        key = _tmdb_key()
        if key:
            try:
                from scrapers import tmdb
                res = [r for r in tmdb.buscar(titulo, key, 10) if getattr(r, "tipo", "") == tipo]
                igual = [r for r in res if db.clave_nombre(r.titulo) == db.clave_nombre(titulo)] or res[:1]
                if igual:
                    det = tmdb.detalle(igual[0].tmdb_id, tipo, key)
                    datos = {**(det.__dict__ if det else igual[0].__dict__), "tipo": tipo}
            except Exception as e:  # noqa: BLE001
                log.warning("TMDB: %s", e)
        db.cambiar_ficha_media(m["id"], datos)
    vistos = _vistos_media()
    lista = set(vistos.get(str(m["id"])) or [])
    if antes_e:
        lista.discard(f"{int(antes_t or 1)}x{int(antes_e)}")
    cambios: dict = {}
    if tipo == "pelicula":
        lista.clear()
        cambios = {"estado_usuario": "completado", "episodios_vistos": 0}
    elif episodio:
        lista.add(f"{int(temporada or 1)}x{int(episodio)}")
        cambios = {"episodios_vistos": len(lista)}
        if m.get("estado_usuario") in ("pendiente", "completado", "", None):
            cambios["estado_usuario"] = "viendo"
    if lista:
        vistos[str(m["id"])] = sorted(lista)
    else:
        vistos.pop(str(m["id"]), None)
    db.set_config(CLAVE_VISTOS_MEDIA, json.dumps(vistos, ensure_ascii=False))
    if cambios:
        db.actualizar_media(m["id"], cambios)
    final = db.obtener_media(int(m["id"])) or m
    if tipo == "serie" and episodio and final.get("tmdb_id"):
        _a_trakt(lambda t: t.visto_serie(int(final["tmdb_id"]), int(temporada or 1), int(episodio)))
    return {"ok": True, "accion": "pelicula" if tipo == "pelicula" else "serie", "nombre": final["titulo"],
            "id": final["id"], "seccion": "media", "imagen": final.get("imagen") or "",
            "temporada": int(temporada or 0), "ep_serie": int(episodio or 0)}


def resumen_semana() -> dict:
    """v2.18.47: lo de los últimos 7 días, para la ventana de la extensión."""
    with db.get_conn() as c:
        fila = c.execute("""SELECT
              SUM(CASE WHEN COALESCE(a.tipo,'anime') != 'manga' THEN 1 ELSE 0 END),
              SUM(CASE WHEN a.tipo = 'manga' THEN 1 ELSE 0 END)
            FROM ep_log e LEFT JOIN animes a ON a.nombre = e.nombre
            WHERE e.fecha >= datetime('now', '-7 days')""").fetchone()
        media = c.execute("SELECT COUNT(*) FROM media_log WHERE fecha >= datetime('now', '-7 days')").fetchone()
    return {"episodios": int((fila and fila[0]) or 0), "capitulos": int((fila and fila[1]) or 0),
            "series": int((media and media[0]) or 0)}


def _vistos_media() -> dict:
    try:
        v = json.loads(db.get_config(CLAVE_VISTOS_MEDIA) or "{}")
        return v if isinstance(v, dict) else {}
    except ValueError:
        return {}


def _a_trakt(fn: Callable) -> None:
    """v2.18.38: lo que acabas de ver, también a Trakt (si está conectado)."""
    try:
        import trakt
        fn(trakt)
    except Exception as e:  # noqa: BLE001
        log.info("Trakt: %s", e)


def registrar_no_anime(serie: str, temporada: Optional[int], episodio: Optional[int],
                       clave_ep: str = "", fecha: str = "") -> dict:
    """Un episodio (o una peli) de algo que no es anime → «Series y pelis»."""
    serie = limpiar_plataforma(serie)
    if not serie:
        return {"ok": False, "accion": "nada"}
    pelicula = not episodio and not clave_ep
    # v2.18.45: sin episodio no tiene por qué ser una peli («Prime Video: Beast
    # Games» se apuntó como película vista). Si existe como serie y no como peli,
    # es una serie de la que no se sabe el episodio: se pone en «Viendo».
    if pelicula and (_buscar_media_local(serie, "serie") or
                     (not _buscar_media_local(serie, "pelicula") and _es_serie_tmdb(serie))):
        m = _buscar_media_local(serie, "serie") or _guardar_media(serie, "serie")
        if not m:
            return {"ok": False, "accion": "nada"}
        if m.get("estado_usuario") in ("pendiente", "", None):
            db.actualizar_media(m["id"], {"estado_usuario": "viendo"})
        return {"ok": True, "accion": "serie sin episodio", "nombre": m["titulo"], "id": m["id"],
                "episodios_vistos": int(m.get("episodios_vistos") or 0), "seccion": "media",
                "imagen": m.get("imagen") or ""}
    tipo = "pelicula" if pelicula else "serie"
    m = _buscar_media_local(serie, tipo) or _guardar_media(serie, tipo)
    if not m:
        return {"ok": False, "accion": "nada"}
    if pelicula:
        if m.get("estado_usuario") != "completado":
            db.actualizar_media(m["id"], {"estado_usuario": "completado"})
            _a_trakt(lambda t: t.visto_peli(int(m.get("tmdb_id") or 0)))
        return {"ok": True, "accion": "pelicula", "nombre": m["titulo"], "seccion": "media", "id": m["id"],
                "imagen": m.get("imagen") or ""}
    vistos = _vistos_media()
    lista = set(vistos.get(str(m["id"])) or [])
    k = clave_ep or f"{int(temporada or 1)}x{int(episodio or 0)}"
    nuevo = k not in lista
    lista.add(k)
    vistos[str(m["id"])] = sorted(lista)
    db.set_config(CLAVE_VISTOS_MEDIA, json.dumps(vistos, ensure_ascii=False))
    cambios = {"episodios_vistos": len(lista)}
    if m.get("estado_usuario") in ("pendiente", "", None):
        cambios["estado_usuario"] = "viendo"
    db.actualizar_media(m["id"], cambios)
    if nuevo and episodio:
        _a_trakt(lambda t: t.visto_serie(int(m.get("tmdb_id") or 0), int(temporada or 1), int(episodio)))
    return {"ok": True, "accion": "serie" if nuevo else "ya estaba", "nombre": m["titulo"], "id": m["id"],
            "episodios_vistos": len(lista), "seccion": "media", "imagen": m.get("imagen") or ""}


# ── 3. Historial de Netflix ──────────────────────────────────────────────────
# Netflix escribe «Serie: Temporada 2: Título del episodio» (o «Serie: Parte 1:
# …», «Serie: Miniserie: …», «Serie: Libro 1: …»). Una película es solo el título.
_TEMP = re.compile(r"^(?:temporada|season|saison|staffel|parte|part|teil|libro|book|volumen|volume|vol\.?)\s*(\d+)$", re.I)
_LIMITADA = re.compile(r"^(?:miniserie|serie limitada|limited series|mini-série|miniserie|colección|collection)$", re.I)


_COMILLAS = "\"“«'"
_CIERRE = "\"”»'"


def partir_titulo(t: str) -> dict:
    """«Arcane: Temporada 2: Lobos» → {serie: Arcane, temporada: 2, episodio: «Lobos»}.

    `seguro`: True si el título dice que es un episodio (temporada o comillas,
    como en la página de Netflix). Si no (el archivo de «Descargar todo»:
    «Fool Night: Loto»), la serie es todo menos lo último y lo decide
    `agrupar` según se repita o no (si sale una vez, es una peli:
    «Black Mirror: Bandersnatch»)."""
    t = (t or "").strip()
    partes = [p.strip() for p in t.split(": ")]
    # «Code Geass: Lelouch…: Temporada 2: Ep»: la temporada puede ir en cualquier trozo.
    for i in range(1, len(partes) - 1):
        m = _TEMP.match(partes[i])
        if m or _LIMITADA.match(partes[i]):
            return {"serie": ": ".join(partes[:i]), "temporada": int(m.group(1)) if m else 1,
                    "episodio": ": ".join(partes[i + 1:]).strip(_COMILLAS + _CIERRE + " "), "seguro": True}
    if len(partes) >= 2 and partes[-1]:
        ep = partes[-1]
        citado = len(ep) >= 2 and ep[0] in _COMILLAS and ep[-1] in _CIERRE
        return {"serie": ": ".join(partes[:-1]), "temporada": 1,
                "episodio": ep.strip(_COMILLAS + _CIERRE + " "), "seguro": citado}
    return {"serie": t, "temporada": None, "episodio": None, "seguro": True}


def fecha_iso(f: str, dia_primero: bool = True) -> str:
    """«3/12/26» → «2026-12-03». Con `dia_primero=False` (Netflix en EE. UU. y su
    archivo de «Descargar todo»), «12/3/26» → «2026-12-03»."""
    m = re.match(r"\s*(\d{1,4})[/.-](\d{1,2})[/.-](\d{1,4})", str(f or ""))
    if not m:
        return str(f or "")
    a, b, c = (int(x) for x in m.groups())
    if a > 31:                       # ya viene como 2026-12-03
        return f"{a:04d}-{b:02d}-{c:02d}"
    if b > 12:
        d, mes = b, a
    elif a > 12:
        d, mes = a, b
    else:
        d, mes = (a, b) if dia_primero else (b, a)
    if c < 100:
        c += 2000
    return f"{c:04d}-{mes:02d}-{d:02d}"


def _orden_fechas(fechas: list[str]) -> bool:
    """¿Día primero? Lo dice cualquier fecha imposible al revés («22/11», «11/22»)."""
    for f in fechas:
        m = re.match(r"\s*(\d{1,2})[/.-](\d{1,2})[/.-]", f or "")
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            if a > 12:
                return True
            if b > 12:
                return False
    return True


def agrupar(entradas: list[dict]) -> OrderedDict[str, dict]:
    """Por serie: temporadas con sus episodios distintos y la última fecha."""
    partidas = [(partir_titulo(str(e.get("titulo") or "")), str(e.get("titulo") or "").strip(), str(e.get("fecha") or ""))
                for e in entradas or []]
    # Sin temporada ni comillas («Stranger Things: Stranger Things 5: Capítulo uno: Al rescate»):
    # la serie es el principio MÁS LARGO que comparten al menos dos títulos.
    veces: dict[str, int] = {}
    for p, entero, _ in partidas:
        if p["episodio"] and not p["seguro"]:
            trozos = entero.split(": ")
            for k in range(1, len(trozos)):
                pre = ": ".join(x.strip() for x in trozos[:k])
                veces[pre] = veces.get(pre, 0) + 1
    dia_primero = _orden_fechas([f for _, _, f in partidas])
    g: OrderedDict[str, dict] = OrderedDict()
    for p, entero, fecha in partidas:
        if not p["serie"].strip(" :"):
            continue                                                       # sin nombre: no se sabe qué es
        if p["episodio"] and not p["seguro"]:
            trozos = [x.strip() for x in entero.split(": ")]
            p = {"serie": entero, "temporada": None, "episodio": None}      # si no se repite: peli
            for k in range(len(trozos) - 1, 0, -1):
                pre = ": ".join(trozos[:k])
                if veces.get(pre, 0) >= 2:
                    p = {"serie": pre, "temporada": 1, "episodio": ": ".join(trozos[k:])}
                    break
        s = g.setdefault(p["serie"], {"serie": p["serie"], "temporadas": {}, "pelicula": True, "fecha": ""})
        if p["episodio"]:
            s["pelicula"] = False
            s["temporadas"].setdefault(p["temporada"] or 1, set()).add(p["episodio"].casefold())
        f = fecha_iso(fecha, dia_primero)
        if f > s["fecha"]:
            s["fecha"] = f
    return g


# ── v2.18.22: importación rápida ─────────────────────────────────────────────
# Antes: por cada título una búsqueda en AniList (que solo deja 30 por minuto) y
# 0,8 s de pausa fija; por cada episodio se releía toda la lista de series y se
# reescribía el JSON de episodios vistos. Con ~140 títulos, más de 5 minutos.
# Ahora:
#   1. Lo que ya se sabe de otra vez (anime → su cadena de AniList guardada;
#      «no es anime» → CLAVE_NO_ANIME) no se pregunta.
#   2. Lo demás se pregunta a TMDB en paralelo (8 a la vez). Si un resultado
#      con el título exacto no es animación, no es anime: ni se pregunta a
#      AniList. Si es animación, la lista de equivalencias da su ID de AniList
#      y se piden todos juntos (50 por petición).
#   3. Solo lo que TMDB no conoce con ese título (o animación sin equivalencia)
#      se busca en AniList, uno a uno, al ritmo que AniList permite.
#   4. Las series y pelis se escriben de golpe, en una transacción.
CLAVE_NO_ANIME = "netflix_no_anime"
_TMDB_A_LA_VEZ = 8


def _no_anime() -> set:
    try:
        v = json.loads(db.get_config(CLAVE_NO_ANIME) or "[]")
        return set(v) if isinstance(v, list) else set()
    except ValueError:
        return set()


def _guardar_no_anime(nuevas: set) -> None:
    if not nuevas:
        return
    todas = [*(_no_anime() - nuevas), *sorted(nuevas)]
    db.set_config(CLAVE_NO_ANIME, json.dumps(todas[-5000:], ensure_ascii=False))


def _exactas(serie: str, tipo: str, res: list) -> list:
    q = streaming.norm(serie)
    return [r for r in res if q and getattr(r, "tipo", "") == tipo
            and (streaming.norm(r.titulo) == q or streaming.norm(getattr(r, "original", "")) == q)]


_ASIA = {"ja", "zh", "ko", "cn"}


def _clasificar(s: dict, key: str, mapa) -> dict:
    """Qué dice TMDB de un título: {"clase": "no" | "mapa" | "buscar", ...}.
    `mapa`: las equivalencias (o un Future que las trae)."""
    from scrapers import tmdb
    tipo = "pelicula" if s["pelicula"] else "serie"
    res = [r for r in tmdb.buscar(s["serie"], key, 10) if getattr(r, "tipo", "") == tipo]
    if hasattr(mapa, "result"):
        try:
            mapa = mapa.result(timeout=60) or {}
        except Exception:  # noqa: BLE001
            mapa = {}
    ex = _exactas(s["serie"], tipo, res)
    if ex:
        anim = [r for r in ex if getattr(r, "animacion", False)]
        if not anim:
            return {"clase": "no", "res": res}               # título exacto y no es animación
        for r in anim:
            aids = equivalencias.anilist_de(r.tmdb_id, tipo, mapa)
            if aids:
                return {"clase": "mapa", "res": res, "aids": aids, "exacto": True}
        if any((getattr(r, "idioma", "") or "") in _ASIA for r in anim):
            return {"clase": "buscar", "res": res}           # animación asiática sin equivalencia
        return {"clase": "no", "res": res}                   # animación occidental (Big Mouth, Arcane…)
    # TMDB lo tiene con otro nombre («Las Quintillizas» por «The Quintessential
    # Quintuplets»): si es animación con equivalencia, se trae de AniList y vale
    # solo si su título casa ENTERO, como siempre.
    for r in res[:3]:
        if getattr(r, "animacion", False):
            aids = equivalencias.anilist_de(r.tmdb_id, tipo, mapa)
            if aids:
                return {"clase": "mapa", "res": res, "aids": aids, "exacto": False}
    return {"clase": "buscar", "res": res}                   # TMDB no lo conoce así: que decida AniList


def _semilla(aids: list, pelicula: bool, por_id: dict, serie: str = "", exacto: bool = True) -> Optional[dict]:
    """La entrada de AniList desde la que empieza la serie (o la película).
    Primero, como siempre, una cuyo título casa entero con el de Netflix
    («JoJo's Bizarre Adventure: Stone Ocean» es esa parte, no la primera)."""
    formatos = streaming._FORMATOS_PELI if pelicula else streaming._FORMATOS_SERIE
    cands = [(t, por_id[a]) for a, t in aids if a in por_id and por_id[a].get("format") in formatos
             and (pelicula or t != 0)]
    casan = [m for _, m in cands if serie and streaming.casa_entero(serie, m)]
    if casan:
        return max(casan, key=lambda m: m.get("popularity") or 0)
    if not exacto or not cands:
        return None
    if pelicula:
        return max((m for _, m in cands), key=lambda m: m.get("popularity") or 0)
    serie_c = [(99 if t is None else t, m) for t, m in cands]
    tmin = min(t for t, _ in serie_c)
    primeras = [m for t, m in serie_c if t == tmin]
    secuelas = {streaming._secuela_serie(m) for m in primeras}
    raiz = [m for m in primeras if int(m["id"]) not in secuelas] or primeras
    return min(raiz, key=lambda m: int(m["id"]))


def _media_index() -> dict:
    return {(db.clave_nombre(m.get("titulo") or ""), m.get("tipo")): m for m in db.listar_media()}


def _guardar_no_anime_lote(lista: list[dict], perfil: str, avanzar: Callable) -> list[tuple]:
    """Series y pelis de golpe. Devuelve [(grupo, media_id | None)]."""
    from scrapers import tmdb
    key = _tmdb_key()
    idx = _media_index()
    falta_buscar = [s for s in lista if (db.clave_nombre(s["serie"]), s["_tipo"]) not in idx
                    and "res" not in s.get("_tmdb", {})]
    if key and falta_buscar:
        encontrados = core.en_paralelo(lambda s: [r for r in tmdb.buscar(s["serie"], key, 10)
                                                  if getattr(r, "tipo", "") == s["_tipo"]],
                                       falta_buscar, _TMDB_A_LA_VEZ)
        for s, r in zip(falta_buscar, encontrados, strict=True):
            s["_tmdb"] = {"res": r if isinstance(r, list) else []}
    # Qué ficha va con cada título nuevo (igual que antes: el exacto o, si no, el primero)
    elegidos: dict = {}
    for s in lista:
        if (db.clave_nombre(s["serie"]), s["_tipo"]) in idx:
            continue
        res = (s.get("_tmdb") or {}).get("res") or []
        igual = [r for r in res if db.clave_nombre(r.titulo) == db.clave_nombre(s["serie"])] or res[:1]
        if igual:
            elegidos[id(s)] = igual[0]
    if key and elegidos:
        unicos = list({(r.tmdb_id, r.tipo): r for r in elegidos.values()}.values())
        dets = core.en_paralelo(lambda r: tmdb.detalle(r.tmdb_id, r.tipo, key), unicos, _TMDB_A_LA_VEZ)
        det_de = {(r.tmdb_id, r.tipo): d for r, d in zip(unicos, dets, strict=True) if d and not isinstance(d, Exception)}
    else:
        det_de = {}
    nuevos = []
    for s in lista:
        if (db.clave_nombre(s["serie"]), s["_tipo"]) in idx:
            continue
        r = elegidos.get(id(s))
        datos = dict((det_de.get((r.tmdb_id, r.tipo)) or r).__dict__) if r else {"titulo": s["serie"]}
        datos["tipo"] = s["_tipo"]
        s["_titulo_tmdb"] = datos.get("titulo") or s["serie"]
        nuevos.append(datos)
    db.guardar_media_lote(nuevos)
    idx = _media_index()
    vistos = _vistos_media()
    cambios: dict = {}
    hechos = []
    for s in lista:
        tipo = s["_tipo"]
        m = idx.get((db.clave_nombre(s["serie"]), tipo)) or idx.get((db.clave_nombre(s.get("_titulo_tmdb") or ""), tipo))
        if not m:
            hechos.append((s, None))
            avanzar(s["serie"])
            continue
        actual = {**m, **cambios.get(m["id"], {})}
        if tipo == "pelicula":
            if actual.get("estado_usuario") != "completado":
                cambios.setdefault(m["id"], {})["estado_usuario"] = "completado"
        else:
            vis = set(vistos.get(str(m["id"])) or [])
            for t in sorted(s["temporadas"]):
                vis.update(f"{t}:{ep}" for ep in s["temporadas"][t])
            vistos[str(m["id"])] = sorted(vis)
            c = cambios.setdefault(m["id"], {})
            c["episodios_vistos"] = len(vis)
            if actual.get("estado_usuario") in ("pendiente", "", None):
                c["estado_usuario"] = "viendo"
        hechos.append((s, m["id"]))
        avanzar(s["serie"])
    db.set_config(CLAVE_VISTOS_MEDIA, json.dumps(vistos, ensure_ascii=False))
    db.actualizar_media_lote(cambios)
    db.marcar_perfiles([("media", mid, perfil) for _, mid in hechos if mid])
    return hechos


def importar_netflix(entradas: list[dict], progreso: Callable = lambda *a: None,
                     post: Callable = al._post, pausa: float = 0.0, perfil: str = "") -> dict:
    """Reparte tu historial de Netflix. Anime: a tu lista con los episodios que
    viste de cada temporada (Netflix no da el número, se cuentan). Lo demás:
    a «Series y pelis». (`pausa` ya no se usa: el ritmo de AniList lo lleva
    scrapers.anilist.Ritmo.)"""
    grupos = list(agrupar(entradas).values())
    total = len(grupos)
    res = {"anime": [], "series": [], "peliculas": [], "fallos": 0, "total": total}
    cuenta = [0]
    cerrojo = threading.Lock()

    def avanzar(nombre: str, extra: str = ""):
        with cerrojo:                       # lo llaman varios hilos
            cuenta[0] += 1
            progreso(cuenta[0], total, nombre + extra)

    for s in grupos:
        s["_tipo"] = "pelicula" if s["pelicula"] else "serie"
        s["_clave"] = streaming.clave_cache(s["serie"], s["pelicula"])
    cadenas = streaming._guardadas()
    ya_no = _no_anime()
    anime, no_anime, pend, buscar = [], [], [], []
    for s in grupos:
        (anime if s["_clave"] in cadenas else no_anime if s["_clave"] in ya_no else pend).append(s)

    # 1. TMDB en paralelo decide casi todo (la lista de equivalencias se carga a la vez)
    por_id: dict = {}
    memo: dict = {}                 # búsquedas de AniList ya hechas {nombre: respuesta}
    fallidas: set = set()           # búsquedas que fallaron por la red (no se guarda nada de ellas)
    key = _tmdb_key()
    if pend and key:
        mapa_f = core.executor.submit(equivalencias.cargar)
        clasif = core.en_paralelo(lambda s: _clasificar(s, key, mapa_f), pend, _TMDB_A_LA_VEZ)
        mapeados = []
        for s, c in zip(pend, clasif, strict=True):
            s["_tmdb"] = c if isinstance(c, dict) else {"clase": "buscar"}
            {"no": no_anime, "mapa": mapeados}.get(s["_tmdb"]["clase"], buscar).append(s)
    else:
        mapeados = []
        buscar += pend

    # 2. A la vez: las series y pelis (TMDB + BD) en otro hilo, y AniList aquí.
    lote: dict = {}

    def _lote():
        try:
            lote["hechos"] = _guardar_no_anime_lote(no_anime, perfil, avanzar)
        except Exception as e:  # noqa: BLE001 — se rehace uno a uno abajo
            lote["error"] = e
    hilo = threading.Thread(target=_lote, name="netflix-lote", daemon=True)
    hilo.start()

    if mapeados:
        try:
            por_id = streaming.por_ids([a for s in mapeados for a, _ in s["_tmdb"]["aids"]], post)
        except Exception as e:  # noqa: BLE001 — se buscarán uno a uno
            log.warning("AniList por IDs: %s", e)
        semillas = {}
        for s in mapeados:
            m = _semilla(s["_tmdb"]["aids"], s["pelicula"], por_id, s["serie"], s["_tmdb"].get("exacto", True))
            if m:
                semillas[s["_clave"]] = m
                anime.append(s)
            else:
                buscar.append(s)
        streaming.sembrar(semillas)
    if buscar:
        hechas = [0]
        lock = threading.Lock()

        def _buscar_una(s):
            try:
                memo[s["serie"]] = post(streaming.QUERY_BUSCAR, {"search": s["serie"]}, timeout=15)
            except Exception:  # noqa: BLE001
                fallidas.add(s["serie"])
            with lock:
                hechas[0] += 1
                quedan = len(buscar) - hechas[0]
            eta = int(quedan * 0.15 + al.RITMO.espera(quedan)) if quedan > 1 else 0
            avanzar(s["serie"], f" · ~{eta} s" if eta >= 3 else "")
        core.en_paralelo(_buscar_una, buscar, 3)

    def post_rapido(q, v, timeout=15):
        """Lo que ya se trajo (por ID o buscado) no se vuelve a pedir."""
        v = v or {}
        if q is streaming.QUERY_ID and int(v.get("id") or 0) in por_id:
            return {"Media": por_id[int(v["id"])]}
        if q is streaming.QUERY_BUSCAR and v.get("search") in memo:
            return memo[v["search"]]
        if q is streaming.QUERY_BUSCAR and v.get("search") in fallidas:
            raise RuntimeError("AniList no contestó")
        return post(q, v, timeout=timeout)

    hilo.join()
    if "error" in lote:
        log.warning("Netflix (lote): %s", lote["error"])
        for s in no_anime:
            _uno_a_uno(s, perfil, res, lambda *_: None)
    else:
        for s, _mid in lote.get("hechos", []):
            res["peliculas" if s["pelicula"] else "series"].append(s["serie"])
    _guardar_no_anime({s["_clave"] for s in no_anime if (s.get("_tmdb") or {}).get("clase") == "no"})

    # 3. Anime: ya conocido, traído por ID o buscado (casi todo sin red ya)
    perfiles: list[tuple] = []
    sobra_no: list[dict] = []
    for s in anime:
        _anime_o_no(s, post_rapido, perfil, res, perfiles, sobra_no, avanzar)
    seguro_no = set()
    for s in buscar:
        antes = len(sobra_no)
        _anime_o_no(s, post_rapido, perfil, res, perfiles, sobra_no, lambda *_: None)
        if len(sobra_no) > antes and s["serie"] not in fallidas:
            seguro_no.add(s["_clave"])
    if sobra_no:
        try:
            for s, _mid in _guardar_no_anime_lote(sobra_no, perfil, lambda *_: None):
                res["peliculas" if s["pelicula"] else "series"].append(s["serie"])
        except Exception as e:  # noqa: BLE001
            log.warning("Netflix (lote final): %s", e)
            for s in sobra_no:
                _uno_a_uno(s, perfil, res, lambda *_: None)
        _guardar_no_anime(seguro_no)
    db.marcar_perfiles(perfiles)
    return res


def _anime_o_no(s: dict, post: Callable, perfil: str, res: dict, perfiles: list,
                sobra_no: list, avanzar: Callable, extra: str = "") -> None:
    try:
        if s["pelicula"]:
            r = streaming.resolver(s["serie"], None, None, post=post)
            ep = 0
        else:
            temps = sorted(s["temporadas"])
            eps = len(s["temporadas"][temps[-1]])
            r = streaming.resolver(s["serie"], temps[-1], eps, post=post)
            ep = int(r.get("episodio") or eps)
        if r["media"] is not None or r["local"] is not None:
            perfiles.append(("anime", _anime_desde(r, ep, s["serie"]), perfil))
            res["anime"].append(s["serie"])
            avanzar(s["serie"], extra)
            return
        sobra_no.append(s)
        avanzar(s["serie"], extra)
    except Exception as e:  # noqa: BLE001
        log.warning("Netflix (%s): %s", s["serie"], e)
        res["fallos"] += 1
        avanzar(s["serie"], extra)


def _uno_a_uno(s: dict, perfil: str, res: dict, avanzar: Callable) -> None:
    """El camino de antes, por si el lote falla."""
    try:
        if s["pelicula"]:
            db.marcar_perfil("media", registrar_no_anime(s["serie"], None, None).get("id"), perfil)
            res["peliculas"].append(s["serie"])
        else:
            ult: dict = {}
            for t in sorted(s["temporadas"]):
                for ep in s["temporadas"][t]:
                    ult = registrar_no_anime(s["serie"], t, None, clave_ep=f"{t}:{ep}")
            db.marcar_perfil("media", ult.get("id"), perfil)
            res["series"].append(s["serie"])
    except Exception as e:  # noqa: BLE001
        log.warning("Netflix (%s): %s", s["serie"], e)
        res["fallos"] += 1
    avanzar(s["serie"])


def _anime_desde(r: dict, ep: int, serie: str) -> str:
    """Pasa el anime a tu lista. Devuelve su nombre en Miraru ("" si no se pudo)."""
    local, media = r["local"], r["media"]
    if local is None and media is not None:
        ficha = streaming.a_ficha(media)
        if ficha is None:
            return ""
        datos = dict(ficha.__dict__)
        datos.pop("adulto", None)
        total = str(datos.get("capitulos") or "").strip()
        es_peli = total == "película"
        completo = es_peli or (total.isdigit() and int(total) > 0 and ep >= int(total))
        datos.update({"tipo": "anime", "estado_usuario": "completado" if completo else "viendo",
                      "episodios_vistos": 0 if es_peli else ep})
        db.guardar_anime(datos)
        return datos.get("nombre") or ""
    if local is not None:
        actual = int(local.get("episodios_vistos") or 0)
        if str(local.get("capitulos") or "") == "película":
            if local.get("estado_usuario") != "completado":
                db.actualizar_anime(local["nombre"], {"estado_usuario": "completado"})
        elif ep > actual:
            db.actualizar_anime(local["nombre"], {"episodios_vistos": ep})
    return (local or {}).get("nombre") or ""


def coincidencias_aparte(perfil: str) -> dict:
    """v2.18.20: lo que está en tu lista y solo aparece en el historial de OTRO
    perfil (guardado aparte): seguramente lo trajo una importación de antes, cuando
    no se separaba por perfiles. No cuenta nada que tenga la etiqueta de un perfil
    (lo tuyo, al importarlo, la lleva) ni lo que no salga de su historial."""
    filas = db.leer_aparte(perfil)
    if not filas:
        return {"media": [], "anime": []}
    etiquetados = db.perfiles_origen()
    con_media = {i for p in etiquetados.values() for i in p["media"]}
    con_anime = {n for p in etiquetados.values() for n in p["anime"]}
    media, anime = [], []
    for s in agrupar(filas).values():
        m = _buscar_media_local(s["serie"], "pelicula" if s["pelicula"] else "serie")
        if m and m["id"] not in con_media and all(x["id"] != m["id"] for x in media):
            media.append({"id": m["id"], "titulo": m["titulo"]})
        a = db.obtener_anime(s["serie"])
        if a and a["nombre"] not in con_anime and a["nombre"] not in anime:
            anime.append(a["nombre"])
    return {"media": media, "anime": anime}


# ── v2.18.25: anime que acabó en «Series y pelis» ───────────────────────────
def duplicados_anime() -> list[dict]:
    """Fichas de «Series y pelis» que en realidad son un anime de tu lista: o
    TMDB y AniList dicen que son la misma obra (lista de equivalencias), o se
    llaman igual, o Netflix ya la reconoció como ese anime. Pasaba con lo que
    Netflix llama en español (Beastars, Las Quintillizas…) antes de la 2.18.22.
    [{id, titulo, tipo, anime}]"""
    animes = db.listar_animes()
    por_aid = {int(a.get("anilist_id") or 0): a["nombre"] for a in animes if int(a.get("anilist_id") or 0) > 0}
    por_nombre = {streaming.norm(a["nombre"]): a["nombre"] for a in animes if streaming.norm(a["nombre"])}
    cadenas = streaming._guardadas()
    try:
        mapa = equivalencias.cargar()
    except Exception:  # noqa: BLE001
        mapa = {}
    out = []
    for m in db.listar_media():
        tipo = m.get("tipo") or ""
        anime = None
        tid = int(m.get("tmdb_id") or 0)
        if tid and mapa:
            for aid, temp in equivalencias.anilist_de(tid, tipo, mapa):
                if aid in por_aid and temp != 0:
                    anime = por_aid[aid]
                    break
        if not anime:
            anime = por_nombre.get(streaming.norm(m.get("titulo") or ""))
        if not anime:
            for c in cadenas.get(streaming.clave_cache(m.get("titulo") or "", tipo == "pelicula")) or []:
                if int((c or {}).get("id") or 0) in por_aid:
                    anime = por_aid[int(c["id"])]
                    break
        if anime:
            out.append({"id": int(m["id"]), "titulo": m.get("titulo") or "", "tipo": tipo, "anime": anime,
                        "imagen": m.get("imagen") or ""})
    return out
