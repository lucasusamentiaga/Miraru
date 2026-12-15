"""v2.18.32: sagas por ID/coletillas, orden para manga, completar bien, sin estrenar."""
import importlib
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import emision
import orden_visionado as ov
from scrapers import anilist as al


@pytest.fixture
def cliente(db):
    import main
    importlib.reload(main)
    with TestClient(main.app, client=("127.0.0.1", 1)) as c:
        yield c, main


def _alta(db, nombre, **kw):
    d = {"nombre": nombre, "fuente": "anilist", "capitulos": "12", "estado_anime": "Finalizado",
         "imagen": "", "genero": [], "sinopsis": ""}
    d.update(kw)
    ok, msg = db.guardar_anime(d)
    assert ok, msg


def test_variantes_quitan_coletillas_y_no_cortan_titulos():
    v = al._variantes_busqueda("Kimetsu no Yaiba: Mugen Ressha-hen Arc TV")
    assert v[0] == "Kimetsu no Yaiba: Mugen Ressha-hen Arc TV" and "Kimetsu no Yaiba" in v
    assert al._variantes_busqueda("86") == ["86"]
    assert al._variantes_busqueda("Shingeki no Kyojin Season 3 Part 2")[1] == "Shingeki no Kyojin"


def _m(i, fmt, rel=(), titulo=None, pop=10):
    return {"id": i, "format": fmt, "type": "MANGA" if fmt in ("MANGA", "NOVEL", "ONE_SHOT") else "ANIME",
            "title": {"romaji": titulo or f"Obra {i}"}, "popularity": pop, "startDate": {"year": 2000 + i},
            "episodes": 12, "chapters": 50, "status": "FINISHED", "genres": [], "coverImage": {},
            "relations": {"edges": [{"relationType": t, "node": {"id": j, "type": "MANGA" if fmt in ("MANGA", "NOVEL") else "ANIME"}}
                                    for t, j in rel]}}


def test_franquicia_reintenta_sin_coletilla():
    vistas = []

    def post(q, v):
        vistas.append(v.get("search"))
        if v.get("search") == "Kimetsu no Yaiba":
            return {"Page": {"media": [_m(1, "TV", [("SEQUEL", 2)], "Kimetsu no Yaiba"), _m(2, "TV", [("PREQUEL", 1)], "Kimetsu no Yaiba 2")]}}
        return {"Page": {"media": []}}
    out = al.franquicia("Kimetsu no Yaiba: Mugen Ressha-hen Arc TV", post=post)
    assert len(out) == 2 and vistas[0].endswith("Arc TV")


def test_franquicia_desde_id_y_manga():
    def post(q, v):
        assert v["tipo"] == "MANGA"
        if v.get("ids") == [5]:
            return {"Page": {"media": [_m(5, "MANGA", [("SEQUEL", 6)], "Solo Leveling")]}}
        return {"Page": {"media": [_m(6, "MANGA", [("PREQUEL", 5)], "Solo Leveling: Ragnarok")]}}
    out = al.franquicia("lo que sea", post=post, tipo="MANGA", desde_id=5)
    assert [e["anilist_id"] for e in out] == [5, 6] and out[0]["url"].startswith("https://anilist.co/manga/")


def test_orden_manga_principal_y_novela_extra():
    ents = [{"anilist_id": 1, "nombre": "A", "formato": "MANGA", "capitulos": 100, "anio": 2010, "raiz": True,
             "popularidad": 9, "rel": [["SEQUEL", 2], ["ADAPTATION", 3]]},
            {"anilist_id": 2, "nombre": "A 2", "formato": "MANGA", "capitulos": 50, "anio": 2015, "popularidad": 5,
             "rel": [["PREQUEL", 1]]},
            {"anilist_id": 3, "nombre": "A novela", "formato": "NOVEL", "capitulos": 0, "anio": 2012, "popularidad": 1,
             "rel": [["SIDE_STORY", 1]]}]
    pasos = ov.ordenar(ents, "manga")
    tipos = {p["anilist_id"]: p["tipo"] for p in pasos}
    assert tipos[1] == tipos[2] == "principal" and tipos[3] == "extra"
    assert ov.resumen(pasos)["horas_principal"] >= 12


def test_api_orden_manga(cliente, db, monkeypatch):
    c, main = cliente
    _alta(db, "Solo Leveling", tipo="manga", anilist_id=5, capitulos="200")
    llamadas = {}

    def fq(nombre, tipo="ANIME", desde_id=None, **_k):
        llamadas.update(tipo=tipo, desde_id=desde_id)
        return [{"anilist_id": 5, "nombre": "Solo Leveling", "formato": "MANGA", "capitulos": "200", "anio": 2018,
                 "raiz": True, "popularidad": 9, "rel": [], "titulos": ["Solo Leveling"]}]
    monkeypatch.setattr(al, "franquicia", fq)
    d = c.post("/api/orden", json={"nombre": "Solo Leveling", "tipo": "manga", "anilist_id": 5}).json()
    assert d["ok"] and d["tipo"] == "manga" and llamadas == {"tipo": "MANGA", "desde_id": 5}
    assert d["pasos"][0]["mio"]["nombre"] == "Solo Leveling"


def test_sin_estrenar_no_se_completa(cliente, db):
    c, _ = cliente
    _alta(db, "Futuro", estado_anime="Sin estrenar", capitulos="?")
    assert not emision.puede_completar({"estado_anime": "Sin estrenar"})
    r = c.patch("/api/animes/" + "Futuro", json={"estado_usuario": "completado"})
    assert r.status_code == 409


def test_completar_rellena_episodios_y_fecha(db):
    _alta(db, "Serie12", capitulos="12")
    db.actualizar_anime("Serie12", {"episodios_vistos": 3})
    db.actualizar_anime("Serie12", {"estado_usuario": "completado"})
    a = db.obtener_anime("Serie12")
    assert a["episodios_vistos"] == 12 and a["fecha_fin"]


def test_anadir_por_id_como_visto(cliente, db, monkeypatch):
    c, main = cliente
    ficha = SimpleNamespace(nombre="Koe no Katachi", fuente="anilist", anilist_id=20954, capitulos="película",
                            imagen="", genero=[], sinopsis="", estado_anime="Finalizado")
    monkeypatch.setitem(main.SCRAPERS, "anilist", SimpleNamespace(buscar_por_ids=lambda ids, media_type="ANIME": {20954: ficha}))
    assert c.post("/api/animes/por-id", json={"anilist_id": 20954, "estado": "completado"}).status_code == 200
    assert db.obtener_anime("Koe no Katachi")["estado_usuario"] == "completado"


# ── Estadísticas: revisiones, películas aparte, títulos (saga = 1), Total ──
import sagas
import stats_util


def test_revisiones_multiplican_y_peliculas_aparte():
    a = {"estado_usuario": "completado", "capitulos": "12", "episodios_vistos": 12, "revisionados": 1}
    assert stats_util.anime_vistos(a)[0] == 24
    a["revisionados"] = 999                       # tope: 25 veces en total
    assert stats_util.anime_vistos(a)[0] == 12 * 25
    r = stats_util.resumen_anime([{"estado_usuario": "completado", "capitulos": "película"},
                                  {"estado_usuario": "completado", "capitulos": "10"}])
    assert r["episodios"] == 10 and r["peliculas"] == 1


def test_api_stats_y_total(cliente, db):
    c, _ = cliente
    _alta(db, "Saga", capitulos="12", anilist_id=0, estado_usuario="completado")
    _alta(db, "Saga 2", capitulos="12", anilist_id=0, estado_usuario="completado")
    _alta(db, "Peli", capitulos="película", estado_usuario="completado")
    d = c.get("/api/stats").json()
    assert d["total_episodes"] == 24 and d["total_movies"] == 1 and d["titles_watched"] == 2
    t = c.get("/api/stats/total").json()
    assert t["horas"] > 0 and {p["id"] for p in t["partes"]} >= {"anime", "manga", "series", "pelis"}


def test_revisionados_maximo_24(cliente, db):
    c, _ = cliente
    _alta(db, "X")
    assert c.patch("/api/animes/X", json={"revisionados": 25}).status_code == 422
    assert c.patch("/api/animes/X", json={"revisionados": 24}).status_code == 200


def test_sagas_une_aunque_falte_lo_de_en_medio():
    # 1 → 2 → 3; tienes 1 y 3 (la 2 no): misma raíz
    rel = {1: [("SEQUEL", 2)], 2: [("PREQUEL", 1), ("SEQUEL", 3)], 3: [("PREQUEL", 2)], 9: []}

    def post(q, v):
        return {"Page": {"media": [{"id": i, "relations": {"edges": [{"relationType": t, "node": {"id": j, "type": "ANIME"}}
                                                                      for t, j in rel[i]]}} for i in v["ids"] if i in rel]}}
    r = sagas.calcular([1, 3, 9], post)
    assert r[1] == r[3] and r[9] != r[1]
    extra = sagas.relaciones_extra({str(k): v for k, v in r.items()}, [1, 3, 9])
    assert extra["1"] == [3] and "9" not in extra


def test_sagas_sin_anilist_no_toca_nada():
    assert sagas.calcular([1, 2], lambda q, v: {}) == {}


def test_recuperar_desde_archivo(cliente, db, tmp_path):
    import copia_nube
    c, _ = cliente
    _alta(db, "Antes")
    datos, info = copia_nube.zip_en_memoria()
    assert info["animes"] == 1
    db.eliminar_anime("Antes") if hasattr(db, "eliminar_anime") else None
    r = c.post("/api/copia/recuperar-archivo", files={"file": ("copia.zip", datos, "application/zip")})
    assert r.status_code == 200 and r.json()["animes"] == 1
    assert c.post("/api/copia/recuperar-archivo", files={"file": ("x.zip", b"basura", "application/zip")}).status_code == 400


def test_logros_nuevos_no_rompen():
    import achievements
    import gamificacion
    st = gamificacion.construir_stats([{"nombre": "A", "capitulos": "120", "estado_usuario": "completado", "revisionados": 4,
                                        "genero": "Acción, Drama", "puntuacion": 10}], [], {})
    ev = achievements.evaluar_logros(st)
    ids = {lg["id"] for lg in ev["logros"] if lg["unlocked"]}
    assert {"largo_aliento", "otra_vez", "obsesion"} <= ids


def test_temporada_nueva_entra_sola_y_no_vuelve(cliente, db, monkeypatch):
    c, main = cliente
    ficha = SimpleNamespace(nombre="Serie 2", fuente="anilist", anilist_id=77, capitulos="12", imagen="", genero=[],
                            sinopsis="", estado_anime="En emisión")
    monkeypatch.setattr(main, "_calcular_secuelas", lambda: [{"anilist_id": 77, "nombre": "Serie 2"}])
    monkeypatch.setitem(main.SCRAPERS, "anilist", SimpleNamespace(buscar_por_ids=lambda ids, media_type="ANIME": {77: ficha}))
    assert main._anadir_temporadas_nuevas() == ["Serie 2"]
    db.eliminar_anime("Serie 2")
    assert main._anadir_temporadas_nuevas() == []          # la quitaste: no vuelve
    db.set_config("temporadas_auto", "0")
    db.set_config("temporadas_auto_hechas", "[]")
    assert main._anadir_temporadas_nuevas() == []          # apagado
