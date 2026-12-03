"""v2.18.9: ritmo para terminar, portadas servidas por Miraru y ranking top 50."""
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
    d = {"nombre": nombre, "fuente": "anilist", "capitulos": 12, "imagen": "https://img.test/" + nombre + ".jpg",
         "genero": [], "sinopsis": "", "estado_anime": "Finalizado", "estado_usuario": "viendo", "episodios_vistos": 3}
    d.update(k)
    assert db.guardar_anime(d)[0]


def test_ritmo_separa_lo_que_queda_de_lo_terminado(cliente, db):
    c, _ = cliente
    _anime(db, "Viendo", episodios_vistos=4)
    _anime(db, "Hecho", estado_usuario="completado", episodios_vistos=12)
    with db.get_conn() as conn:
        for i, n in enumerate(["Viendo", "Viendo", "Hecho", "Hecho"]):
            conn.execute("INSERT INTO ep_log(nombre, episodio, fecha) VALUES(?,?,datetime('now', ?))",
                         (n, i + 1, f"-{i} days"))
    d = c.get("/api/stats/completion").json()
    assert [a["nombre"] for a in d["en_curso"]] == ["Viendo"]
    assert d["en_curso"][0]["quedan"] == 8 and d["en_curso"][0]["dias_estimados"]
    assert [a["nombre"] for a in d["animes"]] == ["Hecho"]


def test_portada_solo_de_tu_lista(cliente, db, monkeypatch):
    c, main = cliente
    _anime(db, "Con portada")
    assert c.get("/api/portada", params={"url": "https://otra.test/x.jpg"}).status_code == 404
    assert c.get("/api/portada", params={"url": "file:///etc/passwd"}).status_code == 400

    class _R:
        status_code = 200
        headers = {"Content-Type": "image/jpeg"}

        class raw:
            @staticmethod
            def read(n, decode_content=True):
                return b"\xff\xd8jpeg"
    monkeypatch.setattr(main.requests, "get", lambda *a, **k: _R())
    r = c.get("/api/portada", params={"url": "https://img.test/Con portada.jpg"})
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg" and r.content == b"\xff\xd8jpeg"


def test_top_marca_lo_que_ya_tienes(cliente, db, monkeypatch):
    c, main = cliente
    _anime(db, "Frieren", anilist_id=154587)
    main._TOP_CACHE.clear()
    monkeypatch.setattr(main, "_anilist_con_error", lambda q, v, timeout=15: ({"Page": {"media": [
        {"id": 154587, "title": {"english": "Frieren", "romaji": "Sousou no Frieren"}, "averageScore": 90,
         "genres": ["Adventure"], "episodes": 28, "format": "TV", "seasonYear": 2023},
        {"id": 5114, "title": {"english": "Fullmetal Alchemist: Brotherhood", "romaji": "Hagane"}, "averageScore": 90,
         "genres": ["Action"], "episodes": 64, "format": "TV", "seasonYear": 2009}]}}, ""))
    top = c.get("/api/recomendaciones/top").json()["top"]
    assert [t["puesto"] for t in top] == [1, 2]
    assert top[0]["en_lista"] is True and top[1]["en_lista"] is False


def test_copia_semanal_guarda_cuatro(tmp_path, monkeypatch):
    import copia_nube
    monkeypatch.setattr(copia_nube, "nombre_equipo", lambda: "pc")
    z = tmp_path / "x.zip"
    import zipfile
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("anime_tracker.db", b"")
        f.writestr("miraru.json", "{}")
    sem = tmp_path / copia_nube.SEMANALES
    sem.mkdir()
    for k in range(1, 7):
        (sem / f"{copia_nube.PREFIJO}pc-2026-S{k:02d}.zip").write_bytes(z.read_bytes())
    assert copia_nube._guardar_semanal(tmp_path, z) is not None
    assert len(list(sem.glob("*.zip"))) == 4
    assert copia_nube._guardar_semanal(tmp_path, z) is None          # una por semana
    assert len(copia_nube.copias_semanales(tmp_path)) == 4
