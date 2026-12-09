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
import time
from collections import OrderedDict
from collections.abc import Callable
from typing import Optional

import database as db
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


def registrar_capitulo(titulo: str, capitulo: float, post: Callable = al._post) -> dict:
    """Apunta que has leído `capitulo` de `titulo`. Nunca baja el progreso."""
    titulo = limpiar_titulo(titulo)
    cap = int(capitulo or 0)
    if not titulo or cap <= 0:
        return {"ok": False, "accion": "nada", "motivo": "sin título o capítulo"}
    local = _locales_manga().get(db.clave_nombre(titulo))
    media = None
    if local is None:
        try:
            media = _buscar_manga(titulo, post)
        except Exception as e:  # noqa: BLE001
            log.warning("Manga (extensión): %s", e)
            return {"ok": False, "accion": "reintentar", "motivo": "AniList no responde"}
        if media is None:
            return {"ok": False, "accion": "nada", "motivo": f"«{titulo}» no parece un manga de AniList"}
        # ¿Lo tienes guardado con otro de sus títulos?
        locales = _locales_manga()
        for t in streaming._titulos(media):
            if db.clave_nombre(t) in locales:
                local = locales[db.clave_nombre(t)]
                break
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


def _vistos_media() -> dict:
    try:
        v = json.loads(db.get_config(CLAVE_VISTOS_MEDIA) or "{}")
        return v if isinstance(v, dict) else {}
    except ValueError:
        return {}


def registrar_no_anime(serie: str, temporada: Optional[int], episodio: Optional[int],
                       clave_ep: str = "", fecha: str = "") -> dict:
    """Un episodio (o una peli) de algo que no es anime → «Series y pelis»."""
    serie = (serie or "").strip()
    if not serie:
        return {"ok": False, "accion": "nada"}
    pelicula = not episodio and not clave_ep
    tipo = "pelicula" if pelicula else "serie"
    m = _buscar_media_local(serie, tipo) or _guardar_media(serie, tipo)
    if not m:
        return {"ok": False, "accion": "nada"}
    if pelicula:
        if m.get("estado_usuario") != "completado":
            db.actualizar_media(m["id"], {"estado_usuario": "completado"})
        return {"ok": True, "accion": "pelicula", "nombre": m["titulo"], "seccion": "media", "id": m["id"]}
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
    return {"ok": True, "accion": "serie" if nuevo else "ya estaba", "nombre": m["titulo"], "id": m["id"],
            "episodios_vistos": len(lista), "seccion": "media"}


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


def importar_netflix(entradas: list[dict], progreso: Callable = lambda *a: None,
                     post: Callable = al._post, pausa: float = 0.8, perfil: str = "") -> dict:
    """Reparte tu historial de Netflix. Anime: a tu lista con los episodios que
    viste de cada temporada (Netflix no da el número, se cuentan). Lo demás:
    a «Series y pelis»."""
    grupos = agrupar(entradas)
    res = {"anime": [], "series": [], "peliculas": [], "fallos": 0, "total": len(grupos)}
    for i, s in enumerate(grupos.values(), 1):
        progreso(i, len(grupos), s["serie"])
        try:
            if s["pelicula"]:
                r = streaming.resolver(s["serie"], None, None, post=post)
                if r["media"] is not None or r["local"] is not None:
                    db.marcar_perfil("anime", _anime_desde(r, 0, s["serie"]), perfil)
                    res["anime"].append(s["serie"])
                else:
                    db.marcar_perfil("media", registrar_no_anime(s["serie"], None, None).get("id"), perfil)
                    res["peliculas"].append(s["serie"])
            else:
                temps = sorted(s["temporadas"])
                ult = temps[-1]
                eps = len(s["temporadas"][ult])
                r = streaming.resolver(s["serie"], ult, eps, post=post)
                if r["media"] is not None or r["local"] is not None:
                    db.marcar_perfil("anime", _anime_desde(r, int(r["episodio"] or eps), s["serie"]), perfil)
                    res["anime"].append(s["serie"])
                else:
                    ult_r: dict = {}
                    for t in temps:
                        for ep in s["temporadas"][t]:
                            ult_r = registrar_no_anime(s["serie"], t, None, clave_ep=f"{t}:{ep}")
                    db.marcar_perfil("media", ult_r.get("id"), perfil)
                    res["series"].append(s["serie"])
        except Exception as e:  # noqa: BLE001
            log.warning("Netflix (%s): %s", s["serie"], e)
            res["fallos"] += 1
        if pausa:
            time.sleep(pausa)               # AniList: como mucho ~90 consultas por minuto
    return res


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
