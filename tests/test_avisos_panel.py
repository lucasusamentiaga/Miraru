"""v2.18.8: el panel de Avisos (campana): qué sale, de qué avisa y quitar animes."""
from __future__ import annotations

import importlib
import time

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def cliente(db):
    import main
    importlib.reload(main)
    with TestClient(main.app, client=("127.0.0.1", 1)) as c:
        yield c, main


def _anime(db, nombre, **k):
    d = {"nombre": nombre, "fuente": "anilist", "capitulos": 12, "imagen": "", "genero": [],
         "sinopsis": "", "estado_anime": "En emisión", "estado_usuario": "viendo", "episodios_vistos": 3}
    d.update(k)
    ok, msg = db.guardar_anime(d)
    assert ok, msg


def test_ultimo_emitido_ignora_lo_que_termino_hace_tiempo(cliente):
    _, main = cliente
    ahora = time.time()
    assert main._ultimo_emitido({"next_ep": 8, "next_at": ahora + 100}, ahora) == 7
    assert main._ultimo_emitido({"total": 12, "status": "FINISHED", "fin": ahora - 3 * 86400}, ahora) == 12
    assert main._ultimo_emitido({"total": 12, "status": "FINISHED", "fin": ahora - 90 * 86400}, ahora) is None
    assert main._ultimo_emitido({"total": 12}, ahora) == 12          # sin datos de fin: como antes


def test_check_devuelve_pendientes_proximos_y_vigilados(cliente, db, monkeypatch):
    c, main = cliente
    _anime(db, "Viendo y en emisión")                                  # automático
    _anime(db, "Con campana", estado_usuario="pendiente", estado_anime="Finalizado", notif_activa=1)
    _anime(db, "Sin nada", estado_usuario="completado", estado_anime="Finalizado")
    ahora = time.time()
    monkeypatch.setattr(main, "_fetch_ultimos_episodios", lambda activos: {
        "Viendo y en emisión": {"total": 12, "next_ep": 6, "next_at": ahora + 3600},
        "Con campana": {"total": 12, "status": "FINISHED", "fin": ahora - 86400},
    })
    d = c.get("/api/notif/check").json()
    vig = {v["nombre"]: v["motivo"] for v in d["vigilados"]}
    assert vig == {"Viendo y en emisión": "viendo", "Con campana": "campana"}
    pend = {p["nombre"]: p for p in d["pendientes"]}
    assert pend["Viendo y en emisión"]["nuevos"] == 2 and pend["Viendo y en emisión"]["siguiente"] == 4
    assert pend["Con campana"]["ultimo_emitido"] == 12
    assert d["proximos"][0]["nombre"] == "Viendo y en emisión" and d["proximos"][0]["ep"] == 6


def test_quitar_y_volver_a_vigilar(cliente, db, monkeypatch):
    c, main = cliente
    _anime(db, "Auto")
    _anime(db, "Campana", estado_usuario="pendiente", estado_anime="Finalizado", notif_activa=1)
    monkeypatch.setattr(main, "_fetch_ultimos_episodios", lambda activos: {})
    nombres = lambda: {v["nombre"] for v in c.get("/api/notif/check").json()["vigilados"]}  # noqa: E731
    assert nombres() == {"Auto", "Campana"}
    assert c.post("/api/notif/vigilar", json={"nombre": "Auto", "activo": False}).json()["ok"]
    assert c.post("/api/notif/vigilar", json={"nombre": "Campana", "activo": False}).json()["ok"]
    assert nombres() == set()
    c.post("/api/notif/vigilar", json={"nombre": "Auto", "activo": True})
    assert nombres() == {"Auto"}
    assert c.post("/api/notif/vigilar", json={"nombre": "No existe", "activo": True}).status_code == 404
