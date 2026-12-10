"""v2.18.31: fallos encontrados al depurar con los datos reales."""
from __future__ import annotations

import importlib

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def cliente(db):
    import main
    importlib.reload(main)
    with TestClient(main.app, client=("127.0.0.1", 1)) as c:
        yield c, main


def _anime(db, nombre, **k):
    d = {"nombre": nombre, "fuente": "anilist", "capitulos": 12, "imagen": "", "genero": [], "sinopsis": "",
         "estado_anime": "Finalizado", "estado_usuario": "viendo", "episodios_vistos": 0}
    d.update(k)
    assert db.guardar_anime(d)[0]


def test_calendario_por_id_y_un_solo_punto(cliente, db, monkeypatch):
    """Antes: 1 alias por anime (25 de 30 puntos/min) y, sin cupo, salía vacío."""
    c, main = cliente
    import time

    from scrapers import anilist as al
    _anime(db, "Mi nombre", anilist_id=21, estado_anime="En emisión", capitulos="?")
    consultas = []

    def _falso(q, v, timeout=15):
        consultas.append((q, v))
        return {"Page": {"media": [{"id": 21, "title": {"romaji": "One Piece"},
                                    "nextAiringEpisode": {"airingAt": int(time.time()) + 3600, "episode": 1100}}]}}, ""
    monkeypatch.setattr(main, "_anilist_con_error", _falso)
    d = c.get("/api/calendario").json()
    assert d["total"] == 1 and list(d["dias"].values())[0][0]["nombre"] == "Mi nombre"
    assert len(consultas) == 1 and al.coste_consulta(consultas[0][0]) == 1


def test_calendario_si_falla_dice_error_no_vacio(cliente, db, monkeypatch):
    c, main = cliente
    _anime(db, "Algo", anilist_id=21, estado_anime="En emisión", capitulos="?")
    monkeypatch.setattr(main, "_anilist_con_error", lambda q, v, timeout=15: ({}, "AniList está ocupado"))
    d = c.get("/api/calendario").json()
    assert d["total"] == 0 and d.get("error")


def test_no_mas_episodios_de_los_que_tiene(cliente, db):
    c, _ = cliente
    _anime(db, "Doce", capitulos=12, episodios_vistos=12)
    r = c.patch("/api/animes/Doce", json={"episodios_vistos": 23})
    assert r.status_code == 409 and "12" in r.json()["detail"]
    assert db.obtener_anime("Doce")["episodios_vistos"] == 12
    # en emisión o sin total conocido sigue igual que antes
    _anime(db, "Sin total", capitulos="?", episodios_vistos=3)
    assert c.patch("/api/animes/Sin total", json={"episodios_vistos": 40}).status_code == 200


def test_nunca_dos_animes_con_el_mismo_id(db):
    _anime(db, "Kimi no Na wa.", anilist_id=21519, capitulos="película")
    _anime(db, "Suntory", anilist_id=0, capitulos=3)
    # Una «reparación» que casa mal por nombre no puede darle el ID ocupado ni sus datos
    ok, msg = db.refrescar_metadata_anime("Suntory", {"anilist_id": 21519, "capitulos": "película"})
    assert not ok and "otro anime" in msg
    assert int(db.obtener_anime("Suntory")["anilist_id"] or 0) == 0
    assert str(db.obtener_anime("Suntory")["capitulos"]) == "3"
    db.actualizar_anime("Suntory", {"anilist_id": 21519, "estado_usuario": "completado"})
    a = db.obtener_anime("Suntory")
    assert int(a["anilist_id"] or 0) == 0 and a["estado_usuario"] == "completado"
    # El mismo ID en un manga sí puede (son tipos distintos)
    assert db.id_ocupado("Suntory", 21519, "manga") is None
