"""Discord Rich Presence — v2.18.37.

Enseña en tu perfil de Discord lo que estás viendo («Viendo Frieren ·
T1 · Ep 5»), igual que Spotify enseña la canción. Sin servidores: Miraru habla
con la app de Discord de tu PC por su tubería local (\\\\.\\pipe\\discord-ipc-N),
el mismo canal que usan los juegos.

Quién avisa: la extensión del navegador, cada ~15 s mientras suena un vídeo
(POST /api/presencia). Si dejan de llegar avisos 75 s, se quita del perfil.

Si Discord no está abierto, no pasa nada: se reintenta en el siguiente aviso.
Se apaga con config `discord_rpc` = "0".
"""
from __future__ import annotations

import json
import os
import struct
import sys
import threading
import time
import uuid

from core import log

# Application ID de la app «Miraru» del Discord Developer Portal (cuenta de
# Lucas). Mientras esté vacío, la presencia no se activa. También se puede poner
# sin publicar versión: config `discord_client_id` (POST /api/discord).
CLIENT_ID = "1582724303416332572"

CADUCA = 75                 # s sin avisos → se quita la actividad
_TIENDA = "https://apps.microsoft.com/detail/9PJZK97ZG03G"
_LOGO = "https://raw.githubusercontent.com/lucasusamentiaga/Miraru/main/static/logo.png"
_NOMBRES = {"netflix": "Netflix", "crunchyroll": "Crunchyroll", "animeflv": "AnimeFLV", "animeav1": "AnimeAV1",
            "primevideo": "Prime Video", "disneyplus": "Disney+", "max": "Max", "appletv": "Apple TV+",
            "skyshowtime": "SkyShowtime", "movistarplus": "Movistar Plus+", "filmin": "Filmin",
            "paramountplus": "Paramount+", "animefenix": "AnimeFenix"}

_lock = threading.Lock()
_estado: dict = {"pipe": None, "clave": None, "ultimo": 0.0, "inicio": 0, "vigia": None, "error": ""}


def activo() -> bool:
    if not _client_id():
        return False
    try:
        import database as db
        return (db.get_config("discord_rpc") or "1") != "0"
    except Exception:  # noqa: BLE001
        return True


def _client_id() -> str:
    try:
        import database as db
        return (db.get_config("discord_client_id") or "").strip() or CLIENT_ID
    except Exception:  # noqa: BLE001
        return CLIENT_ID


# ── Protocolo IPC de Discord ──────────────────────────────────────────────────
# Cada mensaje: opcode (int32 LE) + longitud (int32 LE) + JSON en UTF-8.
# 0 = HANDSHAKE, 1 = FRAME, 2 = CLOSE.

def empaquetar(op: int, datos: dict) -> bytes:
    cuerpo = json.dumps(datos, ensure_ascii=False).encode("utf-8")
    return struct.pack("<ii", op, len(cuerpo)) + cuerpo


def desempaquetar(crudo: bytes) -> tuple[int, dict]:
    op, n = struct.unpack("<ii", crudo[:8])
    return op, json.loads(crudo[8:8 + n].decode("utf-8") or "{}")


def _leer(pipe) -> tuple[int, dict]:
    cab = pipe.read(8)
    if len(cab) < 8:
        raise OSError("Discord cerró la conexión")
    op, n = struct.unpack("<ii", cab)
    return op, json.loads(pipe.read(n).decode("utf-8") or "{}")


def _conectar():
    if sys.platform != "win32":
        raise OSError("Solo en Windows")
    ultimo_error: Exception | None = None
    for i in range(10):
        try:
            pipe = open(rf"\\.\pipe\discord-ipc-{i}", "r+b", buffering=0)  # noqa: SIM115
        except OSError as e:
            ultimo_error = e
            continue
        pipe.write(empaquetar(0, {"v": 1, "client_id": _client_id()}))
        op, resp = _leer(pipe)
        if op == 1 and resp.get("evt") == "READY":
            return pipe
        pipe.close()
        ultimo_error = OSError(resp.get("message") or "Discord no aceptó la conexión")
    raise ultimo_error or OSError("Discord no está abierto")


def _enviar(actividad: dict | None) -> None:
    """Manda SET_ACTIVITY (None = quitarla). Reconecta una vez si hace falta."""
    msg = {"cmd": "SET_ACTIVITY", "args": {"pid": os.getpid(), "activity": actividad}, "nonce": str(uuid.uuid4())}
    for intento in range(2):
        try:
            if _estado["pipe"] is None:
                _estado["pipe"] = _conectar()
            _estado["pipe"].write(empaquetar(1, msg))
            op, resp = _leer(_estado["pipe"])
            if resp.get("evt") == "ERROR":
                raise OSError((resp.get("data") or {}).get("message") or "error de Discord")
            _estado["error"] = ""
            return
        except OSError as e:
            _cerrar()
            _estado["error"] = str(e)
            if intento:
                raise


def _cerrar() -> None:
    p = _estado.get("pipe")
    _estado["pipe"] = None
    if p is not None:
        try:
            p.close()
        except OSError:
            pass


# ── Qué se enseña ─────────────────────────────────────────────────────────────

def actividad(datos: dict, imagen: str = "", inicio: int = 0, total: int | None = None) -> dict:
    """La actividad de Discord para lo que suena ahora."""
    serie = (datos.get("serie") or datos.get("titulo") or "").strip()[:120] or "Miraru"
    partes = []
    if datos.get("temporada") and int(datos.get("temporada") or 0) > 1:
        partes.append(f"T{int(datos['temporada'])}")
    if datos.get("episodio"):
        ep = f"Ep {int(datos['episodio'])}"
        if total:
            ep += f" / {total}"
        partes.append(ep)
    plataforma = _NOMBRES.get((datos.get("servicio") or "").lower(), "")
    estado = " · ".join(partes) or "Película"
    if plataforma:
        estado += f" · {plataforma}"
    act: dict = {
        "type": 3,                      # «Viendo …»
        "details": serie,
        "state": estado[:128],
        "assets": {"large_image": imagen or _LOGO, "large_text": serie[:128],
                   "small_image": _LOGO, "small_text": "Miraru"},
        "buttons": [{"label": "Miraru: Anime Tracker", "url": _TIENDA}],
        "instance": False,
    }
    if inicio:
        act["timestamps"] = {"start": int(inicio)}
    return act


def _ficha(serie: str) -> tuple[str, int | None]:
    """Portada y episodios totales si la serie está en tu lista."""
    try:
        import database as db
        nombre = db.buscar_por_clave(serie)
        if not nombre:
            return "", None
        a = db.obtener_anime(nombre) or {}
        try:
            total = int(a.get("capitulos") or 0) or None
        except (TypeError, ValueError):
            total = None
        img = a.get("imagen") or ""
        return (img if img.startswith("https://") else ""), total
    except Exception:  # noqa: BLE001
        return "", None


def actualizar(datos: dict) -> dict:
    """Llamado por /api/presencia. Devuelve {ok, discord, error}."""
    if not activo():
        return {"ok": True, "discord": False, "apagado": True, "sin_id": not _client_id()}
    serie = (datos.get("serie") or datos.get("titulo") or "").strip()
    if not serie:
        return {"ok": False, "error": "sin título"}
    clave = (serie.lower(), datos.get("temporada"), datos.get("episodio"))
    with _lock:
        _estado["ultimo"] = time.time()
        _arrancar_vigia()
        if _estado["clave"] == clave and _estado["pipe"] is not None:
            return {"ok": True, "discord": True}
        if _estado["clave"] is None or _estado["clave"][0] != clave[0]:
            _estado["inicio"] = int(time.time())
        imagen, total = _ficha(serie)
        try:
            _enviar(actividad(datos, imagen, _estado["inicio"], total))
            _estado["clave"] = clave
            return {"ok": True, "discord": True}
        except OSError as e:
            _estado["clave"] = None
            return {"ok": True, "discord": False, "error": str(e)}


def quitar() -> None:
    with _lock:
        _estado["clave"] = None
        if _estado["pipe"] is not None:
            try:
                _enviar(None)
            except OSError:
                pass
            _cerrar()


def _vigia() -> None:
    while True:
        time.sleep(15)
        if _estado["clave"] is not None and time.time() - _estado["ultimo"] > CADUCA:
            log.info("Discord: nada sonando, se quita la actividad")
            quitar()


def _arrancar_vigia() -> None:
    if _estado["vigia"] is None:
        h = threading.Thread(target=_vigia, name="discord-vigia", daemon=True)
        _estado["vigia"] = h
        h.start()


def estado() -> dict:
    return {"activo": activo(), "tiene_id": bool(_client_id()), "conectado": _estado["pipe"] is not None,
            "viendo": bool(_estado["clave"]), "error": _estado["error"]}
