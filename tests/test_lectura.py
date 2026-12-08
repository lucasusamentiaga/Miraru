"""v2.18.10: manga en cualquier web, lo que no es anime y el historial de Netflix."""
from __future__ import annotations


def _media_manga(id_, titulo, **k):
    return {"id": id_, "isAdult": False, "popularity": 100, "format": "MANGA", "status": "RELEASING",
            "chapters": None, "volumes": None, "title": {"romaji": titulo, "english": titulo, "native": ""},
            "synonyms": [], "coverImage": {"large": ""}, "genres": ["Action"], "description": "", **k}


def test_capitulo_de_manga_nuevo_y_que_solo_sube(db):
    import lectura
    post = lambda q, v, timeout=15: {"Page": {"media": [_media_manga(1, "One Piece")]}}  # noqa: E731
    r = lectura.registrar_capitulo("Leer One Piece Manga Online", 1100, post=post)
    assert r["accion"] == "añadido" and r["nombre"] == "One Piece"
    a = db.obtener_anime("One Piece")
    assert a["tipo"] == "manga" and a["episodios_vistos"] == 1100
    assert lectura.registrar_capitulo("One Piece", 1050, post=post)["accion"] == "ya estaba"
    assert lectura.registrar_capitulo("One Piece", 1101, post=post)["accion"] == "actualizado"
    assert db.obtener_anime("One Piece")["episodios_vistos"] == 1101


def test_lo_que_no_casa_entero_no_se_apunta(db):
    import lectura
    post = lambda q, v, timeout=15: {"Page": {"media": [_media_manga(2, "Noticias del Mundo Ninja")]}}  # noqa: E731
    r = lectura.registrar_capitulo("Noticias del día", 2024, post=post)
    assert r["ok"] is False and r["accion"] == "nada"


def test_no_anime_va_a_series_y_pelis(db):
    import lectura
    r = lectura.registrar_no_anime("Stranger Things", 4, 3)
    assert r["ok"] and r["accion"] == "serie"
    assert lectura.registrar_no_anime("Stranger Things", 4, 3)["accion"] == "ya estaba"
    lectura.registrar_no_anime("Stranger Things", 4, 4)
    m = [x for x in db.listar_media() if x["titulo"] == "Stranger Things"][0]
    assert m["tipo"] == "serie" and m["episodios_vistos"] == 2 and m["estado_usuario"] == "viendo"
    assert lectura.registrar_no_anime("El Irlandés", None, None)["accion"] == "pelicula"


def test_partir_y_agrupar_historial():
    import lectura
    assert lectura.partir_titulo("Arcane: Temporada 2: Lobos") == {"serie": "Arcane", "temporada": 2, "episodio": "Lobos", "seguro": True}
    assert lectura.partir_titulo("El Irlandés")["temporada"] is None
    g = lectura.agrupar([{"titulo": "Arcane: Temporada 1: A"}, {"titulo": "Arcane: Temporada 1: B"},
                         {"titulo": "Arcane: Temporada 1: A"}, {"titulo": "El Irlandés", "fecha": "1/2/24"}])
    assert len(g["Arcane"]["temporadas"][1]) == 2 and g["El Irlandés"]["pelicula"] is True


def test_importar_netflix_reparte(db, monkeypatch):
    import lectura
    import streaming

    def resolver(serie, temporada, episodio, temporada_nombre="", post=None):
        if serie == "Frieren":
            return {"media": {"id": 9, "format": "TV", "episodes": 28, "title": {"romaji": "Frieren"},
                              "coverImage": {"large": ""}, "genres": [], "description": "", "isAdult": False},
                    "episodio": episodio, "local": None}
        return {"media": None, "episodio": 0, "local": None}
    monkeypatch.setattr(streaming, "resolver", resolver)
    r = lectura.importar_netflix([{"titulo": "Frieren: Temporada 1: Ep A"}, {"titulo": "Frieren: Temporada 1: Ep B"},
                                  {"titulo": "Arcane: Temporada 1: Uno"}, {"titulo": "El Irlandés"}], pausa=0)
    assert r["anime"] == ["Frieren"] and r["series"] == ["Arcane"] and r["peliculas"] == ["El Irlandés"]
    assert db.obtener_anime("Frieren")["episodios_vistos"] == 2


def test_pagina_nueva_de_netflix_y_fechas():
    """v2.18.12: «Serie: "Episodio"» (página /settings/viewed) y fechas d/m/aa."""
    import lectura
    assert lectura.partir_titulo('Fool Night: "Loto"') == {"serie": "Fool Night", "temporada": 1, "episodio": "Loto", "seguro": True}
    g = lectura.agrupar([{"titulo": "Black Mirror: Bandersnatch"}, {"titulo": "Fool Night: Loto"}, {"titulo": "Fool Night: Liriope"},
                         {"titulo": "Cyberpunk: Edgerunners: Let You Down"}, {"titulo": "Cyberpunk: Edgerunners: Smooth Criminal"}])
    assert g["Black Mirror: Bandersnatch"]["pelicula"] and not g["Fool Night"]["pelicula"]
    assert len(g["Cyberpunk: Edgerunners"]["temporadas"][1]) == 2
    g2 = lectura.agrupar([{"titulo": "Code Geass: Lelouch: Temporada 2: A"}, {"titulo": "Stranger Things: Stranger Things 5: Capítulo uno: X"},
                          {"titulo": "Stranger Things: Stranger Things 5: Capítulo dos: Y"}, {"titulo": " : Episodio 3"}])
    assert g2["Code Geass: Lelouch"]["temporadas"][2] and len(g2["Stranger Things: Stranger Things 5"]["temporadas"][1]) == 2
    assert len(g2) == 2
    us = lectura.agrupar([{"titulo": 'X: "a"', "fecha": "12/3/26"}, {"titulo": 'X: "b"', "fecha": "11/22/26"}])
    assert us["X"]["fecha"] == "2026-12-03"                                         # mes primero (EE. UU.)
    assert lectura.fecha_iso("3/12/26") == "2026-12-03"
    assert lectura.fecha_iso("12/31/26") == "2026-12-31"
    g = lectura.agrupar([{"titulo": 'X: "a"', "fecha": "3/12/26"}, {"titulo": 'X: "b"', "fecha": "22/11/26"}])
    assert g["X"]["fecha"] == "2026-12-03"


def test_importar_netflix_desde_la_app_y_no_desde_otra_web(db):
    from fastapi.testclient import TestClient

    import main
    c = TestClient(main.app)
    assert c.post("/api/importar/netflix", json={"entradas": []}).status_code == 403
    r = c.post("/api/importar/netflix", json={"entradas": []}, headers={"X-Miraru-App": "1"})
    assert r.status_code == 200 and r.json()["trabajo"]
    # Con filas (Pydantic 1 no tiene model_dump: daba 500)
    import trabajos
    monkey = trabajos.lanzar
    trabajos.lanzar = lambda tipo, fn: "x"
    try:
        r = c.post("/api/importar/netflix", json={"entradas": [{"titulo": "Shrek", "fecha": "1/2/26"}]}, headers={"X-Miraru-App": "1"})
        assert r.status_code == 200
    finally:
        trabajos.lanzar = monkey


def test_deshacer_capitulo_de_manga(db):
    import lectura
    post = lambda q, v, timeout=15: {"Page": {"media": [_media_manga(1, "One Piece")]}}  # noqa: E731
    r = lectura.registrar_capitulo("One Piece", 10, post=post)
    assert r["accion"] == "añadido" and r["anterior"] == 0
    r2 = lectura.registrar_capitulo("One Piece", 12, post=post)
    assert r2["anterior"] == 10
    assert lectura.deshacer_capitulo("One Piece", 11, 10, "actualizado")["ok"] is False   # ya siguió
    assert lectura.deshacer_capitulo("One Piece", 12, 10, "actualizado")["capitulo"] == 10
    assert lectura.deshacer_capitulo("One Piece", 10, 0, "añadido")["accion"] == "quitado"
