"""
reparar_media.py — «Series y pelis» limpia (v2.18.34).

Dos problemas que venían de importar el historial de Netflix:
  1. Animes metidos como serie o película («Code Geass», «BEASTARS», «Monster:
     Capítulo 1»…): se pasan a Anime (con lo que llevabas visto) y se quitan de
     Series y pelis.
  2. Fichas sin TMDB (sin portada): el título venía con el episodio pegado
     («Monster: Capítulo 1» → serie «Monster») y no se encontraba. Se busca con
     el nombre limpio y se completa la ficha (portada, sinopsis, año…).

Antes de cambiar nada se guarda una copia de la base de datos en backups/.
"""
from __future__ import annotations

import datetime
import json
import logging
import re
import sqlite3
from collections.abc import Callable
from typing import Optional

import database as db

log = logging.getLogger("miraru.reparar_media")

IDIOMAS_ANIME = {"ja"}
ANIMACION = re.compile(r"animaci|animation|animat", re.I)
# «Capítulo 1», «Temporada 1 - Parte 1», «Curso 2», «Última temporada», «Parte 2»…
_COLA_EPISODIO = re.compile(
    r"^(cap[ií]tulo|episodio|ep\.?|temporada|season|parte|part|curso|libro|volumen|[uú]ltima temporada|miniserie)\b", re.I)


def titulos_candidatos(titulo: str) -> list[str]:
    """«Serie: Episodio» → [«Serie: Episodio», «Serie»] (y «A: B: C» → «A»)."""
    t = (titulo or "").strip()
    out = [t]
    if ":" in t:
        base = t.split(":", 1)[0].strip()
        if len(base) >= 2:
            out.append(base)
    sin_paren = re.sub(r"\s*\([^)]*\)\s*$", "", t).strip()
    if sin_paren and sin_paren not in out:
        out.append(sin_paren)
    vistos, res = set(), []
    for x in out:
        if x and x.casefold() not in vistos:
            vistos.add(x.casefold())
            res.append(x)
    return res


def parece_episodio(titulo: str) -> bool:
    """«Monster: Capítulo 1» es un episodio de una serie, no una película."""
    if ":" not in (titulo or ""):
        return False
    cola = titulo.split(":", 1)[1].strip()
    return bool(_COLA_EPISODIO.match(cola))


def _copia_seguridad() -> str:
    vivo = db._get_db_path()
    dest = vivo.parent / "backups"
    dest.mkdir(parents=True, exist_ok=True)
    ruta = dest / f"antes-reparar-series-{datetime.datetime.now():%Y%m%d-%H%M%S}.db"
    src, dst = sqlite3.connect(str(vivo)), sqlite3.connect(str(ruta))
    try:
        with dst:
            src.backup(dst)
    finally:
        src.close()
        dst.close()
    return str(ruta)


def _es_animacion_japonesa(det) -> bool:
    if not det or (getattr(det, "idioma", "") or "") not in IDIOMAS_ANIME:
        return False
    generos = det.genero if isinstance(det.genero, list) else [det.genero]
    return any(ANIMACION.search(str(g)) for g in generos)


def _titulos_ingles(det, tmdb, key) -> list[str]:
    """AniList casa por el título inglés o romaji, no por el español ni el japonés."""
    out = []
    try:
        en = tmdb.detalle(det.tmdb_id, det.tipo, key, lang="en-US") if key and det else None
        if en and en.titulo:
            out.append(en.titulo)
            if ":" in en.titulo:
                out.append(en.titulo.split(":", 1)[0].strip())
    except Exception:  # noqa: BLE001
        pass
    return out


def _anime_de(m: dict, det, resolver: Callable, tmdb=None, key: str = "") -> Optional[dict]:
    """Si la ficha es de un anime, lo que devuelve streaming.resolver (con
    «media» de AniList o «local» si ya lo tienes). Si no, None."""
    con_tmdb = int(m.get("tmdb_id") or 0) > 0
    if con_tmdb:
        # Con TMDB solo se mira si es animación japonesa: así «Arcane» o «Rick y
        # Morty» no se confunden nunca con un anime del mismo nombre.
        if not _es_animacion_japonesa(det):
            return None
        titulos = [t for t in (*_titulos_ingles(det, tmdb, key), det.titulo, m.get("titulo")) if t]
    else:
        titulos = titulos_candidatos(m.get("titulo") or "")
        # Sin ficha: TMDB dice si es animación japonesa y cómo se llama en inglés.
        if tmdb is not None and key:
            for t in titulos[::-1]:
                try:
                    res = [x for x in tmdb.buscar(t, key, 5) if (x.idioma or "") in IDIOMAS_ANIME]
                except Exception:  # noqa: BLE001
                    res = []
                if res:
                    det2 = tmdb.detalle(res[0].tmdb_id, res[0].tipo, key)
                    if _es_animacion_japonesa(det2):
                        titulos = _titulos_ingles(det2, tmdb, key) + titulos
                    break
    pelicula = (m.get("tipo") == "pelicula") and not parece_episodio(m.get("titulo") or "")
    # Netflix llama «película» a episodios sueltos («One-Punch Man: El hombre más
    # fuerte del mundo»): si como película no está, se prueba como serie.
    modos = [True, False] if pelicula else [False]
    for t in titulos:
        for como_peli in modos:
            try:
                r = resolver(t, None if como_peli else 1, None if como_peli else 1)
            except Exception as e:  # noqa: BLE001
                log.info("AniList (%s): %s", t, e)
                continue
            if r and (r.get("media") or r.get("local")):
                return r
    return None


def _a_anime(m: dict, r: dict, a_ficha: Callable) -> Optional[str]:
    """Pasa la ficha a Anime con lo que llevabas. Devuelve el nombre del anime."""
    vistos = int(m.get("episodios_vistos") or 0)
    estado = m.get("estado_usuario") or "pendiente"
    if r.get("local"):
        a = r["local"]
        cambios = {}
        if estado == "completado" and a.get("estado_usuario") != "completado":
            cambios["estado_usuario"] = "completado"
        elif estado == "viendo" and a.get("estado_usuario") in ("pendiente", None, ""):
            cambios["estado_usuario"] = "viendo"
        if vistos > int(a.get("episodios_vistos") or 0):
            total = str(a.get("capitulos") or "")
            cambios["episodios_vistos"] = min(vistos, int(total)) if total.isdigit() and int(total) else vistos
        if cambios:
            db.actualizar_anime(a["nombre"], cambios)
        return a["nombre"]
    ficha = a_ficha(r["media"])
    if ficha is None:
        return None
    datos = dict(ficha.__dict__)
    datos.pop("adulto", None)
    total = str(datos.get("capitulos") or "")
    if total == "película":
        datos["episodios_vistos"] = 0
    elif total.isdigit() and int(total):
        datos["episodios_vistos"] = min(vistos, int(total))
    else:
        datos["episodios_vistos"] = vistos
    datos.update({"tipo": "anime", "estado_usuario": estado if estado in ("pendiente", "viendo", "completado", "pausa", "abandonado") else "pendiente"})
    if m.get("puntuacion"):
        datos["puntuacion"] = m["puntuacion"]
    ok, msg = db.guardar_anime(datos)
    if not ok and msg != "duplicado":
        return None
    nombre = datos["nombre"]
    if ok and datos["estado_usuario"] != "pendiente":
        db.actualizar_anime(nombre, {"estado_usuario": datos["estado_usuario"]})
    return nombre


def _completar_tmdb(m: dict, key: str, tmdb) -> Optional[dict]:
    """Busca la ficha de TMDB de algo que no la tiene. Devuelve los datos nuevos."""
    tipos = ["serie", "pelicula"] if (m.get("tipo") == "serie" or parece_episodio(m.get("titulo") or "")) \
        else ["pelicula", "serie"]
    for t in titulos_candidatos(m.get("titulo") or "")[::-1]:     # el nombre limpio primero
        try:
            res = tmdb.buscar(t, key, 10)
        except Exception:  # noqa: BLE001
            continue
        for tipo in tipos:
            cands = [x for x in res if getattr(x, "tipo", "") == tipo]
            igual = [x for x in cands if db.clave_nombre(x.titulo) == db.clave_nombre(t)
                     or db.clave_nombre(x.original or "") == db.clave_nombre(t)]
            if igual:
                det = tmdb.detalle(igual[0].tmdb_id, tipo, key)
                return (det or igual[0]).__dict__
    return None


def reparar(resolver: Optional[Callable] = None, a_ficha: Optional[Callable] = None,
            tmdb=None, key: Optional[str] = None, limite: int = 200, copia: bool = True) -> dict:
    """Revisa «Series y pelis». Devuelve {"a_anime": [...], "completadas": [...], "copia": ruta}."""
    import lectura
    import streaming
    if tmdb is None:
        from scrapers import tmdb as tmdb_mod
        tmdb = tmdb_mod
    resolver = resolver or streaming.resolver
    a_ficha = a_ficha or streaming.a_ficha
    key = lectura._tmdb_key() if key is None else key
    hechos = set(json.loads(db.get_config("media_revisada") or "[]"))
    pendientes = [m for m in db.listar_media() if str(m["id"]) not in hechos][:limite]
    res: dict = {"a_anime": [], "completadas": [], "copia": ""}
    if not pendientes:
        return res
    cambios: list[tuple] = []          # (accion, media, datos)
    for m in pendientes:
        det = None
        if int(m.get("tmdb_id") or 0) and key:
            try:
                det = tmdb.detalle(int(m["tmdb_id"]), m.get("tipo") or "pelicula", key)
            except Exception:  # noqa: BLE001
                det = None
        r = _anime_de(m, det, resolver, tmdb, key)
        if r:
            cambios.append(("anime", m, r))
        elif not int(m.get("tmdb_id") or 0) and key:
            datos = _completar_tmdb(m, key, tmdb)
            if datos:
                cambios.append(("tmdb", m, datos))
            else:
                hechos.add(str(m["id"]))
        else:
            hechos.add(str(m["id"]))
    if cambios and copia:
        res["copia"] = _copia_seguridad()
    for accion, m, x in cambios:
        try:
            if accion == "anime":
                nombre = _a_anime(m, x, a_ficha)
                if nombre:
                    db.eliminar_media(m["id"])
                    res["a_anime"].append({"de": m.get("titulo"), "a": nombre})
                else:
                    hechos.add(str(m["id"]))
            else:
                _rellenar(m, x)
                res["completadas"].append(x.get("titulo") or m.get("titulo"))
                hechos.add(str(m["id"]))
        except Exception as e:  # noqa: BLE001
            log.warning("reparar %s: %s", m.get("titulo"), e)
            hechos.add(str(m["id"]))
    db.set_config("media_revisada", json.dumps(sorted(hechos)))
    if res["a_anime"] or res["completadas"]:
        db.set_config("media_reparada_ultima", json.dumps({"ts": int(datetime.datetime.now().timestamp()), **res},
                                                          ensure_ascii=False))
    return res


def _rellenar(m: dict, d: dict) -> None:
    """Pone la ficha de TMDB en una fila de «Series y pelis» (manteniendo lo tuyo)."""
    gen = d.get("genero") or []
    campos = {
        "titulo": d.get("titulo") or m["titulo"], "tipo": d.get("tipo") or m.get("tipo") or "pelicula",
        "tmdb_id": int(d.get("tmdb_id") or 0), "imagen": d.get("imagen") or "", "sinopsis": d.get("sinopsis") or "",
        "genero": json.dumps(gen, ensure_ascii=False) if isinstance(gen, list) else str(gen),
        "anio": str(d.get("anio") or ""), "duracion": int(d.get("duracion") or 0),
        "temporadas": int(d.get("temporadas") or 0), "estado_media": d.get("estado_media") or "",
        "puntuacion_tmdb": float(d.get("puntuacion_tmdb") or 0),
    }
    with db.get_conn() as conn:
        otro = conn.execute("SELECT id FROM media WHERE titulo=? AND tipo=? AND id<>?",
                            (campos["titulo"], campos["tipo"], m["id"])).fetchone()
        if otro:
            # Ya la tienes con el nombre bueno: te quedas con esa y esta sobra.
            conn.execute("DELETE FROM media WHERE id=?", (m["id"],))
        else:
            sets = ", ".join(f"{k}=?" for k in campos)
            conn.execute(f"UPDATE media SET {sets} WHERE id=?", [*campos.values(), m["id"]])
    db._invalidar_media_cache()
