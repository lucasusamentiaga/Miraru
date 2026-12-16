"""v2.18.47: extensión 1.22 — corregir desde la ventana, esta semana, tema claro para todos, aviso en el reproductor."""
from __future__ import annotations

import json
import types
from pathlib import Path

import pytest

EXT = Path("static/extension-animeav1")


@pytest.fixture
def tmdb_falso(monkeypatch):
    import lectura
    from scrapers import tmdb
    monkeypatch.setattr(lectura, "_tmdb_key", lambda: "k")
    res = [types.SimpleNamespace(titulo="Beast Games", tipo="serie", tmdb_id=249522, imagen="https://img/b.jpg"),
           types.SimpleNamespace(titulo="Dune", tipo="pelicula", tmdb_id=438631, imagen="")]
    monkeypatch.setattr(tmdb, "buscar", lambda q, k, n=10, *a, **kw: res)
    monkeypatch.setattr(tmdb, "detalle", lambda i, t, k, *a, **kw: None)
    return lectura


def _peli_mal(db):
    db.guardar_media({"titulo": "Prime Video: Beast Games", "tipo": "pelicula"})
    m = [x for x in db.listar_media() if x["titulo"] == "Prime Video: Beast Games"][0]
    db.actualizar_media(m["id"], {"estado_usuario": "completado"})
    return m["id"]


def test_corregir_peli_a_serie_con_episodio(db, tmdb_falso):
    mid = _peli_mal(db)
    r = tmdb_falso.corregir_media(mid, "Beast Games", "serie", 3, 1)
    assert r["ok"] and r["nombre"] == "Beast Games" and r["ep_serie"] == 1 and r["imagen"] == "https://img/b.jpg"
    m = db.obtener_media(mid)
    assert m["tipo"] == "serie" and m["tmdb_id"] == 249522 and m["estado_usuario"] == "viendo" and m["episodios_vistos"] == 1
    assert json.loads(db.get_config(tmdb_falso.CLAVE_VISTOS_MEDIA))[str(mid)] == ["3x1"]
    # cambiar el episodio quita el que estaba mal
    tmdb_falso.corregir_media(mid, "Beast Games", "serie", 3, 2, antes_t=3, antes_e=1)
    assert json.loads(db.get_config(tmdb_falso.CLAVE_VISTOS_MEDIA))[str(mid)] == ["3x2"]


def test_corregir_no_pisa_otra_entrada(db, tmdb_falso):
    mid = _peli_mal(db)
    db.guardar_media({"titulo": "Beast Games", "tipo": "serie"})
    r = tmdb_falso.corregir_media(mid, "Beast Games", "serie", 3, 1)
    assert not r["ok"] and "ya está" in r["detalle"]


def test_resumen_semana(db):
    import lectura
    assert lectura.resumen_semana() == {"episodios": 0, "capitulos": 0, "series": 0}
    with db.get_conn() as c:
        c.execute("INSERT INTO media_log(media_id, episodio) VALUES (1, 1)")
        c.execute("INSERT INTO ep_log(nombre, episodio) VALUES ('X', 1)")
    r = lectura.resumen_semana()
    assert r["series"] == 1 and r["episodios"] == 1


def test_rutas_de_la_extension(db, monkeypatch, tmdb_falso):
    import importlib

    from fastapi.testclient import TestClient

    import main
    import plus
    importlib.reload(main)
    c = TestClient(main.app, client=("127.0.0.1", 1))
    h = {"X-Miraru-Extension": "1"}
    assert c.get("/api/extension/semana").status_code == 403
    assert c.get("/api/extension/semana", headers=h).json()["episodios"] == 0
    mid = _peli_mal(db)
    r = c.post("/api/extension/corregir", headers=h, json={"id": mid, "titulo": "Beast Games", "tipo": "serie",
                                                            "temporada": 3, "episodio": 1})
    assert r.status_code == 200 and r.json()["nombre"] == "Beast Games"
    # tema claro sin Plus
    db.set_config("apariencia", json.dumps({"theme": "light", "a": "#e11d48"}))
    monkeypatch.setattr(plus, "estado", lambda *a, **k: {"plus": False})
    assert c.get("/api/extension/apariencia", headers=h).json() == {"plus": False, "theme": "light"}


def test_extension_1_22():
    b = (EXT / "background.js").read_text(encoding="utf-8")
    s = (EXT / "streaming.js").read_text(encoding="utf-8")
    p = (EXT / "popup.js").read_text(encoding="utf-8")
    a = (EXT / "apariencia.js").read_text(encoding="utf-8")
    assert "corregirMedia" in b and "semanaMiraru" in b and "miraru-apuntado" in b and "tabId, ...cuerpo" in b
    assert "avisoApuntado" in s and "duracion:" in s
    assert "abrirCorregir" in p and "pintarSemana" in p and "Se apunta en {n} min" in p
    assert "d.theme === 'light'" in a
