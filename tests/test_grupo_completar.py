"""v2.18.28: «Marcar todo el grupo como visto» en vez de ir uno por uno."""
from __future__ import annotations

import importlib

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def cliente(db):
    import main
    importlib.reload(main)
    with TestClient(main.app, client=("127.0.0.1", 1)) as c:
        yield c


def _anime(db, nombre, **k):
    d = {"nombre": nombre, "fuente": "anilist", "capitulos": 12, "imagen": "", "genero": [], "sinopsis": "",
         "estado_anime": "Finalizado", "estado_usuario": "pendiente", "episodios_vistos": 0, "grupo": "SAO"}
    d.update(k)
    assert db.guardar_anime(d)[0]


def test_completa_el_grupo_y_respeta_emision(cliente, db):
    _anime(db, "SAO", capitulos=25, episodios_vistos=25, estado_usuario="completado")
    _anime(db, "SAO II", capitulos=24, estado_usuario="viendo", episodios_vistos=3)
    _anime(db, "SAO Peli", capitulos="película")
    _anime(db, "SAO Nueva", capitulos=12, estado_anime="En emisión", eps_emitidos=5)
    _anime(db, "SAO Futura", capitulos="?", estado_anime="Próximamente")
    d = cliente.post("/api/grupos/completar",
                     json={"nombres": ["SAO", "SAO II", "SAO Peli", "SAO Nueva", "SAO Futura"]}).json()
    assert d["completados"] == ["SAO II", "SAO Peli"]
    assert d["al_dia"] == ["SAO Nueva"] and d["sin_estrenar"] == ["SAO Futura"]
    a = db.obtener_anime("SAO II")
    assert a["estado_usuario"] == "completado" and int(a["episodios_vistos"]) == 24 and a["fecha_fin"]
    assert db.obtener_anime("SAO Peli")["estado_usuario"] == "completado"
    n = db.obtener_anime("SAO Nueva")
    assert n["estado_usuario"] == "viendo" and int(n["episodios_vistos"]) == 5
    assert db.obtener_anime("SAO Futura")["estado_usuario"] == "pendiente"

    # Deshacer: todo vuelve como estaba
    r = cliente.post("/api/grupos/completar/deshacer", json={"antes": d["antes"]}).json()
    assert r["restaurados"] == 3
    a = db.obtener_anime("SAO II")
    assert a["estado_usuario"] == "viendo" and int(a["episodios_vistos"]) == 3 and not a["fecha_fin"]
    n = db.obtener_anime("SAO Nueva")
    assert n["estado_usuario"] == "pendiente" and int(n["episodios_vistos"]) == 0


def test_no_escribe_episodios_en_el_historial(cliente, db):
    _anime(db, "Corta", capitulos=12)
    cliente.post("/api/grupos/completar", json={"nombres": ["Corta"]})
    with db.get_conn() as conn:
        assert conn.execute("SELECT COUNT(*) FROM ep_log").fetchone()[0] == 0
