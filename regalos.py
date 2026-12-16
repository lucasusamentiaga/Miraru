"""Regalos de Miraru Plus (v2.18.40): una semana de Plus por tu cumpleaños y
otra por apoyar a Miraru siguiendo a su autor en Instagram.

Es un Plus de prueba LOCAL (como la prueba de 7 días de plus.py): no pasa por
la Store ni cobra nada, y se guarda solo en este PC.

- **Cumpleaños**: solo día y mes (nada de año: menos datos personales y ninguna
  edad). Se guarda en la configuración de Miraru, en tu PC, y se puede borrar.
  El regalo se activa SOLO el día del cumpleaños (si ese día no lo activas, se
  pierde) y como mucho una vez al año, aunque cambies la fecha.
- **Instagram**: Instagram no deja comprobar quién te sigue, así que es de
  confianza: «Ya te sigo» da la semana una sola vez por instalación.

Si ya hay Plus activo (prueba u otro regalo), la semana se suma al final.
"""
from __future__ import annotations

import datetime
import json
import time
from typing import Optional

import database as db

CLAVE_CUMPLE = "cumple"                 # "MM-DD"
CLAVE_REGALOS = "plus_regalos"          # {"cumple": {...}, "instagram": {...}}
DIAS = 7
INSTAGRAM = "https://www.instagram.com/lucasuazz_/"


def _leer() -> dict:
    try:
        d = json.loads(db.get_config(CLAVE_REGALOS) or "{}")
        return d if isinstance(d, dict) else {}
    except ValueError:
        return {}


def _guardar(d: dict) -> None:
    db.set_config(CLAVE_REGALOS, json.dumps(d, ensure_ascii=False))


# ── Cumpleaños ───────────────────────────────────────────────────────────────
def cumple() -> Optional[tuple[int, int]]:
    """(día, mes) o None."""
    v = (db.get_config(CLAVE_CUMPLE) or "").strip()
    try:
        mes, dia = (int(x) for x in v.split("-"))
        datetime.date(2000, mes, dia)          # 2000 es bisiesto: el 29-2 vale
        return dia, mes
    except (ValueError, TypeError):
        return None


def poner_cumple(dia: int, mes: int) -> tuple[int, int]:
    datetime.date(2000, int(mes), int(dia))    # ValueError si no existe
    db.set_config(CLAVE_CUMPLE, f"{int(mes):02d}-{int(dia):02d}")
    return int(dia), int(mes)


def borrar_cumple() -> None:
    db.set_config(CLAVE_CUMPLE, "")


def es_cumple(hoy: Optional[datetime.date] = None) -> bool:
    c = cumple()
    if not c:
        return False
    hoy = hoy or datetime.date.today()
    dia, mes = c
    if (dia, mes) == (29, 2):
        # En los años que no son bisiestos se celebra el 28 de febrero.
        try:
            datetime.date(hoy.year, 2, 29)
        except ValueError:
            return (hoy.day, hoy.month) == (28, 2)
    return (hoy.day, hoy.month) == (dia, mes)


# ── Plus de regalo ───────────────────────────────────────────────────────────
def activo(ahora: Optional[float] = None) -> Optional[dict]:
    """El regalo que da Plus ahora mismo: {motivo, inicio, fin} o None."""
    ahora = ahora or time.time()
    vivos = [dict(v, motivo=k) for k, v in _leer().items()
             if isinstance(v, dict) and float(v.get("inicio", 0)) <= ahora < float(v.get("fin", 0))]
    return max(vivos, key=lambda v: float(v["fin"])) if vivos else None


def _fin_de_lo_activo(ahora: float) -> float:
    """Hasta cuándo tienes ya Plus de prueba o de regalo (para sumar la semana)."""
    fin = ahora
    for v in _leer().values():
        if isinstance(v, dict) and float(v.get("fin", 0)) > fin:
            fin = float(v["fin"])
    try:
        import plus
        pr = plus.prueba()
        if pr and pr.get("activa"):
            fin = max(fin, float(pr["fin"]))
    except Exception:  # noqa: BLE001
        pass
    return fin


def _dar(motivo: str, extra: dict, ahora: float) -> dict:
    d = _leer()
    inicio = _fin_de_lo_activo(ahora)
    d[motivo] = {"inicio": inicio, "fin": inicio + DIAS * 86400, "dado": ahora, **extra}
    _guardar(d)
    return {"ok": True, "motivo": motivo, "inicio": inicio, "fin": d[motivo]["fin"], "dias": DIAS}


def ya_tiene_plus() -> bool:
    """v2.18.41: Plus de verdad (comprado, o la versión de siempre que lo trae).
    La prueba gratis o un regalo anterior NO cuentan: ahí la semana se suma."""
    try:
        import plus
        e = plus.estado(refrescar_si_toca=False)
        return bool(e.get("plus")) and e.get("fuente") not in ("prueba", "regalo")
    except Exception:  # noqa: BLE001
        return False


def estado(ahora: Optional[float] = None, hoy: Optional[datetime.date] = None) -> dict:
    ahora = ahora or time.time()
    hoy = hoy or datetime.date.today()
    d = _leer()
    c = cumple()
    rc = d.get("cumple") or {}
    ya_este_anio = int(rc.get("anio", 0) or 0) == hoy.year
    ri = d.get("instagram") or {}
    ya = ya_tiene_plus()
    return {
        "ya_plus": ya,
        "cumple": {"dia": c[0], "mes": c[1]} if c else None,
        "es_cumple": es_cumple(hoy),
        "regalo_cumple": {"disponible": es_cumple(hoy) and not ya_este_anio and not ya, "activado": ya_este_anio,
                          "fin": float(rc.get("fin", 0) or 0)},
        "instagram": {"url": INSTAGRAM, "disponible": not ri and not ya, "activado": bool(ri),
                      "fin": float(ri.get("fin", 0) or 0)},
        "activo": activo(ahora),
        "dias": DIAS,
    }


def regalo_cumple(ahora: Optional[float] = None, hoy: Optional[datetime.date] = None) -> dict:
    ahora = ahora or time.time()
    hoy = hoy or datetime.date.today()
    if not es_cumple(hoy):
        return {"ok": False, "motivo": "no es tu cumpleaños"}
    if ya_tiene_plus():
        return {"ok": False, "motivo": "ya tienes Plus"}
    rc = _leer().get("cumple") or {}
    if int(rc.get("anio", 0) or 0) == hoy.year:
        return {"ok": False, "motivo": "ya lo activaste este año"}
    return _dar("cumple", {"anio": hoy.year}, ahora)


def regalo_instagram(ahora: Optional[float] = None) -> dict:
    ahora = ahora or time.time()
    if _leer().get("instagram"):
        return {"ok": False, "motivo": "ya lo tienes"}
    if ya_tiene_plus():
        return {"ok": False, "motivo": "ya tienes Plus"}
    return _dar("instagram", {}, ahora)
