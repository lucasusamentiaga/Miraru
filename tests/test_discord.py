"""v2.18.37: Discord Rich Presence."""
import importlib

import pytest
from fastapi.testclient import TestClient

import discord_rpc


def test_paquete_ida_y_vuelta():
    crudo = discord_rpc.empaquetar(1, {"cmd": "SET_ACTIVITY", "x": "Frieren · ñ"})
    assert crudo[:4] == (1).to_bytes(4, "little")
    assert discord_rpc.desempaquetar(crudo) == (1, {"cmd": "SET_ACTIVITY", "x": "Frieren · ñ"})


def test_actividad_dice_serie_temporada_episodio_y_plataforma():
    a = discord_rpc.actividad({"serie": "Frieren", "temporada": 2, "episodio": 5, "servicio": "crunchyroll"},
                              "https://img/x.jpg", 1700000000, 28)
    assert a["details"] == "Frieren" and a["state"] == "T2 · Ep 5 / 28 · Crunchyroll"
    assert a["type"] == 3 and a["assets"]["large_image"] == "https://img/x.jpg"
    assert a["timestamps"]["start"] == 1700000000
    peli = discord_rpc.actividad({"serie": "Your Name.", "servicio": "netflix"})
    assert peli["state"] == "Película · Netflix" and "timestamps" not in peli


@pytest.fixture
def cliente(db):
    import main
    importlib.reload(main)
    with TestClient(main.app, client=("127.0.0.1", 1)) as c:
        yield c


def test_sin_application_id_no_se_activa(cliente, monkeypatch):
    monkeypatch.setattr(discord_rpc, "CLIENT_ID", "")  # sin ID
    r = cliente.post("/api/presencia", json={"serie": "Frieren", "episodio": 3}).json()
    assert r["ok"] and r["discord"] is False and r.get("sin_id")
    assert cliente.get("/api/discord").json()["tiene_id"] is False


def test_guardar_application_id_y_apagar(cliente, monkeypatch):
    monkeypatch.setattr(discord_rpc, "CLIENT_ID", "")  # sin ID
    assert cliente.post("/api/discord", json={"client_id": "abc"}).json()["ok"] is False
    r = cliente.post("/api/discord", json={"client_id": "123456789012345678"}).json()
    assert r["ok"] and r["tiene_id"] and r["activo"]
    enviados = []
    monkeypatch.setattr(discord_rpc, "_enviar", lambda act: enviados.append(act))
    discord_rpc._estado["clave"] = None
    discord_rpc._estado["pipe"] = None
    r = cliente.post("/api/presencia", json={"serie": "Frieren", "episodio": 3, "servicio": "netflix"}).json()
    assert r["discord"] is True and enviados[-1]["details"] == "Frieren"
    assert cliente.post("/api/discord", json={"activo": False}).json()["activo"] is False
    r = cliente.post("/api/presencia", json={"serie": "Frieren", "episodio": 4}).json()
    assert r["discord"] is False
