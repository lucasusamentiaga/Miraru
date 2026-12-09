"""Avisos en el móvil (Miraru Plus, v2.18) con ntfy.

Sin servidor de Miraru ni cuentas: ntfy (https://ntfy.sh, gratuito y de código
abierto) reenvía los avisos a su app del móvil. Miraru crea un «tema» con un
nombre largo y aleatorio (solo lo conoces tú: hace de contraseña); lo abres en
la app de ntfy escaneando un código y, cuando sale un episodio nuevo de lo que
sigues, Miraru lo publica en ese tema y te llega al móvil, estés donde estés.

Lo que viaja: el nombre del anime y el número del episodio. Nada más.
"""
from __future__ import annotations

import json
import logging
import secrets
import time

import requests

import database as db

log = logging.getLogger("miraru.avisos_movil")

SERVIDOR = "https://ntfy.sh"
CLAVE = "avisos_movil"


def _leer() -> dict:
    try:
        d = json.loads(db.get_config(CLAVE) or "{}")
        return d if isinstance(d, dict) else {}
    except ValueError:
        return {}


def _guardar(d: dict) -> None:
    db.set_config(CLAVE, json.dumps(d, ensure_ascii=False))


def estado() -> dict:
    d = _leer()
    tema = d.get("tema") or ""
    return {"activo": bool(d.get("activo") and tema), "tema": tema,
            "url": f"{SERVIDOR}/{tema}" if tema else "",
            # Con la app de ntfy instalada, este enlace abre el tema en ella; si no, su web.
            "url_qr": f"{SERVIDOR}/{tema}" if tema else "",
            # v2.18.10: en Android, este enlace abre la app de ntfy ya suscrita al tema.
            "url_app": f"ntfy://ntfy.sh/{tema}" if tema else ""}


def activar() -> dict:
    d = _leer()
    if not d.get("tema"):
        # v2.18.10: en grupos de 4 (se lee y se copia mejor): miraru-k3fa-9xqe-m2pd-7cwz
        abc = "abcdefghjkmnpqrstuvwxyz23456789"
        d["tema"] = "miraru-" + "-".join("".join(secrets.choice(abc) for _ in range(4)) for _ in range(4))
    d["activo"] = True
    _guardar(d)
    return estado()


def desactivar() -> dict:
    d = _leer()
    d["activo"] = False
    _guardar(d)
    return estado()


def nuevo_tema() -> dict:
    """Por si alguien vio el código: tema nuevo (hay que volver a escanear)."""
    d = _leer()
    d["tema"] = ""
    _guardar(d)
    return activar()


def enviar(titulo: str, texto: str, etiquetas: str = "tv", clic: str = "", sesion=None,
           icono: str = "", cuando: float = 0, cola: bool = False, secuencia: str = "") -> bool:
    """Publica un aviso. Nunca lanza. True si ntfy lo aceptó.

    v2.18.18:
    - `cuando` (timestamp): ntfy lo guarda y lo entrega a esa hora, aunque el PC
      esté apagado (como mucho 3 días por delante).
    - `cola=True`: si falla (sin internet, ntfy caído), se guarda y se reintenta
      en la siguiente pasada, para que el aviso no se pierda."""
    e = estado()
    if not e["activo"]:
        return False
    cuerpo = {"topic": e["tema"], "title": titulo[:200], "message": texto[:1000],
              "tags": [t for t in etiquetas.split(",") if t], **({"click": clic} if clic else {}),
              # v2.18.1: la portada del anime como icono del aviso (solo URLs públicas https)
              **({"icon": icono} if icono.startswith("https://") else {})}
    # v2.18.21: mismo id para el aviso programado y el del momento del mismo episodio:
    # si llegan los dos, el móvil enseña uno solo (el segundo sustituye al primero).
    if secuencia:
        cuerpo["sequence_id"] = secuencia[:64]
    if cuando and cuando > time.time() + 60:
        cuerpo["delay"] = str(int(min(cuando, time.time() + MAX_RETRASO)))
    ok = _publicar(cuerpo, sesion)
    registrar("movil" + (" (programado)" if "delay" in cuerpo else ""), titulo, texto, ok)
    if not ok and cola:
        _encolar(cuerpo)
    return ok


# ntfy.sh guarda los mensajes programados hasta 3 días: un poco de margen.
MAX_RETRASO = 3 * 24 * 3600 - 600
CLAVE_COLA = "avisos_movil_cola"
CLAVE_REGISTRO = "avisos_registro"


def _publicar(cuerpo: dict, sesion=None) -> bool:
    try:
        s = sesion or requests
        # Cabeceras HTTP en latin-1: el título va en el cuerpo JSON (admite tildes y emojis).
        r = s.post(SERVIDOR, timeout=10, json=cuerpo)
        return r.status_code < 300
    except Exception as ex:  # noqa: BLE001
        log.warning("ntfy: %s", ex)
        return False


def _cola() -> list:
    try:
        c = json.loads(db.get_config(CLAVE_COLA) or "[]")
        return c if isinstance(c, list) else []
    except ValueError:
        return []


def _encolar(cuerpo: dict) -> None:
    c = _cola()
    c.append({**cuerpo, "_t": time.time()})
    db.set_config(CLAVE_COLA, json.dumps(c[-30:], ensure_ascii=False))


def reintentar_cola(sesion=None) -> int:
    """Reenvía lo que falló. Lo de hace más de 2 días ya no tiene sentido. Devuelve los enviados."""
    c = _cola()
    if not c or not estado()["activo"]:
        return 0
    quedan, enviados = [], 0
    for x in c:
        if time.time() - float(x.get("_t") or 0) > 2 * 24 * 3600:
            continue
        cuerpo = {k: v for k, v in x.items() if k != "_t"}
        cuerpo["topic"] = estado()["tema"]          # por si cambió el tema
        if "delay" in cuerpo and int(cuerpo["delay"]) <= time.time() + 60:
            cuerpo.pop("delay")                       # ya pasó la hora: que llegue ya
        if _publicar(cuerpo, sesion):
            enviados += 1
            registrar("movil (reintento)", cuerpo.get("title", ""), cuerpo.get("message", ""), True)
        else:
            quedan.append(x)
    db.set_config(CLAVE_COLA, json.dumps(quedan, ensure_ascii=False))
    return enviados


def pendientes_en_cola() -> int:
    return len(_cola())


def registrar(canal: str, titulo: str, texto: str, ok: bool) -> None:
    """Últimos 40 avisos (de cualquier canal), para ver qué se mandó y si llegó a salir."""
    try:
        r = json.loads(db.get_config(CLAVE_REGISTRO) or "[]")
        r = r if isinstance(r, list) else []
    except ValueError:
        r = []
    r.append({"t": int(time.time()), "canal": canal, "titulo": titulo[:120], "texto": texto[:200], "ok": bool(ok)})
    db.set_config(CLAVE_REGISTRO, json.dumps(r[-40:], ensure_ascii=False))


def registro() -> list:
    try:
        r = json.loads(db.get_config(CLAVE_REGISTRO) or "[]")
        return r if isinstance(r, list) else []
    except ValueError:
        return []


def secuencia_ep(nombre: str, ep: int) -> str:
    """Id del aviso de un episodio (solo letras, números y guiones)."""
    import hashlib
    return f"ep-{hashlib.sha1(nombre.encode('utf-8')).hexdigest()[:12]}-{int(ep)}"
