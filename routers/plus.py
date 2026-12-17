"""
routers/plus.py — Miraru Plus (v2.18): estado, compra y las funciones de pago
(avisos en el móvil, sincronización entre PCs, estadísticas avanzadas).
"""
from __future__ import annotations

import asyncio
import datetime
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

import avisos_movil
import plus
import sincro_pcs
import stats_plus
import valorar
from core import executor

router = APIRouter(tags=["plus"])


async def _hilo(f, *a):
    return await asyncio.get_running_loop().run_in_executor(executor, f, *a)


def _exigir_plus():
    if not plus.activo():
        raise HTTPException(402, "Esto es de Miraru Plus")


class _Plan(BaseModel):
    plan: str = "anual"


class _Activa(BaseModel):
    activa: bool


@router.post("/api/valorar/quizas")
async def valorar_quizas():
    """v2.18.4: tras un buen momento (marcar un episodio, completar un anime) la
    página pregunta; si toca, se abre la ventana de valorar de la Store."""
    if not valorar.toca():
        return {"pedida": False}
    return await _hilo(valorar.pedir)


@router.post("/api/valorar/dia")
async def valorar_dia():
    """v2.18.42: la app se ha abierto hoy (cuenta para pedir la valoración)."""
    return {"dias": valorar.apuntar_dia()}


@router.post("/api/valorar/ahora")
async def valorar_ahora():
    """v2.18.42: «Valorar Miraru» desde el menú: la ventana oficial de la Store
    (o su ficha web si no es la versión de la Store)."""
    r = await _hilo(lambda: valorar.pedir(forzar=True))
    if not r.get("pedida") and not r.get("url"):
        r["url"] = valorar.FICHA
    return r


@router.get("/api/plus")
async def plus_estado():
    return plus.estado()


@router.post("/api/plus/refrescar")
async def plus_refrescar():
    return await _hilo(plus.refrescar)


@router.post("/api/plus/recordatorio/visto")
async def plus_recordatorio_visto():
    """v2.18.8: el aviso de «tu Plus se renueva pronto» ya se enseñó: no repetirlo."""
    plus.recordatorio_visto()
    return {"ok": True}


@router.post("/api/plus/comprar")
async def plus_comprar(req: _Plan):
    if req.plan not in plus.OFERTAS:
        raise HTTPException(400, "Plan no válido")
    return await _hilo(plus.comprar, req.plan)


@router.get("/api/extension/plus")
async def plus_extension(request: Request):
    """La extensión pregunta si puede usar «Saltar opening» y «Siguiente automático»."""
    if request.headers.get("X-Miraru-Extension") != "1":
        raise HTTPException(403, "Solo la extensión de Miraru puede usar esta ruta")
    return {"plus": plus.activo()}


# ── Avisos en el móvil ──────────────────────────────────────────────────────
@router.get("/api/plus/movil")
async def movil_estado():
    return {**avisos_movil.estado(), "plus": plus.activo()}


@router.post("/api/plus/movil/activar")
async def movil_activar():
    _exigir_plus()
    return avisos_movil.activar()


@router.post("/api/plus/movil/desactivar")
async def movil_desactivar():
    return avisos_movil.desactivar()


@router.post("/api/plus/movil/nuevo")
async def movil_nuevo():
    _exigir_plus()
    return avisos_movil.nuevo_tema()


@router.post("/api/plus/movil/probar")
async def movil_probar():
    _exigir_plus()
    ok = await _hilo(avisos_movil.enviar, "📺 Miraru", "¡Listo! Así te llegarán los episodios nuevos.")
    if not ok:
        raise HTTPException(502, "No se pudo enviar el aviso. ¿Hay internet?")
    return {"ok": True}


# ── Avisos en Telegram (v2.18.24) ───────────────────────────────────────────
class _Token(BaseModel):
    token: str


@router.get("/api/plus/telegram")
async def telegram_estado():
    import avisos_telegram
    return {**avisos_telegram.estado(), "plus": plus.activo()}


@router.post("/api/plus/telegram/token")
async def telegram_token(req: _Token):
    _exigir_plus()
    import avisos_telegram
    try:
        return await _hilo(avisos_telegram.configurar, req.token)
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    except ConnectionError as e:
        raise HTTPException(502, str(e)) from None


@router.post("/api/plus/telegram/desconectar")
async def telegram_desconectar():
    import avisos_telegram
    return avisos_telegram.desconectar()


@router.post("/api/plus/telegram/probar")
async def telegram_probar():
    """Un aviso de verdad con un anime de tu lista (el que estás viendo), con sus botones."""
    _exigir_plus()
    import animeav1_sync
    import avisos_telegram
    import database as db
    if not avisos_telegram.estado()["conectado"]:
        raise HTTPException(409, "Primero conecta tu bot")
    animes = [a for a in db.listar_animes() if a.get("estado_usuario") == "viendo"] or db.listar_animes()
    if animes:
        a = max(animes, key=lambda x: (bool(x.get("imagen")), int(x.get("notif_activa") or 0), int(x.get("id") or 0)))
        ep = int(a.get("episodios_vistos") or 0) + 1
        ok = await _hilo(lambda: avisos_telegram.enviar_episodio(a, ep, url_ver=animeav1_sync.url_ver(a["nombre"], ep)))
    else:
        ok = await _hilo(avisos_telegram.enviar_texto, "✨ <b>Miraru</b>\nAsí te llegarán los episodios nuevos.")
    if not ok:
        raise HTTPException(502, "No se pudo enviar. ¿Hay internet?")
    return {"ok": True}


# ── Sincronización entre PCs ────────────────────────────────────────────────
@router.get("/api/plus/sync")
async def sync_estado():
    return {**(await _hilo(sincro_pcs.estado)), "plus": plus.activo()}


@router.post("/api/plus/sync")
async def sync_poner(req: _Activa):
    if req.activa:
        _exigir_plus()
    est = sincro_pcs.poner(req.activa)
    if req.activa:
        est["resultado"] = await _hilo(sincro_pcs.sincronizar, True)
    return est


@router.post("/api/plus/sync/ahora")
async def sync_ahora():
    _exigir_plus()
    return await _hilo(sincro_pcs.sincronizar, True)


# ── Estadísticas ────────────────────────────────────────────────────────────
@router.get("/api/stats/avanzadas")
async def stats_avanzadas():
    _exigir_plus()
    return await _hilo(stats_plus.avanzadas)


@router.get("/api/stats/wrapped/extra")
async def wrapped_extra(year: Optional[int] = None):
    _exigir_plus()
    return await _hilo(stats_plus.wrapped_extra, year or datetime.datetime.now().year)


# ── v2.18.40: regalos (cumpleaños e Instagram): una semana de Plus local ────
class _Cumple(BaseModel):
    dia: int
    mes: int


@router.get("/api/regalos")
async def regalos_estado(prueba: int = 0):
    import regalos
    d = regalos.estado()
    d["plus_de_pago"] = d["ya_plus"]
    if prueba and not d.get("recuerdo"):        # v2.18.48: vista previa de la felicitación (#feliz-cumple)
        d["recuerdo"] = regalos.recuerdo()
    return d


@router.post("/api/regalos/cumple")
async def regalos_poner_cumple(req: _Cumple):
    """Solo día y mes (sin año). Se guarda en este PC."""
    import regalos
    try:
        regalos.poner_cumple(req.dia, req.mes)
    except (ValueError, TypeError) as e:
        raise HTTPException(422, "Esa fecha no existe") from e
    return regalos.estado()


@router.delete("/api/regalos/cumple")
async def regalos_borrar_cumple():
    import regalos
    regalos.borrar_cumple()
    return regalos.estado()


@router.post("/api/regalos/cumple/activar")
async def regalos_activar_cumple():
    import regalos
    r = regalos.regalo_cumple()
    if not r["ok"]:
        raise HTTPException(409, r["motivo"])
    return {**r, "plus": plus.estado()}


@router.post("/api/regalos/instagram")
async def regalos_instagram():
    import regalos
    r = regalos.regalo_instagram()
    if not r["ok"]:
        raise HTTPException(409, r["motivo"])
    return {**r, "plus": plus.estado()}
