"""v2.18.20: historial de Netflix separado por perfiles, géneros de series y la bandeja."""
from __future__ import annotations

import importlib


class _Prog:
    def __init__(self):
        self.t, self.n = 0, 0

    def total(self, t):
        self.t = t

    def avanzar(self, n, s=""):
        self.n += n


def _resolver_fake(monkeypatch):
    import streaming

    def resolver(serie, temporada, episodio, temporada_nombre="", post=None):
        if serie == "Frieren":
            return {"media": {"id": 9, "format": "TV", "episodes": 28, "title": {"romaji": "Frieren"},
                              "coverImage": {"large": ""}, "genres": [], "description": "", "isAdult": False},
                    "episodio": episodio, "local": None}
        return {"media": None, "episodio": 0, "local": None}
    monkeypatch.setattr(streaming, "resolver", resolver)
    import lectura
    monkeypatch.setattr(lectura.time, "sleep", lambda s: None)


def test_lo_mio_a_mi_lista_con_etiqueta_y_lo_de_otro_aparte(db, monkeypatch):
    _resolver_fake(monkeypatch)
    import main
    importlib.reload(main)
    filas = [{"titulo": "Frieren: Temporada 1: A", "perfil": "Lucas"}, {"titulo": "Arcane: Temporada 1: Uno", "perfil": "Lucas"},
             {"titulo": "El Irlandés", "perfil": "Lucas"}, {"titulo": "Bluey: Temporada 1: Perros", "perfil": "Peques"}]
    r = main._importar_por_perfiles(filas, "", ["Lucas"], _Prog())
    assert r["anime"] == ["Frieren"] and r["series"] == ["Arcane"] and r["peliculas"] == ["El Irlandés"]
    assert r["aparte"] == {"Peques": 1}
    p = db.perfiles_origen()
    assert p["Lucas"]["anime"] == ["Frieren"] and len(p["Lucas"]["media"]) == 2
    assert p["Peques"]["aparte"] == 1 and not p["Peques"]["anime"]
    assert db.leer_aparte("Peques")[0]["titulo"] == "Bluey: Temporada 1: Perros"
    # Bluey no entró en tu lista
    assert not [m for m in db.listar_media() if m["titulo"].startswith("Bluey")]


def test_sin_elegir_todo_a_mi_lista_como_antes(db, monkeypatch):
    _resolver_fake(monkeypatch)
    import main
    r = main._importar_por_perfiles([{"titulo": "Frieren: Temporada 1: A"}], "Lucas", None, _Prog())
    assert r["anime"] == ["Frieren"] and db.perfiles_origen()["Lucas"]["anime"] == ["Frieren"]


def test_endpoints_de_perfiles(db, monkeypatch):
    _resolver_fake(monkeypatch)
    from fastapi.testclient import TestClient
    import main
    import trabajos
    db.guardar_aparte("Mamá", [{"titulo": "El Irlandés", "fecha": ""}])
    corrido = {}
    monkeypatch.setattr(trabajos, "lanzar", lambda tipo, fn: corrido.setdefault("r", fn(_Prog())) and "x")
    c = TestClient(main.app, client=("127.0.0.1", 1))
    assert c.get("/api/netflix/perfiles").json()["perfiles"]["Mamá"]["aparte"] == 1
    assert c.post("/api/netflix/perfiles/a-mi-lista", json={"perfil": "Mamá"}).status_code == 200
    assert corrido["r"]["peliculas"] == ["El Irlandés"]
    pf = c.get("/api/netflix/perfiles").json()["perfiles"]["Mamá"]
    assert pf["aparte"] == 0 and len(pf["media"]) == 1
    assert c.post("/api/netflix/perfiles/a-mi-lista", json={"perfil": "Mamá"}).status_code == 404
    db.guardar_aparte("Otro", [{"titulo": "X"}])
    assert c.post("/api/netflix/perfiles/borrar", json={"perfil": "Otro"}).json()["borradas"] == 1


def test_generos_de_series_en_json():
    import generos
    assert generos.separar('["Animación", "Comedia"]') == ["Animación", "Comedia"]
    assert generos.separar("[]") == [] and generos.separar(None) == []
    assert generos.separar("Action, Drama") == ["Action", "Drama"]
    assert generos.nombre("Sci-Fi & Fantasy", "es") == "Ciencia ficción y fantasía"


def test_stats_de_series_sin_corchetes(db):
    from fastapi.testclient import TestClient
    import main
    db.guardar_media({"titulo": "Arcane", "tipo": "serie", "genero": ["Animación", "Action & Adventure"]})
    db.guardar_media({"titulo": "Dark", "tipo": "serie", "genero": []})
    c = TestClient(main.app, client=("127.0.0.1", 1))
    g = c.get("/api/stats/biblioteca?tipo=media").json()["genres"]
    assert all("[" not in k and '"' not in k for k in g) and g.get("Animación") == 1


def test_la_bandeja_abre_aunque_no_se_abra_al_arrancar(monkeypatch):
    import os
    antes = {k: os.environ.get(k) for k in ("ANIME_FROZEN_DIR", "ANIME_APP_DIR", "ANIME_DB_PATH", "ANIME_EMPAQUETADO")}
    import launcher
    for k, v in antes.items():       # launcher apunta a la carpeta del proyecto al importarse
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v
    abiertos = []
    monkeypatch.setenv("MIRARU_NO_BROWSER", "1")
    monkeypatch.setattr(launcher.webbrowser, "open", lambda u: abiertos.append(u))
    import navegadores
    monkeypatch.setattr(navegadores, "abrir", lambda u, *a: abiertos.append(u) or "x")
    launcher._abrir_navegador("")
    assert abiertos == []
    launcher._abrir_navegador("/stats", forzar=True)
    assert abiertos and abiertos[0].endswith("/stats")


def test_quitar_lo_que_solo_vio_otro_perfil(db, monkeypatch):
    from fastapi.testclient import TestClient
    import main
    db.guardar_media({"titulo": "Bluey", "tipo": "serie"})          # de una importación de antes, sin perfil
    db.guardar_media({"titulo": "Arcane", "tipo": "serie"})
    arc = [m for m in db.listar_media() if m["titulo"] == "Arcane"][0]
    db.marcar_perfil("media", arc["id"], "Lucas")                     # lo tuyo lleva etiqueta: no se toca
    db.guardar_aparte("Peques", [{"titulo": "Bluey: Temporada 1: A"}, {"titulo": "Bluey: Temporada 1: B"},
                                 {"titulo": "Arcane: Temporada 1: X"}])
    monkeypatch.setattr(main, "_crear_backup_disco", lambda: "copia.db")
    c = TestClient(main.app, client=("127.0.0.1", 1))
    co = c.get("/api/netflix/perfiles/coincidencias", params={"perfil": "Peques"}).json()
    assert [m["titulo"] for m in co["media"]] == ["Bluey"]
    r = c.post("/api/netflix/perfiles/quitar", json={"perfil": "Peques"}).json()
    assert r == {"quitados": 1, "copia": "copia.db"}
    assert [m["titulo"] for m in db.listar_media()] == ["Arcane"]
