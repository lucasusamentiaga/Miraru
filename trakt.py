"""Trakt — v2.18.38.

Lo que marcas en Miraru (episodios de anime, de series y películas) se apunta
también en tu cuenta de Trakt, y tu historial de Trakt se puede traer a Miraru.

Conexión de un botón con el «device flow» de Trakt: Miraru pide un código, tú
lo escribes en la página de Trakt que te indica (con tu sesión de Trakt) y Miraru recibe sola
la autorización. No hace falta redirección ni servidor.

Qué se manda (POST /sync/history):
- Anime: con el ID de AniList, la lista de equivalencias (equivalencias.py) da
  su serie de TMDB y la temporada → «Sxx Eyy». Si la lista no dice temporada,
  el número de episodio se cuenta de forma absoluta con las temporadas de
  Trakt. Si dos entradas de AniList comparten temporada (partes de una misma
  temporada) y no se puede saber el desplazamiento, NO se manda: mejor nada
  que un episodio equivocado en tu historial.
- Series y pelis: por su ID de TMDB.

Nunca se manda dos veces lo mismo: solo cuando un episodio se apunta por
primera vez (ep_log) y nunca mientras se importa algo (historial de Trakt,
Netflix…), que no son cosas vistas ahora.
"""
from __future__ import annotations

import contextlib
import datetime
import json
import logging
import threading
import time
from collections.abc import Callable
from typing import Optional

log = logging.getLogger("miraru.trakt")

API = "https://api.trakt.tv"
AUTH = "https://auth.trakt.tv"          # todas las rutas /oauth/* (desde nov. 2026)
ACTIVAR = "https://auth.trakt.tv/activate"

# App «Miraru» en developer.trakt.tv (cuenta de Lucas). Vacío = la conexión no
# se ofrece. También se puede poner sin publicar versión con la config
# `trakt_client_id`. El flujo de dispositivo solo necesita el Client ID: Trakt
# pide no mandar nunca el Client Secret desde una app de escritorio.
# v2.18.50: app 292289 de Production (concedida el 16-12-2026): la conexión se
# ofrece a todos. La 292074 (Development) sigue en la config del PC de Lucas, que
# tiene sus tokens de esa app.
CLIENT_ID = "PbG9t3IlCRxbRKguwVRVnwU0vV9YpCDuX4c1u4pi7SA"

_CLAVE_TOKENS = "trakt_tokens"          # contiene «token»: no va en las copias
_CLAVE_COLA = "trakt_cola"
_CLAVE_IDS = "trakt_ids"                # {tmdb_tv: trakt_id}
_CLAVE_TEMPS = "trakt_temporadas"       # {trakt_id: [[temporada, episodios], ...]}
_MAX_COLA = 500

_lock = threading.Lock()
_evento = threading.Event()
_estado: dict = {"hilo": None, "error": "", "codigo": None, "silencio": 0, "enviados": 0}


# ── Configuración ────────────────────────────────────────────────────────────

def _db():
    import database as db
    return db


def client_id() -> str:
    try:
        return (_db().get_config("trakt_client_id") or "").strip() or CLIENT_ID
    except Exception:  # noqa: BLE001
        return CLIENT_ID


def disponible() -> bool:
    return bool(client_id())


def _tokens() -> dict:
    try:
        return json.loads(_db().get_config(_CLAVE_TOKENS) or "{}") or {}
    except (ValueError, TypeError):
        return {}


def _guardar_tokens(t: dict) -> None:
    _db().set_config(_CLAVE_TOKENS, json.dumps(t))


def conectado() -> bool:
    return bool(_tokens().get("access_token"))


def enviar_activo() -> bool:
    return conectado() and (_db().get_config("trakt_enviar") or "1") != "0"


def estado() -> dict:
    t = _tokens()
    cod = _estado.get("codigo")
    if cod and time.time() > cod.get("caduca", 0):
        _estado["codigo"] = cod = None
    return {"disponible": disponible(), "conectado": bool(t.get("access_token")),
            "usuario": t.get("usuario") or "", "enviar": (_db().get_config("trakt_enviar") or "1") != "0",
            "pendientes": len(_cola()), "enviados": _estado["enviados"], "error": _estado["error"],
            "codigo": ({"codigo": cod["user_code"], "url": cod["url"], "caduca": int(cod["caduca"])}
                       if cod else None)}


# ── Red ──────────────────────────────────────────────────────────────────────

def _sesion():
    from scrapers import net
    try:
        from core import VERSION
    except Exception:  # noqa: BLE001
        VERSION = "?"
    return net.make_session({"Content-Type": "application/json", "User-Agent": f"Miraru/{VERSION}",
                             "trakt-api-version": "2"}, total=1, reintentar_429=False)


def _peticion(metodo: str, ruta: str, datos: Optional[dict] = None, auth: bool = True, timeout: float = 20):
    cab = {"trakt-api-key": client_id()}
    if auth:
        cab["Authorization"] = "Bearer " + _token_vigente()
    r = _sesion().request(metodo, API + ruta, json=datos, headers=cab, timeout=timeout)
    if r.status_code == 401 and auth:
        _renovar(forzar=True)
        cab["Authorization"] = "Bearer " + _token_vigente()
        r = _sesion().request(metodo, API + ruta, json=datos, headers=cab, timeout=timeout)
    return r


def _token_vigente() -> str:
    t = _tokens()
    if t.get("access_token") and time.time() > float(t.get("caduca") or 0) - 3600:
        _renovar()
        t = _tokens()
    return t.get("access_token") or ""


def _con_caducidad(resp: dict, usuario: str = "") -> dict:
    creado = float(resp.get("created_at") or time.time())
    return {"access_token": resp.get("access_token", ""), "refresh_token": resp.get("refresh_token", ""),
            "caduca": creado + float(resp.get("expires_in") or 86400), "usuario": usuario}


def _renovar(forzar: bool = False) -> None:
    t = _tokens()
    if not t.get("refresh_token"):
        return
    if not forzar and time.time() < float(t.get("caduca") or 0) - 3600:
        return
    # Los refresh_token son de un solo uso: se guarda siempre el nuevo.
    r = _sesion().post(AUTH + "/oauth/token", json={
        "refresh_token": t["refresh_token"], "client_id": client_id(),
        "redirect_uri": "urn:ietf:wg:oauth:2.0:oob", "grant_type": "refresh_token"}, timeout=20)
    if r.status_code == 200:
        _guardar_tokens(_con_caducidad(r.json(), t.get("usuario", "")))
        _estado["error"] = ""
    elif r.status_code in (400, 401):
        # La autorización ya no vale (la quitaste en trakt.tv): hay que volver a conectar.
        _guardar_tokens({})
        _estado["error"] = "Trakt ya no acepta la conexión: vuelve a conectar."


# ── Conectar (device flow) ───────────────────────────────────────────────────

def empezar_conexion() -> dict:
    """Pide a Trakt un código para escribir en trakt.tv/activate y se queda
    esperando (en un hilo) a que lo apruebes."""
    if not disponible():
        return {"ok": False, "error": "Trakt aún no está disponible en esta versión"}
    r = _sesion().post(AUTH + "/oauth/device/code", json={"client_id": client_id()}, timeout=20)
    if r.status_code != 200:
        return {"ok": False, "error": f"Trakt no contestó ({r.status_code})"}
    d = r.json()
    cod = {"device_code": d["device_code"], "user_code": d["user_code"],
           "url": d.get("verification_url") or ACTIVAR, "intervalo": max(1, int(d.get("interval") or 5)),
           "caduca": time.time() + int(d.get("expires_in") or 600)}
    _estado["codigo"] = cod
    _estado["error"] = ""
    threading.Thread(target=_esperar_aprobacion, args=(cod,), name="trakt-conectar", daemon=True).start()
    return {"ok": True, "codigo": cod["user_code"], "url": cod["url"], "caduca": int(cod["caduca"])}


def _esperar_aprobacion(cod: dict, dormir: Callable[[float], None] = time.sleep) -> bool:
    intervalo = cod["intervalo"]
    while time.time() < cod["caduca"] and _estado.get("codigo") is cod:
        dormir(intervalo)
        try:
            r = _sesion().post(AUTH + "/oauth/device/token",
                               json={"code": cod["device_code"], "client_id": client_id()}, timeout=20)
        except Exception as e:  # noqa: BLE001 — la red falla a ratos: se sigue esperando
            log.info("Trakt: esperando aprobación (%s)", e)
            continue
        if r.status_code == 200:
            tokens = _con_caducidad(r.json())
            _guardar_tokens(tokens)
            try:
                u = _peticion("GET", "/users/settings")
                if u.status_code == 200:
                    tokens["usuario"] = ((u.json().get("user") or {}).get("username")) or ""
                    _guardar_tokens(tokens)
            except Exception:  # noqa: BLE001
                pass
            _estado["codigo"] = None
            log.info("Trakt: conectado como %s", tokens.get("usuario") or "?")
            arrancar()
            return True
        if r.status_code == 400:            # aún no lo has aprobado
            continue
        if r.status_code == 429:            # demasiado deprisa
            intervalo += 1
            continue
        _estado["error"] = {404: "Código no válido", 409: "Ese código ya se usó", 410: "El código caducó",
                            418: "Rechazaste la conexión en Trakt"}.get(r.status_code, f"Trakt: {r.status_code}")
        break
    if _estado.get("codigo") is cod:
        _estado["codigo"] = None
    return False


def cancelar_conexion() -> None:
    _estado["codigo"] = None


def desconectar() -> None:
    t = _tokens()
    if t.get("access_token"):
        try:
            _sesion().post(AUTH + "/oauth/revoke", json={"token": t["access_token"], "client_id": client_id()},
                           timeout=10)
        except Exception:  # noqa: BLE001
            pass
    _guardar_tokens({})
    _db().set_config(_CLAVE_COLA, "[]")
    _estado["error"] = ""


# ── Qué episodio es en Trakt ─────────────────────────────────────────────────

def _json_config(clave: str) -> dict:
    try:
        return json.loads(_db().get_config(clave) or "{}") or {}
    except (ValueError, TypeError):
        return {}


def _trakt_id(tmdb_tv: int) -> Optional[int]:
    ids = _json_config(_CLAVE_IDS)
    if str(tmdb_tv) in ids:
        return ids[str(tmdb_tv)]
    r = _peticion("GET", f"/search/tmdb/{int(tmdb_tv)}?type=show")
    if r.status_code != 200:
        return None
    res = r.json() or []
    tid = ((res[0].get("show") or {}).get("ids") or {}).get("trakt") if res else None
    ids[str(tmdb_tv)] = tid
    _db().set_config(_CLAVE_IDS, json.dumps(ids))
    return tid


def _temporadas(tmdb_tv: int) -> list[list[int]]:
    """[[temporada, episodios], …] sin la temporada 0 (especiales)."""
    tid = _trakt_id(tmdb_tv)
    if not tid:
        return []
    cache = _json_config(_CLAVE_TEMPS)
    c = cache.get(str(tid))
    if c and time.time() - c.get("ts", 0) < 7 * 86400:
        return c["t"]
    r = _peticion("GET", f"/shows/{tid}/seasons?extended=full")
    if r.status_code != 200:
        return []
    t = sorted([[int(s["number"]), int(s.get("episode_count") or s.get("aired_episodes") or 0)]
                for s in r.json() or [] if int(s.get("number") or 0) > 0])
    cache[str(tid)] = {"ts": time.time(), "t": t}
    _db().set_config(_CLAVE_TEMPS, json.dumps(cache))
    return t


def absoluto_a_temporada(n: int, temporadas: list[list[int]]) -> Optional[tuple[int, int]]:
    """Episodio 30 con temporadas [[1,24],[2,12]] → (2, 6)."""
    for num, eps in temporadas:
        if eps <= 0:
            break
        if n <= eps:
            return num, n
        n -= eps
    return None


def _reverso(mapa: dict) -> dict:
    """{anilist_id: ("tv", tmdb, temporada, hermanos) | ("movie", tmdb)}."""
    rev: dict = {}
    for tmdb, lista in (mapa.get("tv") or {}).items():
        por_temp: dict = {}
        for aid, temp in lista:
            por_temp.setdefault(temp, []).append(int(aid))
        for temp, aids in por_temp.items():
            for aid in aids:
                rev.setdefault(aid, ("tv", int(tmdb), temp, sorted(aids)))
    for tmdb, lista in (mapa.get("movie") or {}).items():
        for aid in lista:
            rev.setdefault(int(aid), ("movie", int(tmdb)))
    return rev


_rev_cache: dict = {"de": None, "rev": {}}


def _donde_anime(anilist_id: int) -> Optional[tuple]:
    import equivalencias
    mapa = equivalencias.cargar()
    if _rev_cache["de"] is not mapa:
        _rev_cache["rev"] = _reverso(mapa)
        _rev_cache["de"] = mapa
    return _rev_cache["rev"].get(int(anilist_id))


def _desplazamiento(hermanos: list[int], aid: int) -> Optional[int]:
    """Partes de una misma temporada de TMDB: lo que suman las anteriores. None si
    falta alguna en tu lista (no se sabe cuántos episodios tiene)."""
    total = 0
    db = _db()
    por_id = {int(a.get("anilist_id") or 0): a for a in db.listar_animes_slim()}
    for h in hermanos:
        if h == aid:
            return total
        a = por_id.get(h)
        cap = str((a or {}).get("capitulos") or "")
        if not cap.isdigit() or not int(cap):
            return None
        total += int(cap)
    return None


def _ahora() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def item_anime(nombre: str, episodio: int) -> Optional[dict]:
    """Lo que hay que mandar a Trakt por el episodio N de un anime de tu lista."""
    a = _db().obtener_anime(nombre) or {}
    if (a.get("tipo") or "anime") == "manga" or not int(a.get("anilist_id") or 0):
        return None
    donde = _donde_anime(int(a["anilist_id"]))
    if not donde:
        return None
    if donde[0] == "movie":
        return {"tipo": "peli", "tmdb": donde[1]}
    _, tmdb, temp, hermanos = donde
    if temp is None:
        return {"tipo": "abs", "tmdb": tmdb, "n": int(episodio)}
    ep = int(episodio)
    if len(hermanos) > 1:
        desp = _desplazamiento(hermanos, int(a["anilist_id"]))
        if desp is None:
            log.info("Trakt: %s comparte temporada con otras partes; no se manda", nombre)
            return None
        ep += desp
    return {"tipo": "ep", "tmdb": tmdb, "t": int(temp), "e": ep}


def _historia(items: list[dict]) -> dict:
    """Junta la cola en el cuerpo de /sync/history."""
    shows: dict = {}
    pelis = []
    for it in items:
        cuando = it.get("cuando") or _ahora()
        if it["tipo"] == "peli":
            pelis.append({"ids": {"tmdb": it["tmdb"]}, "watched_at": cuando})
            continue
        if it["tipo"] == "abs":
            pos = absoluto_a_temporada(it["n"], _temporadas(it["tmdb"]))
            if not pos:
                continue
            t, e = pos
        else:
            t, e = it["t"], it["e"]
        temps = shows.setdefault(it["tmdb"], {})
        temps.setdefault(t, []).append({"number": int(e), "watched_at": cuando})
    cuerpo: dict = {}
    if shows:
        cuerpo["shows"] = [{"ids": {"tmdb": tm}, "seasons": [{"number": t, "episodes": eps} for t, eps in temps.items()]}
                           for tm, temps in shows.items()]
    if pelis:
        cuerpo["movies"] = pelis
    return cuerpo


# ── Cola y envío ─────────────────────────────────────────────────────────────

def _cola() -> list:
    try:
        return json.loads(_db().get_config(_CLAVE_COLA) or "[]") or []
    except (ValueError, TypeError):
        return []


@contextlib.contextmanager
def silencio():
    """Mientras dure, lo que se apunte no va a Trakt (importaciones)."""
    with _lock:
        _estado["silencio"] += 1
    try:
        yield
    finally:
        with _lock:
            _estado["silencio"] -= 1


def encolar(item: Optional[dict]) -> bool:
    if not item or _estado["silencio"] or not enviar_activo():
        return False
    item = {**item, "cuando": item.get("cuando") or _ahora()}
    with _lock:
        cola = _cola()
        cola.append(item)
        _db().set_config(_CLAVE_COLA, json.dumps(cola[-_MAX_COLA:]))
    arrancar()
    _evento.set()
    return True


def visto_anime(nombre: str, episodio: int) -> None:
    """Llamado por database.log_episode la primera vez que se apunta un episodio."""
    if _estado["silencio"] or not enviar_activo():
        return
    # Se resuelve en el hilo de Trakt: aquí no se toca la red.
    encolar({"tipo": "anime", "nombre": nombre, "e": int(episodio)})


def visto_serie(tmdb: int, temporada: int, episodio: int) -> None:
    if tmdb:
        encolar({"tipo": "ep", "tmdb": int(tmdb), "t": int(temporada or 1), "e": int(episodio)})


def visto_serie_absoluto(tmdb: int, n: int) -> None:
    if tmdb and n > 0:
        encolar({"tipo": "abs", "tmdb": int(tmdb), "n": int(n)})


def visto_peli(tmdb: int) -> None:
    if tmdb:
        encolar({"tipo": "peli", "tmdb": int(tmdb)})


def enviar_cola() -> dict:
    """Manda lo pendiente. Lo que no se pudo resolver se descarta; si la red
    falla, se queda para el siguiente intento."""
    with _lock:
        cola = _cola()
    if not cola or not conectado():
        return {"ok": True, "enviados": 0}
    listos = []
    for it in cola:
        if it.get("tipo") == "anime":
            try:
                r = item_anime(it["nombre"], it["e"])
            except Exception as e:  # noqa: BLE001
                log.info("Trakt: no se pudo situar %s: %s", it.get("nombre"), e)
                r = None
            if r:
                listos.append({**r, "cuando": it.get("cuando")})
        else:
            listos.append(it)
    cuerpo = _historia(listos) if listos else {}
    if cuerpo:
        r = _peticion("POST", "/sync/history", cuerpo)
        if r.status_code not in (200, 201):
            _estado["error"] = f"Trakt no aceptó el envío ({r.status_code})"
            raise OSError(_estado["error"])
        datos = r.json() if r.content else {}
        n = sum((datos.get("added") or {}).values())
        if any(datos.get("not_found", {}).get(k) for k in ("shows", "movies", "episodes", "seasons")):
            # p. ej. Trakt junta en una temporada lo que TMDB parte en dos: no se apunta nada mal.
            log.info("Trakt: no encontró %s", json.dumps(datos.get("not_found"))[:300])
        _estado["enviados"] += n
        log.info("Trakt: %d apuntados", n)
    _estado["error"] = ""
    with _lock:
        resto = _cola()[len(cola):]           # lo que entró mientras se enviaba
        _db().set_config(_CLAVE_COLA, json.dumps(resto))
    return {"ok": True, "enviados": len(listos)}


def _bucle() -> None:
    espera = 0.0
    while True:
        _evento.wait(timeout=espera or 300)
        _evento.clear()
        time.sleep(5)                         # juntar varios en un envío
        try:
            enviar_cola()
            espera = 0
        except Exception as e:  # noqa: BLE001
            log.warning("Trakt: %s", e)
            espera = 300


def arrancar() -> None:
    if _estado["hilo"] is None:
        h = threading.Thread(target=_bucle, name="trakt", daemon=True)
        _estado["hilo"] = h
        h.start()


# ── Traer tu historial ───────────────────────────────────────────────────────

def entradas_historial(shows: list, pelis: list) -> list[dict]:
    """Lo visto en Trakt con la forma de un historial de Netflix («Serie:
    Season 2: E5»), para que lo reparta el mismo importador (anime a tu lista,
    lo demás a Series y pelis)."""
    out = []
    for s in shows or []:
        titulo = ((s.get("show") or {}).get("title") or "").strip()
        if not titulo:
            continue
        for temp in s.get("seasons") or []:
            n = int(temp.get("number") or 0)
            if n <= 0:
                continue
            for ep in temp.get("episodes") or []:
                out.append({"titulo": f"{titulo}: Season {n}: “E{int(ep.get('number') or 0)}”",
                            "fecha": (ep.get("last_watched_at") or s.get("last_watched_at") or "")[:10]})
    for p in pelis or []:
        titulo = ((p.get("movie") or {}).get("title") or "").strip()
        if titulo:
            out.append({"titulo": titulo, "fecha": (p.get("last_watched_at") or "")[:10]})
    return out


def traer_historial() -> list[dict]:
    shows = _peticion("GET", "/sync/watched/shows", timeout=60)
    pelis = _peticion("GET", "/sync/watched/movies", timeout=60)
    if shows.status_code != 200 or pelis.status_code != 200:
        raise OSError(f"Trakt no dio tu historial ({shows.status_code}/{pelis.status_code})")
    return entradas_historial(shows.json(), pelis.json())
