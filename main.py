"""
main.py — FastAPI app principal.
Resuelve rutas desde ANIME_FROZEN_DIR (sys._MEIPASS en el .exe).
"""
from __future__ import annotations

# stdlib — sorted alphabetically for clarity
import asyncio
import csv
import datetime
import hashlib
import hmac
import io
import json
import logging as _logging
import os
import random
import re
import secrets
import sqlite3
import sys
import tempfile
import threading
import time as _time
import urllib.parse
import zipfile
from collections import Counter, OrderedDict
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal, Optional

import requests


# ── Logging persistente en disco ──────────────────────────────────────────────
def _setup_file_logging() -> None:
    """Añade RotatingFileHandler para guardar warnings+ en %APPDATA%/AnimeTracker/app.log"""
    try:
        import logging.handlers as _lh
        log_dir = Path(os.environ.get("APPDATA", Path.home())) / "AnimeTracker"
        log_dir.mkdir(parents=True, exist_ok=True)
        fh = _lh.RotatingFileHandler(
            log_dir / "app.log", maxBytes=500_000, backupCount=2, encoding="utf-8"
        )
        fh.setLevel(_logging.WARNING)
        fh.setFormatter(_logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        _logging.getLogger().addHandler(fh)
    except Exception:
        pass

_setup_file_logging()

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import (
    FileResponse,
    HTMLResponse,
    JSONResponse,
    RedirectResponse,
    Response,
    StreamingResponse,
)
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

try:
    from pydantic import field_validator
except ImportError:  # Pydantic 1 (Python puro): el que usa install.ps1, sin DLL que
    # el Control inteligente de aplicaciones de Windows pueda bloquear.
    from pydantic import validator as _validator

    def field_validator(*campos):
        def deco(f):
            f = f.__func__ if isinstance(f, classmethod) else f
            return _validator(*campos, allow_reuse=True)(f)
        return deco

import acceso_movil
import anilist_sync
import animeav1_sync
import copia_nube
import database as db
import emision
import generos
import metadatos
import sheets_sync
import trabajos
from i18n import TRANSLATIONS, get_lang, set_lang
from scrapers import SCRAPERS, AnimeData, adulto
from scrapers import anilist as _al_mod
from scrapers.anilist import candidatos_busqueda

# ── Rutas ─────────────────────────────────────────────────────────────────────
FROZEN_DIR    = Path(os.environ.get("ANIME_FROZEN_DIR", Path(__file__).parent))
APP_DIR       = Path(os.environ.get("ANIME_APP_DIR",    Path(__file__).parent))
TEMPLATES_DIR = FROZEN_DIR / "templates"
STATIC_DIR    = FROZEN_DIR / "static"
CREDENTIALS   = APP_DIR / "credentials.json"

# ── Init ──────────────────────────────────────────────────────────────────────
# La inicialización de la BD y la restauración de idioma se hacen al arrancar el
# servidor (ver _lifespan), no al importar el módulo: importar main NO debe tener
# efectos de disco (hace los tests frágiles y puede romper en arranques donde la
# ruta de la BD aún no es escribible).

# La versión vive en core.py y solo ahí; aquí se reexporta para no romper a
# quien haga `from main import VERSION`.
from core import VERSION  # noqa: E402


def _sin_hilos_de_fondo() -> bool:
    """Los tests ponen MIRARU_SIN_HILOS_FONDO=1: cada test recarga main y, sin
    esto, cada recarga lanzaba otra tanda de hilos de fondo (copias, AniList,
    notificaciones) que segundos después escribían en la BD de OTRO test y
    hacían fallar tests al azar (además de llamar a AniList de verdad)."""
    return os.environ.get("MIRARU_SIN_HILOS_FONDO") == "1"


@asynccontextmanager
async def _lifespan(app: FastAPI):
    """Arranque y apagado del servidor.

    Sustituye a `@app.on_event("startup")`, que FastAPI marca como obsoleto.
    Las funciones que llama se definen más abajo en el módulo: no es un problema
    porque Python resuelve los nombres globales en el momento de la llamada, y
    esto se ejecuta cuando el módulo ya está cargado del todo.
    """
    # ── Arranque ──
    db.init_db()
    try:
        set_lang(db.get_config("lang") or _idioma_inicial())
    except Exception:
        pass
    _start_auto_backup_once()
    try:
        _marcar_primer_arranque()
    except Exception:  # noqa: BLE001 — nunca debe impedir arrancar
        pass
    if not _sin_hilos_de_fondo():
        # v2.18.24: avisos en Telegram (los botones «Marcar visto» llegan por aquí)
        try:
            import avisos_telegram
            _bucle_ppal = asyncio.get_running_loop()
            avisos_telegram.iniciar(lambda n, e: asyncio.run_coroutine_threadsafe(
                _marcar_desde_aviso(n, e), _bucle_ppal).result(60), ordenes=_ordenes_telegram())
        except Exception as e:  # noqa: BLE001
            _sync_log.warning("telegram: %s", e)
        copia_nube.iniciar_hilo()
        try:   # v2.18.38: lo que quedó por mandar a Trakt
            if trakt.conectado():
                trakt.arrancar()
                trakt._evento.set()
        except Exception as e:  # noqa: BLE001
            _sync_log.warning("trakt: %s", e)
        import plus as _plus
        import sincro_pcs
        sincro_pcs.iniciar_hilo(_plus.activo)    # v2.18: Plus, entre PCs
        # Google Sheets: cualquier cambio de la lista llega a la hoja (v2.16).
        sheets_sync.vigilar(_get_sheets_config, lambda: db._cache_gen,
                            db.listar_animes, _record_sync)
    migrations.completar_episodios_vistos()   # rápido (solo SQL), idempotente
    _start_cap200_fix_once()
    _start_emision_refresh_once()
    _start_enrich_unknown_eps()
    _start_notif_daemon_once()
    _start_imdb_once()
    # v2.17: si el acceso móvil estaba activado, se vuelve a abrir en la WiFi
    # (solo con el lanzador de verdad, que pone MIRARU_PUERTO; nunca en tests).
    if os.environ.get("MIRARU_PUERTO") and _mobile_mode_active():
        threading.Thread(target=acceso_movil.arrancar, args=(app, int(os.environ["MIRARU_PUERTO"])),
                         daemon=True, name="miraru-red-arranque").start()
    if os.environ.get("MIRARU_PUERTO"):   # v2.18.18: avisos encendidos de serie (solo con el lanzador)
        try:
            import bandeja as _bandeja
            if _bandeja.arrancado_con_windows():   # v2.18.20: para ver que de verdad se abre solo
                db.set_config("ultimo_arranque_windows", str(int(_time.time())))
        except Exception:  # noqa: BLE001
            pass
        try:   # v2.18.25: respaldo de avisos al apagar/suspender (ver _respaldo_movil)
            import ventana_windows as _vw
            if _respaldo_movil not in _vw.antes_de_apagar:
                _vw.antes_de_apagar.append(_respaldo_movil)
        except Exception:  # noqa: BLE001
            pass
        try:   # v2.18.23: nombre/icono de los avisos modernos y el protocolo miraru://
            import toast_windows as _tw
            threading.Thread(target=_tw.registrar, args=(int(os.environ["MIRARU_PUERTO"]),),
                             daemon=True, name="miraru-avisos-registro").start()
        except Exception:  # noqa: BLE001
            pass
        try:
            _arranque_por_defecto()
        except Exception:  # noqa: BLE001
            pass
    if os.environ.get("MIRARU_PUERTO"):   # v2.18.10: «Continuar viendo» en Windows (solo con el lanzador)
        try:
            import jumplist
            jumplist.refrescar(jumplist._idioma(), str(STATIC_DIR / "icon.ico"))
        except Exception:  # noqa: BLE001
            pass
    try:   # v2.17: la extensión instalada con «Preparar» se pone al día sola
        import extension_local
        extension_local.actualizar_si_existe(STATIC_DIR / "extension-animeav1")
    except Exception:  # noqa: BLE001
        pass

    yield          # ← aquí el servidor atiende peticiones



app = FastAPI(title="Miraru", version=VERSION, lifespan=_lifespan)

# CORS — v2: restringido a localhost + LAN privada + esquemas de PWA/Capacitor.
# Antes era "*" → cualquier web visitada por el usuario podía atacar la API local.
_CORS_ORIGINS_RE = (
    r"^(https?://(127\.0\.0\.1|localhost|miraru\.localhost"
    r"|192\.168\.\d{1,3}\.\d{1,3}"
    r"|10\.\d{1,3}\.\d{1,3}\.\d{1,3}"
    r"|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})(:\d+)?"
    r"|capacitor://localhost"
    r"|ionic://localhost)$"
)
app.add_middleware(GZipMiddleware, minimum_size=500)  # comprimir respuestas > 500B
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=_CORS_ORIGINS_RE,
    allow_methods=["*"],
    allow_headers=["*"],
    allow_credentials=False,
)

STATIC_DIR.mkdir(parents=True, exist_ok=True)
TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# ── Routers por dominio ───────────────────────────────────────────────────────
# main.py era un monolito de ~2.900 líneas: se va troceando por dominios para
# que cada archivo sea manejable (y quepa en contexto al iterar con la IA).
import seguridad  # noqa: E402
import trakt  # noqa: E402
from routers import discord as discord_router  # noqa: E402
from routers import gamificacion as gamificacion_router  # noqa: E402
from routers import media as media_router  # noqa: E402  (tras crear `app`)
from routers import noticias as noticias_router  # noqa: E402
from routers import plus as plus_router  # noqa: E402
from routers import push as push_router  # noqa: E402
from routers import themes as themes_router  # noqa: E402
from routers import trakt as trakt_router  # noqa: E402

app.include_router(media_router.router)
app.include_router(gamificacion_router.router)
app.include_router(noticias_router.router)
app.include_router(themes_router.router)
app.include_router(push_router.router)
app.include_router(plus_router.router)
app.include_router(discord_router.router)
app.include_router(trakt_router.router)


# ── v2.18.13: otras webs no pueden cambiar nada de Miraru (ver seguridad.py) ──
@app.middleware("http")
async def _guardian_de_origen(request: Request, call_next):
    if request.method in seguridad.METODOS_QUE_CAMBIAN and request.url.path.startswith("/api/"):
        origen = request.headers.get("origin")
        if not seguridad.permitido(origen, request.headers.get("host", "")):
            r = seguridad.registrar(origen or "", request.url.path, request.method)
            _sync_log.warning("Bloqueado: %s quiso %s %s", r["sitio"], request.method, request.url.path)
            if r["nuevo"]:
                try:
                    import bandeja
                    bandeja.avisar("🛡️ Miraru ha bloqueado una web",
                                   f"{r['sitio']} intentó cambiar cosas de tu lista. No ha podido.", url="/app#avisos")
                except Exception:  # noqa: BLE001
                    pass
            return JSONResponse({"detail": "Esta web no puede cambiar nada en Miraru."}, status_code=403)
    return await call_next(request)


# ── Middleware: cuando modo móvil está activo, exigir token en LAN ───────────
# Sustituye a la "auth opcional" del v1 que dejaba todos los endpoints abiertos
# en cuanto se activaba el binding 0.0.0.0.
@app.middleware("http")
async def _lan_auth_guard(request: Request, call_next):
    path = request.url.path
    # Preflight CORS — dejarlo pasar siempre para que el CORSMiddleware
    # responda los Access-Control-* sin que nuestro guard se interponga.
    if request.method == "OPTIONS":
        return await call_next(request)
    # Si no estamos en modo móvil, el binding sigue siendo 127.0.0.1: nadie
    # remoto puede llegar aquí. Pasamos directo.
    if not _mobile_mode_active():
        return await call_next(request)

    ip = (request.client.host if request.client else "?") or "?"
    if _is_loopback(ip):
        return await call_next(request)

    # La documentación interactiva de FastAPI se quedaba fuera del guard porque
    # este solo miraba rutas /api/: en modo móvil, cualquiera del WiFi podía
    # abrir /docs y llevarse el mapa completo de la API (rutas, parámetros y
    # esquemas) sin token. 404 en vez de 401 para no confirmar que existen.
    if path in _RUTAS_SOLO_LOCAL:
        return JSONResponse({"detail": "No encontrado"}, status_code=404)

    # v2.16: desde el móvil, la web de PC no sirve (sus llamadas no llevan
    # token y todo da 401). Quien abre la dirección del PC en el navegador del
    # móvil va directo a la versión para móvil, que pide el PIN.
    if path in ("/", "/app", "/manga"):
        return RedirectResponse("/m", status_code=307)

    # Páginas HTML (no /api) — siempre OK: no llevan datos, los piden luego a
    # /api/, que sí exige token.
    if not path.startswith("/api/"):
        return await call_next(request)

    # Cliente remoto + modo móvil activo: solo whitelist o token válido.
    if path in _PUBLIC_LAN_PATHS:
        return await call_next(request)

    token = request.headers.get("X-Mobile-Token") or request.query_params.get("token", "")
    if not _token_valido(token):
        return JSONResponse(
            {"detail": "Acceso desde la red local requiere token válido."},
            status_code=401,
        )
    return await call_next(request)


@app.middleware("http")
async def _cache_headers(request: Request, call_next):
    """Cache largo para assets estáticos, corto para API."""
    response = await call_next(request)
    path = request.url.path
    if path.startswith(("/static/fonts/", "/static/emblems/")) or path.endswith((".png", ".ico", ".woff2")):
        # Fuentes e imágenes: no cambian entre versiones → caché larga.
        response.headers["Cache-Control"] = "public, max-age=604800"
    elif path.startswith("/static/"):
        # JS y CSS: antes "immutable" una semana → tras actualizar Miraru el
        # navegador seguía usando los scripts viejos hasta 7 días (por eso a
        # algunos no les salían las novedades). Ahora se revalida siempre (en
        # localhost un 304 cuesta nada).
        response.headers["Cache-Control"] = "no-cache"
    elif path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-cache"
    return response


@app.get("/api/health")
async def health():
    """Endpoint trivial para health-check del launcher (sin estado, sin auth)."""
    return {"ok": True, "version": VERSION, "ts": int(_time.time())}


# ── Estado en memoria del último Sheets sync (para el indicador de UI) ───────
# v2.2: protegido con lock — _sync_bg escribe desde threads del executor y
# el endpoint /api/sync/status lee desde el event loop.
_last_sync = {"ts": 0.0, "ok": True, "msg": ""}
_last_sync_lock = threading.Lock()

def _record_sync(ok: bool, msg: str):
    with _last_sync_lock:
        _last_sync["ts"] = _time.time()
        _last_sync["ok"] = ok
        _last_sync["msg"] = (msg or "")[:120]


@app.get("/api/sync/status")
async def sync_status():
    """Devuelve el estado del último sync de Sheets — para el indicador de UI.
    Si nunca se ha sincronizado en esta sesión, ts == 0."""
    with _last_sync_lock:
        snap = dict(_last_sync)
    return {
        "configured": bool(_get_sheets_config()),
        "last_ts":    int(snap["ts"]),
        "last_ok":    bool(snap["ok"]),
        "last_msg":   snap["msg"],
        "seconds_ago": int(_time.time() - snap["ts"]) if snap["ts"] else None,
    }


# ── Update checker contra GitHub Releases ────────────────────────────────────
_update_cache = {"ts": 0.0, "data": None}
_UPDATE_TTL = 6 * 3600   # cachear 6 horas

@app.get("/api/version/latest")
async def latest_version():
    """Consulta GitHub Releases. Cacheado 6h para no spamear la API pública (60 req/h sin token)."""
    now = _time.time()
    if _update_cache["data"] and (now - _update_cache["ts"]) < _UPDATE_TTL:
        return _update_cache["data"]
    loop = asyncio.get_running_loop()
    instalacion = _tipo_instalacion()
    # v2.12.1: instalada desde Microsoft Store, lo que cuenta es la versión que la
    # Store ofrece YA (tras certificar), no la de GitHub: la release sale horas o
    # días antes y avisar entonces mandaría a una Store que aún no la tiene.
    comprobar = _check_store_version if instalacion == "store" else _check_github_release
    data = await loop.run_in_executor(executor, comprobar)
    data["instalacion"] = instalacion
    if data.get("update_available") and data.get("latest"):
        data["novedades"] = await loop.run_in_executor(executor, novedades_de, data["latest"])
    _update_cache["ts"] = now
    _update_cache["data"] = data
    return data


# ── Actualizar con un clic (instalaciones hechas con install.ps1) ─────────────
_URL_INSTALADOR = "https://raw.githubusercontent.com/lucasusamentiaga/Miraru/main/install.ps1"
_MARCA_INSTALACION = ".miraru-instalado"   # la escribe install.ps1 (igual que launcher.py)


def _tipo_instalacion() -> str:
    """'ps1' = instalada con install.ps1 (se puede actualizar desde la app),
    'exe' = instalador/portable .exe, 'store' = Microsoft Store (se actualiza solo),
    'codigo' = copia del repositorio."""
    import sys
    if os.environ.get("ANIME_EMPAQUETADO") == "1":
        return "store"
    if getattr(sys, "frozen", False):
        return "exe"
    if os.name == "nt" and (APP_DIR / _MARCA_INSTALACION).exists():
        return "ps1"
    return "codigo"


def _lanzar_actualizador() -> None:
    """Abre una ventana de PowerShell visible que ejecuta el instalador oficial sobre
    esta misma carpeta. El instalador cierra Miraru (/api/apagar), actualiza el código
    sin tocar la lista y vuelve a abrirlo. Solo usa programas firmados (powershell.exe)."""
    import subprocess
    env = dict(os.environ)
    env.update(MIRARU_DESTINO=str(APP_DIR), MIRARU_PAUSA="1", MIRARU_IDIOMA=get_lang() or "es",
               MIRARU_TRAS_ACTUALIZAR="1")
    # MIRARU_SIN_ACCESOS se conserva: si se instaló sin accesos directos, se actualiza igual.
    for k in ("MIRARU_SIN_ABRIR", "MIRARU_ZIP", "MIRARU_FORZAR_PYTHON"):
        env.pop(k, None)
    subprocess.Popen(
        ["powershell.exe", "-NoProfile", "-Command", f"irm {_URL_INSTALADOR} | iex"],
        cwd=tempfile.gettempdir(), env=env,
        creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0),
    )


# La pestaña que lanzó la actualización consulta esto hasta que Miraru vuelve;
# launcher.py lo mira para no abrir una segunda pestaña (MIRARU_TRAS_ACTUALIZAR).
_pestana_esperando = {"ts": 0.0}


@app.get("/api/actualizacion/espera")
async def actualizacion_espera():
    _pestana_esperando["ts"] = _time.time()
    return {"version": VERSION}


@app.post("/api/actualizar")
async def actualizar(request: Request):
    """Actualiza Miraru a la última versión publicada. Solo desde este ordenador y
    solo si se instaló con install.ps1 (el .exe sin firma no puede actualizarse solo)."""
    if not _is_loopback(_client_ip(request)):
        raise HTTPException(403, "Miraru solo puede actualizarse desde este ordenador.")
    origen = request.headers.get("origin")
    if origen and not re.match(r"^https?://(127\.0\.0\.1|localhost|miraru\.localhost|\[::1\])(:\d+)?$", origen):
        raise HTTPException(403, "Origen no permitido.")
    if _tipo_instalacion() != "ps1":
        raise HTTPException(409, "Esta copia de Miraru no se instaló con el instalador: descarga la nueva versión desde GitHub.")
    _lanzar_actualizador()
    return {"ok": True, "mensaje": "Se ha abierto el actualizador. Miraru se cerrará y volverá a abrirse solo."}


def _check_github_release() -> dict:
    try:
        resp = requests.get(
            "https://api.github.com/repos/lucasusamentiaga/Miraru/releases/latest",
            headers={"User-Agent": f"AnimeTracker/{VERSION}", "Accept": "application/vnd.github+json"},
            timeout=8,
        )
        if resp.status_code != 200:
            return {"current": VERSION, "latest": None, "update_available": False, "error": f"HTTP {resp.status_code}"}
        rel = resp.json()
        tag = (rel.get("tag_name") or "").lstrip("v")
        return {
            "current":          VERSION,
            "latest":           tag or None,
            "update_available": bool(tag and _is_newer(tag, VERSION)),
            "url":              rel.get("html_url") or "",
            "name":             rel.get("name") or tag,
            "published_at":     rel.get("published_at") or "",
        }
    except Exception as e:
        return {"current": VERSION, "latest": None, "update_available": False, "error": str(e)[:120]}


_URL_CHANGELOG = "https://raw.githubusercontent.com/lucasusamentiaga/Miraru/main/CHANGELOG.md"


def novedades_en_changelog(texto: str, version: str, maximo: int = 5) -> list[str]:
    """Los titulares (lo que va en **negrita** al empezar cada punto) de la
    sección «## vX.Y.Z» del CHANGELOG: lo que se enseña en el aviso de
    actualización para que se vea qué trae la versión nueva."""
    m = re.search(rf"^## v{re.escape(version)}\b.*?$(.*?)(?=^## |\Z)", texto or "", re.M | re.S)
    if not m:
        return []
    out = []
    for linea in re.findall(r"^- (.+?)$", m.group(1), re.M):
        t = re.match(r"\*\*(.+?)\*\*", linea)
        if not t:
            continue                       # solo los puntos con titular
        frase = t.group(1).replace("`", "").strip().rstrip(".:")
        if frase:
            out.append(frase[:140])
        if len(out) >= maximo:
            break
    return out


def novedades_de(version: str) -> list[str]:
    try:
        r = requests.get(_URL_CHANGELOG, timeout=8, headers={"User-Agent": f"Miraru/{VERSION}"})
        return novedades_en_changelog(r.text, version) if r.status_code == 200 else []
    except Exception:  # noqa: BLE001
        return []


STORE_ID = "9PJZK97ZG03G"
STORE_URL_APP = f"ms-windows-store://pdp/?productid={STORE_ID}"
STORE_URL_WEB = f"https://apps.microsoft.com/detail/{STORE_ID}"
_URL_CATALOGO_STORE = ("https://displaycatalog.mp.microsoft.com/v7.0/products"
                       f"?bigIds={STORE_ID}&market=ES&languages=es-es&MS-CV=miraru.0")


def version_en_store(texto_catalogo: str) -> str:
    """Saca la versión publicada del catálogo público de Microsoft Store.
    El JSON trae p. ej. "PackageFullName":"LucasUsamentiaga.Miraru_2.11.4.0_x64__…";
    de ahí sale "2.11.4". Devuelve la más alta si hay varias, o "" si no hay."""
    versiones = re.findall(r'"PackageFullName"\s*:\s*"[^"_]+_(\d+)\.(\d+)\.(\d+)\.\d+_',
                           texto_catalogo or "")
    if not versiones:
        return ""
    return ".".join(str(n) for n in max(tuple(int(x) for x in v) for v in versiones))


def _check_store_version() -> dict:
    base = {"current": VERSION, "latest": None, "update_available": False,
            "url": STORE_URL_APP, "url_web": STORE_URL_WEB, "fuente": "store"}
    try:
        resp = requests.get(_URL_CATALOGO_STORE, timeout=10,
                            headers={"User-Agent": f"Miraru/{VERSION}", "Accept": "application/json"})
        if resp.status_code != 200:
            return {**base, "error": f"HTTP {resp.status_code}"}
        v = version_en_store(resp.text)
        return {**base, "latest": v or None, "name": f"v{v}" if v else "",
                "update_available": bool(v and _is_newer(v, VERSION))}
    except Exception as e:
        return {**base, "error": str(e)[:120]}


def _is_newer(a: str, b: str) -> bool:
    """Compara dos versiones x.y.z. Devuelve True si a > b."""
    def parts(s):
        try:
            return tuple(int(p) for p in re.split(r"[.\-+]", s) if p.isdigit())
        except Exception:
            return (0,)
    return parts(a) > parts(b)


# ── Backup automático diario ─────────────────────────────────────────────────
def _auto_backup_loop():
    """Thread que dispara backup local cada 24h (silencioso). Retención: 7 días."""
    while True:
        try:
            last = float(db.get_config("last_auto_backup") or 0)
            now = _time.time()
            if now - last >= 24 * 3600:
                _crear_backup_disco(retencion=7)
                db.set_config("last_auto_backup", str(now))
        except Exception as e:
            _sync_log.warning("auto backup: %s", e)
        # Comprobar cada 30 minutos
        _time.sleep(30 * 60)


def _limpiar_copias_viejas(carpeta: Path, dias: int = 365, guardar: int = 3) -> list[str]:
    """v2.18.13: copias de más de un año fuera (las «antes de recuperar» no se
    borraban nunca). De cada tipo se guardan siempre las `guardar` más nuevas."""
    borradas: list[str] = []
    limite = _time.time() - dias * 86400
    for patron in ("anime_tracker_*.zip", "antes_de_recuperar_*.db"):
        try:
            archivos = sorted(carpeta.glob(patron), key=lambda f: f.stat().st_mtime)
        except OSError:
            continue
        for f in archivos[:-guardar] if guardar else archivos:
            try:
                if f.stat().st_mtime < limite:
                    f.unlink()
                    borradas.append(f.name)
            except OSError:
                pass
    return borradas


def _crear_backup_disco(retencion: int = 10) -> Optional[str]:
    """Crea backup en disco y poda los antiguos. Devuelve el nombre o None si falla.

    Usa sqlite3.Connection.backup() en lugar de copiar el .db directamente:
    la BD va en modo WAL y los datos recientes viven en el fichero -wal hasta
    el próximo checkpoint; una copia directa los pierde. La API de backup en
    línea de SQLite garantiza una foto coherente incluyendo el WAL.
    """
    try:
        # Leer APP_DIR en runtime (igual que /api/backup) para que los tests
        # que setean ANIME_APP_DIR antes de llamar a esta función lo vean bien.
        _app_dir = Path(os.environ.get("ANIME_APP_DIR", str(APP_DIR)))
        backup_dir = _app_dir / "backups"
        backup_dir.mkdir(exist_ok=True)
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_path = backup_dir / f"anime_tracker_{ts}.zip"
        db_path = Path(os.environ.get("ANIME_DB_PATH", str(_app_dir / "anime_tracker.db")))
        if not db_path.exists():
            return None
        with zipfile.ZipFile(backup_path, "w", zipfile.ZIP_DEFLATED) as z, \
             tempfile.TemporaryDirectory() as tmp:
                copia = Path(tmp) / "anime_tracker.db"
                origen = sqlite3.connect(str(db_path))
                destino = sqlite3.connect(str(copia))
                try:
                    with destino:
                        origen.backup(destino)
                finally:
                    destino.close()
                    origen.close()
                z.write(copia, "anime_tracker.db")
        backups = sorted(backup_dir.glob("anime_tracker_*.zip"), key=lambda f: f.stat().st_mtime)
        for old in backups[:-retencion]:
            old.unlink(missing_ok=True)
        _limpiar_copias_viejas(backup_dir)
        return backup_path.name
    except Exception as e:
        _sync_log.warning("crear backup disco: %s", e)
        return None


# v2.2: arrancar el thread de auto-backup una sola vez incluso si main.py
# se carga más de una vez (launcher.py usa importlib, tests reload módulos).
_auto_backup_started = False
def _start_auto_backup_once():
    global _auto_backup_started
    if _auto_backup_started or _sin_hilos_de_fondo():
        return
    _auto_backup_started = True
    threading.Thread(target=_auto_backup_loop, daemon=True, name="auto-backup").start()


# ── v2.6.3: auto-reparación del bug histórico "cap=200 fantasma" ──────────────
# El código ya NO clampa a 200, pero las entradas guardadas antes de v2.6.2 aún
# tienen capitulos="200". En vez de depender de que el usuario lance el refresco
# a mano, lo reparamos solos al arrancar (en segundo plano, una sola vez).
# La lógica vive en migrations.py (módulo ligero, testeable de forma aislada).
import migrations

_cap200_started = False
def _start_cap200_fix_once():
    global _cap200_started
    if _cap200_started or _sin_hilos_de_fondo():
        return
    _cap200_started = True
    threading.Thread(target=migrations.migrar_cap200, daemon=True, name="cap200-fix").start()


# v2.6.3: refresco periódico de metadatos de series EN EMISIÓN (los episodios
# crecen / pasan a finalizado). Cada 12h, en segundo plano. No toca el progreso.
def _emision_loop():
    while True:
        try:
            migrations.refrescar_en_emision()
        except Exception as e:
            _sync_log.warning("refresco emisión loop: %s", e)
        _time.sleep(12 * 3600)

_emision_started = False
def _start_emision_refresh_once():
    global _emision_started
    if _emision_started or _sin_hilos_de_fondo():
        return
    _emision_started = True
    # Espera inicial breve para no competir con el arranque ni con cap200-fix.
    def _run():
        _time.sleep(120)
        _emision_loop()
    threading.Thread(target=_run, daemon=True, name="emision-refresh").start()


# ── Enriquecimiento de animes con episodios desconocidos (arranque) ──────────
# Una pasada: busca en AniList los capítulos de animes con "?" eps.
_enrich_started = False

# Compartido con anilist_sync (evita importar main): ver metadatos.py
_resolver_en_anilist = metadatos.resolver_en_anilist


# Portadas que se sustituyen por la de AniList cuando se encuentra:
# - animeflv: hotlinking 403.
# - anime-planet: su scraper toma la primera tarjeta del listado aunque no
#   coincida → Naruto con la de "Road of Naruto", Dragon Ball Daima con
#   "Tokyo Underground", placeholders default-anime-*.png…
_HOSTS_PORTADA_POCO_FIABLE = metadatos.HOSTS_PORTADA_POCO_FIABLE


def _enrich_needs(a: dict) -> tuple[bool, bool]:
    """(necesita_eps, necesita_imagen) para un anime de la lista."""
    caps = str(a.get("capitulos") or "").strip()
    img = (a.get("imagen") or "").strip().lower()
    return (caps in ("?", "") or caps.endswith("+"),
            not img or any(h in img for h in _HOSTS_PORTADA_POCO_FIABLE))


def _enrich_cambios(a: dict, r, need_eps: bool, need_img: bool) -> dict:
    """Campos de fuente a actualizar a partir de un AnimeData de AniList."""
    cambios: dict = {}
    if need_eps and r.capitulos not in ("?", "", None) \
            and str(r.capitulos) != str(a.get("capitulos") or ""):
        cambios["capitulos"] = str(r.capitulos)
    if need_img and r.imagen and not any(
            h in r.imagen.lower() for h in _HOSTS_PORTADA_POCO_FIABLE):
        cambios["imagen"] = r.imagen
    if not a.get("anilist_id") and r.anilist_id:
        cambios["anilist_id"] = r.anilist_id
    if (a.get("tipo") == "manga" and not a.get("volumenes_totales")
            and getattr(r, "volumenes_totales", 0)):
        cambios["volumenes_totales"] = r.volumenes_totales
    return cambios


def _enriquecer_desde_anilist(animes: list[dict], anilist,
                              sleep=_time.sleep) -> tuple[int, int]:
    """Rellena eps desconocidos/en emisión ("?", "", "N+") y repara portadas
    vacías o de AnimeFLV usando AniList.

    Animes con `anilist_id` → lookup por lotes de 50 IDs (1 petición/lote).
    Sin ID → búsqueda por nombre (1 petición/anime). Rate limit ANILIST_MIN_INTERVAL (30 req/min).
    Devuelve (eps_actualizados, portadas_reparadas)."""
    pend = []
    for a in animes:
        ne, ni = _enrich_needs(a)
        if ne or ni:
            pend.append((a, ne, ni))
    eps_fixed = img_fixed = 0
    con_portada: set = set()

    def _aplicar(a, r, ne, ni):
        nonlocal eps_fixed, img_fixed
        cambios = _enrich_cambios(a, r, ne, ni)
        if not cambios:
            return
        ok, _ = db.refrescar_metadata_anime(a["nombre"], cambios)
        if ok:
            eps_fixed += "capitulos" in cambios
            img_fixed += "imagen" in cambios
            if "imagen" in cambios:
                con_portada.add(a["nombre"])

    for tipo, mtype in (("anime", "ANIME"), ("manga", "MANGA")):
        con_id = [p for p in pend if p[0].get("anilist_id")
                  and (p[0].get("tipo") or "anime") == tipo]
        for i in range(0, len(con_id), 50):
            lote = con_id[i:i + 50]
            try:
                res = anilist.buscar_por_ids(
                    [int(p[0]["anilist_id"]) for p in lote], media_type=mtype)
            except Exception:
                res = {}
            for a, ne, ni in lote:
                r = res.get(int(a["anilist_id"]))
                if r:
                    _aplicar(a, r, ne, ni)
            _al_mod.esperar_cupo(1, sleep)

    # v2.16.3: los que no se pudieron identificar en los últimos 7 días no se
    # vuelven a buscar en cada arranque (eran ~50 búsquedas lentas cada vez).
    try:
        fallos = json.loads(db.get_config("resolver_fallos") or "{}")
        fallos = fallos if isinstance(fallos, dict) else {}
    except ValueError:
        fallos = {}
    ahora = _time.time()
    sin_id = [p for p in pend if not p[0].get("anilist_id")
              and ahora - float(fallos.get(p[0]["nombre"], 0) or 0) > 7 * 86400]
    for a, ne, ni in sin_id:
        try:
            r = _resolver_en_anilist(a["nombre"], a.get("tipo") or "anime", anilist=anilist)
            if r:
                _aplicar(a, r, ne, ni)
            else:
                fallos[a["nombre"]] = ahora
        except Exception:
            pass
        # hasta una petición por variante del título + la de idMal
        _al_mod.esperar_cupo(len(candidatos_busqueda(a["nombre"])) + 1, sleep)
    if sin_id:
        try:
            db.set_config("resolver_fallos", json.dumps(fallos, ensure_ascii=False))
        except Exception:  # noqa: BLE001
            pass

    # v2.17.11: los animes que AniList no identifica se quedaban para siempre sin
    # portada (o con la de AnimeFLV, que no carga). Kitsu, solo si el título casi
    # coincide (fuentes_respaldo.portada_segura). Una vez por semana cada uno.
    img_fixed += _portadas_de_respaldo(pend, con_portada, sleep)
    return eps_fixed, img_fixed


def _portadas_de_respaldo(pend: list, ya: set, sleep=_time.sleep) -> int:
    import fuentes_respaldo
    try:
        intentos = json.loads(db.get_config("portada_respaldo") or "{}")
        intentos = intentos if isinstance(intentos, dict) else {}
    except ValueError:
        intentos = {}
    ahora = _time.time()
    faltan = [a for a, _ne, ni in pend
              if ni and a["nombre"] not in ya and not a.get("anilist_id")
              and (a.get("tipo") or "anime") == "anime"
              and ahora - float(intentos.get(a["nombre"], 0) or 0) > 7 * 86400]
    arregladas = 0
    for a in faltan[:30]:
        img = fuentes_respaldo.portada_segura(a["nombre"])
        if img and not any(h in img.lower() for h in _HOSTS_PORTADA_POCO_FIABLE):
            ok, _ = db.refrescar_metadata_anime(a["nombre"], {"imagen": img})
            arregladas += bool(ok)
        else:
            intentos[a["nombre"]] = ahora
        sleep(1)
    if faltan:
        try:
            db.set_config("portada_respaldo", json.dumps(intentos, ensure_ascii=False))
        except Exception:  # noqa: BLE001
            pass
    return arregladas


_RESOLVER_IDS_POR_ARRANQUE = 40


def _start_enrich_unknown_eps():
    global _enrich_started
    if _enrich_started or _sin_hilos_de_fondo():
        return
    _enrich_started = True

    def _repetidos():
        # v2.16.3: en su propio hilo y pronto. Antes iba al final del
        # enriquecido, que con Jikan bloqueado tardaba horas: nunca llegaba.
        _time.sleep(20)
        try:
            _fusionar_repetidos()
        except Exception as e:  # noqa: BLE001
            _sync_log.warning("repetidos: %s", e)

    threading.Thread(target=_repetidos, daemon=True, name="repetidos").start()

    def _run():
        _time.sleep(60)  # espera para no competir con el arranque
        anilist = SCRAPERS.get("anilist")
        if not anilist:
            return
        try:
            eps, imgs = _enriquecer_desde_anilist(db.listar_animes(), anilist)
        except Exception as e:
            _sync_log.warning("enrich daemon: %s", e)
            return
        if eps:
            _sync_log.info("Enriquecidos %d animes con eps desconocidos", eps)
        if imgs:
            _sync_log.info("Reparadas %d portadas rotas/animeflv → AniList", imgs)
        # v2.13: relaciones de AniList para agrupar sagas de títulos distintos.
        try:
            n = _actualizar_relaciones(db.listar_animes_slim())
            if n:
                _sync_log.info("Relaciones de AniList de %d animes", n)
        except Exception as e:
            _sync_log.warning("relaciones: %s", e)
        # Resolver poco a poco los anilist_id que faltan (notificaciones y
        # refrescos por lotes los necesitan). Tope por arranque para no
        # acaparar el cupo de AniList (30 req/min) que usa también la UI.
        try:
            r = anilist_sync.resolve_anilist_ids(limite=_RESOLVER_IDS_POR_ARRANQUE)
            if r.get("resolved"):
                _sync_log.info("Resueltos %d anilist_id", r["resolved"])
        except Exception as e:
            _sync_log.warning("resolver IDs: %s", e)
        # v2.16.1: el mismo anime con nombres de fuentes distintas
        # («Attack on Titan» y «Shingeki no Kyojin») se junta en uno.
        _fusionar_repetidos()

    threading.Thread(target=_run, daemon=True, name="enrich-eps").start()


_fusion_lock = threading.Lock()


def _fusionar_repetidos() -> dict:
    """Junta los animes repetidos (ver duplicados.py). Antes, una copia de
    seguridad por si acaso. Se puede llamar a mano desde /api/duplicados.
    Con candado: lo llaman el arranque, el enriquecido y la extensión."""
    with _fusion_lock:
        return _fusionar_repetidos_sin_candado()


def _fusionar_repetidos_sin_candado() -> dict:
    import duplicados
    from scrapers.anilist import _post as _anilist_post
    try:
        if not db.buscar_duplicados() and not _hay_ids_repetidos() and not _hay_sin_id():
            return {"fusionados": 0, "detalle": []}
        _crear_backup_disco()
    except Exception as e:  # noqa: BLE001
        _sync_log.warning("copia antes de fusionar: %s", e)
        return {"fusionados": 0, "detalle": [], "error": "sin copia de seguridad"}
    r = duplicados.fusionar_repetidos(_anilist_post)
    if r.get("fusionados"):
        _sync_log.info("Fusionados %d animes repetidos", r["fusionados"])
    return r


def _hay_sin_id() -> bool:
    with db.get_conn() as conn:
        return bool(conn.execute(
            "SELECT 1 FROM animes WHERE COALESCE(anilist_id,0)=0 LIMIT 1").fetchone())


def _hay_ids_repetidos() -> bool:
    with db.get_conn() as conn:
        return bool(conn.execute(
            "SELECT 1 FROM animes WHERE anilist_id > 0 GROUP BY anilist_id, tipo HAVING COUNT(*) > 1 LIMIT 1"
        ).fetchone())


# ── Daemon de notificaciones de nuevos episodios ─────────────────────────────
# Comprueba periódicamente si los animes con notif_activa (campanita) tienen
# episodio nuevo y avisa por Web Push (si algún navegador está suscrito: llega
# aunque la pestaña esté cerrada). El último episodio
# avisado se guarda en config para no repetir avisos tras reiniciar (antes
# vivía solo en memoria).

_notif_daemon_started = False
_CFG_NOTIF_VISTO = "notif_last_seen"


def _notif_cargar_visto() -> dict[str, int]:
    try:
        d = json.loads(db.get_config(_CFG_NOTIF_VISTO) or "{}")
        return {str(k): int(v) for k, v in d.items()}
    except Exception:
        return {}


_FIN_RECIENTE = 21 * 86400


def _ultimo_emitido(meta: dict, now_ts: float) -> Optional[int]:
    """Último episodio ya emitido, o None si no hay nada «nuevo» que avisar.
    v2.18.8: un anime que terminó hace más de 3 semanas no tiene episodios
    nuevos (antes cualquier anime terminado a medias salía como «nuevo»)."""
    next_ep, next_at = meta.get("next_ep") or 0, meta.get("next_at") or 0
    if next_ep and next_at > now_ts:
        return max(0, int(next_ep) - 1)
    fin = meta.get("fin") or 0
    if meta.get("status") == "FINISHED" and fin and now_ts - fin > _FIN_RECIENTE:
        return None
    return int(meta.get("total") or 0)


_SILENCIO_DEF = {"activo": True, "desde": 0, "hasta": 8}


def _silencio() -> dict:
    """v2.18.21: horas sin avisos (de serie, de 0:00 a 8:00). No se pierde nada:
    lo que salga en ese rato llega al acabar."""
    try:
        d = {**_SILENCIO_DEF, **json.loads(db.get_config("avisos_silencio") or "{}")}
    except ValueError:
        d = dict(_SILENCIO_DEF)
    d["desde"], d["hasta"] = int(d["desde"]) % 24, int(d["hasta"]) % 24
    d["activo"] = bool(d["activo"]) and d["desde"] != d["hasta"] and os.environ.get("MIRARU_SIN_SILENCIO") != "1"
    return d


def _en_silencio(ts: float, s: Optional[dict] = None) -> bool:
    s = s or _silencio()
    if not s["activo"]:
        return False
    h = datetime.datetime.fromtimestamp(ts).hour
    return s["desde"] <= h < s["hasta"] if s["desde"] < s["hasta"] else (h >= s["desde"] or h < s["hasta"])


def _fin_silencio(ts: float, s: Optional[dict] = None) -> float:
    """Cuándo acaba el silencio en el que cae `ts` (o `ts` si no cae en ninguno)."""
    s = s or _silencio()
    if not _en_silencio(ts, s):
        return ts
    d = datetime.datetime.fromtimestamp(ts)
    fin = d.replace(hour=s["hasta"], minute=0, second=0, microsecond=0)
    if fin <= d:
        fin += datetime.timedelta(days=1)
    return fin.timestamp()


def _comprobar_nuevos_episodios() -> list[tuple[str, int]]:
    """Una pasada del daemon. Devuelve [(nombre, ultimo_emitido)] avisados."""
    import avisos_movil
    import plus
    import push_web
    activos = db.listar_con_notif()
    # Avisos en el móvil (Plus): también cuentan como «alguien escucha».
    movil = avisos_movil.estado()["activo"] and plus.activo()
    hay_push = push_web.num_suscripciones() > 0
    # v2.18.12: avisos de Windows desde el icono de la bandeja (sin pestaña abierta)
    windows = _avisos_windows()
    tg = _telegram_activo()                  # v2.18.24: avisos en Telegram (Plus)
    if not activos or not (hay_push or movil or windows or tg):
        return []
    now_ts = _time.time()
    callado = _en_silencio(now_ts)
    if movil and not callado:
        avisos_movil.reintentar_cola()       # v2.18.18: lo que falló la otra vez
    info = _fetch_ultimos_episodios(activos)
    _ULTIMA_INFO.update(info)                # v2.18.25: para el respaldo al apagar
    visto = _notif_cargar_visto()
    programados = _movil_programados() if movil else {}
    if tg:   # v2.18.24: Telegram no programa mensajes: Miraru los manda a su hora
        _programar_telegram(activos, info, now_ts)
    if callado:
        # v2.18.21: de noche no se avisa; lo nuevo queda sin marcar como avisado y
        # sale en la primera pasada al acabar el silencio. Lo próximo sí se programa.
        if movil and not tg:
            _programar_movil(activos, info, programados, now_ts)
        return []
    avisados: list[tuple[str, int]] = []
    para_windows: list[tuple[str, str, str]] = []
    for a in activos:
        meta = info.get(a["nombre"])
        if not meta:
            continue
        ultimo_emitido = _ultimo_emitido(meta, now_ts)
        if ultimo_emitido is None:
            continue
        vistos = int(a.get("episodios_vistos") or 0)
        prev = visto.get(a["nombre"], vistos)
        if ultimo_emitido > vistos and ultimo_emitido > prev:
            visto[a["nombre"]] = ultimo_emitido
            avisados.append((a["nombre"], ultimo_emitido))
            pendientes = ultimo_emitido - vistos
            titulo = f"📺 {a['nombre']}"
            texto = (f"Episodio {vistos + 1} disponible" if pendientes == 1
                     else f"{pendientes} episodios sin ver (hasta el {ultimo_emitido})")
            if windows:
                para_windows.append((titulo, texto, a["nombre"], vistos + 1, a.get("imagen") or ""))
            if tg and int(programados.get(a["nombre"]) or 0) < ultimo_emitido:   # si no, llegó por el respaldo
                _telegram_episodio(a, vistos + 1, ultimo_emitido)
            if hay_push and not windows:   # si avisa Windows, el Web Push repetiría el aviso
                try:
                    push_web.enviar(titulo, texto, url="/app",
                                    tag=f"anime-{a['nombre']}-{ultimo_emitido}",
                                    icono=a.get("imagen") or None)
                except Exception as e:
                    _sync_log.warning("push: %s", e)
            # v2.18.18: si ya iba programado en ntfy (le llegó aunque el PC estuviera
            # apagado), no se repite. v2.18.25: con Telegram, ntfy solo es el respaldo
            # de cuando el PC está apagado (lo programa _respaldo_movil al apagar).
            if movil and not tg and int(programados.get(a["nombre"]) or 0) < ultimo_emitido:
                # Al tocar el aviso: buscar el anime en AnimeAV1 para verlo ya.
                avisos_movil.enviar(a["nombre"], texto, clic=_clic_movil(a["nombre"]),
                                    icono=a.get("imagen") or "", cola=True,
                                    secuencia=avisos_movil.secuencia_ep(a["nombre"], ultimo_emitido))
    if movil and not tg:
        _programar_movil(activos, info, programados, now_ts)
        try:
            _semana_movil(activos, info, now_ts)
        except Exception as e:  # noqa: BLE001
            _sync_log.warning("semana móvil: %s", e)
    if tg:
        try:
            _semana_telegram(activos, info, now_ts)
        except Exception as e:  # noqa: BLE001
            _sync_log.warning("semana telegram: %s", e)
    if para_windows:
        _avisar_windows(para_windows)
    if avisados:
        db.set_config(_CFG_NOTIF_VISTO, json.dumps(visto))
    return avisados


_CFG_MOVIL_PROGRAMADOS = "avisos_movil_programados"
# El episodio sale en Japón a la hora de AniList; subtitulado tarda un poco más.
_MARGEN_MOVIL = 30 * 60


_DIAS_ES = ("Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo")


def _semana_en_emision(activos: list, info: dict, desde: float, hasta: float) -> list[tuple[float, str, int]]:
    """Episodios que salen entre `desde` y `hasta`: el próximo de AniList y, como
    casi todo sale semanal, los siguientes cada 7 días (sin pasar del total)."""
    salen: list[tuple[float, str, int]] = []
    for a in activos:
        meta = info.get(a["nombre"]) or {}
        try:
            ep, at, total = int(meta.get("next_ep") or 0), float(meta.get("next_at") or 0), int(meta.get("total") or 0)
        except (TypeError, ValueError):
            continue
        while ep and at and at < hasta and (not total or ep <= total):
            if at >= desde:
                salen.append((at, a["nombre"], ep))
            ep, at = ep + 1, at + 7 * 86400
    return sorted(salen)


def _semana_movil(activos: list, info: dict, now_ts: float) -> Optional[str]:
    """v2.18.19: el lunes a las 9:00, al móvil, lo que sale esa semana de lo que sigues.
    Se programa en ntfy hasta 3 días antes: llega aunque el PC esté apagado el lunes.
    Devuelve la semana (ISO) programada en esta pasada, o None."""
    import avisos_movil
    if db.get_config("resumen_semanal") == "0":
        return None
    hoy = datetime.datetime.fromtimestamp(now_ts)
    lunes = (hoy - datetime.timedelta(days=hoy.weekday())).replace(hour=9, minute=0, second=0, microsecond=0)
    for objetivo in (lunes, lunes + datetime.timedelta(days=7)):
        t = objetivo.timestamp()
        semana = f"{objetivo.isocalendar()[0]}-{objetivo.isocalendar()[1]:02d}"
        hechas = (db.get_config("movil_semana") or "").split(",")
        if semana in hechas:
            continue
        # Por delante: si cabe en ntfy (3 días). Ya pasado: hasta las 21:00 (PC encendido tarde).
        if not (0 < t - now_ts <= avisos_movil.MAX_RETRASO or 0 <= now_ts - t <= 12 * 3600):
            continue
        salen = _semana_en_emision(activos, info, t, t + 7 * 86400)
        if not salen:
            continue
        por_dia: dict[int, list[str]] = {}
        for at, nombre, ep in salen:
            por_dia.setdefault(datetime.datetime.fromtimestamp(at).weekday(), []).append(f"{nombre} ({ep})")
        texto = "\n".join(f"{_DIAS_ES[d]}: " + ", ".join(n) for d, n in sorted(por_dia.items()))
        titulo = f"📅 Esta semana salen {len(salen)} episodio" + ("s" if len(salen) != 1 else "")
        if avisos_movil.enviar(titulo, texto, etiquetas="calendar", clic="", cuando=_fin_silencio(t), cola=True):
            db.set_config("movil_semana", ",".join([x for x in hechas if x][-3:] + [semana]))
            return semana
    return None


# ── v2.18.24: Telegram ──────────────────────────────────────────────────────
_CFG_TG_ENVIADOS = "telegram_enviados"      # {nombre: último episodio mandado}
_tg_lock = threading.Lock()
_tg_timers: dict = {}                       # {nombre: ep} con un temporizador en marcha


def _proximos_estrenos(dias: int = 7) -> list[tuple[float, str, int]]:
    """v2.18.25: [(cuando, nombre, ep)] de lo que sigues (avisos o «viendo») en los próximos días."""
    animes = [a for a in db.listar_animes()
              if (int(a.get("notif_activa") or 0) or a.get("estado_usuario") == "viendo")
              and (a.get("tipo") or "anime") != "manga"]
    if not animes:
        return []
    info = _fetch_ultimos_episodios(animes)
    ahora = _time.time()
    return _semana_en_emision(animes, info, ahora, ahora + dias * 86400)


def _pendientes_por_ver() -> list[dict]:
    """Lo que estás viendo con episodios ya disponibles, lo más nuevo primero."""
    import emision
    out = []
    for a in db.listar_animes():
        if a.get("estado_usuario") != "viendo" or (a.get("tipo") or "anime") == "manga":
            continue
        vistos, tope = int(a.get("episodios_vistos") or 0), emision.tope(a)
        if tope > vistos:
            out.append({"nombre": a["nombre"], "id": a.get("id"), "ep": vistos + 1, "quedan": tope - vistos,
                        "emision": emision.en_emision(a)})
    out.sort(key=lambda x: (not x["emision"], x["quedan"], x["nombre"].lower()))
    return out


def _buscar_para_telegram(q: str) -> Optional[dict]:
    r = SCRAPERS["anilist"].buscar(q) if "anilist" in SCRAPERS else None
    if not r or not getattr(r, "anilist_id", 0):
        return None
    locales = db.listar_animes()
    en_lista = any(int(a.get("anilist_id") or 0) == int(r.anilist_id) for a in locales) or \
        any(db.clave_nombre(a["nombre"]) == db.clave_nombre(r.nombre) for a in locales)
    partes = [p for p in (getattr(r, "estado_anime", "") or "", f"{r.capitulos} eps" if r.capitulos else "") if p]
    return {"nombre": r.nombre, "anilist_id": int(r.anilist_id), "imagen": r.imagen or "",
            "sinopsis": re.sub(r"<[^>]+>", "", r.sinopsis or ""), "detalle": " · ".join(partes), "en_lista": en_lista}


def _anadir_desde_telegram(anilist_id: int) -> str:
    r = SCRAPERS["anilist"].buscar_por_ids([int(anilist_id)]) if "anilist" in SCRAPERS else {}
    ficha = (r or {}).get(int(anilist_id)) if isinstance(r, dict) else None
    if not ficha:
        raise RuntimeError("No se encontró")
    datos = ficha.__dict__.copy()
    ok, msg = db.guardar_anime(datos)
    if not ok and msg != "duplicado":
        raise RuntimeError(msg)
    return ficha.nombre


def _ordenes_telegram() -> dict:
    import animeav1_sync
    import calendario_ics
    import que_veo
    return {"pendientes": _pendientes_por_ver,
            "queveo": lambda: que_veo.recomendar(3),
            "semana": lambda: _proximos_estrenos(7),
            "buscar": _buscar_para_telegram,
            "anadir": _anadir_desde_telegram,
            "calendario": lambda: (lambda salen: calendario_ics.generar(salen, url_de=animeav1_sync.url_ver)
                                   if salen else b"")(_proximos_estrenos(28))}


@app.get("/api/que-veo/hoy")
async def que_veo_hoy():
    """v2.18.25: «¿Qué veo hoy?» — de lo que estás viendo, qué toca y por qué."""
    import que_veo
    return {"recomendaciones": await asyncio.get_running_loop().run_in_executor(executor, que_veo.recomendar, 3)}


@app.get("/api/calendario.ics")
async def calendario_ics_descargar():
    """v2.18.25: tus estrenos de las próximas 4 semanas para importarlos en tu calendario."""
    import animeav1_sync
    import calendario_ics
    salen = await asyncio.get_running_loop().run_in_executor(executor, _proximos_estrenos, 28)
    return Response(calendario_ics.generar(salen, url_de=animeav1_sync.url_ver), media_type="text/calendar; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="miraru-estrenos.ics"'})


_ULTIMA_INFO: dict = {}


def _respaldo_movil() -> int:
    """v2.18.25: con Telegram activo, justo antes de apagar o suspender el PC se dejan
    programados en ntfy los episodios de los próximos 3 días: Telegram no puede
    programar y, con el PC apagado, no avisaría. Si vuelves a encender antes, ese
    episodio llega por ntfy y Telegram no lo repite."""
    import avisos_movil
    import plus
    if not (_telegram_activo() and avisos_movil.estado()["activo"] and plus.activo() and _ULTIMA_INFO):
        return 0
    activos = db.listar_con_notif()
    programados = _movil_programados()
    return len(_programar_movil(activos, dict(_ULTIMA_INFO), programados, _time.time()))


def _telegram_estado() -> dict:
    try:
        import avisos_telegram
        e = avisos_telegram.estado()
        return {"activo": bool(e["activo"] and _telegram_activo()), "bot": e["bot"]}
    except Exception:  # noqa: BLE001
        return {"activo": False, "bot": ""}


def _telegram_activo() -> bool:
    try:
        import avisos_telegram
        import plus
        return avisos_telegram.activo() and plus.activo()
    except Exception:  # noqa: BLE001
        return False


def _tg_enviados() -> dict:
    try:
        d = json.loads(db.get_config(_CFG_TG_ENVIADOS) or "{}")
        return d if isinstance(d, dict) else {}
    except ValueError:
        return {}


def _telegram_episodio(anime: dict, ep: int, ultimo: int = 0, silencioso: bool = False) -> bool:
    """Manda a Telegram el episodio `ep` (el siguiente por ver) si no se mandó ya."""
    import animeav1_sync
    import avisos_telegram
    nombre = anime["nombre"]
    with _tg_lock:
        env = _tg_enviados()
        if int(env.get(nombre) or 0) >= max(ep, ultimo or ep):
            return False
        ok = avisos_telegram.enviar_episodio(anime, ep, url_ver=animeav1_sync.url_ver(nombre, ep),
                                             ultimo=ultimo or ep, silencioso=silencioso)
        if ok:
            env[nombre] = max(ep, ultimo or ep)
            db.set_config(_CFG_TG_ENVIADOS, json.dumps(env, ensure_ascii=False))
        return ok


def _programar_telegram(activos: list, info: dict, now_ts: float) -> None:
    """Lo que sale en la próxima media hora se manda justo a su hora (el daemon
    pasa cada 30 min; sin esto, el aviso podía llegar hasta media hora tarde).
    De noche llega en silencio: está ahí al despertar y no suena."""
    for a in activos:
        meta = info.get(a["nombre"]) or {}
        try:
            ep, at = int(meta.get("next_ep") or 0), float(meta.get("next_at") or 0)
        except (TypeError, ValueError):
            continue
        cuando = at + _MARGEN_MOVIL
        if not ep or not at or cuando <= now_ts or cuando - now_ts > _NOTIF_CADA + 300:
            continue
        if int(a.get("episodios_vistos") or 0) >= ep or int(_tg_enviados().get(a["nombre"]) or 0) >= ep:
            continue
        if _tg_timers.get(a["nombre"]) == ep:
            continue
        _tg_timers[a["nombre"]] = ep

        def _disparar(nombre=a["nombre"], ep=ep, cuando=cuando):
            _tg_timers.pop(nombre, None)
            try:
                actual = db.obtener_anime(nombre)
                if actual and int(actual.get("episodios_vistos") or 0) < ep:
                    vistos = int(actual.get("episodios_vistos") or 0)
                    _telegram_episodio(actual, vistos + 1, ep, silencioso=_en_silencio(cuando))
            except Exception as e:  # noqa: BLE001
                _sync_log.warning("telegram a su hora: %s", e)
        t = threading.Timer(max(1.0, cuando - now_ts), _disparar)
        t.daemon = True
        t.start()


def _semana_telegram(activos: list, info: dict, now_ts: float) -> bool:
    """El lunes (de 9:00 a 21:00), lo que sale esa semana, una vez."""
    import avisos_telegram
    if db.get_config("resumen_semanal") == "0":
        return False
    hoy = datetime.datetime.fromtimestamp(now_ts)
    if hoy.weekday() != 0 or not (9 <= hoy.hour < 21):
        return False
    semana = f"{hoy.isocalendar()[0]}-{hoy.isocalendar()[1]:02d}"
    if db.get_config("telegram_semana") == semana:
        return False
    lunes = hoy.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    salen = _semana_en_emision(activos, info, lunes, lunes + 7 * 86400)
    if not salen:
        return False
    if avisos_telegram.enviar_texto(avisos_telegram.texto_semana(salen), "📅 Tu semana"):
        db.set_config("telegram_semana", semana)
        return True
    return False


def _clic_movil(nombre: str) -> str:
    return "https://animeav1.com/catalogo?search=" + urllib.parse.quote(nombre)


def _movil_programados() -> dict:
    try:
        d = json.loads(db.get_config(_CFG_MOVIL_PROGRAMADOS) or "{}")
        return d if isinstance(d, dict) else {}
    except ValueError:
        return {}


def _programar_movil(activos: list, info: dict, programados: dict, now_ts: float) -> list[tuple[str, int]]:
    """v2.18.18: deja en ntfy, con su hora, el aviso del próximo episodio de cada
    anime que sale en menos de 3 días. Así llega al móvil aunque el PC esté
    apagado ese día. Devuelve [(nombre, ep)] programados en esta pasada."""
    import avisos_movil
    hechos: list[tuple[str, int]] = []
    nombres = {a["nombre"] for a in activos}
    limpio = {n: e for n, e in programados.items() if n in nombres}
    for a in activos:
        meta = info.get(a["nombre"]) or {}
        try:
            ep, at = int(meta.get("next_ep") or 0), float(meta.get("next_at") or 0)
        except (TypeError, ValueError):
            continue
        if not ep or not at or at <= now_ts or at + _MARGEN_MOVIL > now_ts + avisos_movil.MAX_RETRASO:
            continue
        if int(limpio.get(a["nombre"]) or 0) >= ep or int(a.get("episodios_vistos") or 0) >= ep:
            continue
        cuando = at + _MARGEN_MOVIL
        texto = f"Episodio {ep} recién salido"
        if _en_silencio(cuando):              # v2.18.21: de noche, a la hora de levantarte
            cuando = _fin_silencio(cuando)
            texto = f"Episodio {ep}: salió esta noche"
        if avisos_movil.enviar(a["nombre"], texto, clic=_clic_movil(a["nombre"]),
                               icono=a.get("imagen") or "", cuando=cuando,
                               secuencia=avisos_movil.secuencia_ep(a["nombre"], ep)):
            limpio[a["nombre"]] = ep
            hechos.append((a["nombre"], ep))
    if limpio != programados or hechos:
        db.set_config(_CFG_MOVIL_PROGRAMADOS, json.dumps(limpio, ensure_ascii=False))
    programados.clear(); programados.update(limpio)
    return hechos


def _avisar_windows(lista: list[tuple]) -> None:
    """Avisos de Windows: uno por anime, como mucho 3; el resto, en uno solo
    (la primera vez podrían ser muchos y no se trata de llenar la pantalla).
    v2.18.23: avisos modernos con botón «Marcar ep N como visto» (ver toast_windows)."""
    import bandeja
    try:
        for titulo, texto, nombre, ep, imagen in lista[:3] if len(lista) <= 4 else lista[:2]:
            ok = bandeja.avisar_episodio(nombre, ep, titulo, texto, imagen)
            _registrar_aviso("windows", titulo, texto, ok)
            _time.sleep(1.5)        # que no salgan todos en el mismo instante
        if len(lista) > 4:
            resto = [x[2] for x in lista[2:]]
            bandeja.avisar(f"📺 {len(resto)} animes con episodios nuevos",
                           ", ".join(resto[:4]) + ("…" if len(resto) > 4 else ""), url="/app#avisos")
    except Exception as e:  # noqa: BLE001
        _sync_log.warning("bandeja: %s", e)


def _registrar_aviso(canal: str, titulo: str, texto: str, ok) -> None:
    try:
        import avisos_movil
        avisos_movil.registrar(canal, titulo, texto, bool(ok))
    except Exception:  # noqa: BLE001
        pass


def _avisos_windows() -> bool:
    """¿Avisa Windows (icono en la bandeja y el interruptor encendido)?"""
    try:
        import bandeja
        return bandeja.activa() and db.get_config("avisos_windows") != "0"
    except Exception:  # noqa: BLE001
        return False


def _avisos_del_dia(hoy: Optional[datetime.date] = None) -> list[str]:
    """v2.18.13: una vez al día, con los avisos de Windows: el resumen de la semana
    (el lunes o el primer día que toque) y un anime a medias que llevas tiempo sin tocar."""
    import resumen
    hoy = hoy or datetime.date.today()
    hechos: list[str] = []
    if db.get_config("avisos_dia") == hoy.isoformat():
        return hechos
    db.set_config("avisos_dia", hoy.isoformat())
    import bandeja
    semana_iso = f"{hoy.isocalendar()[0]}-{hoy.isocalendar()[1]}"
    if db.get_config("resumen_semana_avisado") != semana_iso and db.get_config("resumen_semanal") != "0":
        r = resumen.semana(hoy)
        if r["episodios"]:
            db.set_config("resumen_semana_avisado", semana_iso)
            top = ", ".join(t["nombre"] for t in r["top"][:2])
            bandeja.avisar("📊 Tu semana en Miraru",
                           f"{r['episodios']} episodios (~{r['horas']:g} h). Lo que más: {top}.", url="/app#semana")
            hechos.append("semana")
    # v2.18.17: «Mi año en anime» listo (una vez, a partir del 15 de diciembre)
    if hoy.month == 12 and hoy.day >= 15 and db.get_config("ano_avisado") != str(hoy.year):
        db.set_config("ano_avisado", str(hoy.year))
        bandeja.avisar("✨ Tu año en anime ya está listo", "Lo que más viste este año, tus meses y tu resumen para compartir.",
                       url="/stats#mi-ano")
        hechos.append("ano")
    if db.get_config("recordar_a_medias") != "0":
        x = resumen.para_recordar(hoy)
        if x:
            ud = "cap." if x["tipo"] == "manga" else "ep"
            bandeja.avisar(f"⏸ ¿Sigues con {x['nombre']}?"[:63],
                           f"Lo dejaste hace {x['dias']} días. Te toca el {ud} {x['siguiente']}.",
                           url="/app#anime=" + urllib.parse.quote(x["nombre"], safe=""))
            hechos.append("a_medias")
    return hechos


def _notif_daemon_loop():
    """Hilo daemon: comprueba nuevos episodios cada hora (antes cada 2 h: con
    los avisos de Windows, 2 h de retraso se notan)."""
    while True:
        try:
            _comprobar_nuevos_episodios()
        except Exception as e:
            _sync_log.warning("notif daemon: %s", e)
        try:
            if _avisos_windows() and 10 <= datetime.datetime.now().hour < 23:
                _avisos_del_dia()
        except Exception as e:  # noqa: BLE001
            _sync_log.warning("avisos del día: %s", e)
        _ciclo_sagas()                   # v2.18.32: sagas al día y temporadas nuevas
        try:
            import avisos_telegram
            avisos_telegram.mandar_copia()   # v2.18.32: copia semanal fuera del PC
        except Exception as e:  # noqa: BLE001
            _sync_log.warning("copia por Telegram: %s", e)
        _time.sleep(_NOTIF_CADA)


# v2.18.18: cada 30 min (antes 1 h) y la primera a los 90 s de arrancar: al
# encender el PC, lo que salió mientras estaba apagado avisa enseguida.
_NOTIF_CADA = 1800


def _start_notif_daemon_once():
    global _notif_daemon_started
    if _notif_daemon_started or _sin_hilos_de_fondo():
        return
    _notif_daemon_started = True
    def _run():
        _time.sleep(90)  # v2.18.18: antes 5 min
        _notif_daemon_loop()
    threading.Thread(target=_run, daemon=True, name="notif-daemon").start()


# (El arranque de estos hilos lo orquesta _lifespan, definido arriba.)

# ── Caché de búsquedas — LRU con cap duro (v2) ────────────────────────────────
# Antes: dict sin tope real — solo limpiaba entradas ya expiradas.
_CACHE_TTL = 300
_CACHE_MAX = 200
# (guardado_en, valor, ttl). El TTL va por entrada: 5 minutos vale para una
# búsqueda, pero las portadas de la lista fija de animes para principiantes no
# cambian en meses y recalcularlas cuesta ~3s de peticiones a la red.
_search_cache: OrderedDict[str, tuple[float, object, float]] = OrderedDict()
_cache_lock = threading.Lock()

def _cache_get(key: str):
    with _cache_lock:
        e = _search_cache.get(key)
        if not e:
            return None
        if _time.time() - e[0] >= e[2]:
            _search_cache.pop(key, None)
            return None
        _search_cache.move_to_end(key)
        return e[1]

def _cache_set(key: str, val, ttl: float = _CACHE_TTL):
    with _cache_lock:
        _search_cache[key] = (_time.time(), val, ttl)
        _search_cache.move_to_end(key)
        while len(_search_cache) > _CACHE_MAX:
            _search_cache.popitem(last=False)

# El pool vive en core.py y se comparte con los routers. Antes había DOS pools
# de 6 hilos (uno aquí y otro en core) que se ignoraban: uno podía estar saturado
# mientras el otro estaba ocioso, que es exactamente lo que core.py existe para
# evitar. Se reexporta para no tocar los ~40 usos de `executor` de este módulo.
from core import executor  # noqa: E402


class PinRequest(BaseModel):
    pin: str


# Token de sesión en memoria — se regenera al reiniciar la app
_mobile_tokens: dict[str, float] = {}   # token -> expiry
_TOKEN_TTL = 86400 * 30  # 30 días

# Rate-limit por IP para /api/mobile/auth — evita fuerza bruta del PIN (v2)
_AUTH_WINDOW = 60            # 1 minuto
_AUTH_MAX_TRIES = 5          # máximo 5 intentos por ventana
_AUTH_BAN_AFTER = 20         # tras 20 fallos seguidos: bloqueo más largo
_AUTH_BAN_SECONDS = 600      # 10 minutos
_auth_attempts: dict[str, list[float]] = {}
_auth_bans: dict[str, float] = {}
_auth_lock = threading.Lock()
_auth_last_gc = 0.0          # v2.2: timestamp del último GC del rate limiter
_AUTH_GC_INTERVAL = 600      # purgar IPs sin actividad cada 10 minutos

def _auth_gc(now: float):
    """Purga IPs sin actividad reciente. v2.2: evita memory leak bajo DDoS."""
    global _auth_last_gc
    if now - _auth_last_gc < _AUTH_GC_INTERVAL:
        return
    _auth_last_gc = now
    stale_ips = [
        ip for ip, tries in _auth_attempts.items()
        if not tries or now - max(tries) > _AUTH_WINDOW * 10
    ]
    for ip in stale_ips:
        _auth_attempts.pop(ip, None)
    expired_bans = [ip for ip, until in _auth_bans.items() if now > until]
    for ip in expired_bans:
        _auth_bans.pop(ip, None)

def _client_ip(request: Request) -> str:
    return (request.client.host if request.client else "?") or "?"

def _auth_rate_check(ip: str) -> tuple[bool, str]:
    """Devuelve (ok, motivo). Llamar ANTES de validar PIN."""
    now = _time.time()
    with _auth_lock:
        _auth_gc(now)
        ban_until = _auth_bans.get(ip, 0)
        if now < ban_until:
            return False, f"Demasiados intentos. Espera {int(ban_until - now)}s."
        tries = [t for t in _auth_attempts.get(ip, []) if now - t < _AUTH_WINDOW]
        if len(tries) >= _AUTH_MAX_TRIES:
            return False, f"Demasiados intentos. Espera {int(_AUTH_WINDOW - (now - tries[0]))}s."
        return True, "ok"

def _auth_record_fail(ip: str):
    now = _time.time()
    with _auth_lock:
        tries = [t for t in _auth_attempts.get(ip, []) if now - t < _AUTH_WINDOW]
        tries.append(now)
        _auth_attempts[ip] = tries
        # Si acumula muchos fallos en la ventana → ban prolongado
        if len(tries) >= _AUTH_BAN_AFTER:
            _auth_bans[ip] = now + _AUTH_BAN_SECONDS

def _auth_record_ok(ip: str):
    with _auth_lock:
        _auth_attempts.pop(ip, None)
        _auth_bans.pop(ip, None)

# v2.2: lock para proteger _mobile_tokens contra mutación concurrente.
# El middleware corre en el event loop, pero _sync_bg y los endpoints pueden
# modificar el dict desde threads del executor — iterar sin lock daba
# "RuntimeError: dictionary changed size during iteration".
_tokens_lock = threading.Lock()

def _gen_token() -> str:
    return secrets.token_urlsafe(32)

def _token_valido(token: str) -> bool:
    """Verifica el token con comparación en tiempo constante (compare_digest)."""
    if not token:
        return False
    now = _time.time()
    with _tokens_lock:
        # Limpieza perezosa de tokens caducados
        expired = [t for t, exp in _mobile_tokens.items() if now > exp]
        for t in expired:
            _mobile_tokens.pop(t, None)
        # Snapshot para iterar sin riesgo (otra thread podría modificar)
        snapshot = list(_mobile_tokens.items())
    # Bucle explícito a propósito: es código de autenticación y se prefiere que
    # la comparación en tiempo constante quede a la vista antes que un any(...).
    for stored, exp in snapshot:  # noqa: SIM110
        if hmac.compare_digest(stored, token) and now <= exp:
            return True
    # v2.17: sesiones guardadas en la BD: el móvil sigue conectado aunque se
    # reinicie el PC (antes había que volver a escribir el PIN cada vez).
    return acceso_movil.sesion_valida(token)

# ── Salt persistente para hashing del PIN ────────────────────────────────────
def _pin_salt() -> bytes:
    """Devuelve un salt aleatorio único por instalación. Se genera al primer uso."""
    s = db.get_config("pin_salt")
    if not s:
        s = secrets.token_hex(16)
        db.set_config("pin_salt", s)
    return s.encode()

def _hash_pin(pin: str) -> str:
    """HMAC-SHA256(salt, pin). Reemplaza al SHA256 sin salt de v1."""
    return hmac.new(_pin_salt(), pin.encode(), hashlib.sha256).hexdigest()

def _check_pin(pin: str, stored: str) -> bool:
    """Comparación en tiempo constante. Compatible con BD v1 (sha256 sin salt)."""
    if not stored:
        return False
    # Nuevo formato (HMAC con salt)
    if hmac.compare_digest(_hash_pin(pin), stored):
        return True
    # Fallback v1 — si coincide, migrar al nuevo formato
    legacy = hashlib.sha256(pin.encode()).hexdigest()
    if hmac.compare_digest(legacy, stored):
        db.set_config("mobile_pin", _hash_pin(pin))
        return True
    return False

# ── Autorización ─────────────────────────────────────────────────────────────
def _is_loopback(ip: str) -> bool:
    return ip in ("127.0.0.1", "::1", "localhost")

def _mobile_mode_active() -> bool:
    return db.get_config("mobile_enabled") == "1"

# Endpoints accesibles desde la LAN sin token cuando el modo móvil está activo.
# Todo lo demás bajo /api/ exige token de móvil para clientes no-loopback.
_PUBLIC_LAN_PATHS = {
    "/api/version",
    "/api/mobile/ping",
    "/api/mobile/auth",
    "/api/mobile/emparejar",
    "/api/health",
    # v2.17.10: los textos de la interfaz en tu idioma (sin datos tuyos): la web
    # del móvil salía siempre en español porque esto pedía token.
    "/api/i18n/ui",
}

# Útiles para desarrollar en este PC, pero no hay razón para publicarlas a la
# red local: describen la API entera. Solo accesibles desde loopback.
_RUTAS_SOLO_LOCAL = {
    "/docs",
    "/docs/oauth2-redirect",
    "/redoc",
    "/openapi.json",
}

def _require_auth(request: Request):
    """Dependencia FastAPI: verifica token de móvil en header o query."""
    token = request.headers.get("X-Mobile-Token") or request.query_params.get("token", "")
    if not _token_valido(token):
        raise HTTPException(401, "Token inválido o expirado. Reconecta la app móvil.")

_sync_log = _logging.getLogger("anime_tracker")

def _sync_bg(fn, *args):
    """Ejecuta sincronización en background sin bloquear la API.

    v2.1: registra el resultado en _last_sync para que la UI pueda mostrar un
    indicador "✓ Sincronizado / ⚠ Error" en lugar de fallar en silencio.
    """
    def _run():
        try:
            result = fn(*args)
            # Las funciones de sheets_sync devuelven (ok, msg). El email no.
            if isinstance(result, tuple) and len(result) == 2:
                ok, msg = result
                _record_sync(bool(ok), str(msg))
            else:
                _record_sync(True, "ok")
        except Exception as e:
            _sync_log.warning("Sheets sync (%s): %s", fn.__name__, e)
            _record_sync(False, str(e)[:120])
    threading.Thread(target=_run, daemon=True).start()

def _get_sheets_config() -> tuple[str, str] | None:
    """Devuelve (spreadsheet_id, credentials_path) si están configurados."""
    sid = db.get_config("spreadsheet_id")
    if not sid:
        return None
    if not CREDENTIALS.exists():
        return None
    return sid, str(CREDENTIALS)

# ── Modelos ───────────────────────────────────────────────────────────────────

class BuscarRequest(BaseModel):
    nombre: str
    fuente: str = "anilist"
    tipo: str = "anime"          # "anime" o "manga"
    rapido: bool = False         # v2.18.10: la vista previa mientras escribes no espera más de 8 s
    # v2.13: al añadir una saga entera, todas sus entradas van a este grupo.
    grupo: Optional[str] = Field(default=None, max_length=120)
    anilist_id: int = 0          # v2.18.32: saga desde un anime que ya tienes (fiable)


class GrupoRequest(BaseModel):
    """v2.13: grupos hechos por el usuario. grupo "" = automático, "-" = suelto."""
    nombres: list[str]
    grupo: str = Field(default="", max_length=120)

# Estados que entienden las estadísticas, los filtros y la gamificación.
# Cualquier otro valor se guardaba igual y luego no casaba con ninguna consulta:
# el anime desaparecía de los recuentos sin que nada avisara.
# "pausa" lo usan la UI (editor, filtros), las estadísticas y las importaciones
# de MAL (On-Hold) y AniList (PAUSED); faltaba aquí y elegir "En pausa" en el
# editor daba 422.
ESTADOS_VALIDOS = ("pendiente", "viendo", "completado", "abandonado", "pausa")


FECHA_MINIMA = datetime.date(1917, 1, 1)   # el anime más antiguo conservado


def validar_fecha_vista(v: str) -> str:
    try:
        f = datetime.date.fromisoformat(str(v).strip()[:10])
    except ValueError:
        raise ValueError("Fecha no válida: usa el formato AAAA-MM-DD.") from None
    # +1 día: con husos horarios el «hoy» del navegador puede ir por delante.
    if f > datetime.date.today() + datetime.timedelta(days=1):
        raise ValueError("La fecha no puede estar en el futuro.")
    if f < FECHA_MINIMA:
        raise ValueError("La fecha es demasiado antigua (antes de 1917 no había anime).")
    return f.isoformat()


class ActualizarRequest(BaseModel):
    """Los límites viven aquí, no en el frontend.

    El modelo aceptaba cualquier cosa: `puntuacion: 999` y
    `episodios_vistos: -50` se guardaban tal cual y corrompían en silencio la
    nota media, las horas vistas y el heatmap (que pasaban a dar negativo). La
    interfaz nunca manda eso, pero el cliente móvil, un `fetch` a mano o un
    error de tecleo sí — y el daño quedaba en la base de datos.
    """
    estado_usuario:      Optional[str]   = None
    puntuacion:          Optional[float] = Field(default=None, ge=0, le=10)
    fecha_inicio:        Optional[str]   = None
    fecha_fin:           Optional[str]   = None
    episodios_vistos:    Optional[int]   = Field(default=None, ge=0)
    temporada:           Optional[str]   = None
    lista_personalizada: Optional[str]   = None
    favorito:            Optional[int]   = Field(default=None, ge=0, le=1)
    notif_activa:        Optional[int]   = Field(default=None, ge=0, le=1)
    notas:               Optional[str]   = Field(default=None, max_length=5000)
    volumenes_leidos:    Optional[int]   = Field(default=None, ge=0)
    revisionados:        Optional[int]   = Field(default=None, ge=0, le=24)   # v2.18.32: visto 25 veces como mucho
    grupo:               Optional[str]   = Field(default=None, max_length=120)

    @field_validator("grupo")
    @classmethod
    def _grupo_sin_espacios(cls, v):
        """"   " se guardaba tal cual; es lo mismo que vacío (automático)."""
        return v.strip() if isinstance(v, str) else v

    @field_validator("fecha_inicio", "fecha_fin")
    @classmethod
    def _fecha_posible(cls, v):
        """v2.12: «Empecé a verlo en 1893» se guardaba sin más. Una fecha de
        visionado tiene que existir y no puede ser anterior al primer anime
        (1917) ni posterior a hoy. "" borra la fecha."""
        if v is None or v == "":
            return v
        return validar_fecha_vista(v)

    @field_validator("estado_usuario")
    @classmethod
    def _estado_conocido(cls, v):
        if v is None:
            return v
        v = v.strip().lower()
        # El inglés se aceptaba en otras partes del código; se normaliza aquí
        # para no acabar con "watching" y "viendo" conviviendo en la misma BD.
        equivalencias = {"watching": "viendo", "completed": "completado",
                         "pending": "pendiente", "dropped": "abandonado",
                         "paused": "pausa", "on-hold": "pausa", "on hold": "pausa",
                         "en pausa": "pausa"}
        v = equivalencias.get(v, v)
        if v not in ESTADOS_VALIDOS:
            raise ValueError(
                f"Estado no válido: {v!r}. Debe ser uno de {', '.join(ESTADOS_VALIDOS)}."
            )
        return v

class ConfigRequest(BaseModel):
    spreadsheet_id: str

class SyncRequest(BaseModel):
    spreadsheet_id: Optional[str] = None

class LangRequest(BaseModel):
    lang: str

# Los modelos de películas/series viven ahora en routers/media.py

ANILIST_URL = "https://graphql.anilist.co"

def _anilist(query: str, variables: dict, timeout: int = 15):
    """POST a AniList GraphQL con headers consistentes.

    v2.3: fuerza `Accept-Encoding: identity` para evitar el error
    'Error -3 while decompressing data: incorrect header check'. AniList está
    detrás de Cloudflare y a veces declara un Content-Encoding (gzip/br) que no
    casa con el cuerpo recibido, y requests revienta al descomprimir. Al pedir
    identity, el servidor no comprime y no hay nada que descomprimir. Los
    payloads son de pocos KB, el coste es despreciable.

    Devuelve el objeto `data` del JSON, o {} si falla / status != 200.
    """
    data, _ = _anilist_con_error(query, variables, timeout)
    return data


def _anilist_con_error(query: str, variables: dict, timeout: int = 15) -> tuple:
    """Como `_anilist`, pero además devuelve el motivo del fallo.

    Nació de un incidente real: AniList empezó a responder 403 ("The AniList API
    has been temporarily disabled due to severe stability issues") y, como el
    error se tragaba devolviendo {}, Novedades y Recomendaciones se quedaban en
    blanco diciéndole al usuario que comprobara *su* conexión. Quien llama
    necesita distinguir "no hay resultados" de "la fuente está caída" para poder
    tirar de respaldo y dar un mensaje honesto.

    Devuelve (data, error): error es "" si todo fue bien.
    """
    try:
        # v2.18.26: por el mismo control de ritmo que el resto de Miraru (antes iba por
        # libre: si otra parte había gastado el cupo, AniList contestaba 429 y el
        # ranking decía «no se puede cargar»). Si no hay cupo en 10 s, se dice así.
        from scrapers import anilist as _al
        try:
            resp = _al._enviar(query, variables, timeout, ua=f"AnimeTracker/{VERSION}", max_espera=10)
        except _al.SinCupo:
            return {}, "AniList está ocupado (límite de consultas por minuto)"
        if resp.status_code != 200:
            detalle = ""
            try:                       # AniList explica el motivo en el cuerpo
                errores = resp.json().get("errors") or []
                if errores:
                    detalle = f": {errores[0].get('message', '')}"
            except Exception:
                pass
            error = f"AniList HTTP {resp.status_code}{detalle}"
            _sync_log.warning("%s", error)
            return {}, error
        cuerpo = resp.json()
        errores = cuerpo.get("errors") or []
        if errores:
            error = f"AniList: {errores[0].get('message', 'error desconocido')}"
            _sync_log.warning("%s", error)
            return {}, error
        return cuerpo.get("data") or {}, ""
    except Exception as e:
        _sync_log.warning("AniList request: %s", e)
        return {}, f"No se pudo contactar con AniList: {e}"


def _find_anime_image(nombre: str) -> str:
    """Busca imagen de un anime en AniList como fallback cuando el scraper no devuelve una."""
    query = """query($search: String) {
      Media(search: $search, type: ANIME, isAdult: false) {
        coverImage { large medium }
        bannerImage
      }
    }"""
    media = _anilist(query, {"search": nombre}, timeout=8).get("Media")
    if media:
        cover = media.get("coverImage") or {}
        return cover.get("large") or cover.get("medium") or media.get("bannerImage") or ""
    return ""

@app.get("/api/version")
async def get_version():
    return {"version": VERSION, "name": "Miraru"}

# ── v6: Películas y Series (TMDB) ─────────────────────────────────────────────
# Los endpoints viven ahora en routers/media.py (ver include_router más abajo).

# ── Páginas ───────────────────────────────────────────────────────────────────

@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    """Icono de la pestaña.

    Los navegadores piden /favicon.ico a la raíz por su cuenta cuando la página
    no declara uno. Aquí no existía esa ruta (404), así que solo se veía el logo
    en las dos páginas que traían <link rel="icon">; en Estadísticas, Novedades y
    demás salía el icono genérico de documento. Ahora todas lo declaran *y*
    existe esta ruta, para que una página futura que se despiste siga saliendo
    bien.
    """
    icono = STATIC_DIR / "icon.ico"
    if not icono.exists():
        raise HTTPException(404, "No hay icono")
    return FileResponse(str(icono), media_type="image/x-icon",
                        headers={"Cache-Control": "public, max-age=86400"})


@app.get("/sw.js", include_in_schema=False)
async def service_worker():
    """Service Worker servido desde la raíz con alcance "/".

    Antes se registraba en /static/sw.js y, sin la cabecera
    Service-Worker-Allowed, su alcance quedaba en /static/: nunca controlaba
    /app ni ninguna página (ni caché offline, ni push, y getRegistration()
    desde /app devolvía undefined). no-cache: el navegador comprueba en cada
    carga si hay versión nueva."""
    sw = STATIC_DIR / "sw.js"
    if not sw.exists():
        raise HTTPException(404, "No hay service worker")
    return FileResponse(str(sw), media_type="application/javascript",
                        headers={"Service-Worker-Allowed": "/",
                                 "Cache-Control": "no-cache"})


@app.post("/api/apagar")
async def apagar(request: Request):
    """Cierra Miraru del todo.

    Existe porque la app ya no se lanza con una consola visible: antes se cerraba
    cerrando la ventana negra, y sin ella el servidor se quedaría corriendo de
    fondo para siempre sin forma evidente de pararlo.

    Solo desde este ordenador: en modo red el móvil también llega al servidor, y
    nadie quiere que un tirón de pantalla en el móvil apague el PC.
    """
    ip = _client_ip(request)
    if ip not in ("127.0.0.1", "::1", "localhost"):
        raise HTTPException(403, "Miraru solo puede apagarse desde este ordenador.")

    def _adios():
        # Margen para que la respuesta HTTP salga antes de morir; si no, el
        # navegador muestra un error de red justo al pulsar "Salir".
        _time.sleep(0.6)
        os._exit(0)

    threading.Thread(target=_adios, daemon=True).start()
    return {"ok": True, "mensaje": "Miraru se está cerrando."}


@app.get("/", response_class=HTMLResponse)
async def menu():
    """Menú principal."""
    return FileResponse(str(TEMPLATES_DIR / "menu.html"))

@app.get("/m", response_class=HTMLResponse)
async def movil_web():
    """v2.16: Miraru para el navegador del móvil (misma WiFi). Se abre
    escaneando el QR de «Acceso móvil»: no hace falta instalar nada."""
    return FileResponse(str(FROZEN_DIR / "mobile" / "index.html"))

@app.get("/app", response_class=HTMLResponse)
async def index():
    """App principal de tracking."""
    return FileResponse(str(TEMPLATES_DIR / "index.html"))

@app.get("/manga", response_class=HTMLResponse)
async def manga_page():
    """v2.17: apartado de manga. Es la misma página que /app en «modo manga»
    (la plantilla mira la ruta): solo enseña y añade manga."""
    return FileResponse(str(TEMPLATES_DIR / "index.html"))

@app.get("/setup", response_class=HTMLResponse)
async def setup_page():
    return FileResponse(str(TEMPLATES_DIR / "setup.html"))

@app.get("/stats", response_class=HTMLResponse)
async def stats_page():
    return FileResponse(str(TEMPLATES_DIR / "stats.html"))

@app.get("/import", response_class=HTMLResponse)
async def import_page():
    return FileResponse(str(TEMPLATES_DIR / "import.html"))

@app.get("/mobile", response_class=HTMLResponse)
async def mobile_page():
    return FileResponse(str(TEMPLATES_DIR / "mobile.html"))

@app.get("/peliculas", response_class=HTMLResponse)
async def peliculas_page():
    """v6: sección de películas y series (no-anime, vía TMDB)."""
    return FileResponse(str(TEMPLATES_DIR / "peliculas.html"))

# ── Idioma ────────────────────────────────────────────────────────────────────

def _idioma_inicial() -> str:
    """v2.18.36: sin idioma guardado (primera vez), el de Windows si Miraru lo
    habla; si no, inglés. Antes era siempre español, y la mayoría de quien
    instala desde la Store no habla español (Francia, EE. UU., India, Brasil…).
    Fuera de Windows (tests, desarrollo) sigue siendo español."""
    if sys.platform != "win32":
        return "es"
    try:
        import ventana_windows
        lang = ventana_windows.idioma_sistema()
    except Exception:  # noqa: BLE001
        return "es"
    return lang if lang in TRANSLATIONS else "en"


@app.get("/api/lang")
async def get_language():
    # v2.18.5: «generos» traduce los géneros (vienen en inglés) en las tarjetas.
    return {"lang": get_lang(), "translations": TRANSLATIONS.get(get_lang(), {}),
            "generos": generos.mapa(get_lang())}

@app.post("/api/lang")
async def set_language(req: LangRequest):
    if req.lang not in TRANSLATIONS:
        raise HTTPException(400, f"Idioma no soportado: {req.lang}")
    set_lang(req.lang)
    db.set_config("lang", req.lang)
    return {"ok": True, "lang": req.lang}

@app.get("/api/i18n/ui")
async def get_ui_translations():
    """Textos de interfaz escritos en español en las plantillas → idioma activo (ver i18n_ui.py)."""
    import i18n_ui
    return i18n_ui.ui_para(get_lang())


# ── Setup ─────────────────────────────────────────────────────────────────────

@app.post("/api/setup/upload-credentials")
async def upload_credentials(file: UploadFile = File(...)):
    if not (file.filename or "").endswith(".json"):
        raise HTTPException(400, "El archivo debe ser un .json")
    content = await file.read()
    try:
        parsed = json.loads(content)
    except json.JSONDecodeError:
        raise HTTPException(400, "JSON inválido")
    if parsed.get("type") != "service_account":
        raise HTTPException(400, "El archivo no es de una cuenta de servicio de Google")
    CREDENTIALS.write_bytes(content)
    email = parsed.get("client_email", "")
    db.set_config("service_account_email", email)
    return {"ok": True, "email": email}

@app.post("/api/setup/verify")
def verify_setup(req: ConfigRequest):
    ok, msg = sheets_sync.verificar_credenciales(req.spreadsheet_id, str(CREDENTIALS))
    if not ok:
        raise HTTPException(400, msg)
    db.set_config("spreadsheet_id", req.spreadsheet_id)
    sheets_sync.olvidar_huella()
    return {"ok": True}

@app.get("/api/setup/status")
async def setup_status():
    return {
        "configured":            db.is_configured(),
        "spreadsheet_id":        db.get_config("spreadsheet_id") or "",
        "service_account_email": db.get_config("service_account_email") or "",
        "lang":                  get_lang(),
    }

# ── Animes ────────────────────────────────────────────────────────────────────


@app.get("/api/animes/random")
async def anime_aleatorio(estado: str = "pendiente", tipo: str = "anime"):
    """Selecciona un anime inteligente basado en géneros favoritos del usuario.
    v2.16.2: solo del tipo pedido (anime por defecto; `tipo=manga` para manga)."""
    tipo = "manga" if tipo == "manga" else "anime"
    todos = [a for a in db.listar_animes() if ((a.get("tipo") or "anime") == "manga") == (tipo == "manga")]
    if not todos:
        return {"anime": None, "mensaje": "Lista vacía"}

    # Calcular géneros favoritos a partir de animes completados/bien valorados
    genre_weight: Counter = Counter()
    for a in todos:
        if a.get("estado_usuario") in ("completado","completed","viendo","watching"):
            score_bonus = 2 if (a.get("puntuacion") or 0) >= 8 else 1
            for g in generos.separar(a.get("genero")):
                g = g.strip()
                if g:
                    genre_weight[g] += score_bonus

    # Candidatos: pendientes (o filtro de estado pedido)
    candidatos = [a for a in todos if a.get("estado_usuario") == (estado or "pendiente")]
    if not candidatos:
        candidatos = todos  # fallback a toda la lista

    if not genre_weight:
        # Sin historial: aleatorio puro
        return {"anime": random.choice(candidatos), "metodo": "aleatorio"}

    # Puntuar candidatos por coincidencia de géneros con los favoritos
    def puntuacion_candidato(anime):
        score = 0
        for g in generos.separar(anime.get("genero")):
            g = g.strip()
            if g in genre_weight:
                score += genre_weight[g]
        return score + random.uniform(0, 0.5)  # pequeño factor aleatorio para variedad

    # Tomar el top-10 ponderado y elegir aleatoriamente entre ellos
    candidatos_ordenados = sorted(candidatos, key=puntuacion_candidato, reverse=True)
    pool = candidatos_ordenados[:min(10, len(candidatos_ordenados))]
    elegido = random.choice(pool)

    top_generos = [g for g, _ in genre_weight.most_common(3)]
    return {"anime": elegido, "metodo": "inteligente", "basado_en": top_generos}


# ── Motor de decisión "¿Qué veo esta noche?" ────────────────────────────────

# Mapeo de ánimo → géneros prioritarios (se expanden al puntuar candidatos)
_MOOD_GENRES: dict[str, list[str]] = {
    "accion":    ["Action", "Adventure", "Thriller", "Mecha", "Sports"],
    "comedia":   ["Comedy", "Slice of Life", "Parody"],
    "romance":   ["Romance", "Drama", "Shoujo"],
    "terror":    ["Horror", "Thriller", "Psychological", "Mystery"],
    "drama":     ["Drama", "Psychological", "Tragedy"],
    "chill":     ["Slice of Life", "Iyashikei", "Music", "Comedy"],
    "epico":     ["Action", "Fantasy", "Sci-Fi", "Adventure", "Supernatural"],
    "llorar":    ["Drama", "Romance", "Tragedy", "Psychological"],
    "misterio":  ["Mystery", "Thriller", "Psychological", "Suspense"],
    "fantasia":  ["Fantasy", "Supernatural", "Magic", "Isekai"],
}

@app.get("/api/que-veo")
async def que_veo_esta_noche(
    animo: str = "",
    minutos: int = 0,
):
    """Motor de decisión: dado un estado de ánimo y tiempo disponible,
    devuelve UNA recomendación concreta de la biblioteca del usuario.

    Parámetros:
    - animo: accion|comedia|romance|terror|drama|chill|epico|llorar|misterio|fantasia
    - minutos: tiempo disponible (0 = sin filtro). 30 → corto, 60 → medio, 180+ → maratón
    """
    # v2.16.2: es para VER esta noche: el manga no entra.
    todos = [a for a in db.listar_animes() if (a.get("tipo") or "anime") != "manga"]
    if not todos:
        return {"anime": None, "mensaje": "Tu biblioteca está vacía"}

    # Candidatos: pendientes o viendo (no completados ni abandonados)
    candidatos = [
        a for a in todos
        if a.get("estado_usuario") in ("pendiente", "viendo", "watching", "pending")
    ]
    if not candidatos:
        return {"anime": None, "mensaje": "No tienes animes pendientes o en progreso"}

    # Filtro por duración si hay restricción de tiempo
    EP_MIN = 24
    if minutos > 0:
        filtrados = []
        for a in candidatos:
            caps_raw = str(a.get("capitulos") or "").strip()
            es_peli = "pel" in caps_raw.lower()
            nums = re.findall(r"\d+", caps_raw)
            caps_total = int(nums[0]) if nums else 0
            vistos = int(a.get("episodios_vistos") or 0)
            restantes = max(1, (caps_total - vistos) if caps_total else 12)
            # ¿Cuántos eps caben en el tiempo disponible?
            eps_posibles = max(1, minutos // EP_MIN)
            if es_peli:
                # Película: cabe si tenemos al menos 90 min
                if minutos >= 80:
                    filtrados.append(a)
            elif restantes <= eps_posibles * 2 or eps_posibles >= 1:
                # Si le quedan pocos eps y caben, o si al menos cabe 1 ep
                filtrados.append(a)
        if filtrados:
            candidatos = filtrados

    # Puntuar por ánimo
    mood_genres = set()
    animo_key = animo.strip().lower().replace("á", "a").replace("é", "e").replace("í", "i")
    if animo_key in _MOOD_GENRES:
        mood_genres = {g.lower() for g in _MOOD_GENRES[animo_key]}

    # Géneros favoritos del usuario (historial)
    genre_weight: Counter = Counter()
    for a in todos:
        if a.get("estado_usuario") in ("completado", "completed", "viendo", "watching"):
            bonus = 2 if (a.get("puntuacion") or 0) >= 8 else 1
            for g in generos.separar(a.get("genero")):
                g = g.strip()
                if g:
                    genre_weight[g] += bonus

    def _score(anime):
        s = 0.0
        gs = [g.strip() for g in generos.separar(anime.get("genero")) if g.strip()]
        # Bonus por coincidencia con el ánimo pedido
        for g in gs:
            if g.lower() in mood_genres:
                s += 5
            if g in genre_weight:
                s += genre_weight[g] * 0.3
        # Bonus por puntuación del anime (popularidad)
        punt = float(anime.get("puntuacion") or 0)
        if punt:
            s += punt * 0.5
        # Bonus ligero por estar "viendo" (ya empezaste, es más fácil retomarlo)
        if anime.get("estado_usuario") in ("viendo", "watching"):
            s += 3
        # Variedad: ruido aleatorio para no recomendar siempre lo mismo
        s += random.uniform(0, 2)
        return s

    candidatos.sort(key=_score, reverse=True)
    elegido = candidatos[0]

    # Info extra sobre la recomendación
    caps_raw = str(elegido.get("capitulos") or "").strip()
    nums = re.findall(r"\d+", caps_raw)
    caps_total = int(nums[0]) if nums else 0
    vistos = int(elegido.get("episodios_vistos") or 0)
    restantes = max(0, caps_total - vistos) if caps_total else None
    tiempo_est = (restantes * EP_MIN) if restantes else None

    return {
        "anime": elegido,
        "animo": animo_key if animo_key in _MOOD_GENRES else None,
        "animos_disponibles": list(_MOOD_GENRES.keys()),
        "episodios_restantes": restantes,
        "tiempo_estimado_min": tiempo_est,
        "razon": _generar_razon(elegido, animo_key, mood_genres, genre_weight),
    }


def _generar_razon(anime: dict, animo: str, mood_genres: set, genre_weight: Counter) -> str:
    """Genera una frase corta explicando por qué se recomienda este anime."""
    razones = []
    gs = [g.strip() for g in generos.separar(anime.get("genero")) if g.strip()]
    matched = [g for g in gs if g.lower() in mood_genres]
    if matched and animo:
        nombre_animo = {"accion": "acción", "epico": "épico", "fantasia": "fantasía",
                        "llorar": "para llorar", "chill": "relax"}.get(animo, animo)
        razones.append(f"encaja con tu mood «{nombre_animo}» ({', '.join(matched[:2])})")
    if anime.get("estado_usuario") in ("viendo", "watching"):
        vistos = int(anime.get("episodios_vistos") or 0)
        razones.append(f"ya llevas {vistos} eps")
    punt = float(anime.get("puntuacion") or 0)
    if punt >= 8:
        razones.append(f"puntuación alta ({punt})")
    fav_match = [g for g in gs if genre_weight.get(g, 0) >= 3]
    if fav_match and not matched:
        razones.append(f"te gusta {fav_match[0]}")
    return " · ".join(razones) if razones else "variedad: algo diferente"



@app.get("/api/animes")
async def listar_animes():
    return {"animes": db.listar_animes()}


@app.get("/api/animes/slim")
async def listar_animes_slim():
    """Versión ligera — solo campos del grid, sin sinopsis/notas."""
    return {"animes": db.listar_animes_slim()}


# ── Nota de IMDb (v2.16.1, ver imdb.py) ──────────────────────────────────────
_imdb_memo: dict = {"clave": None, "notas": {}}


def _idmal_de(anilist_id: int) -> int:
    """id de MyAnimeList de un anime de AniList (guardado para no repetir)."""
    if not anilist_id:
        return 0
    try:
        guardado = json.loads(db.get_config("anilist_idmal") or "{}")
    except ValueError:
        guardado = {}
    if str(anilist_id) in guardado:
        return int(guardado[str(anilist_id)] or 0)
    try:
        from scrapers.anilist import _post as _anilist_post
        m = (_anilist_post("query($id:Int){Media(id:$id){idMal}}", {"id": int(anilist_id)}, timeout=6)
             .get("Media") or {})
    except Exception:  # noqa: BLE001
        return 0
    guardado[str(anilist_id)] = m.get("idMal") or 0
    db.set_config("anilist_idmal", json.dumps(guardado))
    return int(guardado[str(anilist_id)])


def _con_imdb(datos: dict) -> dict:
    """Añade la nota de IMDb a un resultado de búsqueda (si la hay)."""
    import imdb
    d = dict(datos)
    info = imdb.cargar(APP_DIR)
    if info.get("notas"):
        aid = int(d.get("anilist_id") or 0)
        n = imdb.nota(info, aid) or (imdb.nota(info, 0, _idmal_de(aid)) if aid else None)
        if n:
            d["imdb"] = n[0]
    return d


@app.get("/api/imdb/biblioteca")
async def imdb_biblioteca():
    """{nombre: nota de IMDb} de tu lista (las temporadas sin ficha propia
    llevan la de su saga). Se recalcula solo si la lista o las notas cambian."""
    import imdb
    datos = imdb.cargar(APP_DIR)
    txt_mal = db.get_config("anilist_idmal") or "{}"
    clave = (db._cache_gen, datos.get("ts"), _relaciones_version, len(txt_mal))
    if _imdb_memo["clave"] != clave:
        try:
            id_mal = json.loads(txt_mal)
        except ValueError:
            id_mal = {}
        fq = (await listar_franquicias())["franquicias"]
        _imdb_memo.update(clave=clave, notas=imdb.notas_biblioteca(datos, db.listar_animes_slim(), fq, id_mal))
    # pendiente: toca descargarlas (al arrancar, o el formato cambió); la
    # página vuelve a preguntar hasta que lleguen.
    return {"notas": _imdb_memo["notas"], "actualizado": datos.get("ts") or 0,
            "pendiente": imdb.caducado(APP_DIR)}


_imdb_started = False


def _start_imdb_once():
    """Una vez por semana: notas de IMDb y enlaces de Wikidata (en segundo
    plano: si no hay internet, la app sigue igual, sin las notas)."""
    global _imdb_started
    if _imdb_started or _sin_hilos_de_fondo():
        return
    _imdb_started = True

    def _run():
        import imdb
        _time.sleep(15 if imdb.caducado(APP_DIR) else 90)
        try:
            if imdb.caducado(APP_DIR):
                imdb.actualizar(APP_DIR)
        except Exception as e:  # noqa: BLE001
            _sync_log.warning("IMDb: %s", e)
        # id de MyAnimeList de lo que tienes (Wikidata enlaza más animes por él)
        try:
            from scrapers.anilist import _post as _anilist_post
            guardado = json.loads(db.get_config("anilist_idmal") or "{}")
            faltan = sorted({int(a["anilist_id"]) for a in db.listar_animes_slim()
                             if a.get("anilist_id") and str(a["anilist_id"]) not in guardado
                             and (a.get("tipo") or "anime") != "manga"})
            for i in range(0, len(faltan), 50):
                d = _anilist_post("query($ids:[Int]){Page(perPage:50){media(id_in:$ids){id idMal}}}",
                                  {"ids": faltan[i:i + 50]})
                for m in ((d.get("Page") or {}).get("media") or []):
                    guardado[str(m["id"])] = m.get("idMal") or 0
                _time.sleep(2.5)
            if faltan:
                db.set_config("anilist_idmal", json.dumps(guardado))
                _imdb_memo["clave"] = None
        except Exception as e:  # noqa: BLE001
            _sync_log.warning("IMDb (idMal): %s", e)

    threading.Thread(target=_run, daemon=True, name="imdb").start()


# Cache de franquicias — se invalida automáticamente con listar_animes_slim()
# y cuando llegan relaciones nuevas de AniList.
_franquicias_cache: list | None = None
_franquicias_version: tuple = ()
_relaciones_cache: dict | None = None
_relaciones_version = 0


def _relaciones_guardadas() -> dict:
    """{anilist_id (str): [ids de la misma saga]} guardado en config."""
    global _relaciones_cache
    if _relaciones_cache is None:
        from scrapers.anilist import RELACIONES_VERSION
        try:
            if (db.get_config("anilist_relaciones_v") or "1") != RELACIONES_VERSION:
                # Guardadas con otro conjunto de relaciones: se vuelven a pedir
                # (el hilo de fondo lo hace al arrancar, en lotes de 50).
                db.set_config("anilist_relaciones", "{}")
                db.set_config("anilist_relaciones_v", RELACIONES_VERSION)
            _relaciones_cache = json.loads(db.get_config("anilist_relaciones") or "{}")
            if not isinstance(_relaciones_cache, dict):
                _relaciones_cache = {}
        except Exception:
            _relaciones_cache = {}
    return _relaciones_cache


def _guardar_relaciones(nuevas: dict) -> None:
    global _relaciones_cache, _relaciones_version
    rel = dict(_relaciones_guardadas())
    rel.update({str(k): [int(x) for x in v] for k, v in nuevas.items()})
    db.set_config("anilist_relaciones", json.dumps(rel, separators=(",", ":")))
    _relaciones_cache = rel
    _relaciones_version += 1


def _actualizar_relaciones(animes: list[dict], anilist_mod=None, sleep=None) -> int:
    """Pide a AniList las relaciones (secuelas, precuelas…) de los animes que
    aún no las tienen guardadas, en lotes de 50. Así se agrupan solas sagas
    cuyos títulos no se parecen ("Bunny Girl Senpai" / "Santa Claus")."""
    if anilist_mod is None:
        from scrapers import anilist as anilist_mod
    sleep = sleep or _time.sleep
    hechas = _relaciones_guardadas()
    ids = sorted({int(a.get("anilist_id") or 0) for a in animes
                  if (a.get("tipo") or "anime") == "anime"} - {0}
                 - {int(k) for k in hechas if str(k).isdigit()})
    nuevas = 0
    for i in range(0, len(ids), 50):
        lote = ids[i:i + 50]
        res = anilist_mod.relaciones_por_ids(lote)
        if not res:
            break                      # AniList no responde: otro día
        # Los que no vengan se guardan vacíos para no pedirlos en cada arranque.
        _guardar_relaciones({k: res.get(k, []) for k in lote})
        nuevas += len(lote)
        _al_mod.esperar_cupo(1, sleep)
    return nuevas



# ── v2.18.32: sagas completas (sagas.py) y temporadas nuevas automáticas ─────
_SAGAS_CADA = 20 * 3600


def _sagas_guardadas() -> dict:
    try:
        d = json.loads(db.get_config("sagas_v1") or "{}")
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _raiz_de_saga_fn():
    """Función anime → raíz de su saga (o None), para agrupar_franquicias."""
    d = _sagas_guardadas()
    ids, nombres = d.get("ids") or {}, d.get("nombres") or {}
    if not ids and not nombres:
        return None

    def raiz(a):
        aid = int(a.get("anilist_id") or 0)
        if aid and str(aid) in ids:
            return ids[str(aid)]
        return nombres.get(db.clave_nombre(a.get("nombre") or ""))
    return raiz


def _actualizar_sagas(forzar: bool = False) -> bool:
    """Recalcula a qué saga pertenece cada anime (una vez al día, o antes si hay
    animes nuevos). Los que no tienen ID de AniList se buscan por su nombre."""
    global _relaciones_version
    import sagas
    from scrapers import anilist as anilist_mod
    d = _sagas_guardadas()
    animes = [a for a in db.listar_animes_slim() if (a.get("tipo") or "anime") == "anime"]
    aids = {int(a.get("anilist_id") or 0) for a in animes} - {0}
    sin_id = [a for a in animes if not int(a.get("anilist_id") or 0)]
    hechos = {int(k) for k in (d.get("ids") or {})}
    reciente = d.get("t", 0) > _time.time() - _SAGAS_CADA
    if not forzar and reciente and aids <= hechos and all(db.clave_nombre(a["nombre"]) in (d.get("intentados") or [])
                                                          for a in sin_id):
        return False
    if forzar or not reciente:
        ids = sagas.calcular(aids, anilist_mod._post, esperar=lambda: _al_mod.esperar_cupo(1))
        if not ids:
            return False                 # AniList no responde: se queda lo de antes
    else:
        ids = {int(k): v for k, v in (d.get("ids") or {}).items()}
        nuevos = aids - hechos
        if nuevos:
            # Los nuevos se recalculan con todo lo que tienes para enlazarlos bien.
            ids = sagas.calcular(aids, anilist_mod._post, esperar=lambda: _al_mod.esperar_cupo(1)) or ids
    nombres = dict(d.get("nombres") or {}) if reciente and not forzar else {}
    intentados = list(d.get("intentados") or []) if reciente and not forzar else []
    for a in sin_id:
        k = db.clave_nombre(a["nombre"])
        if k in nombres or k in intentados:
            continue
        intentados.append(k)
        try:
            ents = anilist_mod.franquicia(a["nombre"])
        except Exception:
            ents = []
        if not ents or not saga_casa_con(a["nombre"], ents):
            continue
        raices = [ids[int(e["anilist_id"])] for e in ents if int(e.get("anilist_id") or 0) in ids]
        nombres[k] = raices[0] if raices else min(int(e["anilist_id"]) for e in ents if e.get("anilist_id"))
    db.set_config("sagas_v1", json.dumps({"t": _time.time(), "ids": {str(k): v for k, v in ids.items()},
                                          "nombres": nombres, "intentados": intentados[-500:]},
                                         separators=(",", ":")))
    _relaciones_version += 1             # las cajas se recalculan
    return True


def _temporadas_auto_on() -> bool:
    return (db.get_config("temporadas_auto") or "1") != "0"


def _anadir_temporadas_nuevas() -> list[str]:
    """Las temporadas nuevas de lo que ves o has visto entran solas en tu lista
    (como «Para ver») y van a la caja de su saga. Si quitas una, no vuelve."""
    if not _temporadas_auto_on() or "anilist" not in SCRAPERS:
        return []
    try:
        hechas = set(json.loads(db.get_config("temporadas_auto_hechas") or "[]"))
    except Exception:
        hechas = set()
    try:
        items = _calcular_secuelas()
    except Exception:
        return []
    nuevas = [x for x in items if x.get("anilist_id") and x["anilist_id"] not in hechas]
    if not nuevas:
        return []
    fichas = SCRAPERS["anilist"].buscar_por_ids([x["anilist_id"] for x in nuevas]) or {}
    anadidas = []
    for x in nuevas:
        hechas.add(x["anilist_id"])
        f = fichas.get(x["anilist_id"]) if isinstance(fichas, dict) else None
        if not f:
            continue
        ok, _msg = db.guardar_anime(f.__dict__.copy())
        if ok:
            anadidas.append(f.nombre)
    db.set_config("temporadas_auto_hechas", json.dumps(sorted(hechas)))
    if anadidas:
        try:
            db.set_config("temporadas_auto_ultimas", json.dumps({"t": _time.time(), "nombres": anadidas},
                                                                ensure_ascii=False))
        except Exception:
            pass
        _sync_log.info("Temporadas nuevas añadidas solas: %s", ", ".join(anadidas))
    return anadidas


class TemporadasAutoRequest(BaseModel):
    activa: bool


@app.get("/api/temporadas-auto")
def temporadas_auto_estado():
    try:
        ult = json.loads(db.get_config("temporadas_auto_ultimas") or "{}")
    except ValueError:
        ult = {}
    reciente = ult if ult.get("t", 0) > _time.time() - 7 * 86400 else {}
    return {"activa": _temporadas_auto_on(), "ultimas": reciente.get("nombres") or []}


@app.post("/api/temporadas-auto")
def temporadas_auto_poner(req: TemporadasAutoRequest):
    db.set_config("temporadas_auto", "1" if req.activa else "0")
    return temporadas_auto_estado()


@app.post("/api/media/reparar")
async def media_reparar():
    """v2.18.34: pasa a Anime lo que es anime en «Series y pelis» y completa las
    fichas sin portada. Antes guarda una copia de la base de datos."""
    import reparar_media
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(executor, reparar_media.reparar)


@app.get("/api/media/reparada")
def media_reparada():
    try:
        return json.loads(db.get_config("media_reparada_ultima") or "{}")
    except ValueError:
        return {}


def _ciclo_sagas() -> None:
    try:
        import reparar_media
        reparar_media.reparar()          # v2.18.34: anime fuera de «Series y pelis», portadas
    except Exception as e:  # noqa: BLE001
        _sync_log.warning("reparar series y pelis: %s", e)
    try:
        cambio = _actualizar_sagas()
    except Exception as e:  # noqa: BLE001
        _sync_log.warning("sagas: %s", e)
        cambio = False
    if cambio:
        try:
            if _anadir_temporadas_nuevas():
                _actualizar_sagas()      # enlaza lo recién añadido
        except Exception as e:  # noqa: BLE001
            _sync_log.warning("temporadas nuevas: %s", e)


@app.get("/api/franquicias")
async def listar_franquicias():
    global _franquicias_cache, _franquicias_version
    import franquicias as fq_mod
    # Versión = generación de la caché de la biblioteca (sube con cada cambio).
    # Antes era id(lista): Python reutiliza los id de listas liberadas, así que
    # una lista nueva podía "parecer" la vieja y las cajas no se actualizaban.
    # Se lee ANTES de listar: si algo cambia en medio, la siguiente vez recalcula.
    v = (db._cache_gen, _relaciones_version)
    animes = db.listar_animes_slim()
    if _franquicias_cache is None or v != _franquicias_version:
        import sagas as sagas_mod
        rel = dict(_relaciones_guardadas())
        extra = sagas_mod.relaciones_extra((_sagas_guardadas().get("ids") or {}),
                                           [a.get("anilist_id") for a in animes])
        for k, v2 in extra.items():
            rel[k] = sorted(set(rel.get(k) or []) | set(v2))
        _franquicias_cache = fq_mod.agrupar_franquicias(animes, rel, raiz_de=_raiz_de_saga_fn())
        _franquicias_version = v
    return {"franquicias": _franquicias_cache}


@app.post("/api/grupos")
async def asignar_grupo(req: GrupoRequest):
    """v2.13: el usuario crea, renombra o deshace grupos (cajas de franquicia).
    grupo="" vuelve al agrupado automático; "-" deja los animes siempre sueltos."""
    grupo = (req.grupo or "").strip()
    if not req.nombres or len(req.nombres) > 2000:
        raise HTTPException(422, "Elige entre 1 y 2000 animes.")
    cambiados = db.asignar_grupo(req.nombres, grupo)
    return {"ok": True, "cambiados": cambiados, "grupo": grupo}


@app.post("/api/buscar/franquicia")
async def buscar_franquicia(req: BuscarRequest):
    """v2.13: toda la saga (temporadas, películas, OVAs) del anime buscado,
    sacada de las relaciones de AniList, con lo que ya está en la lista marcado."""
    import franquicias as fq_mod
    from scrapers import anilist as anilist_mod
    q = (req.nombre or "").strip()
    if len(q) < 2 or _detect_url(q):
        return {"ok": False, "entradas": []}
    aid = int(getattr(req, "anilist_id", 0) or 0)
    ck = f"franquicia:{aid}:{q.lower()}"
    resp = _cache_get(ck)
    if not resp:
        loop = asyncio.get_running_loop()
        fuente = "anilist"
        try:
            entradas = await asyncio.wait_for(
                loop.run_in_executor(executor, lambda: (anilist_mod.franquicia(q, desde_id=aid) if aid
                                                               else anilist_mod.franquicia(q))), timeout=25)
        except Exception:
            entradas = []
        if not entradas:
            # AniList caído o sin resultados (en oct. 2026 su API estuvo cortada
            # días): las relaciones de Kitsu dan lo mismo.
            from scrapers import kitsu as kitsu_mod
            fuente = "kitsu"
            try:
                entradas = await asyncio.wait_for(
                    loop.run_in_executor(executor, kitsu_mod.franquicia, q), timeout=25)
            except Exception:
                entradas = []
        if not entradas or (not aid and not saga_casa_con(q, entradas)):
            return {"ok": False, "entradas": []}
        raiz = next((e for e in entradas if e["raiz"]), entradas[0])
        series = [e for e in entradas if e["formato"] in ("TV", "TV_SHORT", "ONA")]
        nombre = fq_mod.nombre_comun([fq_mod._base_name(e["nombre"]) for e in (series or entradas)])
        # Sin principio común («Naruto», «Naruto: Shippuuden», «Boruto»), el
        # más corto salía de nombre («BORUTO» al buscar naruto): manda la raíz.
        if not nombre or nombre.casefold() not in raiz["nombre"].casefold():
            nombre = fq_mod._base_name(raiz["nombre"]) or raiz["nombre"]
        resp = {"ok": True, "nombre": nombre or raiz["nombre"], "fuente": fuente,
                "entradas": entradas}
        _cache_set(ck, resp)
    # "En tu lista" se calcula siempre (la caché no debe quedarse vieja).
    animes = db.listar_animes_slim()
    ids = {int(a.get("anilist_id") or 0) for a in animes}
    claves = {db.clave_nombre(a.get("nombre", "")) for a in animes}
    def _ya(e):
        if e.get("anilist_id") and e["anilist_id"] in ids:
            return True
        return any(db.clave_nombre(t) in claves for t in [e["nombre"], *(e.get("titulos") or [])])
    entradas = [dict(e, en_lista=_ya(e)) for e in resp["entradas"]]
    return dict(resp, entradas=entradas, resumen=resumen_saga(entradas))


class OrdenRequest(BaseModel):
    nombre: str = Field(..., min_length=1, max_length=300)
    tipo: str = "anime"             # v2.18.32: "manga" = «¿En qué orden lo leo?»
    anilist_id: int = 0             # si ya está en tu lista: la saga se saca desde él (fiable)


def _saga_para_orden(nombre: str, tipo: str, anilist_id: int) -> list[dict]:
    """Entradas de la saga para «¿En qué orden…?». Desde el ID si se sabe; si
    no, por nombre (con los recortes de coletillas de anilist.franquicia)."""
    from scrapers import anilist as anilist_mod
    ck = f"orden:{tipo}:{anilist_id}:{nombre.lower()}"
    hit = _cache_get(ck)
    if hit is not None:
        return hit
    entradas = anilist_mod.franquicia(nombre, tipo="MANGA" if tipo == "manga" else "ANIME",
                                      desde_id=anilist_id or None)
    if entradas and not anilist_id and not saga_casa_con(nombre, entradas):
        entradas = []
    if entradas:
        _cache_set(ck, entradas)
    return entradas


@app.post("/api/orden")
async def orden_visionado_api(req: OrdenRequest):
    """v2.18.30: «¿En qué orden lo veo?»: la saga entera en orden, qué es
    imprescindible y qué opcional, y por dónde vas tú."""
    import franquicias as fq_mod
    import orden_visionado as ov
    tipo = "manga" if (req.tipo or "").lower() == "manga" else "anime"
    loop = asyncio.get_running_loop()
    try:
        entradas = await asyncio.wait_for(
            loop.run_in_executor(executor, _saga_para_orden, req.nombre.strip(), tipo, int(req.anilist_id or 0)),
            timeout=30)
    except Exception:
        entradas = []
    if not entradas and tipo == "anime":
        d = await buscar_franquicia(BuscarRequest(nombre=req.nombre))    # Kitsu de respaldo
        entradas = d.get("entradas") if d.get("ok") else []
    if not entradas:
        return {"ok": False, "pasos": []}
    raiz = next((e for e in entradas if e.get("raiz")), entradas[0])
    principales = [e for e in entradas if e.get("formato") in (("MANGA",) if tipo == "manga" else _FORMATOS_SERIE)]
    nombre_saga = fq_mod.nombre_comun([fq_mod._base_name(e["nombre"]) for e in (principales or entradas)])
    if not nombre_saga or nombre_saga.casefold() not in raiz["nombre"].casefold():
        nombre_saga = fq_mod._base_name(raiz["nombre"]) or raiz["nombre"]
    d = {"nombre": nombre_saga, "entradas": entradas}
    animes = [a for a in db.listar_animes_slim() if ((a.get("tipo") or "anime") == "manga") == (tipo == "manga")]
    por_id = {int(a.get("anilist_id") or 0): a for a in animes if a.get("anilist_id")}
    por_clave = {db.clave_nombre(a.get("nombre", "")): a for a in animes}

    def _mio(e):
        a = por_id.get(int(e.get("anilist_id") or 0))
        if not a:
            a = next((por_clave[k] for k in (db.clave_nombre(t) for t in [e["nombre"], *(e.get("titulos") or [])])
                      if k in por_clave), None)
        return a

    pasos = []
    for p in ov.ordenar(d["entradas"], tipo):
        a = _mio(p)
        pasos.append({k: p.get(k) for k in ("anilist_id", "nombre", "formato", "capitulos", "imagen", "anio",
                                            "estado_anime", "tipo", "motivo", "tras", "minutos", "url")}
                     | {"anio": p.get("anio") or None,
                        "mio": ({"nombre": a["nombre"], "estado": a.get("estado_usuario") or "pendiente",
                                 "vistos": int(a.get("episodios_vistos") or 0)} if a else None)})
    # Por dónde vas: lo primero de la historia principal que no has terminado.
    sig = next((i for i, p in enumerate(pasos) if p["tipo"] == "principal"
                and not (p["mio"] and p["mio"]["estado"] == "completado")), None)
    return {"ok": True, "nombre": d["nombre"], "tipo": tipo, "pasos": pasos, "siguiente": sig,
            "resumen": ov.resumen(pasos)}


def saga_casa_con(q: str, entradas: list[dict]) -> bool:
    """¿La saga tiene algo que ver con lo buscado? Kitsu devuelve lo más popular
    aunque la búsqueda sea basura ("%%%<>" → Attack on Titan). Basta con que una
    palabra de la búsqueda (3+ letras) se parezca a una de algún título; se
    toleran erratas ("atack on titans")."""
    import difflib
    palabras = [w for w in re.findall(r"\w+", q.casefold()) if len(w) >= 3]
    if not palabras:
        return bool(re.search(r"\w", q))       # "K-On", "86": no hay con qué comparar
    titulos = set()
    for e in entradas:
        for t in [e.get("nombre", ""), *(e.get("titulos") or [])]:
            ws = re.findall(r"\w+", str(t).casefold())
            titulos.update(w for w in ws if len(w) >= 2)
            titulos.add("".join(w[0] for w in ws))      # siglas: "aot", "snk"
    aciertos = sum(1 for p in palabras
                   if p in titulos or difflib.get_close_matches(p, titulos, n=1, cutoff=0.75))
    # v2.18.6: con títulos largos no basta una palabra suelta («saki» dentro de
    # «Tenkou-saki no Seiso…» casaba con la saga de «Saki»).
    hacen_falta = 1 if len(palabras) < 4 else max(2, -(-len(palabras) * 3 // 10))
    return aciertos >= hacen_falta


_FORMATOS_SERIE = ("TV", "TV_SHORT", "ONA")
_MIN_EPISODIO, _MIN_PELICULA = 24, 110


def resumen_saga(entradas: list[dict]) -> dict:
    """Cuántas temporadas, episodios y horas tiene una saga. Numera las
    temporadas (series por orden de estreno) en cada entrada: `temporada`."""
    def _eps(e):
        m = re.match(r"\s*(\d+)", str(e.get("capitulos") or ""))
        return int(m.group(1)) if m else 0

    temporadas = peliculas = extras = episodios = minutos = 0
    incompleto = False
    for e in entradas:
        f = e.get("formato") or ""
        n = _eps(e)
        if f in _FORMATOS_SERIE:
            temporadas += 1
            e["temporada"] = temporadas
            episodios += n
            minutos += n * _MIN_EPISODIO
            # "?" o "12+" (en emisión): el total no es definitivo
            incompleto |= not n or "+" in str(e.get("capitulos"))
        elif f == "MOVIE":
            peliculas += 1
            minutos += _MIN_PELICULA
        else:
            extras += 1
            minutos += n * _MIN_EPISODIO
    tienes = sum(1 for e in entradas if e.get("en_lista"))
    return {"temporadas": temporadas, "episodios": episodios, "peliculas": peliculas,
            "extras": extras, "horas": round(minutos / 60), "incompleto": incompleto,
            "tienes": tienes, "faltan": len(entradas) - tienes}


# ── Detección de URLs de fuentes conocidas ────────────────────────────────────
# Permite pegar la URL del anime en el buscador y resolver directamente la
# fuente correcta, sin búsqueda fuzzy. Devolvemos (fuente, query) o None.
_URL_PATTERNS = [
    # AniList: https://anilist.co/anime/1234/Slug — usamos el ID para query exacta
    (re.compile(r"https?://(?:www\.)?anilist\.co/anime/(\d+)"),       "anilist_id",   "anilist"),
    # MAL: https://myanimelist.net/anime/1234/Slug — buscamos por ID via Jikan
    (re.compile(r"https?://(?:www\.)?myanimelist\.net/anime/(\d+)"),  "mal_id",       "jikan"),
    # Jikan directo
    (re.compile(r"https?://(?:www\.)?api\.jikan\.moe/v4/anime/(\d+)"),"mal_id",       "jikan"),
    # Kitsu
    (re.compile(r"https?://(?:www\.)?kitsu\.(?:io|app)/anime/([\w-]+)"), "slug",      "kitsu"),
    # AnimePlanet
    (re.compile(r"https?://(?:www\.)?anime-planet\.com/anime/([\w-]+)"), "slug",      "animeplanet"),
    # AnimeFLV
    (re.compile(r"https?://(?:www\d*\.)?animeflv\.net/anime/([\w-]+)"),  "slug",      "animeflv"),
    # AnimeAV1
    (re.compile(r"https?://(?:www\.)?animeav1\.com/[^/]*/([\w-]+)"),     "slug",      "animeav1"),
    # v2.18.29: AnimeFenix (ww1.animefenix.vip/<anime>-<código> o /ver/<anime>-<ep>-<código>)
    (re.compile(r"https?://(?:[\w-]+\.)?animefenix\.(?:vip|tv)/ver/([\w-]+)-\d{1,5}-[A-Za-z0-9]{3,6}/?(?:[?#]|$)"),
                                                                        "slug",      "animefenix"),
    (re.compile(r"https?://(?:[\w-]+\.)?animefenix\.(?:vip|tv)/(?!ver/)([\w-]+)-[A-Za-z0-9]{3,6}/?(?:[?#]|$)"),
                                                                        "slug",      "animefenix"),
    # Crunchyroll: el slug a veces va precedido de /series/<id>/<slug>
    (re.compile(r"https?://(?:www\.)?crunchyroll\.com/[\w-]+(?:/series)?/[\w-]+/?([\w-]*)"),
                                                                        "slug",      "crunchyroll"),
]

def _detect_url(s: str) -> Optional[tuple[str, str, str]]:
    """Si `s` es una URL conocida, devuelve (fuente, tipo, valor). Si no, None."""
    if not s or "://" not in s:
        return None
    for pat, tipo, fuente in _URL_PATTERNS:
        m = pat.search(s.strip())
        if m:
            return fuente, tipo, m.group(1)
    return None


def _buscar_por_anilist_id(anime_id: int) -> Optional[AnimeData]:
    """Lookup directo en AniList por ID (añadir pegando una URL de AniList).

    Usa el mismo parser que el resto (scrapers.anilist): antes esta consulta
    propia no pedía nextAiringEpisode (One Piece entraba con "?" episodios) y
    no devolvía el anilist_id, justo el dato que ya teníamos."""
    anilist = SCRAPERS.get("anilist")
    if not anilist or not hasattr(anilist, "buscar_por_ids"):
        return None
    return anilist.buscar_por_ids([int(anime_id)]).get(int(anime_id))


def _buscar_por_mal_id(mal_id: int) -> Optional[AnimeData]:
    """Lookup directo en Jikan por ID."""
    try:
        resp = requests.get(
            f"https://api.jikan.moe/v4/anime/{mal_id}",
            headers={"User-Agent": f"AnimeTracker/{VERSION}", "Accept-Encoding": "identity"},
            timeout=10,
        )
        if not resp.ok:
            return None
        a = resp.json().get("data") or {}
        if not a or adulto.es_adulto(a):
            return None
        eps = a.get("episodes") or 0
        atype = (a.get("type") or "").upper()
        if atype == "MOVIE":
            caps: int | str = "película"
        elif eps > 0:
            caps = int(eps)
        else:
            caps = "?"
        st_map = {"Finished Airing":"Finalizado","Currently Airing":"En emisión","Not yet aired":"Próximamente"}
        return AnimeData(
            nombre=a.get("title_english") or a.get("title") or f"#{mal_id}",
            capitulos=caps,
            imagen=(a.get("images") or {}).get("jpg", {}).get("large_image_url", ""),
            genero=[g["name"] for g in (a.get("genres") or []) if g.get("name")],
            sinopsis=(a.get("synopsis") or "")[:500],
            fuente="jikan",
            estado_anime=st_map.get(a.get("status",""), "Desconocido"),
        )
    except Exception:
        return None


async def _resolver_desde_url(url: str) -> tuple[Optional[AnimeData], str]:
    """Si la entrada es una URL conocida, busca por ID/slug directo en su fuente."""
    info = _detect_url(url)
    if not info:
        return None, ""
    fuente, tipo, valor = info
    loop = asyncio.get_running_loop()
    if tipo == "anilist_id":
        r = await loop.run_in_executor(executor, _buscar_por_anilist_id, int(valor))
        return r, "anilist"
    if tipo == "mal_id":
        r = await loop.run_in_executor(executor, _buscar_por_mal_id, int(valor))
        return r, "jikan"
    if tipo == "slug" and fuente == "animefenix":
        # AnimeFenix no tiene ficha propia que leer: el nombre de la dirección
        # («tantei-wa-mou-shindeiru-season-2») se busca en AniList.
        al = SCRAPERS.get("anilist")
        if al:
            r = await loop.run_in_executor(executor, al.buscar, valor.replace("-", " "))
            return r, "anilist"
        return None, fuente
    if tipo == "slug":
        # Para slugs, pasamos a la búsqueda del scraper específico — son tolerantes a slugs
        scraper = SCRAPERS.get(fuente)
        if scraper and hasattr(scraper, "buscar_por_slug"):
            r = await loop.run_in_executor(executor, scraper.buscar_por_slug, valor)
            return r, fuente
        if scraper:
            r = await loop.run_in_executor(executor, scraper.buscar, valor.replace("-", " "))
            return r, fuente
    return None, fuente


# Fuentes con API estructurada: no dependen del HTML de una web, así que son
# las que usamos para rellenar los huecos de un scraper que se haya roto.
_FUENTES_FIABLES = ("anilist", "jikan", "kitsu", "mal")


async def _rellenar_huecos(resultado, nombre: str, fuente_usada: str):
    """Si la ficha viene pobre, la completa con una fuente de API estructurada.

    Los scrapers que leen HTML (animeflv, animeplanet, animeav1) no fallan de
    forma limpia cuando la web cambia el CSS: devuelven una ficha con el nombre
    pero sin episodios, imagen, sinopsis ni géneros. Como es "verdadera", la
    búsqueda la daba por buena y el usuario acababa guardando una ficha hueca.
    Aquí se detecta y se rellena, conservando lo que la fuente original sí trajo.
    """
    from scrapers import calidad
    if not calidad.esta_incompleto(resultado):
        return resultado
    loop = asyncio.get_running_loop()
    for f in _FUENTES_FIABLES:
        if f == fuente_usada or f not in SCRAPERS:
            continue
        try:
            relleno = await loop.run_in_executor(executor, SCRAPERS[f].buscar, nombre)
        except Exception:
            relleno = None
        if relleno:
            _sync_log.info("Ficha pobre de '%s' completada con '%s' (%s)", fuente_usada, f, nombre)
            return calidad.fusionar(resultado, relleno)
    return resultado


# Plazo máximo para que el conjunto de fuentes conteste. Pasado esto, mejor un
# "no encontrado" honesto que una rueda girando indefinidamente.
_TIMEOUT_BUSQUEDA_TOTAL = 30
_TIMEOUT_BUSQUEDA_RAPIDA = 8
_TIMEOUT_BUSQUEDA_MULTI = 15


def _es_trozo(consulta: str, r) -> bool:
    """v2.18.6: ¿el resultado es solo un trozo del título buscado? Con
    «Tenkou-saki no Seiso Karen na Bishoujo ga, …» una fuente devolvía «Saki»
    (la palabra «saki» está dentro) y se añadía ese anime. Solo cuenta con
    búsquedas largas: con «Shingeki no Kyojin» → «Attack on Titan» no aplica."""
    palabras = [w for w in re.findall(r"\w+", consulta.casefold()) if len(w) >= 3]
    if len(palabras) < 4:
        return False
    kq = db.clave_nombre(consulta)
    kr = db.clave_nombre(getattr(r, "nombre", "") or "")
    return bool(kr) and kr in kq and len(kr) < 0.35 * len(kq)


async def _buscar_con_fallback(nombre: str, fuente_pref: str,
                               plazo: Optional[float] = None) -> tuple[Optional[AnimeData], str]:
    """v2: prueba la fuente preferida primero; si falla, lanza las demás en paralelo
    y se queda con la primera que devuelva resultado. Antes era serial → hasta 80s."""
    loop = asyncio.get_running_loop()
    # Un único plazo para TODA la función, fuente preferida incluida. Esta se
    # esperaba sin límite y sin try: si la fuente elegida se colgaba, la
    # búsqueda entera se colgaba con ella; y si lanzaba una excepción, subía
    # hasta el endpoint como un 500 en vez de caer al resto de fuentes.
    limite = loop.time() + (plazo or _TIMEOUT_BUSQUEDA_TOTAL)

    pref = SCRAPERS.get(fuente_pref)
    if pref:
        r = None
        try:
            r = await asyncio.wait_for(
                loop.run_in_executor(executor, pref.buscar, nombre),
                timeout=max(0.05, limite - loop.time()),
            )
        except asyncio.TimeoutError:
            _sync_log.warning("La fuente preferida %r no respondió a tiempo", fuente_pref)
        except Exception as e:
            _sync_log.warning("La fuente preferida %r falló: %s", fuente_pref, e)
        if r and not _es_trozo(nombre, r):
            return await _rellenar_huecos(r, nombre, fuente_pref), fuente_pref
        reserva = (r, fuente_pref) if r else None      # solo si nada mejor aparece
    else:
        reserva = None
    # Resto en paralelo, devolver el primero válido.
    # NB: run_in_executor devuelve un Future (no una corutina), así que se usa
    # asyncio.ensure_future —NO create_task, que exige corutina y lanzaba
    # TypeError, rompiendo el fallback cuando la fuente preferida no tenía el anime.
    fuentes = [f for f in SCRAPERS if f != fuente_pref]
    pending = {
        asyncio.ensure_future(loop.run_in_executor(executor, SCRAPERS[f].buscar, nombre)): f
        for f in fuentes
    }
    # Lo que quede del plazo se reparte entre las demás fuentes. Antes se
    # esperaba a que TODAS contestaran, sin límite: si una web se quedaba
    # colgada, "Añadir anime" giraba para siempre.
    try:
        while pending:
            restante = limite - loop.time()
            if restante <= 0:
                _sync_log.warning("Búsqueda de %r agotó el plazo; fuentes sin responder: %s",
                                  nombre, sorted(pending.values()))
                break
            done, _ = await asyncio.wait(pending.keys(), timeout=restante,
                                         return_when=asyncio.FIRST_COMPLETED)
            if not done:            # se agotó el plazo esperando
                continue            # el `restante <= 0` de arriba corta el bucle
            for task in done:
                fuente = pending.pop(task)
                try:
                    r = task.result()
                except Exception:
                    r = None
                if r and _es_trozo(nombre, r):
                    reserva = reserva or (r, fuente)
                    continue
                if r:
                    return await _rellenar_huecos(r, nombre, fuente), fuente
    finally:
        # OJO: cancelar el Future no detiene el hilo del executor, solo deja de
        # esperarlo. El hilo se libera cuando vence el timeout de su petición.
        for task in pending:
            task.cancel()
    if reserva:
        return await _rellenar_huecos(reserva[0], nombre, reserva[1]), reserva[1]
    return None, fuente_pref


@app.post("/api/buscar/multi")
async def buscar_multi(req: BuscarRequest):
    """v2.5: busca en TODAS las fuentes en paralelo y devuelve todos los
    resultados encontrados, para que el usuario elija. Si se pega una URL,
    resuelve directo (un solo resultado)."""
    loop = asyncio.get_running_loop()
    if _detect_url(req.nombre):
        resultado, fuente_usada = await _resolver_desde_url(req.nombre)
        if resultado:
            return {"ok": True, "resultados": [{"fuente": fuente_usada, "data": resultado.__dict__}]}
        return {"ok": False, "mensaje": "No se pudo resolver la URL"}

    ck = f"multi:{req.nombre.lower().strip()}"
    cached = _cache_get(ck)
    if cached:
        return cached

    # Con un plazo común: antes se esperaba a TODAS las fuentes y, con una web
    # caída (Jikan, AnimeFLV), "Todas las fuentes" tardaba más de un minuto.
    # Lo que no conteste a tiempo se queda fuera; las respuestas parciales se
    # cachean poco tiempo para volver a intentarlo pronto.
    tareas = {asyncio.ensure_future(loop.run_in_executor(executor, SCRAPERS[f].buscar, req.nombre)): f
              for f in SCRAPERS}
    done, pendientes = await asyncio.wait(tareas.keys(), timeout=_TIMEOUT_BUSQUEDA_MULTI)
    for t in pendientes:
        t.cancel()
    resultados = []
    for t, f in tareas.items():
        if t in done and not t.cancelled() and t.exception() is None and t.result():
            resultados.append({"fuente": f, "data": t.result().__dict__})
    if not resultados:
        return {"ok": False, "mensaje": "No encontrado en ninguna fuente"}
    resp = {"ok": True, "resultados": resultados}
    if pendientes:
        _sync_log.warning("Búsqueda múltiple de %r: sin respuesta de %s", req.nombre,
                          sorted(tareas[t] for t in pendientes))
        _cache_set(ck, resp, ttl=60)
    else:
        _cache_set(ck, resp)
    return resp

@app.post("/api/buscar")
async def buscar_anime(req: BuscarRequest):
    """Busca sin guardar. Usa caché 5 min para no repetir llamadas externas.

    v2.1: si se pega una URL de AniList/MAL/Kitsu/etc., resuelve directo por
    ID/slug — ni búsqueda fuzzy ni fallback en otras fuentes.
    """
    # Atajo por URL
    url_info = _detect_url(req.nombre)
    if url_info:
        ck = f"url:{req.nombre.strip().lower()}"
        cached = _cache_get(ck)
        if cached:
            return cached
        resultado, fuente_usada = await _resolver_desde_url(req.nombre)
        if not resultado:
            return {"ok": False, "mensaje": f"No se pudo resolver la URL ({url_info[0]})"}
        resp = {"ok": True, "data": await asyncio.get_running_loop().run_in_executor(executor, _con_imdb, resultado.__dict__),
                "fuente_usada": fuente_usada, "via": "url"}
        _cache_set(ck, resp)
        return resp

    ck = f"{req.fuente}:{req.nombre.lower().strip()}"
    cached = _cache_get(ck)
    if cached:
        return cached
    # v2.18.13: lo ya buscado otro día sale al momento (caché en disco, 7 días)
    import cache_busqueda
    guardado = cache_busqueda.leer(req.fuente, req.nombre)
    if guardado:
        _cache_set(ck, guardado)
        return guardado
    resultado, fuente_usada = await _buscar_con_fallback(
        req.nombre, req.fuente, _TIMEOUT_BUSQUEDA_RAPIDA if req.rapido else None)
    if not resultado:
        # Lo no encontrado con prisa no se guarda: Enter / «Ver más opciones» busca a fondo.
        return {"ok": False, "mensaje": "Anime no encontrado", "rapido": req.rapido}
    resp = {"ok": True, "data": await asyncio.get_running_loop().run_in_executor(executor, _con_imdb, resultado.__dict__),
            "fuente_usada": fuente_usada}
    _cache_set(ck, resp)
    cache_busqueda.guardar(req.fuente, req.nombre, resp)
    return resp

@app.post("/api/animes")
async def guardar_anime(req: BuscarRequest):
    """Busca y guarda directamente. Acepta URL o nombre."""
    loop = asyncio.get_running_loop()
    # v2.1: si es URL, resolver directo
    if _detect_url(req.nombre):
        resultado, fuente_usada = await _resolver_desde_url(req.nombre)
    else:
        resultado, fuente_usada = await _buscar_con_fallback(req.nombre, req.fuente)
    if not resultado:
        raise HTTPException(404, "Anime no encontrado")

    data = resultado.__dict__.copy()
    # Completar con AniList si falta imagen/episodios, si la portada viene de un
    # host poco fiable (anime-planet/animeflv) o si no hay anilist_id (lo
    # necesitan las notificaciones y el enriquecimiento por lotes).
    need_eps, need_img = _enrich_needs(data)
    needs_enrichment = need_eps or need_img or not data.get("anilist_id")
    if needs_enrichment and fuente_usada != "anilist" and "anilist" in SCRAPERS:
        try:
            alt = await asyncio.wait_for(
                loop.run_in_executor(executor, SCRAPERS["anilist"].buscar, data.get("nombre", req.nombre)),
                timeout=10,
            )
            if alt:
                data.update(_enrich_cambios(data, alt, need_eps, need_img))
        except Exception:
            pass
    elif not data.get("imagen"):
        fallback_img = await loop.run_in_executor(executor, _find_anime_image, req.nombre)
        if fallback_img:
            data["imagen"] = fallback_img

    if not (data.get("nombre") or "").strip():
        raise HTTPException(400, "El anime no tiene nombre válido")
    if req.grupo and req.grupo.strip():
        data["grupo"] = req.grupo.strip()
    ok, msg = db.guardar_anime(data)
    if not ok:
        raise HTTPException(409 if msg == "duplicado" else 500, msg)

    # Sync automático a Sheets en background

    saved = db.obtener_anime(data.get("nombre","")) or data
    saved["fuente_usada"] = fuente_usada
    return {"ok": True, "data": saved}


# ── Manga ────────────────────────────────────────────────────────────────────

@app.post("/api/buscar/manga")
async def buscar_manga(req: BuscarRequest):
    """Busca manga en AniList."""
    ck = f"manga:{req.nombre.lower().strip()}"
    cached = _cache_get(ck)
    if cached:
        return cached
    loop = asyncio.get_running_loop()
    anilist = SCRAPERS.get("anilist")
    if not anilist:
        return {"ok": False, "mensaje": "Fuente AniList no disponible"}
    try:
        r = await asyncio.wait_for(
            loop.run_in_executor(executor, anilist.buscar_manga, req.nombre),
            timeout=15,
        )
    except (asyncio.TimeoutError, Exception):
        r = None
    if not r:
        return {"ok": False, "mensaje": "Manga no encontrado"}
    resp = {"ok": True, "data": r.__dict__, "fuente_usada": "anilist"}
    _cache_set(ck, resp)
    return resp


@app.post("/api/buscar/manga/multi")
async def buscar_manga_multi(req: BuscarRequest):
    """Busca manga en AniList — múltiples resultados."""
    ck = f"manga_multi:{req.nombre.lower().strip()}"
    cached = _cache_get(ck)
    if cached:
        return cached
    loop = asyncio.get_running_loop()
    anilist = SCRAPERS.get("anilist")
    if not anilist:
        return {"ok": False, "mensaje": "Fuente AniList no disponible"}
    try:
        r = await asyncio.wait_for(
            loop.run_in_executor(executor, anilist.buscar_manga, req.nombre),
            timeout=15,
        )
    except (asyncio.TimeoutError, Exception):
        r = None
    if not r:
        return {"ok": False, "mensaje": "Manga no encontrado"}
    resp = {"ok": True, "resultados": [{"fuente": "anilist", "data": r.__dict__}]}
    _cache_set(ck, resp)
    return resp


@app.post("/api/manga")
async def guardar_manga(req: BuscarRequest):
    """Busca manga en AniList y lo guarda."""
    loop = asyncio.get_running_loop()
    anilist = SCRAPERS.get("anilist")
    if not anilist:
        raise HTTPException(500, "Fuente AniList no disponible")
    try:
        resultado = await asyncio.wait_for(
            loop.run_in_executor(executor, anilist.buscar_manga, req.nombre),
            timeout=15,
        )
    except (asyncio.TimeoutError, Exception):
        resultado = None
    if not resultado:
        raise HTTPException(404, "Manga no encontrado")
    data = resultado.__dict__.copy()
    data["tipo"] = "manga"
    if not (data.get("nombre") or "").strip():
        raise HTTPException(400, "El manga no tiene nombre válido")
    ok, msg = db.guardar_anime(data)
    if not ok:
        raise HTTPException(409 if msg == "duplicado" else 500, msg)
    saved = db.obtener_anime(data.get("nombre","")) or data
    saved["fuente_usada"] = "anilist"
    return {"ok": True, "data": saved}


# NOTA: las rutas catch-all PATCH/DELETE de /api/animes/{nombre:path} se registran
# MÁS ABAJO (tras las subrutas /nota, /tags/{tag}, etc.). Si se registraran aquí
# —antes que las subrutas— el conversor :path se tragaría rutas como ".../nota" o
# ".../tags/x" (nombre="X/nota") y las rompería. Ver el final de la sección animes.

@app.post("/api/animes/restore")
async def restaurar_anime(data: dict):
    """Re-inserta un anime EXACTAMENTE como estaba (para 'Deshacer' tras borrar).
    A diferencia de POST /api/animes, NO re-consulta la fuente: restaura el
    registro completo recibido (capítulos, imagen, progreso, listas...) sin red,
    así el undo es instantáneo, fiel y funciona sin conexión."""
    if isinstance(data.get("anime"), dict):
        # Copia completa que devolvió DELETE (fila + historial + episodios + etiquetas)
        ok, msg = db.restaurar_copia(data)
        data = data["anime"]
    elif not isinstance(data.get("nombre"), str) or not data["nombre"].strip():
        raise HTTPException(400, "Falta el nombre")
    else:
        # Formato antiguo: solo la fila. genero puede venir como lista o string.
        ok, msg = db.guardar_anime(data)
    if not ok:
        raise HTTPException({"duplicado": 409, "nombre vacío": 400}.get(msg, 500), msg)
    return {"ok": True}

# ── Sync ──────────────────────────────────────────────────────────────────────

@app.post("/api/sync")
def sync_sheets(req: SyncRequest):
    sid = req.spreadsheet_id or db.get_config("spreadsheet_id")
    if not sid:
        raise HTTPException(400, "No hay spreadsheet_id configurado")
    if not CREDENTIALS.exists():
        # Antes caía en sincronizar_todo y devolvía un 500 genérico
        raise HTTPException(400, "Falta credentials.json en la carpeta de la app "
                                 "(Configuración → subir credenciales)")
    animes = db.listar_animes()
    ok, msg = sheets_sync.sincronizar_todo(animes, sid, str(CREDENTIALS))
    _record_sync(ok, msg)
    if ok:
        sheets_sync._vig["huella"] = sheets_sync.huella(animes)
    if not ok:
        # v2: no filtramos tracebacks/internals al cliente
        _sync_log.warning("Sheets sync error: %s", msg)
        raise HTTPException(500, "Error al sincronizar con Google Sheets")
    return {"ok": True, "mensaje": msg}

# ── v2.6.2: refrescar metadatos de animes ya guardados (arregla cap=200 viejo) ─

# ── Refresco manual de metadatos (en segundo plano) ─────────────────────────
# Antes era una petición síncrona que re-consultaba la FUENTE ORIGINAL de cada
# anime sin rate limit: con ~340 animes AniList respondía 429, la petición
# duraba muchos minutos y, peor, sobrescribía portadas buenas de AniList con
# las erróneas de anime-planet y números conocidos con "?".

_refresco_lock = threading.Lock()
_refresco_estado: dict = {"en_curso": False}


def _refrescar_todo(animes: list[dict], estado: dict, anilist=None,
                    sleep=_time.sleep) -> dict:
    """Refresca metadatos de fuente con metadatos.cambios_seguros.

    1) Animes con anilist_id → AniList por lotes de 50 (1 petición/lote).
    2) Resto (o ID no encontrado) → _resolver_en_anilist (búsqueda + MAL) y,
       si nada, la fuente original. Actualiza `estado` con el progreso."""
    anilist = anilist or SCRAPERS.get("anilist")
    estado.update(total=len(animes), hechos=0, actualizados=0,
                  sin_cambios=0, fallidos=[])

    def _aplicar(a, nuevo):
        cambios = metadatos.cambios_seguros(a, nuevo)
        if cambios:
            db.refrescar_metadata_anime(a["nombre"], cambios)
            estado["actualizados"] += 1
        else:
            estado["sin_cambios"] += 1

    pendientes: list[dict] = []
    for tipo, mtype in (("anime", "ANIME"), ("manga", "MANGA")):
        con_id = [a for a in animes if a.get("anilist_id")
                  and (a.get("tipo") or "anime") == tipo]
        for i in range(0, len(con_id), 50):
            lote = con_id[i:i + 50]
            try:
                res = anilist.buscar_por_ids(
                    [int(a["anilist_id"]) for a in lote], media_type=mtype) if anilist else {}
            except Exception:
                res = {}
            for a in lote:
                nuevo = res.get(int(a["anilist_id"]))
                if nuevo:
                    _aplicar(a, nuevo)
                    estado["hechos"] += 1
                else:
                    pendientes.append(a)
            _al_mod.esperar_cupo(1, sleep)
    pendientes += [a for a in animes if not a.get("anilist_id")]

    for a in pendientes:
        nombre = a["nombre"]
        try:
            nuevo = _resolver_en_anilist(nombre, a.get("tipo") or "anime", anilist=anilist)
            if not nuevo:
                fuente = a.get("fuente") or ""
                if fuente in SCRAPERS and fuente != "anilist":
                    nuevo = SCRAPERS[fuente].buscar(nombre)
            if nuevo:
                _aplicar(a, nuevo)
            else:
                estado["fallidos"].append(nombre)
        except Exception:
            estado["fallidos"].append(nombre)
        estado["hechos"] += 1
        _al_mod.esperar_cupo(len(candidatos_busqueda(nombre)) + 1, sleep)
    return estado


@app.post("/api/animes/refrescar")
async def refrescar_metadata(filtro: dict = None):
    """Lanza el refresco de metadatos en segundo plano y vuelve al momento.
    El progreso se consulta en GET /api/refrescar/estado.

    body opcional: {"solo_cap_200": true} → solo los que tienen 200 capítulos."""
    animes = db.listar_animes()
    if filtro and filtro.get("solo_cap_200"):
        animes = [a for a in animes if str(a.get("capitulos")) == "200"]
    with _refresco_lock:
        if _refresco_estado.get("en_curso"):
            return {"ok": True, "iniciado": False, **_refresco_estado}
        _refresco_estado.clear()
        _refresco_estado.update(en_curso=True, total=len(animes), hechos=0,
                                actualizados=0, sin_cambios=0, fallidos=[],
                                inicio=_time.time(), fin=None)

    def _run():
        try:
            _refrescar_todo(animes, _refresco_estado)
        except Exception as e:
            _sync_log.warning("refresco manual: %s", e)
        finally:
            _refresco_estado.update(en_curso=False, fin=_time.time())

    threading.Thread(target=_run, daemon=True, name="refresco-manual").start()
    return {"ok": True, "iniciado": True, "total": len(animes)}


@app.get("/api/refrescar/estado")
async def refrescar_estado():
    est = dict(_refresco_estado)
    est["fallidos"] = list(est.get("fallidos") or [])[:20]
    return est


# ── Estadísticas ──────────────────────────────────────────────────────────────

@app.get("/api/stats")
async def get_stats():
    import stats_util
    todos  = db.listar_animes()
    # v2.16.1: las cifras son de ANIME. Los mangas van aparte (sus capítulos
    # leídos no son episodios ni horas de anime).
    mangas = [a for a in todos if (a.get("tipo") or "anime") == "manga"]
    animes = [a for a in todos if (a.get("tipo") or "anime") != "manga"]
    total  = len(animes)

    by_state  = {}
    by_source = {}
    genres    = {}
    scores    = []
    for a in animes:
        estado = a.get("estado_usuario", "pendiente")
        by_state[estado] = by_state.get(estado, 0) + 1

        fuente = a.get("fuente", "?")
        by_source[fuente] = by_source.get(fuente, 0) + 1

        for g in generos.separar(a.get("genero")):
            g = generos.nombre(g)       # v2.18.5: en el idioma de la interfaz
            if g:
                genres[g] = genres.get(g, 0) + 1

        if a.get("puntuacion"):
            scores.append(float(a["puntuacion"]))

    # v2.18.32: episodios sin películas (van aparte), con las veces que has
    # vuelto a ver algo. Horas: todo junto.
    ra = stats_util.resumen_anime(animes)
    total_eps, total_min = ra["episodios"], ra["minutos"]
    avg_score     = round(sum(scores) / len(scores), 2) if scores else 0
    fav_genre     = max(genres, key=genres.get) if genres else "—"
    top_rated     = sorted(
        [a for a in animes if a.get("puntuacion")],
        key=lambda x: float(x["puntuacion"]),
        reverse=True,
    )[:6]
    # Mismo número en las dos listas (antes 5 y 8: una tarjeta quedaba medio vacía).
    recently_added = sorted(animes, key=lambda x: x.get("creado_en") or "", reverse=True)[:6]
    watching = _viendo_ahora(animes)

    return {
        "total":          total,
        "total_episodes": total_eps,
        "total_movies":   ra["peliculas"],
        "movie_hours":    round(ra["minutos_peliculas"] / 60, 1),
        "titles_watched": _titulos_vistos(animes),
        "rewatches":      sum(stats_util.veces_extra(a) for a in animes),
        "total_hours":    round(total_min / 60, 1),
        "avg_score":      avg_score,
        "favorite_genre": fav_genre,
        "by_state":       by_state,
        "by_source":      by_source,
        "genres":         dict(sorted(genres.items(), key=lambda x: -x[1])[:10]),
        "top_rated":      top_rated,
        "recently_added": recently_added,
        "watching":       watching,
        "mangas":         len(mangas),
        "capitulos_manga": sum(int(a.get("episodios_vistos") or 0) for a in mangas),
    }

def _titulos_vistos(animes: list[dict]) -> int:
    """v2.18.32: obras vistas: una saga entera (todas sus temporadas) cuenta como
    UN título. Cuenta la caja si has terminado algo de ella."""
    return len(_lista_titulos_vistos(animes))


_HECHO = ("completado", "completed")


def _lista_titulos_vistos(animes: list[dict]) -> list[dict]:
    """v2.18.38: los títulos que cuenta «Títulos vistos» (para enseñarlos en una
    lista). Una saga = una fila, con cuántas de sus partes has terminado."""
    import franquicias as fq_mod
    anime = [a for a in animes if (a.get("tipo") or "anime") != "manga"]
    try:
        grupos = fq_mod.agrupar_franquicias(anime, _relaciones_guardadas(), raiz_de=_raiz_de_saga_fn())
    except Exception:
        grupos = [{"nombre": a.get("nombre"), "imagen": a.get("imagen") or "", "animes": [a]} for a in anime]
    out = []
    for g in grupos:
        hechos = [a for a in g["animes"] if a.get("estado_usuario") in _HECHO]
        if not hechos:
            continue
        uno = len(g["animes"]) == 1
        out.append({"nombre": hechos[0].get("nombre") if uno else (g.get("nombre") or hechos[0].get("nombre")),
                    "ir": hechos[0].get("nombre"),
                    "imagen": next((a.get("imagen") for a in hechos + g["animes"] if a.get("imagen")), g.get("imagen") or ""),
                    "tipo": "anime",
                    "partes": 0 if uno else len(g["animes"]), "terminadas": 0 if uno else len(hechos),
                    "nota": hechos[0].get("puntuacion") if uno else None})
    return out


@app.get("/api/stats/titulos-vistos")
async def stats_titulos_vistos(ambito: str = "anime"):
    """Lista de «Títulos vistos». `ambito=total` añade el manga y las series y
    películas terminados (como la cifra de la pestaña Total)."""
    animes = db.listar_animes()
    filas = _lista_titulos_vistos(animes)
    if ambito == "total":
        filas += [{"nombre": a.get("nombre"), "ir": a.get("nombre"), "imagen": a.get("imagen") or "", "tipo": "manga",
                   "partes": 0, "terminadas": 0, "nota": a.get("puntuacion")}
                  for a in animes if (a.get("tipo") or "anime") == "manga" and a.get("estado_usuario") in _HECHO]
        filas += [{"nombre": m.get("titulo"), "ir": m.get("titulo"), "imagen": m.get("imagen") or "",
                   "tipo": m.get("tipo") or "pelicula", "partes": 0, "terminadas": 0, "nota": m.get("puntuacion")}
                  for m in db.listar_media() if m.get("estado_usuario") in _HECHO]
    filas.sort(key=lambda f: str(f["nombre"] or "").casefold())
    return {"titulos": filas, "total": len(filas)}


def _viendo_ahora(items: list[dict], n: int = 6) -> list[dict]:
    """v2.18.1: lo que estás viendo (o leyendo), lo tocado más recientemente primero."""
    viendo = [a for a in items if a.get("estado_usuario") in ("viendo", "watching")]
    if not viendo:
        return []
    with db.get_conn() as conn:
        ultimo = {r["nombre"]: r["f"] for r in conn.execute(
            "SELECT nombre, MAX(fecha) AS f FROM ep_log GROUP BY nombre")}
    viendo.sort(key=lambda a: (ultimo.get(a["nombre"]) or a.get("creado_en") or ""), reverse=True)
    return viendo[:n]


@app.get("/api/stats/biblioteca")
async def stats_biblioteca(tipo: str = "manga"):
    """v2.18.1: Estadísticas del manga y de las series y películas (la página de
    Estadísticas tiene una pestaña para cada apartado; el anime usa /api/stats)."""
    if tipo == "manga":
        items = [dict(a) for a in db.listar_animes() if (a.get("tipo") or "anime") == "manga"]
        unidades = sum(int(a.get("episodios_vistos") or 0) for a in items)
        extra = {"capitulos": unidades}
    elif tipo == "media":
        items = []
        for m in db.listar_media():
            d = dict(m)
            d["nombre"] = m.get("titulo") or ""
            d["subtipo"] = m.get("tipo") or "pelicula"
            items.append(d)
        pelis = [m for m in items if m["subtipo"] == "pelicula"]
        series = [m for m in items if m["subtipo"] == "serie"]
        vistas = [m for m in pelis if m.get("estado_usuario") == "completado"]
        min_pelis = sum(int(m.get("duracion") or 0) or 110 for m in vistas)
        eps_series = sum(int(m.get("episodios_vistos") or 0) for m in series)
        extra = {"peliculas": len(pelis), "series": len(series), "peliculas_vistas": len(vistas),
                 "episodios_series": eps_series,
                 "horas": round((min_pelis + eps_series * 42) / 60)}
    else:
        raise HTTPException(400, "tipo: manga o media")
    by_state: dict[str, int] = {}
    genres: dict[str, int] = {}
    scores = []
    for a in items:
        e = a.get("estado_usuario") or "pendiente"
        by_state[e] = by_state.get(e, 0) + 1
        for g in generos.separar(a.get("genero")):
            g = generos.nombre(g)
            if g:
                genres[g] = genres.get(g, 0) + 1
        if a.get("puntuacion"):
            scores.append(float(a["puntuacion"]))
    top = sorted([a for a in items if a.get("puntuacion")], key=lambda x: float(x["puntuacion"]), reverse=True)[:6]
    recientes = sorted(items, key=lambda x: x.get("creado_en") or "", reverse=True)[:6]
    viendo = [a for a in items if a.get("estado_usuario") in ("viendo", "watching")]
    if tipo == "manga":
        viendo = _viendo_ahora(items)
    else:
        viendo = sorted(viendo, key=lambda x: x.get("creado_en") or "", reverse=True)[:6]
    return {"tipo": tipo, "total": len(items), **extra,
            "avg_score": round(sum(scores) / len(scores), 2) if scores else 0,
            "favorite_genre": max(genres, key=genres.get) if genres else "",
            "by_state": by_state,
            "genres": dict(sorted(genres.items(), key=lambda x: -x[1])[:16]),
            "top_rated": top, "watching": viendo, "recently_added": recientes}


def _total_extra(todos, animes, mangas, media, pelis_media, series_media) -> dict:
    """v2.18.41: más cifras para «∑ Total»: por apartado, estados, notas,
    actividad por mes y por día de la semana, rachas y dónde se va tu tiempo."""
    import datetime as _dt

    import stats_util
    hecho = ("completado", "completed")

    def apartado(id_, nombre, xs):
        return {"id": id_, "nombre": nombre, "titulos": len(xs),
                "terminados": sum(1 for x in xs if x.get("estado_usuario") in hecho),
                "viendo": sum(1 for x in xs if x.get("estado_usuario") in ("viendo", "watching"))}
    por_tipo = [apartado("anime", "Anime", animes), apartado("manga", "Manga", mangas),
                apartado("series", "Series", series_media), apartado("pelis", "Películas", pelis_media)]
    estados: dict[str, int] = {}
    alias = {"completed": "completado", "watching": "viendo", "planned": "pendiente", "dropped": "abandonado",
             "paused": "pausa", "on_hold": "pausa"}
    for x in todos + media:
        e = alias.get(x.get("estado_usuario") or "pendiente", x.get("estado_usuario") or "pendiente")
        estados[e] = estados.get(e, 0) + 1
    notas = {str(i): 0 for i in range(1, 11)}
    for x in todos + media:
        try:
            n = round(float(x.get("puntuacion") or 0))
        except (TypeError, ValueError):
            n = 0
        if 1 <= n <= 10:
            notas[str(n)] += 1
    # Actividad: episodios y capítulos apuntados (ep_log) en los últimos 12 meses y por día de la semana
    hoy = _dt.date.today()
    meses = []
    y, m = hoy.year, hoy.month
    for _ in range(12):
        meses.append(f"{y:04d}-{m:02d}")
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    meses.reverse()
    por_mes = dict.fromkeys(meses, 0)
    semana = [0] * 7
    try:
        with db.get_conn() as conn:
            # v2.18.42: también series y pelis (media_log)
            for tabla in ("ep_log", "media_log"):
                for r in conn.execute(f"SELECT strftime('%Y-%m', fecha) AS mes, COUNT(*) AS n FROM {tabla} "
                                      "WHERE date(fecha) >= date('now', 'start of month', '-11 months') GROUP BY mes"):
                    if r["mes"] in por_mes:
                        por_mes[r["mes"]] += int(r["n"])
                for r in conn.execute(f"SELECT CAST(strftime('%w', fecha) AS INTEGER) AS d, COUNT(*) AS n FROM {tabla} "
                                      "WHERE date(fecha) >= date('now', '-365 days') GROUP BY d"):
                    semana[(int(r["d"]) + 6) % 7] += int(r["n"])       # 0 = lunes
    except Exception as e:  # noqa: BLE001
        _sync_log.warning("Total: actividad: %s", e)
    try:
        racha = db.ep_log_streak()
    except Exception:  # noqa: BLE001
        racha = {"actual": 0, "max": 0}
    # Dónde se va tu tiempo: los 6 títulos con más horas
    tiempos = []
    for a in animes:
        mi = stats_util.anime_vistos(a)[1]
        if mi:
            tiempos.append({"nombre": a.get("nombre"), "imagen": a.get("imagen") or "", "tipo": "anime", "minutos": mi})
    for a in mangas:
        mi = stats_util.capitulos_leidos(a) * 5
        if mi:
            tiempos.append({"nombre": a.get("nombre"), "imagen": a.get("imagen") or "", "tipo": "manga", "minutos": mi})
    for x in series_media + pelis_media:
        mi = stats_util.media_vistos(x)[1] * (1 + int(x.get("rewatches") or 0))
        if mi:
            tiempos.append({"nombre": x.get("nombre"), "imagen": x.get("imagen") or "", "tipo": "media", "minutos": mi})
    tiempos.sort(key=lambda t: -t["minutos"])
    for t in tiempos:
        t["horas"] = round(t["minutos"] / 60, 1)
    return {"por_tipo": por_tipo, "estados": estados, "notas": notas,
            "meses": [{"mes": k, "n": por_mes[k]} for k in meses], "semana": semana,
            "racha": {"actual": int(racha.get("actual") or 0), "max": int(racha.get("max") or 0)},
            "mas_tiempo": tiempos[:6]}


@app.get("/api/stats/total")
async def stats_total():
    """v2.18.32: pestaña «Total»: anime + manga + series y pelis, con las horas
    sumadas y un resumen conjunto."""
    import stats_util
    todos = db.listar_animes()
    animes = [a for a in todos if (a.get("tipo") or "anime") != "manga"]
    mangas = [a for a in todos if (a.get("tipo") or "anime") == "manga"]
    media = [dict(m, nombre=m.get("titulo") or "") for m in db.listar_media()]
    ra = stats_util.resumen_anime(animes)
    caps = sum(stats_util.capitulos_leidos(a) for a in mangas)
    min_manga = caps * 5                          # ~5 min por capítulo
    pelis_media = [m for m in media if (m.get("tipo") or "pelicula") == "pelicula"]
    series_media = [m for m in media if m.get("tipo") == "serie"]
    min_pelis_media = sum(stats_util.media_vistos(m)[1] for m in pelis_media)
    eps_series = sum(stats_util.media_vistos(m)[0] for m in series_media)
    min_series = eps_series * 42                   # episodio de serie occidental
    hecho = ("completado", "completed")
    partes = [
        {"id": "anime", "nombre": "Anime", "minutos": ra["minutos"] - ra["minutos_peliculas"]},
        {"id": "pelis_anime", "nombre": "Películas de anime", "minutos": ra["minutos_peliculas"]},
        {"id": "manga", "nombre": "Manga", "minutos": min_manga},
        {"id": "series", "nombre": "Series", "minutos": min_series},
        {"id": "pelis", "nombre": "Películas", "minutos": min_pelis_media},
    ]
    total_min = sum(p["minutos"] for p in partes)
    for p in partes:
        p["horas"] = round(p["minutos"] / 60, 1)
        p["pct"] = round(p["minutos"] * 100 / total_min, 1) if total_min else 0
    genres: dict[str, int] = {}
    for x in todos + media:
        if x.get("estado_usuario") not in hecho and not int(x.get("episodios_vistos") or 0):
            continue
        for g in generos.separar(x.get("genero")):
            g = generos.nombre(g)
            if g:
                genres[g] = genres.get(g, 0) + 1
    notas = [x for x in todos + media if x.get("puntuacion")]
    top = sorted(notas, key=lambda x: float(x["puntuacion"]), reverse=True)[:8]
    return {
        "horas": round(total_min / 60, 1),
        "dias": round(total_min / 1440, 1),
        "partes": partes,
        "titulos": len(todos) + len(media),
        "terminados": sum(1 for x in todos + media if x.get("estado_usuario") in hecho),
        "titulos_vistos": _titulos_vistos(animes) + sum(1 for x in mangas + media if x.get("estado_usuario") in hecho),
        "episodios": ra["episodios"] + eps_series,
        "peliculas": ra["peliculas"] + sum(stats_util.media_vistos(m)[0] for m in pelis_media),
        "capitulos": caps,
        "revisiones": sum(stats_util.veces_extra(a) for a in animes) + sum(int(m.get("rewatches") or 0) for m in media),
        "nota_media": round(sum(float(x["puntuacion"]) for x in notas) / len(notas), 2) if notas else 0,
        "generos": dict(sorted(genres.items(), key=lambda x: -x[1])[:10]),
        **_total_extra(todos, animes, mangas, media, pelis_media, series_media),
        "top": [{"nombre": x.get("nombre"), "puntuacion": x.get("puntuacion"), "imagen": x.get("imagen") or x.get("poster") or "",
                 "tipo": "manga" if x.get("tipo") == "manga" else ("media" if "titulo" in x else "anime")} for x in top],
    }


# ── Importar desde texto ─────────────────────────────────────────────────────

# Patrones de texto que NO son nombres de anime
NOISE = re.compile(
        r"(https?://|www\.|\.com|\.net|\.org|"
        r"episode|capitulo|cap\.|ep\s?\d|"
        r"copyright|privacy|terms|cookie|"
        r"login|sign\s?in|register|password|"
        r"home|menu|search|settings|profile|"
        r"facebook|twitter|instagram|youtube|"
        r"loading|advertisement|^\d+$|"
        r"^\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4}$)",
        re.IGNORECASE
    )
class ImportRequest(BaseModel):
    texto: str = Field(..., max_length=500_000)  # ~500 KB max, evita DoS
    fuente_preferida: str = "anilist"

@app.post("/api/import/detect")
async def detectar_animes(req: ImportRequest):
    """
    Recibe texto pegado de una página web (Ctrl+A) y detecta nombres de animes.
    Devuelve lista de candidatos sin guardarlos aún.
    """
    texto = req.texto

    # Limpiar líneas vacías y artefactos comunes de copiar/pegar webs
    lineas = [l.strip() for l in texto.splitlines()]
    lineas = [l for l in lineas if len(l) > 2]

    # Filtrar ruido
    candidatos = []
    vistos = set()
    for linea in lineas:
        if NOISE.search(linea):
            continue
        # Longitud razonable para un título de anime: 3-80 chars
        if not (3 <= len(linea) <= 80):
            continue
        # Ignorar si es solo números o símbolos
        if not re.search(r"[a-zA-Z぀-鿿À-ɏ]", linea):
            continue
        # Desduplicar case-insensitive
        key = linea.lower().strip()
        if key in vistos:
            continue
        vistos.add(key)
        candidatos.append(linea)

    # Limitar a 200 candidatos máximo
    return {"candidatos": candidatos[:200], "total": len(candidatos)}

@app.post("/api/import/bulk")
async def importar_bulk(req: ImportRequest):
    """
    Recibe lista de nombres confirmados y los añade a la BD buscando en las fuentes.
    Devuelve resumen: añadidos, duplicados, no encontrados.
    """
    nombres = [n.strip() for n in req.texto.splitlines() if n.strip()]
    if not nombres:
        raise HTTPException(400, "No hay nombres para importar")
    if len(nombres) > 100:
        raise HTTPException(400, "Máximo 100 animes por importación")

    loop = asyncio.get_running_loop()
    resultados = {"añadidos": [], "duplicados": [], "no_encontrados": []}
    prioridad = [req.fuente_preferida] + [f for f in SCRAPERS if f != req.fuente_preferida]

    def _buscar_uno(nombre):
        for fuente in prioridad:
            scraper = SCRAPERS.get(fuente)
            if not scraper:
                continue
            r = scraper.buscar(nombre)
            if r:
                return r
        return None

    # v2.18.22: las búsquedas, 4 a la vez (antes una detrás de otra); se guardan
    # después en el orden de la lista, para que los repetidos se detecten igual.
    import core as _core
    encontrados = await loop.run_in_executor(executor, lambda: _core.en_paralelo(_buscar_uno, nombres, 4))
    for nombre, resultado in zip(nombres, encontrados, strict=True):
        if isinstance(resultado, Exception):
            resultado = None
        if not resultado:
            resultados["no_encontrados"].append(nombre)
            continue

        ok, msg = db.guardar_anime(resultado.__dict__)
        if msg == "duplicado":
            resultados["duplicados"].append(nombre)
        elif ok:
            resultados["añadidos"].append(resultado.nombre)
        else:
            resultados["no_encontrados"].append(nombre)

    return resultados


@app.get("/api/animes/{nombre:path}/historial")
async def get_historial_anime(nombre: str):
    """Devuelve el historial de cambios de estado de un anime."""
    return {"historial": db.get_historial(nombre)}


async def _refrescar_emitidos(anime: dict) -> int:
    """Pregunta a AniList cuántos episodios han salido ya (por si acaba de
    estrenarse uno) y lo guarda. Devuelve los emitidos (o los de antes si no
    se puede preguntar)."""
    antes = emision.emitidos(anime)
    aid = int(anime.get("anilist_id") or 0)
    if not aid:
        return antes
    try:
        info = await asyncio.get_running_loop().run_in_executor(
            executor, _fetch_ultimos_episodios, [{"nombre": anime["nombre"], "anilist_id": aid}])
        meta = info.get(anime["nombre"]) or {}
        if meta.get("next_ep"):
            nuevo = max(0, int(meta["next_ep"]) - 1)
        elif meta.get("total"):
            nuevo = int(meta["total"])            # ya terminó
        else:
            return antes
        if nuevo != int(anime.get("eps_emitidos") or 0):
            db.refrescar_metadata_anime(anime["nombre"], {"eps_emitidos": nuevo})
        return max(nuevo, int(anime.get("episodios_vistos") or 0))   # lo visto ya ha salido
    except Exception as e:  # noqa: BLE001
        _sync_log.warning("emitidos de %s: %s", anime.get("nombre"), e)
        return antes


@app.post("/api/animes/{nombre:path}/plus1")
async def plus_episodio(nombre: str, nota: str = ""):
    """Suma 1 episodio visto directamente desde la tarjeta.
    Parámetro opcional `nota`: texto breve sobre el episodio (diario de watching)."""
    anime = db.obtener_anime(nombre)
    if not anime:
        raise HTTPException(404, "No encontrado")
    nuevos = (anime.get("episodios_vistos") or 0) + 1
    # No pasar del total: con 12/12, otro +1 (doble clic, el botón del móvil…)
    # dejaba 13/12 y un episodio fantasma en las estadísticas. "24+" (en
    # emisión) o "?" no son un tope.
    total = str(anime.get("capitulos") or "").strip()
    # "24+" (en emisión: el dato puede ir atrasado) o "?" no son un tope aquí;
    # «Continuar viendo» sí esconde el +1 al llegar a los emitidos.
    m_tot = re.match(r"(\d+)(?:\.0+)?$", total)
    if m_tot and int(m_tot.group(1)) > 0 and nuevos > int(m_tot.group(1)):
        raise HTTPException(409, "Ya has visto todos los episodios")
    # v2.17.3: en emisión, el tope es lo ya emitido (antes 7 de 13 dejaba
    # seguir sumando hasta 13). Antes de decir que no, se mira AniList por si
    # acaba de salir.
    em = emision.emitidos(anime) if (anime.get("tipo") or "anime") != "manga" else 0
    if em and nuevos > em:
        em = await _refrescar_emitidos(anime)
        if em and nuevos > em:
            raise HTTPException(409, f"Aún no ha salido el episodio {nuevos}: van {em} emitidos.")
    ok, msg = db.actualizar_anime(nombre, {"episodios_vistos": nuevos})
    if not ok:
        raise HTTPException(500, msg)
    # v2.2: registrar en ep_log para heatmap/streak/wrapped
    db.log_episode(nombre, nuevos)
    # v2.9: guardar nota del episodio si se proporcionó
    if nota and nota.strip():
        db.guardar_nota_episodio(nombre, nuevos, nota.strip()[:2000])
    actualizado = db.obtener_anime(nombre)
    # Igual que al editar: con AniList conectado, el +1 también se sube (antes
    # solo se subía al guardar desde la ficha y el +1 se quedaba en local).
    if actualizado and actualizado.get("anilist_id") and anilist_sync.is_connected():
        _sync_bg(anilist_sync.push_anime, actualizado)
    return {"ok": True, "episodios_vistos": nuevos}

# ── Notas por episodio ────────────────────────────────────────────────────────

class EpisodeNoteRequest(BaseModel):
    nota: str = Field("", max_length=2000)

@app.get("/api/animes/{nombre:path}/notas-episodio")
async def listar_notas_episodio(nombre: str):
    """Devuelve todas las notas escritas por episodio para un anime."""
    anime = db.obtener_anime(nombre)
    if not anime:
        raise HTTPException(404, "No encontrado")
    return {"notas": db.obtener_notas_episodio(nombre)}

@app.post("/api/animes/{nombre:path}/notas-episodio/{episodio}")
async def guardar_nota_episodio(nombre: str, episodio: int, req: EpisodeNoteRequest):
    """Guarda una nota para un episodio concreto."""
    anime = db.obtener_anime(nombre)
    if not anime:
        raise HTTPException(404, "No encontrado")
    if episodio <= 0:
        raise HTTPException(400, "Episodio inválido")
    ok = db.guardar_nota_episodio(nombre, episodio, req.nota)
    if not ok:
        raise HTTPException(500, "Error al guardar la nota")
    return {"ok": True, "episodio": episodio}

@app.delete("/api/animes/{nombre:path}/notas-episodio/{episodio}")
async def borrar_nota_episodio(nombre: str, episodio: int):
    """Borra la nota de un episodio."""
    db.borrar_nota_episodio(nombre, episodio)
    return {"ok": True}


# ── API Móvil ────────────────────────────────────────────────────────────────

@app.get("/api/mobile/ping")
async def mobile_ping():
    """El móvil usa esto para descubrir el servidor en la red local.

    `app` conserva el identificador histórico a propósito: las apps móviles ya
    instaladas comprueban exactamente ese valor y cambiarlo las dejaría sin
    poder conectar. El nombre actual va en `name`."""
    return {"app": "AnimeTracker", "name": "Miraru", "version": VERSION, "ok": True}

@app.post("/api/mobile/auth")
async def mobile_auth(req: PinRequest, request: Request):
    """Autenticación con PIN de 4-8 dígitos configurado en PC. Rate-limited por IP."""
    ip = _client_ip(request)
    ok, motivo = _auth_rate_check(ip)
    if not ok:
        raise HTTPException(429, motivo)

    stored_pin = db.get_config("mobile_pin")
    if not stored_pin:
        raise HTTPException(403, "El PIN móvil no está configurado. Actívalo en Ajustes de la app de PC.")

    if not _check_pin(req.pin, stored_pin):
        _auth_record_fail(ip)
        raise HTTPException(403, "PIN incorrecto.")

    _auth_record_ok(ip)
    token = acceso_movil.nueva_sesion(acceso_movil.dispositivo_de(request.headers.get("user-agent", "")))
    return {"ok": True, "token": token, "expira_en": int(_time.time() + acceso_movil.SESION_TTL)}


class EmparejarRequest(BaseModel):
    codigo: str = Field("", max_length=64)


@app.post("/api/mobile/emparejar")
async def mobile_emparejar(req: EmparejarRequest, request: Request):
    """v2.17: el móvil entra con el código del QR (o el de 6 cifras, o el PIN
    de antes). Mismo límite de intentos por IP que el PIN."""
    ip = _client_ip(request)
    ok, motivo = _auth_rate_check(ip)
    if not ok:
        raise HTTPException(429, motivo)
    cod = (req.codigo or "").strip().replace(" ", "")
    pin = db.get_config("mobile_pin")
    if not (acceso_movil.codigo_valido(cod) or (pin and cod.isdigit() and _check_pin(cod, pin))):
        _auth_record_fail(ip)
        raise HTTPException(403, "Código incorrecto o caducado. Mira el que sale ahora en el PC.")
    _auth_record_ok(ip)
    token = acceso_movil.nueva_sesion(acceso_movil.dispositivo_de(request.headers.get("user-agent", "")))
    return {"ok": True, "token": token}


def _solo_este_pc(request: Request) -> None:
    if not _is_loopback(_client_ip(request)):
        raise HTTPException(403, "Esto solo se puede hacer desde el ordenador donde está Miraru.")


def _puerto_de(request: Request) -> int:
    return int(request.url.port or os.environ.get("MIRARU_PUERTO") or 8765)


def _estado_movil(request: Request, nuevo_codigo: bool = False) -> dict:
    activado = _mobile_mode_active()
    dire = ""
    if activado:
        # También sirve para seguir a la IP si el router se la ha cambiado al PC.
        dire = acceso_movil.arrancar(app, _puerto_de(request))
    out = {"activado": activado, "escuchando": bool(dire), "direccion": dire,
           "error": "" if dire or not activado else acceso_movil.ultimo_error(),
           "moviles": acceso_movil.num_sesiones()}
    if dire:
        c = acceso_movil.codigo(nuevo=nuevo_codigo)
        out.update(url=f"http://{dire}/m", url_qr=f"http://{dire}/m#c={c['largo']}",
                   codigo=c["corto"], expira=c["expira"])
    return out


@app.get("/api/mobile/estado")
def mobile_estado(request: Request):
    """Para la pantalla «Móvil» del PC (solo desde este PC: lleva el código)."""
    _solo_este_pc(request)
    return _estado_movil(request)


@app.post("/api/mobile/conectar")
def mobile_conectar(request: Request):
    """v2.17: un botón. Empieza a escuchar en la WiFi ya (sin reiniciar) y da
    el QR con el código para entrar."""
    _solo_este_pc(request)
    db.set_config("mobile_enabled", "1")
    return _estado_movil(request, nuevo_codigo=True)


@app.post("/api/mobile/codigo-nuevo")
def mobile_codigo_nuevo(request: Request):
    _solo_este_pc(request)
    return _estado_movil(request, nuevo_codigo=True)


@app.get("/api/mobile/status")
async def mobile_status():
    """Estado del acceso móvil — sin auth para que el setup de PC funcione."""
    pin_set = bool(db.get_config("mobile_pin"))
    host = db.get_config("network_host") or ""
    return {
        "pin_configurado": pin_set,
        "activado":        _mobile_mode_active(),
        "tokens_activos":  len(_mobile_tokens) + acceso_movil.num_sesiones(),
        "network_host":    host,
        # ¿De verdad se puede entrar desde la WiFi? Solo si Miraru se abrió
        # con el acceso ya activado (escucha en la red, no solo en este PC).
        "en_red":          acceso_movil.escuchando() or (bool(host) and await asyncio.get_running_loop().run_in_executor(None, _escucha_en, host)),
        "url_movil":       f"http://{host}/m" if host else "",
    }


def _escucha_en(host: str) -> bool:
    import socket
    try:
        ip, _, puerto = host.rpartition(":")
        with socket.create_connection((ip, int(puerto)), timeout=0.6):
            return True
    except (OSError, ValueError):
        return False

# ── Endpoints móvil autenticados (misma lógica que PC pero con auth) ─────────

@app.get("/api/mobile/animes")
async def mobile_listar(request: Request):
    _require_auth(request)
    return {"animes": db.listar_animes()}

@app.patch("/api/mobile/animes/{nombre:path}")
async def mobile_actualizar(nombre: str, req: ActualizarRequest, request: Request):
    _require_auth(request)
    # v2.17.3: mismas reglas que en el PC (emisión, fechas, registro, AniList).
    return await actualizar_anime(nombre, req)

@app.post("/api/mobile/animes/{nombre:path}/plus1")
async def mobile_plus1(nombre: str, request: Request):
    _require_auth(request)
    # Lo mismo que el +1 del PC. Antes era una copia a medias: lo visto desde
    # el móvil no contaba en el mapa de actividad ni en la racha, no se subía a
    # AniList y podía pasar del total de episodios.
    return await plus_episodio(nombre)

@app.get("/api/mobile/stats")
async def mobile_stats(request: Request):
    _require_auth(request)
    # Reutilizar la misma lógica que el endpoint de estadísticas de PC
    animes = db.listar_animes()
    by_state: dict = {}
    scores = []
    total_eps = 0
    genres: Counter = Counter()
    for a in animes:
        st = a.get("estado_usuario", "pendiente")
        by_state[st] = by_state.get(st, 0) + 1
        if a.get("puntuacion"):
            scores.append(float(a["puntuacion"]))
        # Mismo criterio que /api/stats: un anime "completado" cuenta todos sus
        # capitulos aunque nunca se incrementara episodios_vistos a mano.
        caps_raw    = str(a.get("capitulos") or "").strip().lower()
        es_pelicula = "pel" in caps_raw
        nums        = re.findall(r"\d+", caps_raw)
        caps_total  = int(nums[0]) if nums else 0
        ep_vistos   = int(a.get("episodios_vistos") or 0)
        completado  = st in ("completado", "completed")
        if es_pelicula:
            if completado or ep_vistos > 0:
                total_eps += 1
        else:
            total_eps += max(ep_vistos, caps_total) if completado else ep_vistos
        for g in generos.separar(a.get("genero")):
            g = generos.nombre(g)
            if g: genres[g] += 1
    return {
        "total": len(animes),
        "total_episodes": total_eps,
        "avg_score": round(sum(scores) / len(scores), 1) if scores else 0,
        "by_state": by_state,
        "top_generos": [g for g, _ in genres.most_common(5)],
    }

@app.post("/api/mobile/enable")
def enable_mobile(req: PinRequest, request: Request):
    """Activa el modo red y configura el PIN en un solo paso."""
    pin = req.pin.strip()
    if not (4 <= len(pin) <= 8) or not pin.isdigit():
        raise HTTPException(400, "PIN debe tener 4-8 dígitos.")
    db.set_config("mobile_pin", _hash_pin(pin))
    db.set_config("mobile_enabled", "1")
    _mobile_tokens.clear()
    dire = acceso_movil.arrancar(app, _puerto_de(request)) if _is_loopback(_client_ip(request)) else ""
    return {
        "ok": True,
        "mensaje": "Listo: ya puedes entrar desde el móvil." if dire else acceso_movil.ultimo_error(),
        "network_host": dire or db.get_config("network_host") or "",
    }

@app.post("/api/mobile/disable")
def disable_mobile(request: Request):
    """Deja de escuchar en la WiFi y cierra la sesión de todos los móviles."""
    _solo_este_pc(request)
    db.set_config("mobile_enabled", "0")
    db.set_config("mobile_pin", "")
    _mobile_tokens.clear()
    acceso_movil.borrar_sesiones()
    acceso_movil.parar()
    return {"ok": True, "mensaje": "Acceso móvil desactivado."}


# ── Perfil de usuario ─────────────────────────────────────────────────────────

class PerfilRequest(BaseModel):
    nombre_usuario: Optional[str] = None

@app.get("/api/perfil")
async def get_perfil():
    """Devuelve el perfil del usuario guardado."""
    return {
        "nombre_usuario": db.get_config("nombre_usuario") or "",
        "avatar_url":     "/api/perfil/avatar",
        "tiene_avatar":   (APP_DIR / "avatar.jpg").exists() or (APP_DIR / "avatar.png").exists(),
    }

@app.post("/api/perfil")
async def set_perfil(req: PerfilRequest):
    """Guarda el nombre de usuario."""
    if req.nombre_usuario is not None:
        db.set_config("nombre_usuario", req.nombre_usuario.strip()[:50])
    return {"ok": True}

@app.post("/api/perfil/avatar")
async def upload_avatar(file: UploadFile = File(...)):
    """Sube foto de perfil (.jpg o .png)."""
    fname = file.filename or ""
    ext = fname.rsplit(".", 1)[-1].lower() if "." in fname else ""
    if ext not in ("jpg", "jpeg", "png", "webp"):
        raise HTTPException(400, "Formato no soportado. Usa JPG o PNG.")
    content = await file.read()
    if len(content) > 5 * 1024 * 1024:  # 5MB max
        raise HTTPException(400, "La imagen es demasiado grande (máx 5MB).")
    # Guardar como avatar.jpg siempre (sobreescribir anterior)
    dest = APP_DIR / f"avatar.{ext}"
    # Borrar avatar anterior si tiene extensión diferente
    for old_ext in ("jpg", "jpeg", "png", "webp"):
        old = APP_DIR / f"avatar.{old_ext}"
        if old.exists() and old != dest:
            old.unlink(missing_ok=True)
    dest.write_bytes(content)
    db.set_config("avatar_ext", ext)
    return {"ok": True, "url": "/api/perfil/avatar"}

@app.get("/api/perfil/avatar")
async def get_avatar():
    """Devuelve la foto de perfil."""
    for ext in ("jpg", "jpeg", "png", "webp"):
        p = APP_DIR / f"avatar.{ext}"
        if p.exists():
            media = "image/jpeg" if ext in ("jpg","jpeg") else f"image/{ext}"
            return FileResponse(str(p), media_type=media)
    raise HTTPException(404, "Sin avatar")

# ── Novedades — animes recientes de plataformas ───────────────────────────────

_novedades_cache: dict = {}
_NOVEDADES_TTL = 3600  # 1 hora

@app.get("/api/novedades")
async def get_novedades(plataforma: str = "all"):
    """Novedades y estrenos de Netflix, Crunchyroll, etc. via AniList."""
    cache_key = f"novedades:{plataforma}"
    cached = _cache_get(cache_key)
    if cached:
        return cached

    loop = asyncio.get_running_loop()
    result = await loop.run_in_executor(executor, _fetch_novedades, plataforma)
    _cache_set(cache_key, result)
    return result

def _fetch_novedades(plataforma: str) -> dict:
    """Obtiene animes en emisión y recientes de AniList."""
    # AniList GraphQL — animes en emisión ordenados por popularidad
    query = """
    query ($page: Int, $perPage: Int) {
      Page(page: $page, perPage: $perPage) {
        media(status: RELEASING, type: ANIME, sort: POPULARITY_DESC, isAdult: false) {
          title { english romaji }
          episodes
          coverImage { large }
          genres
          status
          description(asHtml: false)
          averageScore
          studios(isMain: true) { nodes { name } }
          nextAiringEpisode { episode airingAt }
          externalLinks { site url }
        }
      }
    }
    """
    streaming_map = {
        "crunchyroll": ["Crunchyroll"],
        "netflix":     ["Netflix"],
        "amazon":      ["Amazon Prime Video"],
        "disney":      ["Disney Plus"],
        "all":         ["Crunchyroll","Netflix","Amazon Prime Video","Disney Plus","Funimation","HIDIVE"],
    }
    target_sites = streaming_map.get(plataforma, streaming_map["all"])

    try:
        data, fallo = _anilist_con_error(query, {"page": 1, "perPage": 50}, timeout=15)
        medias = (data.get("Page") or {}).get("media", [])
        if not medias:
            # AniList caído (o sin datos) -> Kitsu. Ver fuentes_respaldo.py.
            return _novedades_respaldo(plataforma, fallo)

        resultados = []
        for m in medias:
            # Filtrar por plataforma si se especificó
            if plataforma != "all":
                links = [l.get("site","") for l in (m.get("externalLinks") or [])]
                if not any(s.lower() in " ".join(links).lower() for s in target_sites):
                    continue

            # Plataformas disponibles para este anime
            plats = [l.get("site","") for l in (m.get("externalLinks") or [])
                     if l.get("site","") in streaming_map["all"]]

            title = (m.get("title") or {})
            nombre = title.get("english") or title.get("romaji") or "?"
            next_ep = m.get("nextAiringEpisode")

            resultados.append({
                "nombre":      nombre,
                "imagen":      (m.get("coverImage") or {}).get("large", ""),
                "generos":     m.get("genres", [])[:4],
                "estado":      m.get("status", ""),
                "capitulos":   m.get("episodes") or "?",
                "puntuacion":  (m.get("averageScore") or 0) / 10,
                "plataformas": plats[:4],
                "sinopsis":    (m.get("description") or "")[:300],
                "proximo_ep":  next_ep,
            })

        # Ordenar por puntuación
        resultados.sort(key=lambda x: x["puntuacion"], reverse=True)
        return {"novedades": resultados[:30], "plataforma": plataforma,
                "total": len(resultados), "fuente": "AniList"}

    except Exception as e:
        return _novedades_respaldo(plataforma, str(e)[:200])


def _novedades_respaldo(plataforma: str, motivo: str) -> dict:
    """Kitsu cuando AniList no responde. Nunca lanza: es el último recurso."""
    import fuentes_respaldo
    try:
        items = fuentes_respaldo.novedades(plataforma)
        if not items:
            return {"novedades": [], "plataforma": plataforma, "total": 0,
                    "fuente": "Kitsu",
                    "aviso": ("Ahora mismo no se pueden cargar todos los datos y "
                              "no hay resultados para este filtro.") if motivo else ""}
        return {
            "novedades": items[:30],
            "plataforma": plataforma,
            "total": len(items),
            "fuente": "Kitsu",
            "aviso": ("Ahora mismo hay menos datos de lo normal: puede que "
                      "falte el próximo episodio de algunos títulos."),
        }
    except Exception as e:
        _sync_log.warning("Respaldo de novedades (Kitsu): %s", e)
        return {"novedades": [], "plataforma": plataforma, "total": 0,
                "error": "Ahora mismo no se pueden cargar los datos. Inténtalo en un rato."}


# ── Ruta novedades page ────────────────────────────────────────────────────────

@app.get("/calendario", response_class=HTMLResponse)
async def calendario_page():
    return FileResponse(str(TEMPLATES_DIR / "calendario.html"))

@app.get("/recomendaciones", response_class=HTMLResponse)
async def recomendaciones_page():
    return FileResponse(str(TEMPLATES_DIR / "recomendaciones.html"))

@app.get("/novedades", response_class=HTMLResponse)
async def novedades_page():
    return FileResponse(str(TEMPLATES_DIR / "novedades.html"))


@app.get("/noticias", response_class=HTMLResponse)
async def noticias_page():
    """v2.18.12: Noticias con su propia pestaña (antes, un botón dentro de Novedades).
    Es la misma página: al abrirse en /noticias enseña solo las noticias."""
    return FileResponse(str(TEMPLATES_DIR / "novedades.html"))

# ── Backup automático ─────────────────────────────────────────────────────────

@app.post("/api/backup")
async def crear_backup(incluir_credenciales: bool = False):
    """Crea un backup ZIP de la BD en APP_DIR/backups/.

    v2: por defecto NO incluye credentials.json (era riesgo de filtración si el
    usuario subía el zip a la nube). Pasar ?incluir_credenciales=1 para incluirlo.
    """
    # Leer APP_DIR en tiempo de ejecución (no al importar) para que los tests
    # que setean ANIME_APP_DIR antes de llamar al endpoint vean la ruta correcta
    # aunque main.py ya estuviera importado por otro test.
    _app_dir = Path(os.environ.get("ANIME_APP_DIR", str(APP_DIR)))
    backup_dir = _app_dir / "backups"
    backup_dir.mkdir(exist_ok=True)
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = backup_dir / f"anime_tracker_{ts}.zip"
    db_path = Path(os.environ.get("ANIME_DB_PATH", str(_app_dir / "anime_tracker.db")))
    with zipfile.ZipFile(backup_path, "w", zipfile.ZIP_DEFLATED) as z:
        if db_path.exists():
            # NO copiar el .db a pelo. La BD va en modo WAL: lo confirmado hace
            # poco vive en el fichero -wal y solo pasa al .db en un checkpoint,
            # así que una copia directa se lleva una foto SIN los cambios
            # recientes (aquí llegó a haber 93 KB de datos fuera del .db) y
            # encima puede quedar inconsistente si pilla un checkpoint a medias.
            # La API de backup en línea de SQLite sí produce una foto coherente
            # y con el WAL incluido, incluso con la app escribiendo a la vez.
            with tempfile.TemporaryDirectory() as tmp:
                copia = Path(tmp) / "anime_tracker.db"
                origen = sqlite3.connect(str(db_path))
                destino = sqlite3.connect(str(copia))
                try:
                    with destino:
                        origen.backup(destino)
                finally:
                    destino.close()
                    origen.close()
                z.write(copia, "anime_tracker.db")
        if incluir_credenciales:
            creds = _app_dir / "credentials.json"
            if creds.exists():
                z.write(creds, "credentials.json")
    # Mantener solo los 10 backups más recientes
    backups = sorted(backup_dir.glob("anime_tracker_*.zip"), key=lambda f: f.stat().st_mtime)
    for old in backups[:-10]:
        old.unlink(missing_ok=True)
    size_kb = backup_path.stat().st_size // 1024
    return {
        "ok": True,
        "archivo": backup_path.name,
        "size_kb": size_kb,
        "incluye_credenciales": incluir_credenciales,
    }

# ── Aviso de novedades (una vez por versión) ─────────────────────────────────
_CLAVE_NOVEDADES = "novedades_vistas"


@app.get("/api/aviso-novedades")
def novedades_estado():
    """Novedades que este usuario aún no ha visto (una vez por versión). Se
    guarda en la BD, no en el navegador, para que salga una sola vez aunque
    cambies de navegador o abras Miraru en el móvil. Si te saltaste versiones,
    ves también las de esas. Quien instala Miraru por primera vez no ve
    novedades (no hay nada «nuevo» para él): le toca el recorrido guiado."""
    import novedades as _nov
    vista = db.get_config(_CLAVE_NOVEDADES)
    if vista is None and copia_nube.lista_vacia():
        db.set_config(_CLAVE_NOVEDADES, VERSION)
        return {"version": VERSION, "mostrar": False, "versiones": []}
    if vista == VERSION:
        return {"version": VERSION, "mostrar": False, "versiones": []}
    # Antes de la 2.15 no se guardaba qué se había visto: se enseña desde la 2.14.
    versiones = _nov.pendientes(vista or "2.14.99", VERSION)
    return {"version": VERSION, "mostrar": bool(versiones), "versiones": versiones}


_HEX = r"^#[0-9a-fA-F]{6}$"


class AparienciaRequest(BaseModel):
    theme: Literal["dark", "light"] = "dark"
    accent: str = Field("violeta", max_length=30)
    a: str = "#7c3aed"
    b: str = "#a855f7"
    c: str = "#d946ef"
    light: str = "#c4b1ff"
    ink: str = "#5b34d6"
    # v2.18.40: colores del tema (fondo, tarjetas, texto) para la extensión
    fondo: Optional[dict[str, str]] = None


@app.post("/api/apariencia")
def apariencia_guardar(req: AparienciaRequest):
    """v2.18.34: la apariencia elegida en Miraru, para que la extensión (Plus) la use."""
    d = req.model_dump() if hasattr(req, "model_dump") else req.dict()
    if not all(re.match(_HEX, str(d[k])) for k in ("a", "b", "c", "light", "ink")):
        raise HTTPException(422, "color no válido")
    fondo = d.get("fondo") or {}
    claves = ("bg", "elev", "card", "card2", "border", "fg", "muted")
    if fondo and (set(fondo) - set(claves) or not all(re.match(_HEX, str(v)) for v in fondo.values())):
        raise HTTPException(422, "color no válido")
    if not fondo:
        d.pop("fondo", None)
    db.set_config("apariencia", json.dumps(d))
    return {"ok": True}


@app.get("/api/extension/apariencia")
def apariencia_extension(request: Request):
    if request.headers.get("X-Miraru-Extension") != "1":
        raise HTTPException(403, "Solo la extensión de Miraru puede usar esta ruta")
    import plus as plus_mod
    try:
        d = json.loads(db.get_config("apariencia") or "{}")
    except ValueError:
        d = {}
    if not plus_mod.estado().get("plus"):
        # v2.18.47: claro u oscuro, para todos; los colores y temas, solo con Plus.
        return {"plus": False, "theme": d.get("theme") if d.get("theme") in ("light", "dark") else ""}
    return {"plus": True, **d}


@app.get("/api/relleno")
async def relleno_api(nombre: str):
    """v2.18.34: guía de relleno: qué episodios son relleno o resumen (MyAnimeList)."""
    import relleno
    a = db.obtener_anime(nombre)
    if not a or (a.get("tipo") or "anime") == "manga":
        raise HTTPException(404, "No está en tu lista")
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(executor, relleno.guia, int(a.get("anilist_id") or 0))


@app.get("/api/novedades/ultimas")
def novedades_ultimas(n: int = 2):
    """v2.18.34: lo nuevo de las últimas versiones, a mano (botón del inicio)."""
    import novedades as _nov
    return {"version": VERSION, "mostrar": True, "versiones": _nov.NOVEDADES[:max(1, min(5, n))]}


@app.post("/api/aviso-novedades/visto")
def novedades_visto():
    db.set_config(_CLAVE_NOVEDADES, VERSION)
    return {"ok": True}


# ── Recorrido guiado (v2.16): solo para instalaciones nuevas ─────────────────
def _marcar_primer_arranque() -> None:
    """La primera vez que arranca esta versión (o cualquiera posterior) sobre
    una BD: si la lista está vacía es una instalación nueva → recorrido
    pendiente y sin «novedades» (para él no hay nada nuevo). Quien actualiza
    con su lista no ve el recorrido."""
    if db.get_config("primer_arranque"):
        return
    if copia_nube.lista_vacia():
        db.set_config("recorrido_pendiente", "1")
        if db.get_config(_CLAVE_NOVEDADES) is None:
            db.set_config(_CLAVE_NOVEDADES, VERSION)
    db.set_config("primer_arranque", VERSION)


@app.get("/api/recorrido")
def recorrido_estado():
    return {"mostrar": db.get_config("recorrido_pendiente") == "1"}


@app.post("/api/recorrido/visto")
def recorrido_visto():
    db.set_config("recorrido_pendiente", "0")
    return {"ok": True}


# ── Copia en la nube (v2.15): no perder la lista al formatear el PC ──────────

class CopiaCarpetaRequest(BaseModel):
    ruta: str = Field("", max_length=500)     # "" = automática, "-" = apagada


class CopiaRecuperarRequest(BaseModel):
    archivo: str = Field(..., max_length=600)


def _copias_permitidas() -> dict:
    return {c["archivo"]: c for c in copia_nube.buscar_copias() + copia_nube.copias_semanales()}


@app.get("/api/copia")
def copia_estado():
    est = copia_nube.estado()
    est["copias"] = copia_nube.buscar_copias()
    est["semanales"] = copia_nube.copias_semanales()      # v2.18.10
    est["lista_vacia"] = copia_nube.lista_vacia()
    return est


@app.post("/api/copia/carpeta")
def copia_elegir_carpeta(req: CopiaCarpetaRequest):
    ruta = req.ruta.strip()
    if ruta not in ("", "-"):
        p = Path(ruta)
        if not p.is_absolute():
            raise HTTPException(400, "Escribe la ruta completa de la carpeta")
        if p.name.lower() != copia_nube.NOMBRE_CARPETA.lower():
            p = p / copia_nube.NOMBRE_CARPETA
        try:
            p.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            raise HTTPException(400, f"No se puede usar esa carpeta: {e}") from e
        ruta = str(p)
    db.set_config(copia_nube.CLAVE_CARPETA, ruta)
    r = {"ok": True}
    if ruta != "-" and not copia_nube.lista_vacia():
        try:
            r["copia"] = copia_nube.guardar_copia()
        except Exception as e:  # noqa: BLE001
            raise HTTPException(500, f"No se pudo guardar la copia: {e}") from e
    return r


@app.post("/api/copia/ahora")
def copia_ahora():
    if copia_nube.carpeta_activa() is None:
        raise HTTPException(400, "Elige primero dónde guardar la copia")
    r = copia_nube.guardar_copia()
    if not r["ok"] and r.get("motivo") == "pendiente":
        raise HTTPException(409, "Antes decide si recuperas la copia que ya hay")
    return r


@app.post("/api/copia/recuperar")
def copia_recuperar(req: CopiaRecuperarRequest):
    # Solo copias encontradas por Miraru: nada de rutas arbitrarias.
    if req.archivo not in _copias_permitidas():
        raise HTTPException(404, "No encuentro esa copia")
    try:
        r = copia_nube.recuperar(Path(req.archivo))
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    global _relaciones_cache, _franquicias_cache
    _relaciones_cache = None          # las relaciones de AniList vienen en la copia
    _franquicias_cache = None
    return r


@app.post("/api/copia/recuperar-archivo")
def copia_recuperar_archivo(file: UploadFile = File(...)):
    """v2.18.32: recuperar desde un archivo de copia que tengas a mano (el que te
    llegó por Telegram, uno descargado, el de otro PC…). Antes de sustituir nada,
    la lista actual se guarda en backups/."""
    import tempfile as _tf
    contenido = file.file.read(200 * 1024 * 1024 + 1)
    if len(contenido) > 200 * 1024 * 1024:
        raise HTTPException(413, "El archivo es demasiado grande.")
    with _tf.TemporaryDirectory() as tmp:
        ruta = Path(tmp) / "copia.zip"
        ruta.write_bytes(contenido)
        if not copia_nube.leer_info(ruta):
            raise HTTPException(400, "Ese archivo no es una copia de Miraru.")
        try:
            r = copia_nube.recuperar(ruta)
        except ValueError as e:
            raise HTTPException(400, str(e)) from e
    global _relaciones_cache, _franquicias_cache
    _relaciones_cache = None
    _franquicias_cache = None
    return r


@app.post("/api/copia/elegir-carpeta")
def copia_elegir_carpeta_dialogo():
    """v2.18.34: el selector de carpetas de Windows (otra nube, un USB, otro disco).
    Solo desde este PC (el guardián de origen ya impide que otra web lo pida)."""
    import subprocess
    import sys as _sys
    if _sys.platform != "win32":
        raise HTTPException(400, "Solo en Windows")
    ps = ("$s=New-Object -ComObject Shell.Application;"
          "$f=$s.BrowseForFolder(0,'Miraru: elige dónde guardar la copia de tu lista',0x51,0);"
          "if($f){[Console]::OutputEncoding=[Text.Encoding]::UTF8;$f.Self.Path}")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-STA", "-Command", ps], capture_output=True, text=True,
                           encoding="utf-8", timeout=600, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(500, "No se pudo abrir el selector de carpetas") from e
    ruta = (r.stdout or "").strip().splitlines()[-1:] or [""]
    ruta = ruta[0].strip()
    if not ruta:
        return {"ruta": ""}
    return {"ruta": str(Path(ruta) / "Miraru")}


@app.get("/api/copia/telegram")
def copia_telegram_estado():
    import avisos_telegram
    return avisos_telegram.copia_estado()


class CopiaTelegramRequest(BaseModel):
    activa: Optional[bool] = None
    ahora: bool = False


@app.post("/api/copia/telegram")
def copia_telegram(req: CopiaTelegramRequest):
    import avisos_telegram
    if req.activa is not None:
        avisos_telegram.poner_copia(req.activa)
    if req.ahora:
        try:
            r = avisos_telegram.mandar_copia(forzar=True)
        except Exception as e:  # noqa: BLE001
            raise HTTPException(502, f"Telegram no ha aceptado la copia: {e}") from e
        if not r.get("ok"):
            raise HTTPException(400, r.get("motivo") or "No se pudo mandar")
        return {**avisos_telegram.copia_estado(), "mandada": True}
    return avisos_telegram.copia_estado()


# ── Traer la lista de AniList o MyAnimeList de golpe (v2.17) ──────────────────

class ImportarAniListRequest(BaseModel):
    username: str = Field("", max_length=60)


@app.post("/api/import/anilist")
def import_anilist(req: ImportarAniListRequest):
    """Lista pública de AniList por nombre de usuario (anime y manga)."""
    import importar_listas
    r = importar_listas.desde_anilist(req.username)
    if not r.get("ok"):
        raise HTTPException(400, r.get("error") or "No se pudo importar")
    return r


@app.post("/api/import/mal-xml")
def importar_mal_xml(file: UploadFile = File(...)):
    """El .xml que exporta MyAnimeList (anime o manga)."""
    import importar_listas
    contenido = file.file.read(8 * 1024 * 1024 + 1)
    if len(contenido) > 8 * 1024 * 1024:
        raise HTTPException(413, "El archivo es demasiado grande.")
    r = importar_listas.desde_mal_xml(contenido)   # v2.18.22: el ritmo lo lleva scrapers.anilist.Ritmo
    if not r.get("ok"):
        raise HTTPException(400, r.get("error") or "No se pudo importar")
    return r


@app.post("/api/copia/empezar-de-cero")
def copia_empezar_de_cero():
    copia_nube.empezar_de_cero()
    return {"ok": True}





# ── Tags personalizados ───────────────────────────────────────────────────────

class TagRequest(BaseModel):
    tag: str

@app.get("/api/animes/{nombre:path}/tags")
async def get_tags(nombre: str):
    tags_str = db.get_config(f"tags:{nombre}") or ""
    return {"tags": [t.strip() for t in tags_str.split(",") if t.strip()]}

@app.post("/api/animes/{nombre:path}/tags")
async def add_tag(nombre: str, req: TagRequest):
    # "/" no se puede borrar luego: DELETE .../tags/{tag} con %2F se decodifica
    # antes del enrutado y {nombre:path} se traga la barra → 404. Y "," es el
    # separador con que se guardan.
    tag = req.tag.replace("/", "-").replace(",", " ").strip()[:30]
    if not tag:
        raise HTTPException(400, "Tag vacío")
    tags_str = db.get_config(f"tags:{nombre}") or ""
    tags = [t.strip() for t in tags_str.split(",") if t.strip()]
    if tag not in tags:
        tags.append(tag)
    db.set_config(f"tags:{nombre}", ",".join(tags[:20]))
    return {"ok": True, "tags": tags}

@app.delete("/api/animes/{nombre:path}/tags/{tag}")
async def del_tag(nombre: str, tag: str):
    tags_str = db.get_config(f"tags:{nombre}") or ""
    tags = [t.strip() for t in tags_str.split(",") if t.strip() and t.strip() != tag]
    db.set_config(f"tags:{nombre}", ",".join(tags))
    return {"ok": True, "tags": tags}

# ── Sugerencias de búsqueda ───────────────────────────────────────────────────


# ── Listas personalizadas ─────────────────────────────────────────────────────


@app.post("/api/animes/{nombre:path}/favorito")
async def toggle_favorito(nombre: str):
    anime = db.obtener_anime(nombre)
    if not anime:
        raise HTTPException(404, "No encontrado")
    nuevo = 0 if anime.get("favorito") else 1
    ok, msg = db.actualizar_anime(nombre, {"favorito": nuevo})
    if not ok:
        raise HTTPException(500, msg)
    return {"ok": True, "favorito": bool(nuevo), "nombre": nombre}

@app.post("/api/animes/{nombre:path}/notif")
async def toggle_notif(nombre: str):
    anime = db.obtener_anime(nombre)
    if not anime:
        raise HTTPException(404, "No encontrado")
    nuevo = 0 if anime.get("notif_activa") else 1
    ok, msg = db.actualizar_anime(nombre, {"notif_activa": nuevo})
    if not ok:
        raise HTTPException(500, msg)
    return {"ok": True, "notif_activa": bool(nuevo), "nombre": nombre}

@app.get("/api/notif/activas")
async def notif_activas():
    return {"animes": db.listar_con_notif()}


# ── Temporadas nuevas de lo que ya completaste (v2.17) ────────────────────────
# Usa las relaciones de saga que ya están guardadas (se piden al añadir cada
# anime): lo relacionado que NO está en tu lista y sigue en emisión o sin
# estrenar es una temporada (o película) nueva. Nada de red salvo para poner
# nombre y portada a los candidatos, y como mucho una vez al día.

_SECUELAS_TTL = 12 * 3600
_SECUELAS_V = 3            # sube si cambia cómo se calculan: la caché vieja se recalcula


def _secuelas_ignoradas() -> set[int]:
    try:
        return {int(x) for x in json.loads(db.get_config("secuelas_ignoradas") or "[]")}
    except Exception:
        return set()


def _secuela_disponible(x: dict) -> bool:
    """Ya se puede ver: en emisión con episodios, o terminada hace poco."""
    try:
        if x.get("motivo") == "reciente":
            return True
        return x.get("estado_anime") == "En emisión" and int(x.get("eps_emitidos") or 0) > 0
    except (TypeError, ValueError):
        return False


def _calcular_secuelas() -> list[dict]:
    """v2.17.7: búsqueda a fondo en `secuelas.py` (cadena de secuelas con
    relaciones frescas de AniList, de lo que has visto o estás viendo)."""
    import secuelas
    from scrapers import anilist as anilist_mod
    items = secuelas.buscar(
        db.listar_animes(), anilist_mod._post, ignorados=_secuelas_ignoradas(),
        clave=db.clave_nombre,
        es_adulto=lambda m: "hentai" in {g.lower() for g in (m.get("genres") or [])},
        pausa=0)                        # v2.18.22: _post ya va al ritmo de AniList
    return items[:16]


@app.get("/api/secuelas")
async def secuelas_nuevas(refrescar: int = 0):
    """Temporadas nuevas (ya en emisión o recién terminadas) de lo que has visto."""
    try:
        cache = json.loads(db.get_config("secuelas_cache") or "{}")
    except Exception:
        cache = {}
    if not refrescar and cache.get("v") == _SECUELAS_V and cache.get("t", 0) > _time.time() - _SECUELAS_TTL:
        ign = _secuelas_ignoradas()
        claves = {db.clave_nombre(a["nombre"]) for a in db.listar_animes_slim()}
        return {"items": [x for x in cache.get("items", []) if x.get("anilist_id") not in ign
                          and db.clave_nombre(x.get("nombre") or "") not in claves
                          and _secuela_disponible(x)]}
    loop = asyncio.get_running_loop()
    items = await loop.run_in_executor(executor, _calcular_secuelas)
    db.set_config("secuelas_cache", json.dumps({"v": _SECUELAS_V, "t": _time.time(), "items": items},
                                               separators=(",", ":"), ensure_ascii=False))
    return {"items": items}


class GrupoCompletarRequest(BaseModel):
    nombres: list[str]


def _completar_grupo(nombres: list) -> dict:
    """v2.18.28: «Completar todo» en un grupo. Cada anime que ya terminó de emitirse
    pasa a completado con todos sus episodios; lo que sigue en emisión se pone al
    día (todo lo emitido); lo que aún no se ha estrenado se deja igual. Devuelve
    lo que había antes de cada uno para poder deshacerlo."""
    hoy = datetime.date.today().isoformat()
    out = {"completados": [], "al_dia": [], "sin_estrenar": [], "antes": []}
    for nombre in list(dict.fromkeys(nombres))[:300]:
        a = db.obtener_anime(nombre)
        if not a or a.get("estado_usuario") == "completado":
            continue
        if emision.sin_estrenar(a):
            out["sin_estrenar"].append(nombre)
            continue
        vistos = int(a.get("episodios_vistos") or 0)
        campos: dict = {}
        total = emision.total(a)
        # En emisión solo se completa si ya salió el último episodio.
        if emision.en_emision(a) and not (total and emision.emitidos(a) >= total):
            em = emision.emitidos(a)
            if em > vistos:
                campos = {"episodios_vistos": em}
            if a.get("estado_usuario") in ("pendiente", "planeado", "", None):
                campos["estado_usuario"] = "viendo"
            if not campos:
                continue
            out["al_dia"].append(nombre)
        else:
            if not total and str(a.get("capitulos") or "").strip().lower() in ("película", "pelicula"):
                total = 1
            campos = {"estado_usuario": "completado"}
            if total and total > vistos:
                campos["episodios_vistos"] = total
            if not a.get("fecha_fin"):
                campos["fecha_fin"] = hoy
            out["completados"].append(nombre)
        out["antes"].append({"nombre": nombre, "estado_usuario": a.get("estado_usuario") or "pendiente",
                             "episodios_vistos": vistos, "fecha_fin": a.get("fecha_fin") or ""})
        ok, _msg = db.actualizar_anime(nombre, campos)
        if ok and anilist_sync.is_connected() and a.get("anilist_id"):
            nuevo = db.obtener_anime(nombre)
            if nuevo:
                _sync_bg(anilist_sync.push_anime, nuevo)
    return out


@app.post("/api/grupos/completar")
async def grupo_completar(req: GrupoCompletarRequest):
    return await asyncio.get_running_loop().run_in_executor(executor, _completar_grupo, req.nombres)


class GrupoDeshacerRequest(BaseModel):
    antes: list[dict]


@app.post("/api/grupos/completar/deshacer")
async def grupo_completar_deshacer(req: GrupoDeshacerRequest):
    """Vuelve cada anime a como estaba antes de «Completar todo»."""
    n = 0
    for c in req.antes[:300]:
        nombre = str(c.get("nombre") or "")
        if not nombre:
            continue
        campos = {"estado_usuario": str(c.get("estado_usuario") or "pendiente"),
                  "episodios_vistos": int(c.get("episodios_vistos") or 0),
                  "fecha_fin": str(c.get("fecha_fin") or "")}
        if db.actualizar_anime(nombre, campos)[0]:
            n += 1
    return {"ok": True, "restaurados": n}


class AnadirPorIdRequest(BaseModel):
    anilist_id: int = Field(ge=1)
    tipo: str = "anime"                  # v2.18.32: también manga (desde «¿En qué orden lo leo?»)
    estado: str = "pendiente"            # v2.18.32: «Ya lo he visto» → completado


@app.post("/api/animes/por-id")
async def anadir_por_id(req: AnadirPorIdRequest):
    """v2.18.26: añadir desde Recomendaciones por su ID exacto. Antes se buscaba por
    el título que se veía («A Silent Voice») y podía caer en otra ficha o no ver que
    ya la tenías con otro nombre («Koe no Katachi»)."""
    loop = asyncio.get_running_loop()

    manga = (req.tipo or "").lower() == "manga"
    estado = req.estado if req.estado in ("pendiente", "viendo", "completado") else "pendiente"

    def _hacer():
        r = (SCRAPERS["anilist"].buscar_por_ids([req.anilist_id], media_type="MANGA" if manga else "ANIME")
             if "anilist" in SCRAPERS else {})
        ficha = (r or {}).get(req.anilist_id) if isinstance(r, dict) else None
        if not ficha:
            return None, "no encontrado"
        datos = ficha.__dict__.copy()
        if manga:
            datos["tipo"] = "manga"
        ok, msg = db.guardar_anime(datos)
        if not ok:
            return ficha.nombre, msg
        nombre = datos.get("nombre") or ficha.nombre
        if estado != "pendiente":
            fila = db.obtener_anime(nombre) if hasattr(db, "obtener_anime") else None
            if estado == "completado" and fila and not emision.puede_completar(fila):
                estado_final = "viendo"          # aún en emisión o sin estrenar: lo visto hasta hoy no
            else:
                estado_final = estado
            db.actualizar_anime(nombre, {"estado_usuario": estado_final})
        return nombre, ""

    nombre, msg = await loop.run_in_executor(executor, _hacer)
    if msg == "no encontrado":
        raise HTTPException(404, "Anime no encontrado")
    if msg:
        raise HTTPException(409 if msg == "duplicado" else 500, msg)
    return {"ok": True, "nombre": nombre}


class SecuelaIgnorarRequest(BaseModel):
    anilist_id: int = Field(ge=1)


@app.post("/api/secuelas/ignorar")
async def secuela_ignorar(req: SecuelaIgnorarRequest):
    """«No me interesa»: no se vuelve a sugerir."""
    ign = _secuelas_ignoradas() | {req.anilist_id}
    db.set_config("secuelas_ignoradas", json.dumps(sorted(ign)))
    return {"ok": True}


# ── ep_log endpoints (v2.2) ───────────────────────────────────────────────────

class FechaEpisodioRequest(BaseModel):
    episodio: int = Field(ge=1, le=100000)
    fecha: str


@app.get("/api/animes/{nombre:path}/episodios-vistos")
async def episodios_vistos(nombre: str):
    """v2.17: los episodios apuntados de un anime, con su fecha."""
    return {"episodios": db.episodios_vistos_log(nombre)}


@app.post("/api/animes/{nombre:path}/episodios-vistos")
async def cambiar_fecha_episodio(nombre: str, req: FechaEpisodioRequest):
    """v2.17: corrige el día en que viste un episodio (cuenta para el mapa de
    actividad, la racha y «Mi año en anime»)."""
    if not db.obtener_anime(nombre):
        raise HTTPException(404, "No encontrado")
    try:
        fecha = validar_fecha_vista(req.fecha)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    db.cambiar_fecha_episodio(nombre, req.episodio, fecha)
    return {"ok": True}

@app.get("/api/heatmap")
async def heatmap(dias: int = 365):
    """Heatmap estilo GitHub contributions. Devuelve solo días con actividad —
    el frontend rellena los huecos."""
    dias = max(1, min(int(dias), 730))
    return {"dias": db.ep_log_heatmap(dias), "total": db.ep_log_total(dias), "rango": dias}


@app.get("/api/streak")
async def streak():
    """Racha actual y máxima en días con al menos 1 ep visto."""
    return db.ep_log_streak()


_portadas_cache: dict[str, tuple[float, bytes, str]] = {}


@app.get("/api/portada")
async def portada(url: str):
    """v2.18.9: la portada de un anime de TU lista, servida por Miraru. La
    imagen de «Mi año en anime» se dibuja en un lienzo y el navegador no deja
    exportarlo con imágenes de webs sin CORS (salía una letra en vez de la
    portada). Solo sirve URLs que ya son la portada de algún anime guardado."""
    if not url.startswith(("https://", "http://")):
        raise HTTPException(400, "URL no válida")
    with db.get_conn() as conn:
        if not conn.execute("SELECT 1 FROM animes WHERE imagen=? LIMIT 1", (url,)).fetchone():
            raise HTTPException(404, "No es una portada de tu lista")
    hit = _portadas_cache.get(url)
    if hit and hit[0] > _time.time() - 6 * 3600:
        return Response(content=hit[1], media_type=hit[2], headers={"Cache-Control": "max-age=86400"})

    def _bajar():
        r = requests.get(url, timeout=10, headers={"User-Agent": "Mozilla/5.0", "Referer": ""}, stream=True)
        tipo = r.headers.get("Content-Type", "").split(";")[0].strip()
        if r.status_code != 200 or not tipo.startswith("image/"):
            return None, ""
        datos = r.raw.read(5 * 1024 * 1024 + 1, decode_content=True)
        if len(datos) > 5 * 1024 * 1024:
            return None, ""
        return datos, tipo
    datos, tipo = await asyncio.get_running_loop().run_in_executor(executor, _bajar)
    if not datos:
        raise HTTPException(502, "No se pudo bajar la portada")
    if len(_portadas_cache) > 60:
        _portadas_cache.clear()
    _portadas_cache[url] = (_time.time(), datos, tipo)
    return Response(content=datos, media_type=tipo, headers={"Cache-Control": "max-age=86400"})


@app.get("/api/stats/completion")
async def stats_completion():
    """«Ritmo para terminar» (v2.18.9; antes «Tiempo hasta completar», que
    parecía lo que te falta y en realidad eran animes ya terminados):
    - en_curso: lo que estás viendo, cuántos episodios te quedan y cuánto
      tardarías a tu ritmo de los últimos 30 días;
    - animes: lo que ya terminaste y en cuántos días (de ep_log: primer y
      último episodio marcado; los importados de golpe no tienen fechas)."""
    import math

    import emision
    spans = {s["nombre"]: s for s in db.ep_log_spans(min_eps=2)}
    ritmo = db.ep_log_ritmo(30)
    hechos, en_curso = [], []
    for a in db.listar_animes():
        if (a.get("tipo") or "anime") == "manga":
            continue
        estado = a.get("estado_usuario", "")
        if estado in ("completado", "completed"):
            s = spans.get(a["nombre"])
            if s:
                hechos.append({"nombre": a["nombre"], "imagen": a.get("imagen") or "",
                               "episodios": s["episodios"], "dias": s["dias"],
                               "primer": s["primer"], "ultimo": s["ultimo"]})
        elif estado in ("viendo", "watching"):
            vistos = int(a.get("episodios_vistos") or 0)
            try:
                total = int(a.get("capitulos") or 0)
            except (TypeError, ValueError):
                total = 0
            emitidos = int(emision.emitidos(a) or 0) if a.get("estado_anime") == "En emisión" else 0
            tope = emitidos or total
            if not tope or vistos >= tope:
                continue
            quedan = tope - vistos
            r = ritmo.get(a["nombre"]) or ritmo.get("_total") or 0
            en_curso.append({"nombre": a["nombre"], "imagen": a.get("imagen") or "",
                             "vistos": vistos, "total": total, "quedan": quedan,
                             "en_emision": bool(emitidos),
                             "dias_estimados": max(1, math.ceil(quedan / r)) if r else None})
    hechos.sort(key=lambda x: x["ultimo"], reverse=True)
    en_curso.sort(key=lambda x: (x["dias_estimados"] is None, x["dias_estimados"] or 0, x["quedan"]))
    return {"animes": hechos[:12], "en_curso": en_curso[:8]}


@app.get("/api/continuar")
async def continuar_viendo():
    """Animes 'viendo' priorizados por actividad reciente del usuario.
    Devuelve los que tienen progreso pero no están completos, ordenados por
    último ep loggeado (o por creado_en si nunca se loggeó nada)."""
    todos = db.listar_animes()
    candidatos = []
    for a in todos:
        estado = a.get("estado_usuario", "")
        if estado not in ("viendo", "watching"):
            continue
        # Excluir los que ya completaron
        m_tot = re.match(r"\s*(\d+)(?:\.0+)?\s*(\+?)\s*$", str(a.get("capitulos") or ""))
        total = int(m_tot.group(1)) if m_tot else 0
        vistos = int(a.get("episodios_vistos") or 0)
        if total and vistos >= total and not m_tot.group(2):
            continue
        candidatos.append(a)
    if not candidatos:
        return {"animes": []}
    # Obtener última fecha de ep_log para ordenar
    with db.get_conn() as conn:
        rows = conn.execute(
            "SELECT nombre, MAX(fecha) AS ultima FROM ep_log GROUP BY nombre"
        ).fetchall()
        last_seen = {r["nombre"]: r["ultima"] for r in rows}
    def _key(a):
        # Prioriza: 1) tiene actividad reciente, 2) creado más reciente
        return (last_seen.get(a["nombre"], "0"), a.get("creado_en") or "0")
    candidatos.sort(key=_key, reverse=True)
    # v2.17.5: primero lo que tiene episodios por ver; los que están al día
    # con lo emitido (esperando al siguiente) van detrás (sort estable).
    def _al_dia(a) -> bool:
        if (a.get("tipo") or "anime") == "manga":
            return False
        t = emision.tope(a)
        return bool(t) and int(a.get("episodios_vistos") or 0) >= t
    candidatos.sort(key=_al_dia)
    # Enriquecer con next_ep para el botón "ver ep X+1"
    out = []
    for a in candidatos[:12]:
        out.append({
            "nombre":           a["nombre"],
            "imagen":           a.get("imagen") or "",
            "capitulos":        a.get("capitulos"),
            "episodios_vistos": a.get("episodios_vistos") or 0,
            "puntuacion":       a.get("puntuacion"),
            "tipo":             a.get("tipo") or "anime",
            "estado_anime":     a.get("estado_anime") or "",
            "eps_emitidos":     emision.emitidos(a),
            "al_dia":           _al_dia(a),
            "ultima_vista":     last_seen.get(a["nombre"]),
        })
    return {"animes": out}


_notif_cache: dict = {}


class SilencioRequest(BaseModel):
    activo: bool = True
    desde: int = Field(0, ge=0, le=23)
    hasta: int = Field(8, ge=0, le=23)


class SegundoPlanoRequest(BaseModel):
    arranque: Optional[bool] = None
    avisos_windows: Optional[bool] = None
    silencio: Optional[SilencioRequest] = None


def _estado_segundo_plano() -> dict:
    import avisos_movil
    import bandeja
    import plus
    m = avisos_movil.estado()
    return {"windows": bandeja.ES_WINDOWS, "bandeja": bandeja.activa(), "store": bandeja.en_paquete(),
            "arranque": bandeja.arranque_activo(), "avisos_windows": db.get_config("avisos_windows") != "0",
            "ultimo_arranque_windows": int(db.get_config("ultimo_arranque_windows") or 0),
            # v2.18.23: si Windows tiene las notificaciones apagadas, ningún aviso se ve
            "notif_windows_apagadas": _notif_apagadas(),
            "avisos_modernos": _toast_disponible(),
            "silencio": _silencio(),
            # v2.18.18: el móvil, de un vistazo (programados = ya esperan en ntfy con su hora)
            "telegram": _telegram_estado(),
            "movil": {"activo": bool(m["activo"] and plus.activo()), "plus": plus.activo(),
                      "programados": len(_movil_programados()), "en_cola": avisos_movil.pendientes_en_cola()}}


def _notif_apagadas():
    try:
        import toast_windows
        return toast_windows.notificaciones_apagadas()
    except Exception:  # noqa: BLE001
        return None


def _toast_disponible() -> bool:
    try:
        import toast_windows
        return toast_windows.disponible()
    except Exception:  # noqa: BLE001
        return False


@app.post("/api/sistema/abrir-ajustes-notificaciones")
async def abrir_ajustes_notificaciones():
    """v2.18.23: Configuración › Sistema › Notificaciones (ahí se encienden)."""
    import bandeja
    if not bandeja.ES_WINDOWS:
        return {"ok": False}
    try:
        os.startfile("ms-settings:notifications")  # noqa: S606
        return {"ok": True}
    except Exception:  # noqa: BLE001
        return {"ok": False}


class ToastAccion(BaseModel):
    accion: str
    k: str = ""
    nombre: str = ""
    ep: str = ""
    u: str = ""


@app.post("/api/toast/accion")
async def toast_accion(req: ToastAccion, request: Request):
    """v2.18.23: lo que piden los botones de los avisos modernos (miraru_url.py).
    Solo desde este PC y con la clave de los enlaces (una web no puede usarlo)."""
    import bandeja
    import toast_windows
    host = (request.client.host if request.client else "") or ""
    if host not in ("127.0.0.1", "::1", "localhost", "testclient"):
        raise HTTPException(403, "Solo desde este PC")
    if not toast_windows.clave_valida(req.k):
        raise HTTPException(403, "Clave no válida")
    if req.accion == "ping":
        db.set_config("toast_ultimo_ping", str(int(_time.time())))
        return {"ok": True}
    if req.accion == "abrir":
        u = req.u if req.u.startswith("/") and not req.u.startswith("//") else "/app"
        abrir = bandeja._estado.get("abrir")
        try:
            if abrir:
                abrir(u)
            else:
                import webbrowser
                webbrowser.open(f"http://127.0.0.1:{os.environ.get('MIRARU_PUERTO') or 8765}{u}")
        except Exception as e:  # noqa: BLE001
            _sync_log.warning("toast abrir: %s", e)
        return {"ok": True}
    if req.accion != "visto":
        raise HTTPException(400, "Acción desconocida")
    try:
        ep = int(req.ep)
    except (TypeError, ValueError):
        raise HTTPException(400, "Episodio no válido") from None
    if not db.obtener_anime(req.nombre):
        raise HTTPException(404, "No encontrado")
    r = await _marcar_desde_aviso(req.nombre, ep)
    q = urllib.parse.quote(req.nombre, safe="")
    if r.get("ok") and not r.get("ya"):
        _hilo_aviso(f"✓ {req.nombre}"[:63], f"Episodio {ep} marcado como visto.", "/app#anime=" + q)
    elif not r.get("ok") and "episodios_vistos" in r:
        _hilo_aviso(f"✓ {req.nombre}"[:63], f"Vas por el episodio {r['episodios_vistos']}: ábrelo para marcar el que toque.",
                    "/app#anime=" + q)
    elif not r.get("ok"):
        _hilo_aviso(req.nombre[:63], str(r.get("detalle") or "")[:200], "/app#anime=" + q)
    return r


async def _marcar_desde_aviso(nombre: str, ep: int) -> dict:
    """«Marcar ep N como visto» desde un aviso (Windows o Telegram). Solo suma si
    vas justo por el episodio anterior: pulsar dos veces o un aviso viejo no suman."""
    anime = db.obtener_anime(nombre)
    if not anime:
        return {"ok": False, "detalle": "No está en tu lista"}
    vistos = int(anime.get("episodios_vistos") or 0)
    if vistos >= ep:
        return {"ok": True, "ya": True, "episodios_vistos": vistos}
    if vistos != ep - 1:
        return {"ok": False, "episodios_vistos": vistos}
    try:
        await plus_episodio(nombre)
    except HTTPException as e:
        return {"ok": False, "detalle": e.detail}
    return {"ok": True, "episodios_vistos": ep}


def _hilo_aviso(titulo: str, texto: str, url: str) -> None:
    """Confirmación tras pulsar un botón (sin bloquear la respuesta)."""
    import bandeja
    threading.Thread(target=bandeja.avisar, args=(titulo, texto, url), daemon=True).start()


@app.get("/api/notif/registro")
async def notif_registro():
    """v2.18.18: los últimos avisos mandados (Windows y móvil) y si salieron bien."""
    import avisos_movil
    return {"registro": list(reversed(avisos_movil.registro())), "programados": _movil_programados()}


def _arranque_por_defecto() -> None:
    """v2.18.18: «Abrir al encender el PC» viene encendido de serie (una sola vez:
    si luego lo apagas, se respeta). Así los avisos llegan sin tener que acordarse
    de abrir Miraru. En la Store lo hace el manifiesto (StartupTask Enabled)."""
    import bandeja
    if bandeja.ES_WINDOWS and not bandeja.en_paquete():
        try:   # v2.18.20: de la entrada Run (Windows se la saltaba) al acceso directo de Inicio
            if bandeja.migrar_arranque():
                _sync_log.info("Abrir al encender el PC: ahora con acceso directo en Inicio")
        except Exception:  # noqa: BLE001
            pass
    if db.get_config("arranque_por_defecto") or not bandeja.ES_WINDOWS or bandeja.en_paquete():
        return
    db.set_config("arranque_por_defecto", "1")
    if bandeja.arranque_activo() is False:
        bandeja.poner_arranque(True)


@app.get("/api/sistema/segundo-plano")
async def segundo_plano_estado():
    """v2.18.12: icono en la bandeja, «Abrir al encender el PC» y avisos de Windows."""
    return _estado_segundo_plano()


@app.post("/api/sistema/segundo-plano")
async def segundo_plano_cambiar(req: SegundoPlanoRequest):
    import bandeja
    if req.avisos_windows is not None:
        db.set_config("avisos_windows", "1" if req.avisos_windows else "0")
    if req.silencio is not None:
        db.set_config("avisos_silencio", json.dumps({"activo": req.silencio.activo, "desde": req.silencio.desde,
                                                     "hasta": req.silencio.hasta}))
    abre_ajustes = False
    if req.arranque is not None:
        db.set_config("arranque_por_defecto", "1")
    if req.arranque is not None and bandeja.poner_arranque(req.arranque) is None:   # Store: lo lleva Windows
        bandeja.abrir_ajustes_arranque()
        abre_ajustes = True
    return {**_estado_segundo_plano(), "abre_ajustes": abre_ajustes}


@app.post("/api/sistema/aviso-prueba")
async def segundo_plano_prueba():
    import bandeja
    # v2.18.23: el aviso moderno tarda ~1 s (PowerShell): fuera del bucle de eventos.
    ok = await asyncio.get_running_loop().run_in_executor(
        executor, lambda: bandeja.avisar("🔔 Miraru", "Así te avisaré cuando salga un episodio, aunque Miraru esté cerrado."))
    return {"ok": ok, "notif_windows_apagadas": _notif_apagadas()}


@app.get("/api/resumen/semana")
async def resumen_semana():
    """v2.18.13: tu semana (tarjeta en /app y aviso del lunes)."""
    import resumen
    r = resumen.semana()
    semana_iso = f"{datetime.date.today().isocalendar()[0]}-{datetime.date.today().isocalendar()[1]}"
    r["visto"] = db.get_config("resumen_semana_cerrado") == semana_iso
    return r


@app.post("/api/resumen/semana/cerrar")
async def resumen_semana_cerrar():
    hoy = datetime.date.today()
    db.set_config("resumen_semana_cerrado", f"{hoy.isocalendar()[0]}-{hoy.isocalendar()[1]}")
    return {"ok": True}


@app.get("/api/a-medias")
async def a_medias():
    """v2.18.13: lo que estás viendo y llevas 14 días o más sin tocar."""
    import resumen
    return {"a_medias": resumen.a_medias()[:8]}


@app.get("/api/seguridad/bloqueados")
async def seguridad_bloqueados():
    """v2.18.13: webs que intentaron cambiar cosas en Miraru y se bloquearon."""
    return seguridad.resumen()


@app.get("/api/notif/check")
async def notif_check(refrescar: bool = False):
    """Lo que enseña el panel de Avisos (v2.18.8):
    - pendientes: episodios ya emitidos que aún no has visto (de lo que vigilas);
    - proximos: cuándo sale el siguiente episodio de lo que vigilas;
    - vigilados: de qué animes te avisa y por qué (campanita o «lo estás viendo»).
    Lo que dice AniList se guarda 10 min; los episodios vistos se miran siempre."""
    activos = db.listar_con_notif()
    vigilados = [{"nombre": a["nombre"], "imagen": a.get("imagen") or "", "motivo": a["motivo"]}
                 for a in activos]
    nativos = _avisos_windows()
    if not activos:
        return {"pendientes": [], "proximos": [], "vigilados": [], "nativos": nativos}
    loop = asyncio.get_running_loop()
    ck = "notif_eps:" + "|".join(sorted(a["nombre"] for a in activos))
    fresco = _notif_cache.get(ck + ":t", 0) > _time.time() - 600
    info = _notif_cache.get(ck) if fresco and not refrescar else None
    if info is None:
        info = await loop.run_in_executor(executor, _fetch_ultimos_episodios, activos)
        _notif_cache.clear()
        _notif_cache[ck], _notif_cache[ck + ":t"] = info, _time.time()

    pendientes, proximos = [], []
    now_ts = _time.time()
    for a in activos:
        meta = info.get(a["nombre"])
        if not meta:
            continue
        vistos = int(a.get("episodios_vistos") or 0)
        if (meta.get("next_at") or 0) > now_ts and meta.get("next_ep"):
            proximos.append({"nombre": a["nombre"], "imagen": a.get("imagen") or "",
                             "ep": int(meta["next_ep"]), "at": int(meta["next_at"])})
        ultimo_emitido = _ultimo_emitido(meta, now_ts)
        if ultimo_emitido is not None and ultimo_emitido > vistos:
            pendientes.append({
                "nombre":          a["nombre"],
                "imagen":          a.get("imagen") or "",
                "episodios_vistos": vistos,
                "ultimo_emitido":  ultimo_emitido,
                "siguiente":       vistos + 1,
                "nuevos":          ultimo_emitido - vistos,
            })
    proximos.sort(key=lambda x: x["at"])
    try:   # v2.18.16: para el menú de la bandeja («Ver avisos · 3 nuevos»), sin red
        db.set_config("avisos_pendientes", str(len(pendientes)))
    except Exception:  # noqa: BLE001
        pass
    return {"pendientes": pendientes, "proximos": proximos[:8], "vigilados": vigilados, "nativos": nativos}


class _Vigilar(BaseModel):
    nombre: str
    activo: bool


@app.post("/api/notif/vigilar")
async def notif_vigilar(req: _Vigilar):
    """v2.18.8: avisar (o no) de un anime desde el panel de Avisos."""
    if not db.obtener_anime(req.nombre):
        raise HTTPException(404, "No encontrado")
    db.notif_vigilar(req.nombre, req.activo)
    _notif_cache.clear()
    return {"ok": True}


_QUERY_ULTIMOS_EPS = """
query ($ids: [Int]) {
  Page(perPage: 50) {
    media(id_in: $ids, type: ANIME) { id episodes status endDate { year month day } nextAiringEpisode { airingAt episode } }
  }
}"""


def _fetch_ultimos_episodios(animes: list, max_resolver: int = 5,
                             sleep=_time.sleep) -> dict:
    """Para cada anime devuelve {nombre: {total, next_ep, next_at}}.

    Antes hacía una query con un alias `Media(search:)` por nombre, pero AniList
    responde 404 a TODA la query si un solo título no casa (p. ej. nombres de
    AnimeFLV como "Black Clover (TV)"): todos los alias volvían null y ninguna
    notificación funcionaba. Ahora:
      1. Animes sin `anilist_id` se resuelven por búsqueda (con variantes de
         título) y se guarda el ID — máx. `max_resolver` por llamada.
      2. Una query `Page(media(id_in:))` por cada 50 IDs; los IDs que no
         existan simplemente no aparecen, sin romper el resto.
    Acepta dicts de anime o nombres sueltos (compatibilidad)."""
    items = [a if isinstance(a, dict) else {"nombre": a} for a in (animes or [])]
    if not items:
        return {}
    anilist = SCRAPERS.get("anilist")
    resueltos = 0
    for a in items:
        if a.get("anilist_id") or not anilist or resueltos >= max_resolver:
            continue
        resueltos += 1
        try:
            r = _resolver_en_anilist(a["nombre"], anilist=anilist)
            if r and r.anilist_id:
                a["anilist_id"] = r.anilist_id
                db.refrescar_metadata_anime(a["nombre"], {"anilist_id": r.anilist_id})
        except Exception:
            pass
        _al_mod.esperar_cupo(1, sleep)

    por_id: dict[int, list[str]] = {}
    for a in items:
        try:
            aid = int(a.get("anilist_id") or 0)
        except (TypeError, ValueError):
            aid = 0
        if aid:
            por_id.setdefault(aid, []).append(a["nombre"])
    out: dict = {}
    ids = list(por_id)
    try:
        for i in range(0, len(ids), 50):
            data = _anilist(_QUERY_ULTIMOS_EPS, {"ids": ids[i:i + 50]}, timeout=15)
            for m in ((data or {}).get("Page") or {}).get("media") or []:
                if not m or not m.get("id"):
                    continue
                nae = m.get("nextAiringEpisode") or {}
                ed = m.get("endDate") or {}
                fin = 0
                if ed.get("year") and ed.get("month") and ed.get("day"):
                    try:
                        fin = datetime.datetime(int(ed["year"]), int(ed["month"]), int(ed["day"])).timestamp()
                    except (ValueError, OverflowError):
                        fin = 0
                meta = {
                    "total":   m.get("episodes") or 0,
                    "next_ep": nae.get("episode") or 0,
                    "next_at": nae.get("airingAt") or 0,
                    "status":  m.get("status") or "",
                    "fin":     fin,
                }
                for nombre in por_id.get(int(m["id"]), []):
                    out[nombre] = meta
    except Exception as e:
        _sync_log.warning("_fetch_ultimos_episodios: %s", e)
    return out


# ── Animes relacionados ───────────────────────────────────────────────────────

@app.get("/api/animes/{nombre:path}/relacionados")
async def relacionados(nombre: str):
    anime = db.obtener_anime(nombre)
    if not anime:
        raise HTTPException(404, "No encontrado")
    src_genres = {g.strip() for g in generos.separar(anime.get("genero")) if g.strip()}
    if not src_genres:
        return {"relacionados": [], "base": nombre, "generos": []}
    scored = []
    for a in db.listar_animes():
        if a["nombre"] == nombre:
            continue
        ag = {g.strip() for g in generos.separar(a.get("genero")) if g.strip()}
        n = len(src_genres & ag)
        if n > 0:
            scored.append((n, a))
    scored.sort(key=lambda x: -x[0])
    return {"relacionados": [a for _, a in scored[:8]], "base": nombre, "generos": sorted(src_genres)}


# ── Datos extra de AniList: trailer, streaming, similares ──────────────────────
# Una sola llamada a AniList sirve para tres cosas que antes no mostrábamos en la
# ficha: el tráiler (YouTube/Dailymotion), las plataformas donde verlo y las
# recomendaciones "a quien le gustó X también vio Y".

def _trailer_url(tr: Optional[dict]) -> str:
    """Construye la URL del tráiler a partir de {site, id} de AniList."""
    if not tr:
        return ""
    site = (tr.get("site") or "").lower()
    vid = tr.get("id") or ""
    if not vid:
        return ""
    if site == "youtube":
        return f"https://www.youtube.com/watch?v={vid}"
    if site == "dailymotion":
        return f"https://www.dailymotion.com/video/{vid}"
    return ""


def _fetch_extra(nombre: str, anilist_id: int = 0) -> dict:
    """Trailer + enlaces de streaming + animes similares para un título.
    v2.12: también la fecha de estreno (límite inferior de «Fecha inicio»)."""
    query = """query($search: String, $id: Int) {
      Media(search: $search, id: $id, type: ANIME) {
        siteUrl
        startDate { year month day }
        trailer { id site thumbnail }
        externalLinks { site url }
        recommendations(sort: RATING_DESC, perPage: 8) {
          nodes { mediaRecommendation {
            isAdult genres
            title { romaji english }
            coverImage { medium }
            siteUrl averageScore
          } }
        }
      }
    }"""
    variables = {"id": int(anilist_id)} if anilist_id else {"search": nombre}
    m = _anilist(query, variables, timeout=12).get("Media")
    if not m:
        return {"trailer": "", "streaming": [], "similar": [], "siteUrl": "", "estreno": ""}

    trailer = _trailer_url(m.get("trailer"))

    # Solo plataformas de streaming reconocibles (no wikis/redes)
    known = {"Crunchyroll", "Netflix", "Amazon Prime Video", "Disney Plus",
             "Funimation", "HIDIVE", "Hulu", "Bilibili TV", "VRV", "Max", "YouTube"}
    streaming = []
    for l in (m.get("externalLinks") or []):
        site = l.get("site") or ""
        url = l.get("url") or ""
        if site in known and url:
            streaming.append({"site": site, "url": url})

    similar = []
    for node in ((m.get("recommendations") or {}).get("nodes") or []):
        mr = node.get("mediaRecommendation")
        if not mr or adulto.es_adulto(mr):
            continue
        t = mr.get("title") or {}
        titulo = t.get("english") or t.get("romaji") or ""
        if not titulo:
            continue
        similar.append({
            "nombre": titulo,
            "imagen": (mr.get("coverImage") or {}).get("medium") or "",
            "link": mr.get("siteUrl") or "",
            "puntuacion": round((mr.get("averageScore") or 0) / 10, 1),
        })

    return {"trailer": trailer, "streaming": streaming[:6],
            "similar": similar[:8], "siteUrl": m.get("siteUrl") or "",
            "estreno": _fecha_anilist(m.get("startDate"))}


def _fecha_anilist(d: Optional[dict]) -> str:
    """{year, month, day} de AniList → "AAAA-MM-DD" (el día/mes que falte, 1)."""
    if not d or not d.get("year"):
        return ""
    try:
        return datetime.date(int(d["year"]), int(d.get("month") or 1),
                             int(d.get("day") or 1)).isoformat()
    except (TypeError, ValueError):
        return ""


@app.get("/api/animes/{nombre:path}/extra")
async def anime_extra(nombre: str):
    """Datos de AniList que enriquecen la ficha: tráiler, dónde verlo y similares.
    Cacheado 5 min porque cada apertura de ficha lo pediría si no."""
    anime = db.obtener_anime(nombre)
    titulo = anime.get("nombre") if anime else nombre
    aid = int((anime or {}).get("anilist_id") or 0)
    if anime and (anime.get("tipo") or "anime") == "manga":
        aid = 0   # el id es de un manga; la consulta pide ANIME
    ck = f"extra:{aid or titulo.lower().strip()}"
    cached = _cache_get(ck)
    if cached:
        return cached
    loop = asyncio.get_running_loop()
    result = await loop.run_in_executor(executor, _fetch_extra, titulo, aid)
    _cache_set(ck, result)
    return result


# ── Puntuaciones externas (AniList, MAL/Jikan, Kitsu) ──────────────────────────

def _fetch_score_anilist(nombre: str) -> dict:
    """AniList: averageScore (0-100) y meanScore (0-100)."""
    query = """query($search: String) {
      Media(search: $search, type: ANIME) {
        averageScore meanScore siteUrl
      }
    }"""
    try:
        data, _ = _anilist_con_error(query, {"search": nombre}, timeout=10)
        m = data.get("Media") or {}
        avg = m.get("averageScore")  # 0-100 o None
        mean = m.get("meanScore")
        score_raw = avg or mean
        return {
            "score": round(score_raw / 10, 1) if score_raw else None,
            "score_raw": score_raw,
            "url": m.get("siteUrl") or "",
        }
    except Exception:
        return {"score": None, "score_raw": None, "url": ""}


def _fetch_score_mal(nombre: str) -> dict:
    """MAL vía Jikan v4: score ya viene en escala 1-10."""
    from scrapers import jikan as _jk
    if _jk.caida():
        return {"score": None, "score_raw": None, "url": ""}
    try:
        from scrapers.net import make_session
        s = make_session(total=1, backoff=0.3)
        resp = s.get(
            "https://api.jikan.moe/v4/anime",
            params={"q": nombre, "limit": 3, "sfw": True},
            headers={"User-Agent": f"AnimeTracker/{VERSION}", "Accept-Encoding": "identity"},
            timeout=(4, 8),
        )
        resp.raise_for_status()
        items = resp.json().get("data", [])
        if not items:
            return {"score": None, "score_raw": None, "url": ""}
        a = items[0]
        sc = a.get("score")  # 1-10 float o None
        return {
            "score": round(sc, 1) if sc else None,
            "score_raw": sc,
            "url": a.get("url") or "",
        }
    except Exception:
        return {"score": None, "score_raw": None, "url": ""}


def _fetch_score_kitsu(nombre: str) -> dict:
    """Kitsu: averageRating viene en escala 0-100."""
    try:
        from scrapers.net import make_session
        s = make_session(total=1, backoff=0.3)
        resp = s.get(
            "https://kitsu.io/api/edge/anime",
            params={
                "filter[text]": nombre,
                "page[limit]": 3,
                "fields[anime]": "canonicalTitle,averageRating,slug",
            },
            headers={
                "User-Agent": f"AnimeTracker/{VERSION}",
                "Accept": "application/vnd.api+json",
                "Accept-Encoding": "identity",
            },
            timeout=12,
        )
        resp.raise_for_status()
        items = resp.json().get("data", [])
        if not items:
            return {"score": None, "score_raw": None, "url": ""}
        attrs = items[0].get("attributes") or {}
        raw = attrs.get("averageRating")  # "83.41" string or None
        slug = attrs.get("slug") or ""
        score = None
        score_raw = None
        if raw:
            try:
                val = float(raw)
                score_raw = val
                score = round(val / 10, 1)  # → 0-10
            except (ValueError, TypeError):
                pass
        return {
            "score": score,
            "score_raw": score_raw,
            "url": f"https://kitsu.io/anime/{slug}" if slug else "",
        }
    except Exception:
        return {"score": None, "score_raw": None, "url": ""}


_SCORE_VACIO = {"score": None, "score_raw": None, "url": ""}
_SCORES_LIMITE = 12      # segundos como mucho para las tres fuentes juntas


def _combinar_scores(anilist: dict, mal: dict, kitsu: dict) -> dict:
    scores = [s["score"] for s in [anilist, mal, kitsu] if s["score"] is not None]
    media = round(sum(scores) / len(scores), 1) if scores else None
    return {"anilist": anilist, "mal": mal, "kitsu": kitsu, "media": media}


async def _scores_en_paralelo(nombre: str) -> dict:
    """Las tres fuentes a la vez y con un tope total. Antes iban una detrás de
    otra con 3 reintentos: con Jikan inaccesible la ficha esperaba más de 40 s."""
    loop = asyncio.get_running_loop()

    async def _una(fn):
        try:
            return await asyncio.wait_for(loop.run_in_executor(executor, fn, nombre),
                                          timeout=_SCORES_LIMITE)
        except Exception:
            return dict(_SCORE_VACIO)
    a, m, k = await asyncio.gather(_una(_fetch_score_anilist), _una(_fetch_score_mal),
                                   _una(_fetch_score_kitsu))
    return _combinar_scores(a, m, k)



@app.get("/api/animes/{nombre:path}/scores")
async def anime_scores(nombre: str):
    """Puntuaciones de un anime en AniList, MAL y Kitsu + media general.
    Incluye la puntuación del usuario si la tiene. Cacheado 30 min."""
    anime = db.obtener_anime(nombre)
    titulo = anime.get("nombre") if anime else nombre
    ck = f"scores:{titulo.lower().strip()}"
    cached = _cache_get(ck)
    if cached:
        # Siempre actualizar la nota del usuario (puede haber cambiado)
        if anime:
            cached["usuario"] = anime.get("puntuacion") or None
        return cached
    result = await _scores_en_paralelo(titulo)
    # Nota del usuario
    result["usuario"] = (anime.get("puntuacion") or None) if anime else None
    # Si ninguna fuente respondió no se cachea: a los 5 min se vuelve a intentar.
    hay_alguna = any(result[f]["score"] is not None or result[f]["url"] for f in ("anilist", "mal", "kitsu"))
    _cache_set(ck, result, ttl=1800 if hay_alguna else 300)
    return result


# ── Recomendaciones (AniList trending filtrado por géneros del usuario) ────────

@app.get("/api/recomendaciones")
async def api_recomendaciones(pagina: int = 1):
    animes = db.listar_animes()
    genre_weight: Counter = Counter()
    nombres_existentes = set()
    anilist_ids_existentes = set()
    for a in animes:
        nombres_existentes.add(a["nombre"].lower().strip())
        nombres_existentes.add(db.clave_nombre(a["nombre"] or ""))   # v2.18.26: «Haikyuu!!» = «HAIKYU!!»
        aid = a.get("anilist_id")
        if aid:
            anilist_ids_existentes.add(int(aid))
    for a in animes:
        if a.get("estado_usuario") in ("completado","completed","viendo","watching"):
            bonus = 2 if (a.get("puntuacion") or 0) >= 8 else 1
            for g in generos.separar(a.get("genero")):
                g = g.strip()
                if g:
                    genre_weight[g] += bonus
    top_genres = [g for g, _ in genre_weight.most_common(5)]
    if not top_genres:
        top_genres = ["Action", "Adventure", "Fantasy"]
    loop = asyncio.get_running_loop()
    pagina = max(1, min(int(pagina), 10))
    result = await loop.run_in_executor(executor, _fetch_recomendaciones, top_genres, nombres_existentes,
                                        anilist_ids_existentes, pagina)
    return result


def _fetch_recomendaciones(top_genres: list, existentes: set, existentes_ids: set | None = None,
                           pagina: int = 1) -> dict:
    """v2.18.9: por páginas («+ Ver más»): cada página son 30 de AniList, de las
    que se quitan las que ya tienes."""
    try:
        # v2.18.26: genre_in de AniList exige TODOS los géneros a la vez: con tus 5
        # favoritos solo salían rarezas (y con un mínimo de popularidad, nada). Ahora
        # una búsqueda por cada uno de tus 3 géneros principales (alias = 1 punto de
        # cupo cada una) y se ordena por cuántos de tus géneros toca y lo que se ve.
        base = top_genres[:3]
        campos = """id title { romaji english } format description(asHtml:false)
                    coverImage { large } siteUrl genres episodes status averageScore popularity trending"""
        partes = [f"""g{i}: Page(page:$page, perPage:20) {{ pageInfo {{ hasNextPage }}
            media(sort:TRENDING_DESC, type:ANIME, genre_in:[$g{i}], isAdult:false,
                  status_in:[RELEASING,NOT_YET_RELEASED,FINISHED], popularity_greater:4000,
                  format_in:[TV,MOVIE,ONA,TV_SHORT]) {{ {campos} }} }}""" for i in range(len(base))]
        decl = ", ".join(f"$g{i}: String" for i in range(len(base)))
        query = f"query($page: Int, {decl}) {{ {' '.join(partes)} }}"
        variables = {"page": pagina, **{f"g{i}": g for i, g in enumerate(base)}}
        data, fallo = _anilist_con_error(query, variables, timeout=15)
        vistos_ids, items, hay_mas = set(), [], False
        favoritos = {g.lower() for g in top_genres}
        for i in range(len(base)):
            pag = data.get(f"g{i}") or {}
            hay_mas = hay_mas or bool((pag.get("pageInfo") or {}).get("hasNextPage"))
            for m in pag.get("media") or []:
                if m.get("id") in vistos_ids:
                    continue
                vistos_ids.add(m.get("id"))
                items.append(m)
        for m in items:
            toca = len({g.lower() for g in (m.get("genres") or [])} & favoritos)
            m["_orden"] = toca * 1000 + min(m.get("trending") or 0, 999)
        items.sort(key=lambda m: -m["_orden"])
        hay_mas = hay_mas and pagina < 10
        if not items:
            if pagina > 1:
                return {"recomendaciones": [], "hay_mas": False, "pagina": pagina,
                        "generos_base": [generos.nombre(g) for g in top_genres]}
            return _recomendaciones_respaldo(top_genres, existentes, fallo)
        recos = []
        for a in items:
            t = a.get("title") or {}
            titulo_en = (t.get("english") or "").strip()
            titulo_ro = (t.get("romaji") or "").strip()
            titulo = titulo_en or titulo_ro
            # Descartar si CUALQUIER variante del título o ID ya está en la biblioteca
            if titulo_en.lower() in existentes or titulo_ro.lower() in existentes:
                continue
            if ({db.clave_nombre(titulo_en), db.clave_nombre(titulo_ro)} - {""}) & existentes:
                continue
            media_id = a.get("id")
            if existentes_ids and media_id and int(media_id) in existentes_ids:
                continue
            desc = re.sub(r"<[^>]+>", "", (a.get("description") or ""))[:250]
            recos.append({
                "id": media_id,
                "nombre": titulo,
                "imagen": (a.get("coverImage") or {}).get("large") or "",
                "genero": ", ".join(a.get("genres") or []),
                "sinopsis": desc,
                "episodios": a.get("episodes") or "?",
                "formato": a.get("format") or "",
                "puntuacion_global": round((a.get("averageScore") or 0) / 10, 1),
                "estado_anime": {"RELEASING":"En emisión","FINISHED":"Finalizado","NOT_YET_RELEASED":"Próximamente"}.get(a.get("status",""),""),
                "link": a.get("siteUrl") or "",
                "trending": a.get("_orden") or 0,
            })
        recos.sort(key=lambda x: -x["trending"])
        return {"recomendaciones": recos[:15] if pagina == 1 else recos, "generos_base": [generos.nombre(g) for g in top_genres],
                "fuente": "AniList", "pagina": pagina, "hay_mas": hay_mas or (pagina == 1 and len(recos) > 15),
                "sobrantes": recos[15:] if pagina == 1 else []}
    except Exception as e:
        _sync_log.warning("Recomendaciones error: %s", e)
        return _recomendaciones_respaldo(top_genres, existentes, str(e)[:200])


def _recomendaciones_respaldo(top_genres: list, existentes: set, motivo: str) -> dict:
    """Kitsu cuando AniList no responde. Nunca lanza."""
    import fuentes_respaldo
    try:
        recos = fuentes_respaldo.recomendaciones(top_genres, existentes)
        return {
            "recomendaciones": recos[:15],
            "generos_base": [generos.nombre(g) for g in top_genres],
            "fuente": "Kitsu",
            "aviso": ("Ahora mismo hay menos datos de lo normal: estas "
                      "recomendaciones pueden ser menos precisas.") if recos else "",
        }
    except Exception as e:
        _sync_log.warning("Respaldo de recomendaciones (Kitsu): %s", e)
        return {"recomendaciones": [], "generos_base": [generos.nombre(g) for g in top_genres],
                "error": "Ahora mismo no se pueden cargar los datos. Inténtalo en un rato."}


def _anilist_por_ids(ids: list) -> dict:
    """Enriquece varios animes en UNA sola consulta a AniList (id_in).
    Devuelve {id: {imagen, sinopsis, episodios, puntuacion_global, link, estado_anime}}."""
    if not ids:
        return {}
    try:
        query = """query($ids:[Int]){ Page(page:1, perPage:50){
          media(id_in:$ids, type:ANIME){
            id title{romaji english} description(asHtml:false)
            coverImage{large} siteUrl episodes averageScore status
          } } }"""
        data = _anilist(query, {"ids": ids}, timeout=15)
        out = {}
        for a in (data.get("Page") or {}).get("media", []):
            desc = re.sub(r"<[^>]+>", "", (a.get("description") or ""))[:300]
            out[a.get("id")] = {
                "imagen":            (a.get("coverImage") or {}).get("large") or "",
                "sinopsis":          desc,
                "episodios":         a.get("episodes") or "?",
                "puntuacion_global": round((a.get("averageScore") or 0) / 10, 1),
                "link":              a.get("siteUrl") or "",
                "estado_anime":      {"RELEASING": "En emisión", "FINISHED": "Finalizado",
                                      "NOT_YET_RELEASED": "Próximamente"}.get(a.get("status", ""), ""),
            }
        return out
    except Exception as e:
        _sync_log.warning("AniList por ids: %s", e)
        return {}


_TTL_FICHAS_GATEWAY = 12 * 3600      # portadas de una lista fija: cambian nunca


async def _fichas_gateway(pares: list) -> tuple:
    """Portadas y sinopsis de los animes "puerta de entrada".

    `pares` son (id de AniList, título). Devuelve ({id: ficha}, aviso).

    Se cachea aparte del resto de la respuesta porque es la única parte cara y
    la única que NO depende del usuario: la lista de gateway es fija, solo
    cambia el orden según sus géneros. Sin caché, cada visita a la pantalla
    costaba ~3 s (con AniList caído son 13 búsquedas a Kitsu, una por título).
    """
    if not pares:
        return {}, ""

    clave = "gateway:fichas"
    guardado = _cache_get(clave)
    if guardado is not None:
        return guardado

    loop = asyncio.get_running_loop()
    ids = [i for i, _t in pares]
    datos = await loop.run_in_executor(executor, _anilist_por_ids, ids)

    # Los ids de gateway_anime son de AniList, así que si AniList está caído no
    # hay portadas y la pantalla queda con títulos pero sin imágenes. Kitsu no
    # entiende esos ids: hay que buscar por título, solo para los que falten y
    # en paralelo (en serie serían 13 peticiones encadenadas).
    faltan = [(i, t) for i, t in pares if not (datos.get(i) or {}).get("imagen")]
    aviso = ""
    if faltan:
        import fuentes_respaldo
        tareas = [loop.run_in_executor(executor, fuentes_respaldo.ficha_por_titulo, t)
                  for _i, t in faltan]
        rellenos = await asyncio.gather(*tareas, return_exceptions=True)
        recuperadas = 0
        for (anime_id, _t), relleno in zip(faltan, rellenos, strict=True):
            if isinstance(relleno, dict) and relleno.get("imagen"):
                datos.setdefault(anime_id, {}).update(relleno)
                recuperadas += 1
        if recuperadas:
            aviso = "Ahora mismo hay menos datos de lo normal: puede que falte alguna portada."

    # Solo se cachea si se consiguió algo: guardar un resultado vacío dejaría la
    # pantalla sin portadas durante 12 h por un corte de red de un segundo.
    # v2.18.26: si faltaron datos (AniList caído), solo 10 min: antes el aviso «hay
    # menos datos de lo normal» se quedaba 12 h aunque AniList ya hubiera vuelto.
    if any(f.get("imagen") for f in datos.values()):
        _cache_set(clave, (datos, aviso), ttl=600 if (aviso or len(datos) < len(pares)) else _TTL_FICHAS_GATEWAY)
    return datos, aviso


_TOP_CACHE: dict = {}


@app.get("/api/recomendaciones/top")
async def api_reco_top():
    """v2.18.9: «Animes mejor valorados»: los 100 (antes 50) con mejor nota media de AniList
    (con un mínimo de popularidad para que no se cuelen rarezas con 40 votos).
    Los que ya tienes salen marcados, no se quitan: es un ranking."""
    aviso = ""
    if _TOP_CACHE.get("t", 0) > _time.time() - 12 * 3600 and _TOP_CACHE.get("d"):
        items = _TOP_CACHE["d"]
    else:
        # v2.18.32: los 100 (dos páginas de 50 en una sola consulta).
        _campos = """media(sort:SCORE_DESC, type:ANIME, isAdult:false, popularity_greater:20000, format_in:[TV,MOVIE,ONA,OVA,TV_SHORT]) {
              id title { romaji english } coverImage { large } siteUrl genres episodes format
              averageScore popularity seasonYear }"""
        q = "query { p1: Page(page:1, perPage:50) { " + _campos + " } p2: Page(page:2, perPage:50) { " + _campos + " } }"
        data, fallo = await asyncio.get_running_loop().run_in_executor(
            executor, lambda: _anilist_con_error(q, {}, timeout=20))
        items = []
        _medias = [m for k in ("p1", "p2", "Page") for m in (((data or {}).get(k) or {}).get("media") or [])]
        _vistos_top: set = set()
        for m in _medias:
            if not m or m.get("id") in _vistos_top:
                continue
            _vistos_top.add(m.get("id"))
            t = m.get("title") or {}
            items.append({"id": m.get("id"), "nombre": (t.get("english") or t.get("romaji") or "").strip(),
                          "romaji": (t.get("romaji") or "").strip(),
                          "imagen": (m.get("coverImage") or {}).get("large") or "",
                          "generos": [generos.nombre(g) for g in (m.get("genres") or [])[:3]],
                          "episodios": m.get("episodes") or None, "formato": m.get("format") or "",
                          "anio": m.get("seasonYear"), "puntuacion_global": round((m.get("averageScore") or 0) / 10, 1),
                          "link": m.get("siteUrl") or ""})
        aviso = ""
        if items:
            db.set_config("reco_top_cache", json.dumps(items, ensure_ascii=False))
        else:
            # v2.18.26: AniList no contesta → el último ranking bueno (cambia poco)
            try:
                items = json.loads(db.get_config("reco_top_cache") or "[]")
            except ValueError:
                items = []
            if not items:
                return {"top": [], "error": "Ahora mismo no se puede cargar el ranking. Inténtalo en un rato."}
            aviso = "Ranking guardado de otro día: ahora mismo no se puede actualizar."
            _sync_log.info("Ranking: %s (se usa el guardado)", fallo)
        if not aviso:
            _TOP_CACHE.update(t=_time.time(), d=items)
    animes = db.listar_animes()
    ids = {int(a["anilist_id"]) for a in animes if a.get("anilist_id")}
    claves = {db.clave_nombre(a.get("nombre") or "") for a in animes}
    out = []
    for i, it in enumerate(items, 1):
        en = (it["id"] in ids) or db.clave_nombre(it["nombre"]) in claves or db.clave_nombre(it["romaji"]) in claves
        out.append({**it, "puesto": i, "en_lista": en})
    return {"top": out, **({"aviso": aviso} if aviso else {})}


@app.get("/api/recomendaciones/principiante")
async def api_reco_principiante():
    """Para quien empieza en el anime: pick 'empieza por aquí' + animes puerta de
    entrada, ordenados por tus géneros favoritos (o un orden curado si aún no
    tienes historial). Enriquecido con portadas/sinopsis de AniList."""
    import gateway_anime
    animes = db.listar_animes()
    genre_weight: Counter = Counter()
    for a in animes:
        if a.get("estado_usuario") in ("completado", "completed", "viendo", "watching"):
            for g in generos.separar(a.get("genero")):
                g = g.strip()
                if g:
                    genre_weight[g] += 1
    top_genres = [g for g, _ in genre_weight.most_common(5)]
    base = gateway_anime.recomendar_principiante(
        top_genres,
        excluir_ids=[a.get("anilist_id") for a in animes],
        excluir_claves={db.clave_nombre(a.get("nombre") or "") for a in animes},
        clave=db.clave_nombre,
    )

    # `empieza_aqui` es el mismo objeto que recomendaciones[0], no una copia:
    # sin comprobarlo se enriquecería dos veces (y se buscaría dos veces en Kitsu).
    fichas = list(base["recomendaciones"])
    empieza = base.get("empieza_aqui")
    if empieza is not None and not any(f is empieza for f in fichas):
        fichas.append(empieza)

    datos, aviso = await _fichas_gateway([(a["id"], a["titulo"]) for a in fichas])
    for a in fichas:
        a.update(datos.get(a["id"], {}))
    if aviso:
        base["aviso"] = aviso

    base["generos_base"] = [generos.nombre(g) for g in top_genres]
    return base


# ── Calendario semanal de episodios ───────────────────────────────────────────

@app.get("/api/calendario")
async def api_calendario():
    animes = db.listar_animes()
    # El manga no tiene episodios en emisión (antes ocupaba sitio de los 25).
    viendo = [a for a in animes if a.get("estado_usuario") in ("viendo","watching")
              and (a.get("tipo") or "anime") != "manga"]
    if not viendo:
        return {"dias": {}, "total": 0}
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(executor, _fetch_calendario, viendo)


_Q_CAL_IDS = """query($ids:[Int]){ Page(page:1, perPage:50){
  media(id_in:$ids, type:ANIME){ id title{romaji english} nextAiringEpisode{airingAt episode}
                                 coverImage{medium} episodes } } }"""


def _fetch_calendario(animes: list) -> dict:
    """v2.18.31: por ID, de 50 en 50 (1 punto de cupo de AniList por cada 50).
    Antes era una búsqueda por nombre y anime con alias: 25 animes = 25 de los 30
    puntos por minuto, y desde que todo AniList respeta el cupo (2.18.26) casi
    nunca había sitio para mandarla: el calendario salía vacío («esta semana no
    sale nada») sin serlo. Los pocos sin ID se buscan por nombre (como mucho 8).
    Si AniList falla se devuelve `error` (la página lo dice), nunca un falso vacío."""
    if not animes:
        return {"dias": {}, "total": 0}
    con_id = [a for a in animes if int(a.get("anilist_id") or 0)]
    sin_id = [a for a in animes if not int(a.get("anilist_id") or 0)][:8]
    medias: list = []          # (anime de tu lista, media de AniList)
    fallos = 0
    for k in range(0, len(con_id), 50):
        trozo = con_id[k:k + 50]
        data, err = _anilist_con_error(_Q_CAL_IDS, {"ids": [int(a["anilist_id"]) for a in trozo]}, timeout=20)
        if err:
            fallos += 1
            continue
        por_id = {int(m["id"]): m for m in ((data.get("Page") or {}).get("media") or []) if m.get("id")}
        medias += [(a, por_id[int(a["anilist_id"])]) for a in trozo if int(a["anilist_id"]) in por_id]
    if sin_id:
        partes, variables = [], {}
        for i, a in enumerate(sin_id):
            variables[f"s{i}"] = a["nombre"]
            partes.append(f"a{i}: Media(search: $s{i}, type: ANIME) {{ title {{ romaji english }} "
                          f"nextAiringEpisode {{ airingAt episode }} coverImage {{ medium }} episodes }}")
        q = f"query ({', '.join(f'$s{i}: String' for i in range(len(sin_id)))}) {{ {' '.join(partes)} }}"
        data, err = _anilist_con_error(q, variables, timeout=20)
        if err:
            fallos += 1
        else:
            medias += [(a, data.get(f"a{i}")) for i, a in enumerate(sin_id) if data.get(f"a{i}")]
    if fallos and not medias:
        return {"dias": {}, "total": 0, "error": "Ahora mismo no se puede cargar el calendario. Inténtalo en un rato."}

    now_ts = _time.time()
    horizon = now_ts + 7 * 86400
    dias: dict = {}
    for a, media in medias:
        nae = media.get("nextAiringEpisode") or {}
        air_ts = nae.get("airingAt") or 0
        if not air_ts or air_ts < now_ts or air_ts >= horizon:
            continue
        dt = datetime.datetime.fromtimestamp(air_ts)
        dias.setdefault(dt.strftime("%Y-%m-%d"), []).append({
            # El nombre de TU lista (el que reconoces), no el de AniList.
            "nombre":    a.get("nombre") or (media.get("title") or {}).get("english") or (media.get("title") or {}).get("romaji"),
            "episodio":  nae.get("episode", "?"),
            "hora":      dt.strftime("%H:%M"),
            "imagen":    (media.get("coverImage") or {}).get("medium") or a.get("imagen") or "",
            "total_eps": media.get("episodes") or "?",
        })
    for k in dias:
        dias[k].sort(key=lambda e: e["hora"])
    out = {"dias": dict(sorted(dias.items())), "total": sum(len(v) for v in dias.values())}
    if fallos:
        out["aviso"] = "Puede que falte algún anime: ahora mismo no se han podido consultar todos."
    return out


# ── Perfil compartible ────────────────────────────────────────────────────────


# ── Historial timeline ────────────────────────────────────────────────────────


# ── Exportar JSON completo ────────────────────────────────────────────────────

@app.get("/api/export/json")
async def export_json():
    """Exporta toda la lista como JSON para backup o migración."""
    animes = db.listar_animes()
    content = json.dumps({"version": VERSION, "animes": animes}, ensure_ascii=False, indent=2)
    return StreamingResponse(
        iter([content]),
        media_type="application/json",
        headers={"Content-Disposition": "attachment; filename=anime_tracker.json"},
    )


# ── Wrapped — resumen anual del usuario ──────────────────────────────────────

@app.get("/api/stats/wrapped")
async def stats_wrapped(year: Optional[int] = None):
    """Resumen tipo 'año en anime': top géneros, más valorados, completados.

    v2.3: si `year` está presente (o por defecto = año en curso), filtra
    `total_episodios` y `completados` por la actividad real de ese año en
    `ep_log` y `historial`. Antes devolvía totales de toda la vida con la
    etiqueta "Mi año X" → la tarjeta exportable mentía.

    Si `year=0` (o `all`) → comportamiento de toda la vida (legacy).
    """
    animes = db.listar_animes()
    scores = [(a["nombre"], float(a["puntuacion"])) for a in animes if a.get("puntuacion")]
    top_scores = sorted(scores, key=lambda x: -x[1])[:5]

    # Si no se especifica, asumimos año en curso (semántica de "Mi año")
    if year is None:
        year = datetime.datetime.now().year
    use_year = year and year > 0

    # ── Cálculos por año (vía ep_log + historial) ────────────────────────────
    if use_year:
        with db.get_conn() as conn:
            total_eps = int(conn.execute(
                "SELECT COUNT(*) AS c FROM ep_log "
                "WHERE strftime('%Y', fecha) = ? AND " + db._SIN_MANGA, (str(year),)
            ).fetchone()["c"] or 0)
            # Animes únicos con actividad ese año
            nombres_activos = {r["nombre"] for r in conn.execute(
                "SELECT DISTINCT nombre FROM ep_log WHERE strftime('%Y', fecha) = ? AND " + db._SIN_MANGA + "",
                (str(year),)
            ).fetchall()}
            # Completados ESE año = filas de historial con estado completado/completed
            # v2.16: sin contar importaciones ni sincronizaciones masivas
            # (cientos de «completado» en el mismo minuto al importar de
            # AniList no son cientos de animes terminados ese año).
            completados_nombres = {r["nombre"] for r in conn.execute(
                "SELECT DISTINCT h.nombre FROM historial h "
                "WHERE strftime('%Y', h.fecha) = ? AND h.estado IN ('completado','completed') "
                "AND substr(h.fecha, 1, 16) IN ("
                "  SELECT substr(fecha, 1, 16) FROM historial "
                "  WHERE strftime('%Y', fecha) = ? AND estado IN ('completado','completed') "
                "  GROUP BY substr(fecha, 1, 16) HAVING COUNT(*) <= 5)",
                (str(year), str(year))
            ).fetchall()}
            # v2.18.9: también los terminados cuyo ÚLTIMO episodio marcaste ese año
            # (si el cambio de estado no quedó en el historial, contaban 0).
            completados_nombres |= {r["nombre"] for r in conn.execute(
                "SELECT l.nombre FROM ep_log l JOIN animes a ON a.nombre = l.nombre "
                "WHERE a.estado_usuario IN ('completado','completed') AND COALESCE(a.tipo,'anime') <> 'manga' "
                "GROUP BY l.nombre HAVING strftime('%Y', MAX(l.fecha)) = ? "
                "AND MAX(l.episodio) >= COALESCE(MAX(a.episodios_vistos), 0)",
                (str(year),)).fetchall()}
            completados_year = len(completados_nombres)
        # Top géneros: solo de animes con actividad ese año
        relevantes = [a for a in animes if a["nombre"] in nombres_activos]
        genre_cnt: Counter = Counter()
        for a in relevantes:
            for g in generos.separar(a.get("genero")):
                g = generos.nombre(g)
                if g: genre_cnt[g] += 1
        recientes_year = relevantes[:5]
    else:
        completados_year = sum(1 for a in animes if a.get("estado_usuario") in ("completado","completed"))
        total_eps = sum(int(a.get("episodios_vistos") or 0) for a in animes)
        genre_cnt = Counter()
        for a in animes:
            for g in generos.separar(a.get("genero")):
                g = generos.nombre(g)
                if g: genre_cnt[g] += 1
        recientes_year = animes[:5]

    # ── v2.16: más datos para «Mi año en anime» ─────────────────────────────
    por_mes = [0] * 12
    mas_vistos: list[dict] = []
    vistos_anio: list[dict] = []
    dias_activos = racha_max = 0
    nuevos_year = 0
    primero = ultimo = None
    with db.get_conn() as conn:
        anos = sorted({int(r["y"]) for r in conn.execute(
            "SELECT DISTINCT strftime('%Y', fecha) AS y FROM ep_log WHERE fecha IS NOT NULL"
        ).fetchall() if r["y"] and str(r["y"]).isdigit()}, reverse=True)
        if use_year:
            y = str(year)
            for r in conn.execute(
                "SELECT CAST(strftime('%m', fecha) AS INTEGER) AS m, COUNT(*) AS c FROM ep_log "
                "WHERE strftime('%Y', fecha) = ? AND " + db._SIN_MANGA + " GROUP BY m", (y,)
            ).fetchall():
                if r["m"] and 1 <= r["m"] <= 12:
                    por_mes[r["m"] - 1] = r["c"]
            por_anime = conn.execute(
                "SELECT nombre, COUNT(*) AS c FROM ep_log WHERE strftime('%Y', fecha) = ? AND " + db._SIN_MANGA + " "
                "GROUP BY nombre ORDER BY c DESC, MAX(fecha) DESC", (y,)
            ).fetchall()
            dias = [r["d"] for r in conn.execute(
                "SELECT DISTINCT date(fecha) AS d FROM ep_log WHERE strftime('%Y', fecha) = ? AND " + db._SIN_MANGA + " ORDER BY d",
                (y,)
            ).fetchall() if r["d"]]
            orden = conn.execute(
                "SELECT nombre FROM ep_log WHERE strftime('%Y', fecha) = ? AND " + db._SIN_MANGA + " ORDER BY fecha", (y,)
            ).fetchall()
            if orden:
                primero, ultimo = orden[0]["nombre"], orden[-1]["nombre"]
            dias_activos = len(dias)
            racha = 0
            prev = None
            for d_txt in dias:
                d_obj = datetime.date.fromisoformat(d_txt)
                racha = racha + 1 if prev and (d_obj - prev).days == 1 else 1
                racha_max = max(racha_max, racha)
                prev = d_obj
            por_nombre = {a["nombre"]: a for a in animes}
            for r in por_anime:
                a = por_nombre.get(r["nombre"], {})
                # v2.18.5: «vas por el ep N». Solo cuentan los episodios apuntados con
                # fecha; los que entraron al importar tu lista no tienen día y no
                # pueden contarse como de este año (Gurren Lagann: 7 este año, vas por el 21).
                vistos_anio.append({"nombre": r["nombre"], "episodios": r["c"],
                                    "vas_por": int(a.get("episodios_vistos") or 0),
                                    # v2.18.9: terminado → «lo terminaste», no «vas por el ep 27»
                                    "completado": a.get("estado_usuario") in ("completado", "completed"),
                                    "imagen": a.get("imagen") or "", "puntuacion": a.get("puntuacion")})
            mas_vistos = vistos_anio[:5]
            nuevos_year = sum(1 for a in animes if str(a.get("creado_en") or "").startswith(y))
            # «Mejor valorados» de ESE año: los que viste ese año, no los de siempre.
            sc_y = [(a["nombre"], float(a["puntuacion"])) for a in relevantes if a.get("puntuacion")]
            if sc_y:
                top_scores = sorted(sc_y, key=lambda x: -x[1])[:5]
    mes_top = max(range(12), key=lambda i: por_mes[i]) if any(por_mes) else None

    return {
        "year":            year if use_year else None,
        "anos":            anos,
        "animes_vistos":   len(nombres_activos) if use_year else None,
        # Pocos episodios apuntados frente a una lista grande: casi todo vino de
        # una importación (sin fecha). La ventana lo explica en vez de mentir.
        # v2.18.5: o cuando de lo que ves este año ya ibas por delante (lo importado).
        "pocos_datos":     bool(use_year and ((total_eps < 30 and len(animes) >= 40)
                                              or sum(max(0, v["vas_por"] - v["episodios"]) for v in vistos_anio) >= 10)),
        "nuevos":          nuevos_year,
        "por_mes":         por_mes,
        "mes_top":         mes_top,
        "mas_vistos":      mas_vistos,
        "vistos_anio":     vistos_anio,
        "dias_activos":    dias_activos,
        "racha_max":       racha_max,
        "primero":         primero,
        "ultimo":          ultimo,
        "total_animes":    len(animes),
        "completados":     completados_year,
        "total_episodios": total_eps,
        "horas_estimadas": round(total_eps * 24 / 60, 1),  # 24 min por episodio
        "top_generos":     [{"genero": g, "count": c} for g, c in genre_cnt.most_common(5)],
        "mejor_valorados": [{"nombre": n, "puntuacion": s} for n, s in top_scores],
        "recientes":       recientes_year,
    }


# ── Nota rápida desde tarjeta ─────────────────────────────────────────────────

class NotaRequest(BaseModel):
    nota: str

@app.patch("/api/animes/{nombre:path}/nota")
async def nota_rapida(nombre: str, req: NotaRequest):
    """Actualiza solo las notas de un anime (desde la tarjeta, sin abrir modal)."""
    ok, msg = db.actualizar_anime(nombre, {"notas": req.nota[:500]})
    if not ok:
        raise HTTPException(404, msg)
    return {"ok": True}


# v2.17.7: «Carpeta vigilada» eliminada (no se usaba).


# ── AniList Sync ─────────────────────────────────────────────────────────────

@app.get("/api/anilist/status")
async def anilist_status():
    return anilist_sync.get_connection_info()


@app.post("/api/anilist/connect")
async def anilist_connect(req: Request):
    """Recibe client_id, client_secret, code y redirect_uri para completar OAuth2."""
    try:
        body = await req.json()
    except ValueError:
        body = None
    if not isinstance(body, dict):
        raise HTTPException(400, "Faltan client_id, client_secret o code")
    client_id = body.get("client_id", "")
    client_secret = body.get("client_secret", "")
    code = body.get("code", "")
    redirect_uri = body.get("redirect_uri", "")
    if not all([client_id, client_secret, code]):
        raise HTTPException(400, "Faltan client_id, client_secret o code")
    loop = asyncio.get_running_loop()
    try:
        # En el pool: son peticiones a AniList y en el bucle de eventos
        # congelaban TODO el servidor (lista, +1…) hasta que contestaba.
        token_data = await loop.run_in_executor(
            executor, anilist_sync.exchange_code, code, client_id, client_secret, redirect_uri)
        token = token_data.get("access_token", "")
        if not token:
            raise HTTPException(400, "No se recibió access_token")
        viewer = await loop.run_in_executor(executor, anilist_sync.fetch_viewer, token)
        anilist_sync.save_token(token, viewer["name"], viewer["id"])
        return {"ok": True, "username": viewer["name"], "userid": viewer["id"]}
    except HTTPException:
        raise                      # antes el 400 de arriba acababa como 500
    except requests.HTTPError as e:
        raise HTTPException(400, f"Error OAuth: {e}")
    except Exception as e:
        raise HTTPException(500, str(e))


@app.get("/api/anilist/app")
async def anilist_app():
    """v2.17: si Miraru tiene su propia app en AniList, el enlace para conectar
    con un botón (sin Client ID ni Secret)."""
    return {"url": anilist_sync.url_conectar()}


class AniListTokenRequest(BaseModel):
    token: str = Field(..., min_length=20, max_length=4000)


@app.post("/api/anilist/token")
def anilist_token(req: AniListTokenRequest):
    """La página /anilist/conectado manda aquí el token que AniList pone en la
    URL tras pulsar «Authorize». Se comprueba con AniList antes de guardarlo."""
    try:
        viewer = anilist_sync.fetch_viewer(req.token.strip())
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, "AniList no ha aceptado la conexión. Vuelve a intentarlo.") from e
    if not viewer or not viewer.get("id"):
        raise HTTPException(400, "AniList no ha aceptado la conexión. Vuelve a intentarlo.")
    anilist_sync.save_token(req.token.strip(), viewer["name"], viewer["id"])
    return {"ok": True, "username": viewer["name"], "userid": viewer["id"]}


@app.get("/anilist/conectado", response_class=HTMLResponse)
async def anilist_conectado():
    """A donde vuelve AniList tras «Authorize». El token va tras el # de la URL
    (el navegador no lo manda al servidor): la página lo lee y lo envía."""
    return HTMLResponse("""<!DOCTYPE html><html lang="es"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Miraru · AniList</title>
<style>body{background:#0f0f13;color:#e2e2e8;font-family:system-ui,sans-serif;display:flex;align-items:center;
justify-content:center;min-height:100vh;margin:0}.box{text-align:center;padding:36px;background:#1a1a24;
border-radius:16px;border:1px solid #2a2a38;max-width:400px}h2{color:#a78bfa;margin:0 0 10px}
p{color:#9a9ab0;font-size:14px;line-height:1.5}a{color:#a78bfa}</style></head>
<body><div class="box"><h2 id="t">Conectando con AniList…</h2><p id="p">Un momento.</p></div>
<script>
const p = new URLSearchParams(location.hash.slice(1));
const token = p.get('access_token');
history.replaceState(null, '', location.pathname);
const t = document.getElementById('t'), x = document.getElementById('p');
if (!token) { t.textContent = 'No se ha conectado'; x.textContent = 'AniList no ha devuelto la autorización. Cierra esta pestaña y vuelve a intentarlo desde Miraru.'; }
else fetch('/api/anilist/token', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({token})})
  .then(r => r.json().then(d => ({ok: r.ok, d})))
  .then(({ok, d}) => {
    if (ok) { t.textContent = '✅ Conectado con AniList'; x.textContent = 'Como ' + d.username + '. Ya puedes cerrar esta pestaña.'; setTimeout(() => window.close(), 2500); }
    else { t.textContent = 'No se ha conectado'; x.textContent = d.detail || 'Vuelve a intentarlo.'; }
  })
  .catch(() => { t.textContent = 'No se ha conectado'; x.textContent = 'Miraru no responde. ¿Sigue abierto?'; });
</script></body></html>""")


@app.post("/api/anilist/disconnect")
async def anilist_disconnect():
    anilist_sync.disconnect()
    return {"ok": True}


def _anilist_pull_trabajo(progreso):
    try:
        return anilist_sync.pull_all(progreso)
    finally:
        db._invalidar_cache()


def _anilist_resolver_trabajo(progreso):
    try:
        return anilist_sync.resolve_anilist_ids(progreso=progreso)
    finally:
        db._invalidar_cache()


@app.post("/api/anilist/pull")
async def anilist_pull(fondo: bool = False):
    """Descarga la lista de anime + manga de AniList y sincroniza con la BD local.
    Con ?fondo=1 devuelve {"trabajo": id} al momento (ver /api/trabajos)."""
    if not anilist_sync.is_connected():
        raise HTTPException(400, "No conectado a AniList")
    if fondo:
        return {"trabajo": trabajos.lanzar("anilist-pull", _anilist_pull_trabajo)}
    from core import executor
    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(executor, anilist_sync.pull_all)
    db._invalidar_cache()
    return result


@app.post("/api/anilist/push")
async def anilist_push(fondo: bool = False):
    """Sube todos los animes con anilist_id a AniList."""
    if not anilist_sync.is_connected():
        raise HTTPException(400, "No conectado a AniList")
    if fondo:
        return {"trabajo": trabajos.lanzar("anilist-push", anilist_sync.push_all)}
    from core import executor
    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(executor, anilist_sync.push_all)
    return result


@app.post("/api/anilist/resolve-ids")
async def anilist_resolve_ids(fondo: bool = False):
    """Busca el anilist_id de animes que aún no lo tienen."""
    if fondo:
        return {"trabajo": trabajos.lanzar("anilist-resolve", _anilist_resolver_trabajo)}
    from core import executor
    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(executor, anilist_sync.resolve_anilist_ids)
    db._invalidar_cache()
    return result


# ── Trabajos largos con progreso (v2.12) ─────────────────────────────────────

@app.get("/api/trabajos/{tid}")
async def trabajo_estado(tid: str):
    t = trabajos.estado(tid)
    if t is None:
        raise HTTPException(404, "Ese trabajo ya no existe.")
    return t


@app.post("/api/trabajos/{tid}/cancelar")
async def trabajo_cancelar(tid: str):
    return {"ok": trabajos.cancelar(tid)}


# ── AnimeAV1 (v2.12) ─────────────────────────────────────────────────────────

class AnimeAV1ConectarRequest(BaseModel):
    cookie: str = Field(..., min_length=3, max_length=8000)


@app.get("/api/animeav1/status")
async def animeav1_status():
    return animeav1_sync.info()


@app.post("/api/animeav1/connect")
async def animeav1_connect(req: AnimeAV1ConectarRequest):
    loop = asyncio.get_running_loop()
    try:
        return await loop.run_in_executor(executor, animeav1_sync.conectar, req.cookie)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"No se pudo contactar con AnimeAV1: {e}")


class AnimeAV1EventoRequest(BaseModel):
    mediaId: int = Field(..., ge=1)
    episode: Optional[int] = Field(default=None, ge=0, le=100000)
    status: Optional[int] = Field(default=None, ge=-1, le=4)
    slug: str = Field("", max_length=200)
    titulo: str = Field("", max_length=300)
    accion: Optional[Literal["marcar", "desmarcar"]] = None


@app.post("/api/animeav1/evento")
async def animeav1_evento(req: AnimeAV1EventoRequest, request: Request):
    """La extensión del navegador avisa de que has marcado (o desmarcado) un
    episodio en animeav1.com, y Miraru lo copia al momento.

    Exige la cabecera X-Miraru-Extension: una web cualquiera no puede mandarla
    a 127.0.0.1 sin que el navegador pida permiso antes (CORS), así que ninguna
    página puede cambiarte la lista por la espalda."""
    if request.headers.get("X-Miraru-Extension") != "1":
        raise HTTPException(403, "Solo la extensión de Miraru puede usar esta ruta")
    if req.status != -1 and req.accion != "desmarcar":
        import retomar
        retomar.marcado(req.mediaId, req.episode)      # v2.18.1: ya no hay nada que retomar
    loop = asyncio.get_running_loop()
    try:
        r = await asyncio.wait_for(loop.run_in_executor(
            executor, animeav1_sync.resolver_evento, req.mediaId, req.slug, req.titulo), timeout=30)
    except Exception as e:  # noqa: BLE001
        _sync_log.warning("AnimeAV1 (extensión): %s", e)
        raise HTTPException(502, "No se pudo identificar el anime en AnimeAV1") from e
    local, nuevo = r["local"], r["nuevo"]
    if local is None and (req.status == -1 or req.accion == "desmarcar"):
        # Quitar o desmarcar algo que no tienes en Miraru: no se añade nada.
        return {"ok": True, "accion": "nada"}
    if local is None and nuevo is None:
        if r.get("adulto"):
            raise HTTPException(422, "Miraru no guarda contenido para adultos")
        raise HTTPException(404, "No encontré ese anime en Miraru ni en AniList")
    if local is None:
        # No lo tenías en Miraru: se añade con lo que acabas de marcar.
        datos = dict(nuevo.__dict__)
        ep = int(req.episode or 0)
        total = str(datos.get("capitulos") or "").strip()
        completo = total.isdigit() and int(total) > 0 and ep >= int(total)
        datos.update({"tipo": "anime", "estado_usuario": "completado" if completo else "viendo",
                      "episodios_vistos": ep})
        ok, msg = db.guardar_anime(datos)
        if not ok:
            raise HTTPException(409 if msg == "duplicado" else 500, msg)
        animeav1_sync.recordar_id(datos["nombre"], req.mediaId)
        if req.episode:
            db.log_episode(datos["nombre"], int(req.episode))
        animeav1_sync.guardar_ultimo_evento(datos["nombre"], req.episode, "añadido")
        return {"ok": True, "accion": "añadido", "nombre": datos["nombre"],
                "episodios_vistos": int(req.episode or 0), "estado": datos["estado_usuario"],
                "imagen": datos.get("imagen") or "", "capitulos": str(datos.get("capitulos") or "")}
    nombre = local["nombre"]
    if req.status == -1:
        # Quitado de tus listas en AnimeAV1: en Miraru no se borra nada.
        return {"ok": True, "accion": "nada", "nombre": nombre}
    cambios = animeav1_sync.cambios_por_evento(local, req.episode, req.status, req.accion,
                                               registrado=db.max_episodio_registrado(nombre))
    if cambios:
        # Por el mismo camino que editar a mano: registro de actividad (mapa,
        # racha), Google Sheets y AniList.
        await actualizar_anime(nombre, ActualizarRequest(**cambios), estricto=False)
    accion = _accion_evento(local, cambios, req.episode)
    animeav1_sync.guardar_ultimo_evento(nombre, req.episode, accion)
    await _emitidos_si_faltan(nombre)
    # imagen, capitulos y emitidos: la ventana de la extensión enseña la portada y el progreso
    return _respuesta_evento(nombre, local, accion, marcado=req.episode)


def _accion_evento(local: dict, cambios: dict, ep) -> str:
    """v2.17.12: qué pasó, para que la ventana de la extensión lo diga bien.
    «corregido»: Miraru lo tenía más avanzado por una lista importada y ahora
    va por el episodio que marcaste. «ya visto»: ya ibas por delante (p. ej.
    revisionándolo) y no se toca: la ventana ofrece ponerlo en ese episodio."""
    vistos = int(local.get("episodios_vistos") or 0)
    if cambios:
        return "corregido" if ep and int(ep) < vistos else "actualizado"
    if ep and 0 < int(ep) < vistos:
        return "ya visto"
    return "sin cambios"


# ── v2.17: Netflix y Crunchyroll (la misma extensión) ─────────────────────────
SERVICIOS_STREAMING = ("netflix", "crunchyroll", "animeflv", "animefenix",
                       # v2.18.33: las demás plataformas (extensión 1.16)
                       "primevideo", "disneyplus", "max", "appletv", "skyshowtime", "movistarplus", "filmin", "paramountplus")
_SOLO_ANIME = ("animeflv", "animefenix", "crunchyroll")      # webs de anime: lo demás no se apunta


def _perfiles_streaming() -> dict:
    """{servicio: {perfil: "mio" | "otro"}}"""
    try:
        d = json.loads(db.get_config("streaming_perfiles") or "{}")
        return d if isinstance(d, dict) else {}
    except ValueError:
        return {}


def _poner_perfil(servicio: str, perfil: str, mio: bool) -> dict:
    d = _perfiles_streaming()
    d.setdefault(servicio, {})[perfil.strip()[:60]] = "mio" if mio else "otro"
    db.set_config("streaming_perfiles", json.dumps(d, ensure_ascii=False))
    return d


class PerfilStreamingRequest(BaseModel):
    servicio: Literal["netflix"] = "netflix"
    perfil: str = Field(..., min_length=1, max_length=60)
    mio: bool


@app.get("/api/streaming/perfiles")
def streaming_perfiles():
    """v2.18.33: qué perfiles de Netflix son tuyos (lo de los demás no toca tu lista)."""
    return _perfiles_streaming()


@app.post("/api/streaming/perfiles")
def streaming_perfil_poner(req: PerfilStreamingRequest):
    return _poner_perfil(req.servicio, req.perfil, req.mio)


class StreamingEventoRequest(BaseModel):
    servicio: Literal[SERVICIOS_STREAMING]  # type: ignore[valid-type]
    perfil: str = Field("", max_length=60)    # v2.18.33: perfil de Netflix desde el que se vio
    serie: str = Field(..., min_length=1, max_length=300)
    temporada: Optional[int] = Field(default=None, ge=0, le=100)
    episodio: Optional[int] = Field(default=None, ge=0, le=100000)
    temporada_nombre: str = Field("", max_length=300)
    titulo_ep: str = Field("", max_length=300)
    pistas: str = Field("", max_length=1500)   # v2.18.45: lo que se veía si no se leyó el episodio
    # v2.17.3: «Deshacer» del botón de AnimeFLV (te equivocaste de episodio)
    accion: Optional[Literal["marcar", "desmarcar"]] = None


async def _emitidos_si_faltan(nombre: str) -> None:
    """Un anime en emisión sin el dato de emitidos (recién añadido, o de antes
    de la 2.17.3): se pregunta ya a AniList para que la extensión y
    «Continuar» enseñen «7 de 7 emitidos» y no «Ep 8 / 13»."""
    a = db.obtener_anime(nombre)
    if (not a or (a.get("tipo") or "anime") == "manga" or not emision.en_emision(a)
            or int(a.get("eps_emitidos") or 0)):
        return
    try:
        await asyncio.wait_for(_refrescar_emitidos(a), timeout=10)
    except Exception:  # noqa: BLE001
        pass


def _respuesta_evento(nombre: str, local: dict, accion: str, **extra) -> dict:
    final = db.obtener_anime(nombre) or local
    return {"ok": True, "accion": accion, "nombre": nombre,
            "episodios_vistos": final.get("episodios_vistos"), "estado": final.get("estado_usuario"),
            "imagen": final.get("imagen") or "", "capitulos": str(final.get("capitulos") or ""),
            "eps_emitidos": emision.emitidos(final), **extra}


@app.post("/api/streaming/evento")
async def streaming_evento(req: StreamingEventoRequest, request: Request):
    """Has terminado un episodio en Netflix, Crunchyroll, AnimeFLV o AnimeFenix: se apunta en Miraru.

    Solo cuenta si el nombre casa ENTERO con un anime de AniList (o con uno de
    tu lista): lo que no es anime no se apunta nunca. Como la de AnimeAV1,
    exige la cabecera X-Miraru-Extension (ninguna web puede mandarla)."""
    if request.headers.get("X-Miraru-Extension") != "1":
        raise HTTPException(403, "Solo la extensión de Miraru puede usar esta ruta")
    import streaming
    loop = asyncio.get_running_loop()
    import lectura as _lect
    req.serie = _lect.limpiar_plataforma(req.serie)
    if req.pistas and not req.episodio:
        _sync_log.info("Streaming %s sin episodio («%s»): %s", req.servicio, req.serie, req.pistas)
    etiqueta0 = req.serie + (f" · T{req.temporada or 1}:E{req.episodio}" if req.episodio else "")
    perfil = (req.perfil or "").strip()
    if perfil and _perfiles_streaming().get(req.servicio, {}).get(perfil) == "otro":
        # v2.18.33: el perfil de otra persona: se guarda aparte, tu lista no cambia.
        if req.accion != "desmarcar":
            db.anadir_aparte(perfil, etiqueta0)
        return {"ok": True, "accion": "otro perfil", "nombre": req.serie, "perfil": perfil, "origen": etiqueta0, "imagen": ""}
    try:
        r = await asyncio.wait_for(loop.run_in_executor(
            executor, streaming.resolver, req.serie, req.temporada, req.episodio, req.temporada_nombre), timeout=40)
    except Exception as e:  # noqa: BLE001
        _sync_log.warning("Streaming (extensión): %s", e)
        raise HTTPException(502, "Ahora mismo no se puede identificar el anime. Se reintentará.") from e
    local, media, ep = r["local"], r["media"], int(r["episodio"] or 0)
    etiqueta = req.serie + (f" · T{req.temporada}:E{req.episodio}" if req.episodio else "")
    if req.accion == "desmarcar":
        # Deshacer: solo lo que ya está en tu lista, y solo si sigues en ese episodio.
        if local is None:
            return {"ok": True, "accion": "nada", "nombre": "", "origen": etiqueta}
        cambios = animeav1_sync.cambios_deshacer(local, ep)
        if cambios:
            await actualizar_anime(local["nombre"], ActualizarRequest(**cambios), estricto=False)
        animeav1_sync.guardar_ultimo_evento(local["nombre"], ep, "deshecho" if cambios else "sin cambios")
        return _respuesta_evento(local["nombre"], local, "deshecho" if cambios else "sin cambios", origen=etiqueta)
    if local is None and media is None:
        # v2.18.10: lo que no es anime (Netflix) va a «Series y pelis».
        # v2.18.33: desde cualquier plataforma de series y pelis (antes solo Netflix).
        if req.servicio not in _SOLO_ANIME and db.get_config("extension_no_anime") != "0":
            import lectura
            r2 = await loop.run_in_executor(executor, lectura.registrar_no_anime, req.serie, req.temporada, req.episodio)
            if r2.get("ok"):
                if perfil:
                    db.marcar_perfil("media", r2.get("id"), perfil)
                # v2.18.46: con la portada y el episodio, para la ventana de la extensión
                return {**r2, "origen": etiqueta, "imagen": r2.get("imagen") or "",
                        "temporada": req.temporada or 0, "ep_serie": req.episodio or 0}
        raise HTTPException(404, f"«{req.serie}» no parece un anime (no está en AniList con ese nombre)")
    if local is None:
        ficha = streaming.a_ficha(media)
        if ficha is None:
            raise HTTPException(422, "Miraru no guarda contenido para adultos")
        datos = dict(ficha.__dict__)
        datos.pop("adulto", None)
        total = str(datos.get("capitulos") or "").strip()
        es_peli = total == "película"
        completo = es_peli or (total.isdigit() and int(total) > 0 and ep >= int(total))
        datos.update({"tipo": "anime", "estado_usuario": "completado" if completo else "viendo",
                      "episodios_vistos": 0 if es_peli else ep})
        ok, msg = db.guardar_anime(datos)
        if not ok and msg != "duplicado":
            raise HTTPException(500, msg)
        if ok:
            if ep and not es_peli:
                db.log_episode(datos["nombre"], ep)
            animeav1_sync.guardar_ultimo_evento(datos["nombre"], ep, "añadido")
            return {"ok": True, "accion": "añadido", "nombre": datos["nombre"], "episodios_vistos": ep,
                    "estado": datos["estado_usuario"], "imagen": datos.get("imagen") or "",
                    "capitulos": total, "origen": etiqueta}
        local = db.obtener_anime(datos["nombre"]) or db.obtener_anime(db.buscar_por_clave(datos["nombre"]) or "")
        if local is None:
            raise HTTPException(409, "duplicado")
    nombre = local["nombre"]
    if str(local.get("capitulos") or "") == "película":
        cambios = {} if local.get("estado_usuario") == "completado" else {"estado_usuario": "completado"}
    else:
        cambios = animeav1_sync.cambios_por_evento(local, ep, None, "marcar",
                                                   registrado=db.max_episodio_registrado(nombre))
    if cambios:
        await actualizar_anime(nombre, ActualizarRequest(**cambios), estricto=False)
    accion = _accion_evento(local, cambios, ep)
    animeav1_sync.guardar_ultimo_evento(nombre, ep, accion)
    await _emitidos_si_faltan(nombre)
    return _respuesta_evento(nombre, local, accion, origen=etiqueta, marcado=ep)


class MangaLeidoRequest(BaseModel):
    titulo: str = Field(..., min_length=1, max_length=300)
    capitulo: float = Field(..., gt=0, le=100000)
    url: str = Field("", max_length=600)
    # v2.18.40: otros títulos que da la web (inglés, romaji…), por si el principal está traducido
    alternativos: list[str] = Field(default_factory=list, max_items=8)


class MangaElegirRequest(MangaLeidoRequest):
    anilist_id: int = Field(..., ge=0, le=10_000_000)   # 0 = «no es ninguno»


@app.post("/api/extension/manga")
async def extension_manga(req: MangaLeidoRequest, request: Request):
    """v2.18.10: la extensión ha visto que lees un capítulo de manga en
    cualquier web. Solo cuenta si el título casa ENTERO con un manga de
    AniList (o de tu lista)."""
    if request.headers.get("X-Miraru-Extension") != "1":
        raise HTTPException(403, "Solo la extensión de Miraru puede usar esta ruta")
    import lectura
    loop = asyncio.get_running_loop()
    try:
        return await asyncio.wait_for(loop.run_in_executor(
            executor, lambda: lectura.registrar_capitulo(req.titulo, req.capitulo,
                                                         alternativos=[a[:300] for a in req.alternativos])), timeout=40)
    except asyncio.TimeoutError as e:
        raise HTTPException(502, "AniList no responde. Se reintentará.") from e


@app.post("/api/extension/manga/elegir")
async def extension_manga_elegir(req: MangaElegirRequest, request: Request):
    """v2.18.40: «¿Cuál es?» en la web de manga. Se recuerda para ese título."""
    if request.headers.get("X-Miraru-Extension") != "1":
        raise HTTPException(403, "Solo la extensión de Miraru puede usar esta ruta")
    import lectura
    loop = asyncio.get_running_loop()
    try:
        return await asyncio.wait_for(loop.run_in_executor(
            executor, lambda: lectura.elegir_obra(req.titulo, req.capitulo, req.anilist_id,
                                                  alternativos=[a[:300] for a in req.alternativos])), timeout=30)
    except asyncio.TimeoutError as e:
        raise HTTPException(502, "AniList no responde. Se reintentará.") from e


class MangaDeshacerRequest(BaseModel):
    nombre: str = Field(..., min_length=1, max_length=300)
    capitulo: int = Field(..., ge=0, le=100000)
    anterior: int = Field(0, ge=0, le=100000)
    accion: str = Field("", max_length=20)


@app.post("/api/extension/manga/deshacer")
async def extension_manga_deshacer(req: MangaDeshacerRequest, request: Request):
    """v2.18.12: «Deshacer» / «No apuntar en esta web» del aviso en la página."""
    if request.headers.get("X-Miraru-Extension") != "1":
        raise HTTPException(403, "Solo la extensión de Miraru puede usar esta ruta")
    import lectura
    return lectura.deshacer_capitulo(req.nombre, req.capitulo, req.anterior, req.accion)


class NetflixEntrada(BaseModel):
    titulo: str = Field(..., min_length=1, max_length=400)
    fecha: str = Field("", max_length=40)
    perfil: str = Field("", max_length=60)     # v2.18.20: el CSV de toda la cuenta trae «Profile Name»


class NetflixImportRequest(BaseModel):
    entradas: list[NetflixEntrada]
    # v2.18.20: perfil de Netflix de estas filas (la extensión lo lee de la página)
    perfil: str = Field("", max_length=60)
    # Perfiles que son tuyos (van a tu lista). El resto se guarda aparte, sin tocar
    # tu lista. Sin indicar: todo a tu lista, como antes.
    mios: Optional[list[str]] = None


def _importar_por_perfiles(entradas: list[dict], perfil_def: str, mios: Optional[list[str]], progreso) -> dict:
    import lectura
    por: dict[str, list[dict]] = {}
    for e in entradas:
        por.setdefault((e.get("perfil") or perfil_def or "").strip()[:60], []).append(e)
    mios_set = None if mios is None else {m.strip() for m in mios}
    a_lista = {p: v for p, v in por.items() if mios_set is None or p in mios_set}
    if mios_set is not None:                       # v2.18.33: lo que decidiste vale también mientras ves
        for p in por:
            if p:
                _poner_perfil("netflix", p, p in mios_set)
    progreso.total(sum(len(lectura.agrupar(v)) for v in a_lista.values()) or 1)
    res: dict = {"anime": [], "series": [], "peliculas": [], "fallos": 0, "total": 0, "perfiles": {}, "aparte": {}}
    for p, v in por.items():
        if p not in a_lista:
            res["aparte"][p or "Netflix"] = db.guardar_aparte(p, v)
            continue
        with trakt.silencio():     # v2.18.38: lo importado no es «visto ahora»
            r = lectura.importar_netflix(v, lambda i, n, t: progreso.avanzar(1, t), perfil=p)
        for k in ("anime", "series", "peliculas"):
            res[k] += r[k]
        res["fallos"] += r["fallos"]
        res["total"] += r["total"]
        res["perfiles"][p or "Netflix"] = len(r["anime"]) + len(r["series"]) + len(r["peliculas"])
    return res


@app.post("/api/importar/netflix")
async def importar_netflix(req: NetflixImportRequest, request: Request):
    """v2.18.10: tu «Actividad de visionado» de Netflix (la lee la extensión).
    Se procesa en segundo plano: /api/trabajos/{id} dice cómo va."""
    # La extensión, o la propia app al subir el CSV de «Descargar todo» (v2.18.12).
    # Las dos cabeceras son propias: otra web no puede mandarlas sin permiso (CORS).
    if request.headers.get("X-Miraru-Extension") != "1" and request.headers.get("X-Miraru-App") != "1":
        raise HTTPException(403, "Solo la extensión de Miraru puede usar esta ruta")
    if len(req.entradas) > 20000:
        raise HTTPException(413, "Demasiadas filas")
    entradas = [e.model_dump() if hasattr(e, "model_dump") else e.dict() for e in req.entradas]   # Pydantic 1 en el .exe

    def trabajo(progreso):
        r = _importar_por_perfiles(entradas, req.perfil, req.mios, progreso)
        db.set_config("netflix_importado", json.dumps({"ts": int(_time.time()), **{k: (len(v) if isinstance(v, list) else v) for k, v in r.items()}}))
        return r
    return {"trabajo": trabajos.lanzar("netflix-import", trabajo)}


@app.get("/api/netflix/perfiles")
async def netflix_perfiles():
    """v2.18.20: perfiles de Netflix: qué vino de cada uno y qué se guardó aparte."""
    return {"perfiles": db.perfiles_origen()}


class PerfilNetflixRequest(BaseModel):
    perfil: str = Field(..., min_length=1, max_length=60)


@app.post("/api/netflix/perfiles/a-mi-lista")
async def netflix_perfil_a_mi_lista(req: PerfilNetflixRequest):
    """Lo guardado aparte de un perfil pasa a tu lista (con su etiqueta)."""
    filas = db.leer_aparte(req.perfil)
    if not filas:
        raise HTTPException(404, "No hay nada guardado de ese perfil")

    def trabajo(progreso):
        r = _importar_por_perfiles(filas, req.perfil, None, progreso)
        db.borrar_aparte(req.perfil)
        return r
    return {"trabajo": trabajos.lanzar("netflix-import", trabajo)}


@app.get("/api/netflix/perfiles/coincidencias")
async def netflix_perfil_coincidencias(perfil: str):
    """Lo de tu lista que solo sale en el historial de ese perfil (de una importación de antes)."""
    import lectura
    return lectura.coincidencias_aparte(perfil[:60])


@app.post("/api/netflix/perfiles/quitar")
async def netflix_perfil_quitar(req: PerfilNetflixRequest):
    """Quita de tu lista lo que solo vio ese perfil. Antes, copia de seguridad."""
    import lectura
    c = lectura.coincidencias_aparte(req.perfil)
    if not c["media"] and not c["anime"]:
        return {"quitados": 0, "copia": None}
    copia = None
    try:
        copia = _crear_backup_disco()
    except Exception:  # noqa: BLE001
        pass
    n = 0
    for m in c["media"]:
        n += 1 if db.eliminar_media(int(m["id"]))[0] else 0
    for nombre in c["anime"]:
        n += 1 if db.eliminar_anime(nombre)[0] else 0
    return {"quitados": n, "copia": copia}


@app.get("/api/netflix/duplicados")
async def netflix_duplicados():
    """v2.18.25: anime que quedó en «Series y pelis» (y ya está en tu lista de anime)."""
    import lectura
    return {"duplicados": await asyncio.get_running_loop().run_in_executor(executor, lectura.duplicados_anime)}


class QuitarDuplicadosRequest(BaseModel):
    ids: list[int] = Field(default_factory=list)


@app.post("/api/netflix/duplicados/quitar")
async def netflix_duplicados_quitar(req: QuitarDuplicadosRequest):
    """Quita de «Series y pelis» esas fichas (solo las que de verdad son duplicadas). Antes, copia."""
    import lectura
    validos = {d["id"] for d in await asyncio.get_running_loop().run_in_executor(executor, lectura.duplicados_anime)}
    ids = [i for i in req.ids if i in validos]
    if not ids:
        return {"quitados": 0, "copia": None}
    copia = None
    try:
        copia = _crear_backup_disco()
    except Exception:  # noqa: BLE001
        pass
    n = sum(1 for i in ids if db.eliminar_media(int(i))[0])
    return {"quitados": n, "copia": copia}


@app.post("/api/netflix/perfiles/borrar")
async def netflix_perfil_borrar(req: PerfilNetflixRequest):
    """Borra el historial guardado aparte de un perfil (tu lista no se toca)."""
    return {"borradas": db.borrar_aparte(req.perfil)}


@app.get("/api/importar/netflix")
async def importar_netflix_estado():
    try:
        ultimo = json.loads(db.get_config("netflix_importado") or "null")
    except ValueError:
        ultimo = None
    return {"en_curso": trabajos.en_curso("netflix-import"), "ultimo": ultimo}


class DeshacerRequest(BaseModel):
    nombre: str = Field(..., min_length=1, max_length=300)
    episodio: int = Field(..., ge=1, le=100000)


@app.post("/api/extension/deshacer")
async def extension_deshacer(req: DeshacerRequest, request: Request):
    """«Deshacer» en la ventana de la extensión: quita el último episodio
    apuntado (Netflix o Crunchyroll se cuelan a veces: lo dejaste puesto, se
    puso solo el siguiente…). Solo si tu progreso sigue en ese episodio."""
    if request.headers.get("X-Miraru-Extension") != "1":
        raise HTTPException(403, "Solo la extensión de Miraru puede usar esta ruta")
    local = db.obtener_anime(req.nombre)
    if local is None:
        raise HTTPException(404, "Ese anime ya no está en tu lista")
    cambios = animeav1_sync.cambios_deshacer(local, req.episodio)
    if cambios:
        await actualizar_anime(req.nombre, ActualizarRequest(**cambios), estricto=False)
    animeav1_sync.guardar_ultimo_evento(req.nombre, req.episodio, "deshecho" if cambios else "sin cambios")
    return _respuesta_evento(req.nombre, local, "deshecho" if cambios else "sin cambios")


class CorregirRequest(BaseModel):
    id: int = Field(..., ge=1)
    titulo: str = Field(..., min_length=1, max_length=300)
    tipo: Literal["serie", "pelicula"]
    temporada: int = Field(0, ge=0, le=100)
    episodio: int = Field(0, ge=0, le=100000)
    antes_t: int = Field(0, ge=0, le=100)
    antes_e: int = Field(0, ge=0, le=100000)


@app.post("/api/extension/corregir")
async def extension_corregir(req: CorregirRequest, request: Request):
    """v2.18.47: «✎ Corregir» en la ventana de la extensión (Series y pelis)."""
    if request.headers.get("X-Miraru-Extension") != "1":
        raise HTTPException(403, "Solo la extensión de Miraru puede usar esta ruta")
    import lectura
    loop = asyncio.get_running_loop()
    r = await loop.run_in_executor(executor, lectura.corregir_media, req.id, req.titulo, req.tipo,
                                   req.temporada, req.episodio, req.antes_t, req.antes_e)
    if not r.get("ok"):
        raise HTTPException(409, r.get("detalle") or "No se pudo corregir")
    return r


@app.get("/api/extension/semana")
def extension_semana(request: Request):
    """v2.18.47: «Esta semana» en la ventana de la extensión."""
    if request.headers.get("X-Miraru-Extension") != "1":
        raise HTTPException(403, "Solo la extensión de Miraru puede usar esta ruta")
    import lectura
    return lectura.resumen_semana()


@app.post("/api/extension/poner")
async def extension_poner(req: DeshacerRequest, request: Request):
    """v2.17.12: «Poner en el ep N» en la ventana de la extensión. Marcaste un
    episodio anterior al que Miraru tenía (p. ej. un anime que entró como
    completado al importar una lista): se queda en ese episodio, «viendo»."""
    if request.headers.get("X-Miraru-Extension") != "1":
        raise HTTPException(403, "Solo la extensión de Miraru puede usar esta ruta")
    local = db.obtener_anime(req.nombre)
    if local is None:
        raise HTTPException(404, "Ese anime ya no está en tu lista")
    cambios = animeav1_sync.cambios_por_evento(local, req.episodio, None, "desmarcar")
    if cambios:
        await actualizar_anime(req.nombre, ActualizarRequest(**cambios), estricto=False)
    accion = "corregido" if cambios else "sin cambios"
    animeav1_sync.guardar_ultimo_evento(req.nombre, req.episodio, accion)
    return _respuesta_evento(req.nombre, local, accion, marcado=req.episodio)


# ── v2.18.1: «Retomar por donde lo dejaste» (ver retomar.py) ───────────────
class ProgresoRequest(BaseModel):
    mediaId: int = 0
    slug: str = ""
    episode: int = 0
    titulo: str = ""
    t: int = 0
    d: int = 0
    url: str = ""


@app.post("/api/extension/progreso")
async def extension_progreso(req: ProgresoRequest, request: Request):
    if request.headers.get("X-Miraru-Extension") != "1":
        raise HTTPException(403, "Solo la extensión de Miraru puede usar esta ruta")
    import retomar
    r = retomar.guardar(req.dict())
    if not r["ok"]:
        raise HTTPException(422, "Episodio no válido")
    return r


@app.get("/api/retomar")
async def retomar_pendiente():
    import retomar
    return {"retomar": retomar.pendiente()}


@app.post("/api/retomar/descartar")
async def retomar_descartar():
    import retomar
    retomar.descartar()
    return {"ok": True}


# ── v2.16.1: la extensión trae tus listas de AnimeAV1 («Mis Listas») ─────────
class AnimeAV1ListasRequest(BaseModel):
    datos: dict          # el /cuenta/listas/__data.json tal cual, leído con tu sesión


_av1_listas = {"en_curso": False, "resultado": None, "cuando": 0.0}
_av1_listas_lock = threading.Lock()


@app.post("/api/animeav1/listas")
async def animeav1_listas(req: AnimeAV1ListasRequest, request: Request):
    """La extensión lee tus listas de AnimeAV1 (con la sesión de tu navegador,
    sin cookie) y Miraru las mete en tu lista: lo que ya tenías se actualiza
    (nunca baja tu progreso) y lo nuevo se añade una sola vez, aunque en
    Miraru tenga otro nombre (se reconoce por AniList)."""
    if request.headers.get("X-Miraru-Extension") != "1":
        raise HTTPException(403, "Solo la extensión de Miraru puede usar esta ruta")
    try:
        from scrapers import animeav1 as av1_mod
        datos = av1_mod.leer_datos(req.datos)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(422, "No entiendo esas listas de AnimeAV1") from e
    if not isinstance(datos, dict) or not datos.get("libraryEntries"):
        raise HTTPException(401, "Inicia sesión en AnimeAV1 para que Miraru lea tus listas")
    with _av1_listas_lock:
        if _av1_listas["en_curso"]:
            return {"ok": True, "en_curso": True}
        _av1_listas["en_curso"] = True

    def _hacer():
        try:
            r = animeav1_sync.pull(datos=datos)
        except Exception as e:  # noqa: BLE001
            r = {"added": 0, "updated": 0, "errors": 1, "error": str(e)[:200]}
        with _av1_listas_lock:
            _av1_listas.update(en_curso=False, resultado=r, cuando=_time.time())
        if r.get("added"):
            _fusionar_repetidos()          # por si algo entró con otro nombre

    threading.Thread(target=_hacer, daemon=True, name="av1-listas").start()
    return {"ok": True, "en_curso": True, "total": len(datos.get("libraryEntries") or [])}


@app.get("/api/animeav1/listas/estado")
async def animeav1_listas_estado():
    with _av1_listas_lock:
        # reglas: sube cuando cambia cómo se interpretan las listas; la
        # extensión la mete en su huella y así las vuelve a mandar una vez.
        return {**_av1_listas, "reglas": animeav1_sync.REGLAS_LISTAS}


@app.get("/api/animeav1/extension")
async def animeav1_extension_estado():
    """Para la ventana de Miraru: ¿ha llegado algo de la extensión?"""
    return {"ultimo": animeav1_sync.ultimo_evento()}


@app.get("/api/animeav1/extension.zip")
def animeav1_extension_zip():
    """La extensión empaquetada para descargarla desde la propia app."""
    import io
    import zipfile
    carpeta = STATIC_DIR / "extension-animeav1"
    if not carpeta.is_dir():
        raise HTTPException(404, "Esta instalación no trae la extensión")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(carpeta.rglob("*")):
            if f.is_file():
                z.write(f, "miraru-animeav1/" + f.relative_to(carpeta).as_posix())
    return Response(buf.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": 'attachment; filename="miraru-animeav1.zip"'})


@app.post("/api/extension/preparar")
def extension_preparar(request: Request, navegador: str = ""):
    """Instalar la extensión sin descargar ni descomprimir nada (v2.17): la deja
    en una carpeta fija, copia su ruta al portapapeles y abre la página de
    extensiones del navegador. Solo desde este ordenador."""
    import extension_local
    if _client_ip(request) not in ("127.0.0.1", "::1", "localhost"):
        raise HTTPException(403, "Esto solo se puede hacer desde el ordenador donde está Miraru.")
    origen = STATIC_DIR / "extension-animeav1"
    if not origen.is_dir():
        raise HTTPException(404, "Esta instalación no trae la extensión")
    try:
        ruta = extension_local.copiar(origen)
    except OSError as e:
        raise HTTPException(500, f"No se pudo preparar la carpeta: {e}") from e
    return {"ok": True, "ruta": str(ruta),
            "portapapeles": extension_local.al_portapapeles(str(ruta)),
            "navegador": extension_local.abrir_extensiones(navegador[:20])}


# ── v2.17.7: en qué navegador se abre Miraru ─────────────────────────────────
_LOCAL = ("127.0.0.1", "::1", "localhost", "testclient")


@app.get("/api/navegadores")
def navegadores_listar(request: Request):
    """Los navegadores instalados, el elegido y si ya se preguntó.
    `preguntar`: enseñar la pantalla de elección (solo una vez, solo en el PC
    y solo si hay de dónde elegir)."""
    import navegadores
    lista = [{"id": n["id"], "nombre": n["nombre"]} for n in navegadores.detectar()]
    local = _client_ip(request) in _LOCAL
    preguntado = navegadores.preguntado()
    if local and not preguntado and len(lista) < 2:
        navegadores.marcar_preguntado()           # con uno solo no hay nada que elegir
        preguntado = True
    return {"navegadores": lista, "elegido": navegadores.elegido(),
            "predeterminado": navegadores.predeterminado(),
            "preguntar": local and not preguntado}


class NavegadorRequest(BaseModel):
    id: str = Field("", max_length=80)
    abrir: bool = False


@app.post("/api/navegador")
def navegador_elegir(req: NavegadorRequest, request: Request):
    """Guarda el navegador elegido ('' = el predeterminado del sistema) y, si
    se pide, abre Miraru en él ahora mismo. Solo desde este PC."""
    import navegadores
    if _client_ip(request) not in _LOCAL:
        raise HTTPException(403, "Esto solo se puede hacer desde el ordenador donde está Miraru.")
    if req.id and req.id not in {n["id"] for n in navegadores.detectar()}:
        raise HTTPException(404, "Ese navegador no está instalado")
    navegadores.guardar(req.id)
    abierto = None
    if req.abrir:
        abierto = navegadores.abrir(f"http://127.0.0.1:{os.environ.get('MIRARU_PUERTO', '8765')}/", req.id)
    return {"ok": True, "elegido": req.id, "abierto": abierto}


# ── v2.17.6: la extensión se actualiza desde su propia ventana ─────────────────
# La extensión está «descomprimida» en ~/Miraru/extension-navegador (o donde la
# cargaste). Miraru trae dentro la versión más nueva: la extensión pregunta
# cuál es, y si hay una nueva, Miraru copia los archivos a la carpeta y la
# extensión se recarga sola (chrome.runtime.reload). Si la cargaste desde otra
# carpeta, la recarga no cambia nada y la ventana ofrece instalarla bien.
@app.get("/api/extension/version")
def extension_version():
    import extension_local
    origen = STATIC_DIR / "extension-animeav1"
    return {"version": extension_local._version(origen) if origen.is_dir() else "",
            "carpeta": str(extension_local.carpeta()),
            "en_carpeta": extension_local._version(extension_local.carpeta()),
            "id": db.get_config("extension_id") or "",
            "instalada": db.get_config("extension_version") or ""}


class ExtensionHolaRequest(BaseModel):
    id: str = Field(..., min_length=32, max_length=32)
    version: str = Field("", max_length=20)


@app.post("/api/extension/hola")
def extension_hola(req: ExtensionHolaRequest, request: Request):
    """v2.17.7: la extensión dice quién es (su id) al arrancar. Así la guía de
    Miraru (/extension) puede hablar con ella."""
    if request.headers.get("X-Miraru-Extension") != "1":
        raise HTTPException(403, "Solo la extensión de Miraru puede usar esta ruta")
    if not re.fullmatch(r"[a-p]{32}", req.id):          # así son los id de las extensiones de Chrome
        raise HTTPException(422, "id no válido")
    if db.get_config("extension_id") != req.id:
        db.set_config("extension_id", req.id)
    if db.get_config("extension_version") != req.version:
        db.set_config("extension_version", req.version)
    return {"ok": True}


@app.get("/extension", response_class=HTMLResponse)
def guia_extension():
    """v2.17.7: la guía de la extensión con dirección corta
    (http://127.0.0.1:8765/extension en vez de chrome-extension://…)."""
    p = STATIC_DIR / "extension-animeav1" / "bienvenida.html"
    if not p.is_file():
        raise HTTPException(404, "Esta instalación no trae la extensión")
    html = p.read_text(encoding="utf-8").replace(
        "<head>", '<head>\n<base href="/static/extension-animeav1/">', 1)
    return HTMLResponse(html, headers={"Cache-Control": "no-store"})


@app.post("/api/extension/actualizar")
def extension_actualizar(request: Request):
    """Copia la extensión nueva a su carpeta. Solo la propia extensión, y solo
    desde este ordenador."""
    import extension_local
    if request.headers.get("X-Miraru-Extension") != "1":
        raise HTTPException(403, "Solo la extensión de Miraru puede usar esta ruta")
    if _client_ip(request) not in ("127.0.0.1", "::1", "localhost"):
        raise HTTPException(403, "Esto solo se puede hacer desde el ordenador donde está Miraru.")
    origen = STATIC_DIR / "extension-animeav1"
    if not origen.is_dir():
        raise HTTPException(404, "Esta instalación no trae la extensión")
    try:
        ruta = extension_local.copiar(origen)
    except OSError as e:
        raise HTTPException(500, f"No se pudo copiar la extensión: {e}") from e
    return {"ok": True, "version": extension_local._version(origen), "carpeta": str(ruta)}


@app.get("/api/biblioteca/version")
async def biblioteca_version():
    """Número que cambia con cada cambio en la lista: la pestaña de Miraru lo
    consulta para refrescarse sola (p. ej. al marcar un episodio en AnimeAV1)."""
    return {"v": db._cache_gen}


@app.post("/api/animeav1/disconnect")
async def animeav1_disconnect():
    animeav1_sync.desconectar()
    return {"ok": True}


def _animeav1_trabajo(funcion):
    def correr(progreso):
        try:
            return funcion(progreso)
        except animeav1_sync.av1.ErrorAnimeAV1 as e:
            if e.status in (401, 403):
                raise RuntimeError("La sesión de AnimeAV1 ha caducado: vuelve a "
                                   "conectar tu cuenta con una cookie nueva.") from e
            raise RuntimeError(f"AnimeAV1 respondió con un error ({e}).") from e
        finally:
            db._invalidar_cache()
    return correr


@app.post("/api/animeav1/pull")
async def animeav1_pull():
    if not animeav1_sync.is_connected():
        raise HTTPException(400, "No conectado a AnimeAV1")
    return {"trabajo": trabajos.lanzar("animeav1-pull", _animeav1_trabajo(animeav1_sync.pull))}


@app.post("/api/animeav1/push")
async def animeav1_push():
    if not animeav1_sync.is_connected():
        raise HTTPException(400, "No conectado a AnimeAV1")
    return {"trabajo": trabajos.lanzar("animeav1-push", _animeav1_trabajo(animeav1_sync.push))}


@app.get("/api/anilist/callback")
async def anilist_callback(code: str = ""):
    """Callback OAuth2 — AniList redirige aquí con ?code=..."""
    if not code:
        return HTMLResponse("<h2>Error: no se recibió código de autorización</h2>")
    # El código va dentro de un <script>: json.dumps lo convierte en un literal
    # JS válido (antes '{code}' se rompía con una comilla) y "</" se escapa para
    # que no pueda cerrar la etiqueta.
    code_js = json.dumps(code[:2048]).replace("</", "<\\/")
    # Devolver una página que envía el code al frontend vía postMessage o JS
    return HTMLResponse(f"""<!DOCTYPE html>
<html><head><meta charset="UTF-8"><title>Conectando con AniList...</title>
<style>body{{background:#0f0f13;color:#e2e2e8;font-family:system-ui;display:flex;
align-items:center;justify-content:center;height:100vh;margin:0}}
.box{{text-align:center;padding:40px;background:#1a1a24;border-radius:16px;
border:1px solid #2a2a38;max-width:400px}}
h2{{color:#a78bfa;margin-bottom:12px}}p{{color:#6b6b88;font-size:14px}}
</style></head><body><div class="box">
<h2>✅ Conectado con AniList</h2>
<p>Código recibido. Guardando...</p>
<script>
fetch('/api/anilist/connect', {{
  method: 'POST',
  headers: {{'Content-Type': 'application/json'}},
  body: JSON.stringify({{
    code: {code_js},
    client_id: localStorage.getItem('anilist_client_id') || '',
    client_secret: localStorage.getItem('anilist_client_secret') || '',
    redirect_uri: window.location.origin + '/api/anilist/callback'
  }})
}}).then(r => r.json()).then(d => {{
  if (d.ok) {{
    document.querySelector('p').textContent =
      'Conectado como ' + d.username + '. Puedes cerrar esta pestaña.';
  }} else {{
    document.querySelector('p').textContent = 'Error: ' + JSON.stringify(d);
  }}
}}).catch(e => {{
  document.querySelector('p').textContent = 'Error: ' + e.message;
}});
</script></div></body></html>""")


# ── Catch-all de animes (PATCH/DELETE) ────────────────────────────────────────
# IMPORTANTE: se definen AQUÍ, al final, para que se registren DESPUÉS de todas
# las subrutas /api/animes/{nombre:path}/... Con el conversor :path (necesario
# para nombres con '/', p.ej. "Fate/stay night"), si fueran antes se tragarían
# rutas como ".../nota" o ".../tags/x" y las romperían.

@app.patch("/api/animes/{nombre:path}")
async def actualizar_anime(nombre: str, req: ActualizarRequest, estricto: bool = True):
    """`estricto` (lo que hace el usuario a mano): en emisión no deja marcar
    completado ni pasar de los episodios emitidos. Lo que llega de fuera
    (extensión, AnimeAV1, Netflix) se corrige solo en la base de datos sin
    dar error (ver emision.ajustar)."""
    # Compatibilidad Pydantic v1 y v2
    campos = {k: v for k, v in (req.model_dump() if hasattr(req, "model_dump") else req.dict()).items() if v is not None}
    if not campos:
        raise HTTPException(400, "No hay campos para actualizar")
    # v2.2: si suben episodios_vistos, loggear el ep en ep_log — pero solo si
    # es un incremento PEQUEÑO (1-3 eps de golpe). Si alguien corrige un valor
    # de un golpe (ej. de 0 a 50 tras importar), no falsificamos el heatmap
    # con 50 timestamps "now".
    prev = db.obtener_anime(nombre)
    if prev:
        ini = campos.get("fecha_inicio", prev.get("fecha_inicio") or "")
        fin = campos.get("fecha_fin", prev.get("fecha_fin") or "")
        if ini and fin and fin < ini and ("fecha_inicio" in campos or "fecha_fin" in campos):
            raise HTTPException(422, "La fecha de fin no puede ser anterior a la de inicio.")
        if estricto and (prev.get("tipo") or "anime") != "manga":
            vistos_n = int(campos.get("episodios_vistos", prev.get("episodios_vistos") or 0) or 0)
            em = emision.emitidos(prev)
            if "episodios_vistos" in campos and em and vistos_n > em \
                    and vistos_n > int(prev.get("episodios_vistos") or 0):
                em = await _refrescar_emitidos(prev)
                if em and vistos_n > em:
                    raise HTTPException(409, f"Aún no ha salido el episodio {em + 1}: van {em} emitidos.")
            # v2.18.31: terminado de emitir: no más episodios de los que tiene (antes se
            # podía guardar 23/12 a mano; el +1 sí lo paraba).
            total = emision.total(prev)
            if ("episodios_vistos" in campos and not emision.en_emision(prev) and total
                    and vistos_n > total and vistos_n > int(prev.get("episodios_vistos") or 0)):
                raise HTTPException(409, f"Solo tiene {total} episodios. Si has seguido con la siguiente "
                                         "temporada, márcala en su propia ficha.")
            if campos.get("estado_usuario") == "completado" and emision.sin_estrenar(prev):
                raise HTTPException(409, "Aún no se ha estrenado: no se puede marcar como completado.")
            if campos.get("estado_usuario") == "completado" and not emision.puede_completar(prev, vistos_n):
                t = emision.total(prev)
                raise HTTPException(409, "Aún está en emisión" + (f" ({em or '?'} de {t} episodios)" if t else "")
                                    + ": no se puede marcar como completado.")
    ok, msg = db.actualizar_anime(nombre, campos)
    if not ok:
        raise HTTPException(404, msg)
    if "episodios_vistos" in campos and prev:
        nuevos = int(campos["episodios_vistos"] or 0)
        viejos = int(prev.get("episodios_vistos") or 0)
        delta = nuevos - viejos
        # v2.16.1: hasta 12 de golpe (una tanda de un día: «acabo de ver 8»).
        # Más ya suele ser corregir un dato, no ver episodios hoy.
        if 0 < delta <= 12:
            for ep in range(viejos + 1, nuevos + 1):
                db.log_episode(nombre, ep)
        elif delta < 0:
            db.quitar_eps_recientes(nombre, nuevos)
    # Sync automático en background (Sheets + AniList)
    anime_dict = db.obtener_anime(nombre)
    if anime_dict and anilist_sync.is_connected() and anime_dict.get("anilist_id"):
        _sync_bg(anilist_sync.push_anime, anime_dict)
    return {"ok": True}

@app.delete("/api/animes/{nombre:path}")
async def eliminar_anime(nombre: str):
    copia = db.copia_anime(nombre)          # para «Deshacer» (ver db.copia_anime)
    ok, msg = db.eliminar_anime(nombre)
    if not ok:
        raise HTTPException(404, msg)
    # Sync automático a Sheets en background
    return {"ok": True, "copia": copia}



# ── Exportar CSV ──────────────────────────────────────────────────────────────

@app.get("/api/export/csv")
async def export_csv():
    animes = db.listar_animes()
    output = io.StringIO()
    # Orden canónico — mismo que Google Sheets para consistencia
    fields = [
        "nombre", "fuente", "capitulos", "genero", "estado_anime",
        "estado_usuario", "puntuacion", "episodios_vistos",
        "temporada", "lista_personalizada", "favorito", "notif_activa",
        "fecha_inicio", "fecha_fin", "notas",
    ]
    writer = csv.DictWriter(output, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(animes)
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=anime_tracker.csv"},
    )


@app.get("/api/media/export/csv")
async def export_media_csv():
    """v2.6: exporta la colección de pelis/series como CSV."""
    items = db.listar_media()
    output = io.StringIO()
    fields = [
        "titulo", "tipo", "anio", "genero", "estado_media", "estado_usuario",
        "puntuacion", "puntuacion_tmdb", "duracion", "temporadas",
        "episodios_vistos", "rewatches", "favorito", "notas", "tmdb_id",
    ]
    writer = csv.DictWriter(output, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(items)
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=peliculas_series.csv"},
    )


# ── Unificación, gamificación y export social ─────────────────────────────────
# Los endpoints viven ahora en routers/gamificacion.py

# ── Ejecución directa para desarrollo: `python main.py` ───────────────────────
# Levanta el servidor sin el launcher (no abre navegador). El evento de startup
# se encarga de init_db. Para la experiencia completa de escritorio usa
# `python launcher.py`.
if __name__ == "__main__":
    import uvicorn
    _port = int(os.environ.get("ANIME_PORT", "8765"))
    print(f"Miraru — servidor de desarrollo en http://127.0.0.1:{_port}")
    uvicorn.run(app, host="127.0.0.1", port=_port, log_level="warning")
