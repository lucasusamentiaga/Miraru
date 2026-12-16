"""v2.18.40: temas y personalización, cumpleaños y premio por apoyar."""
import importlib
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

JS = (Path(__file__).resolve().parent.parent / "static" / "customize.js").read_text(encoding="utf-8")


@pytest.fixture
def cliente(db):
    import main
    importlib.reload(main)
    with TestClient(main.app, client=("127.0.0.1", 1)) as c:
        yield c, main


def _lum(h):
    v = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    v = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
    return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]


def _contraste(a, b):
    x, y = sorted((_lum(a), _lum(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


def _temas():
    bloque = JS[JS.index("var SURFACES = {"):JS.index("var FONTS")]
    out = {}
    for m in re.finditer(r"(\w+):\s*\{([^}]*)\}", bloque):
        out[m.group(1)] = dict(re.findall(r'(\w+): "(#[0-9a-f]{6})"', m.group(2)))
    return out


def test_todos_los_temas_se_leen_bien():
    temas = _temas()
    assert len(temas) == 9 and {"noche", "claro", "negro", "contraste"} <= set(temas)
    for k, t in temas.items():
        assert _contraste(t["fg"], t["bg"]) >= 7, k
        for capa in ("card", "card2"):
            assert _contraste(t["fg"], t[capa]) >= 7, (k, capa)
            assert _contraste(t["muted"], t[capa]) >= 4.5, (k, capa, "texto secundario")


def test_lo_gratis_y_lo_plus():
    bloque = JS[JS.index("var SURFACES = {"):JS.index("var FONTS")]
    plus = set(re.findall(r"(\w+):\s*\{[^}]*plus: true", bloque))
    assert plus == {"grafito", "oceano", "sumi", "niebla", "hanami"}
    # Los temas de accesibilidad nunca se cobran
    assert "contraste" not in plus and "negro" not in plus


def test_acentos_legibles_en_claro():
    bloque = JS[JS.index("var ACCENTS = {"):JS.index("// ── Temas")]
    for nombre, ink in re.findall(r'(\w+):\s*\{[^}]*ink: "(#[0-9a-f]{6})"', bloque):
        assert _contraste(ink, "#ffffff") >= 4.5, nombre


def test_apariencia_con_colores_del_tema(cliente, monkeypatch):
    c, main = cliente
    base = {"theme": "dark", "accent": "sello", "a": "#e11d48", "b": "#f43f5e", "c": "#fb7185",
            "light": "#fecdd3", "ink": "#be123c"}
    fondo = {"bg": "#06101f", "elev": "#0a1628", "card": "#111f36", "card2": "#0c182b", "border": "#233656",
             "fg": "#e6eefb", "muted": "#99acca"}
    assert c.post("/api/apariencia", json={**base, "fondo": fondo}).status_code == 200
    assert c.post("/api/apariencia", json={**base, "fondo": {"bg": "url(x)"}}).status_code == 422
    assert c.post("/api/apariencia", json={**base, "fondo": {"otra": "#000000"}}).status_code == 422
    import plus
    monkeypatch.setattr(plus, "estado", lambda *a, **k: {"plus": True})
    d = c.get("/api/extension/apariencia", headers={"X-Miraru-Extension": "1"}).json()
    assert d["fondo"]["bg"] == "#06101f" and d["accent"] == "sello"


# ── Extensión: manga y manhwa en cualquier web ──────────────────────────────
import json  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402

LECTOR = Path(__file__).resolve().parent.parent / "static" / "extension-animeav1" / "lector.js"


def _js(expr):
    if not shutil.which("node"):
        pytest.skip("sin node")
    code = f"const L=require({json.dumps(str(LECTOR))});(async()=>{{console.log(JSON.stringify(await ({expr})))}})()"
    return json.loads(subprocess.run(["node", "-e", code], capture_output=True, text=True, encoding="utf-8",
                                     check=True).stdout)


def test_lector_titulos_y_decimales():
    casos = {
        "La heroína Alya a veces oculta sus sentimientos en ruso Capitulo 2.5 manhwa - ManhwaWeb":
            ["La heroína Alya a veces oculta sus sentimientos en ruso", 2.5],
        "One Piece Capítulo 1100 - Leer Manga Online | TuMangaOnline": ["One Piece", 1100],
        "Solo Leveling Chapter 200.00 | Asura Scans": ["Solo Leveling", 200],
        "Vol. 3 Ch. 25 - Frieren - MangaDex": ["Frieren", 25],
        "Tower of God - Episode 640 | WEBTOON": ["Tower of God", 640],
        "Blue Lock 290 | Web": ["Blue Lock", 290],
        "Kagurabachi Cap. 12,5 - Lector": ["Kagurabachi", 12.5],
    }
    for t, (nombre, cap) in casos.items():
        r = _js(f"L.leerTitulo({json.dumps(t)}, '')")
        assert r == {"titulo": nombre, "capitulo": cap}, t
    assert _js("L.leerTitulo('Mi blog de cocina', 'https://x.com/receta')") is None
    assert _js("L.leerTitulo('Solo Leveling | Web', 'https://w.com/solo-leveling/capitulo-12-5/')")["capitulo"] == 12.5


def test_lector_manhwaweb_y_webtoon():
    u = "https://manhwaweb.com/leer/la-heroina-alya-a-veces-oculta-sus-sentimientos-en-ruso_1797428349061-2.5_01"
    assert _js(f"L.urlManhwaweb({json.dumps(u)})") == {
        "obra": "la-heroina-alya-a-veces-oculta-sus-sentimientos-en-ruso_1797428349061", "capitulo": 2.5}
    assert _js("L.urlManhwaweb('https://manhwaweb.com/manhwa/x_1')") is None
    ficha = {"the_real_name": "La heroína Alya", "name_esp": "La heroína Alya",
             "others_name": ["The Hero Alya Sometimes Hides Her Feelings in Russian", "Roshidere"],
             "chapters": [{"chapter": 1}, {"chapter": 2.5}, {"chapter": 10}]}
    assert _js(f"L.fichaManhwaweb({json.dumps(ficha)})") == {
        "titulos": ["La heroína Alya", "The Hero Alya Sometimes Hides Her Feelings in Russian", "Roshidere"], "ultimo": 10}
    w = "https://www.webtoons.com/es/fantasy/tower-of-god/temporada-3-ep-180/viewer?title_no=1&episode_no=640"
    assert _js(f"L.urlWebtoon({json.dumps(w)})") == {"slug": "tower-of-god", "capitulo": 640}


def test_lector_marca_leido_al_final():
    assert _js("[L.leido(0.5, 30), L.leido(0.9, 10), L.leido(0.3, 200)]") == [False, True, True]


def _media(id_, titulo, english=None, syn=()):
    return {"id": id_, "isAdult": False, "popularity": 100, "format": "MANGA", "status": "RELEASING",
            "chapters": None, "volumes": None, "title": {"romaji": titulo, "english": english or titulo, "native": ""},
            "synonyms": list(syn), "coverImage": {"large": ""}, "genres": ["Action"], "description": ""}


def test_titulo_traducido_casa_por_otro_titulo(db):
    import lectura
    alya = _media(77, "Tokidoki Bosotto Roshia-go de Dereru Yuusha no Alya-san",
                  "The Hero Alya Sometimes Hides Her Feelings in Russian")
    vistas = []

    def post(q, v, timeout=15):
        vistas.append(v)
        s = v.get("search", "")
        return {"Page": {"media": [alya] if "Hero Alya" in s else []}}
    r = lectura.registrar_capitulo("La heroína Alya a veces oculta sus sentimientos en ruso", 2.5, post=post,
                                   alternativos=["The Hero Alya Sometimes Hides Her Feelings in Russian"])
    assert r["accion"] == "añadido" and r["capitulo"] == 2
    a = db.obtener_anime(r["nombre"])
    assert a["tipo"] == "manga" and a["anilist_id"] == 77 and a["episodios_vistos"] == 2
    # Recordado: la próxima vez el título traducido va directo, sin preguntar a AniList
    vistas.clear()
    r2 = lectura.registrar_capitulo("La heroína Alya a veces oculta sus sentimientos en ruso", 3, post=post)
    assert r2["accion"] == "actualizado" and not vistas
    assert len([x for x in db.listar_animes() if x.get("anilist_id") == 77]) == 1   # sin duplicados


def test_si_duda_deja_elegir_y_lo_recuerda(db):
    import lectura
    a, b = _media(10, "Ore dake Level Up na Ken", "Solo Leveling"), _media(11, "Solo Leveling: Ragnarok")
    post = lambda q, v, timeout=15: ({"Media": a} if "id" in v else {"Page": {"media": [a, b]}})  # noqa: E731
    r = lectura.registrar_capitulo("Solo Leveling Ragnarok Arise", 5, post=post)
    assert r["accion"] == "elegir" and {o["id"] for o in r["opciones"]} == {11}
    r = lectura.registrar_capitulo("Nivelación en solitario", 5, post=post)
    assert r["accion"] == "nada"            # nada se le parece: ni pregunta
    r = lectura.elegir_obra("Nivelación en solitario", 7, 10, post=post)
    assert r["accion"] == "añadido" and db.obtener_anime(r["nombre"])["anilist_id"] == 10
    assert lectura.registrar_capitulo("Nivelación en solitario", 8, post=post)["accion"] == "actualizado"
    assert lectura.elegir_obra("Un blog cualquiera", 3, 0, post=post)["accion"] == "ignorado"
    assert lectura.registrar_capitulo("Un blog cualquiera", 4, post=post)["accion"] == "ignorado"


def test_ruta_elegir_solo_extension(cliente, monkeypatch):
    c, main = cliente
    import lectura
    monkeypatch.setattr(lectura, "elegir_obra", lambda t, cap, aid, alternativos=None: {"ok": True, "accion": "ignorado",
                                                                                          "alt": alternativos})
    body = {"titulo": "X", "capitulo": 2.5, "anilist_id": 0, "alternativos": ["Y"]}
    assert c.post("/api/extension/manga/elegir", json=body).status_code == 403
    r = c.post("/api/extension/manga/elegir", json=body, headers={"X-Miraru-Extension": "1"}).json()
    assert r["accion"] == "ignorado" and r["alt"] == ["Y"]


def test_apodo_de_la_saga_no_apunta_el_spinoff_en_la_original(db):
    """En ManhwaWeb, el spin-off «La heroína Alya…» trae el apodo «Roshidere», que
    en AniList es de la obra original: no se apunta allí sin preguntar."""
    import lectura
    original = _media(152404, "Tokidoki Bosotto Russia-go de Dereru Tonari no Alya-san",
                      "Alya Sometimes Hides Her Feelings in Russian", syn=["Roshidere"])
    post = lambda q, v, timeout=15: {"Page": {"media": [original] if v.get("search") == "Roshidere" else []}}  # noqa: E731
    r = lectura.registrar_capitulo("La heroína Alya a veces oculta sus sentimientos en ruso", 2.5, post=post,
                                   alternativos=["The Hero Alya Sometimes Hides Her Feelings in Russian", "Roshidere"])
    assert r["accion"] == "elegir" and [o["id"] for o in r["opciones"]] == [152404]
    assert not [a for a in db.listar_animes() if a.get("tipo") == "manga"]


# ── Regalos: cumpleaños e Instagram ─────────────────────────────────────────
import datetime  # noqa: E402


def test_cumple_solo_dia_y_mes_y_borrable(db):
    import regalos
    assert regalos.cumple() is None
    regalos.poner_cumple(14, 3)
    assert regalos.cumple() == (14, 3) and db.get_config("cumple") == "03-14"
    with pytest.raises(ValueError):
        regalos.poner_cumple(31, 2)
    regalos.borrar_cumple()
    assert regalos.cumple() is None


def test_regalo_de_cumple_solo_ese_dia_y_una_vez_al_anio(db, monkeypatch):
    import plus
    import regalos
    monkeypatch.setattr(regalos, "ya_tiene_plus", lambda: False)
    monkeypatch.setattr(plus, "prueba", lambda *a, **k: None)
    regalos.poner_cumple(20, 6)
    t = datetime.datetime(2027, 6, 19, 12).timestamp()
    assert regalos.regalo_cumple(t, datetime.date(2027, 6, 19))["ok"] is False      # el día antes, no
    r = regalos.regalo_cumple(t + 86400, datetime.date(2027, 6, 20))
    assert r["ok"] and r["fin"] - r["inicio"] == 7 * 86400
    assert regalos.activo(t + 2 * 86400)["motivo"] == "cumple"
    assert regalos.activo(t + 9 * 86400) is None
    # Cambiar la fecha no da otro regalo ese año
    regalos.poner_cumple(1, 12)
    assert regalos.regalo_cumple(t, datetime.date(2027, 12, 1))["ok"] is False
    assert regalos.regalo_cumple(t, datetime.date(2028, 12, 1))["ok"] is True       # al año siguiente, sí


def test_29_de_febrero_y_suma_semanas(db, monkeypatch):
    import plus
    import regalos
    monkeypatch.setattr(regalos, "ya_tiene_plus", lambda: False)
    monkeypatch.setattr(plus, "prueba", lambda *a, **k: None)
    regalos.poner_cumple(29, 2)
    assert regalos.es_cumple(datetime.date(2027, 2, 28)) and not regalos.es_cumple(datetime.date(2028, 2, 28))
    assert regalos.es_cumple(datetime.date(2028, 2, 29))
    t = 1_900_000_000.0
    a = regalos.regalo_instagram(t)
    assert a["ok"] and regalos.regalo_instagram(t)["ok"] is False                  # una vez por instalación
    b = regalos.regalo_cumple(t + 3600, datetime.date(2027, 2, 28))
    assert b["inicio"] == a["fin"]                                                   # se suma al final


def test_plus_activo_con_regalo(db, monkeypatch):
    import plus
    import regalos
    monkeypatch.setattr(plus, "desde_codigo", lambda: False)
    monkeypatch.setattr(plus, "venta_abierta", lambda: True)
    monkeypatch.setattr(plus, "prueba", lambda *a, **k: None)
    assert plus.estado()["plus"] is False
    regalos.regalo_instagram()
    e = plus.estado()
    assert e["plus"] and e["fuente"] == "regalo" and e["regalo"]["motivo"] == "instagram"


def test_rutas_de_regalos(cliente, monkeypatch):
    c, main = cliente
    import regalos
    monkeypatch.setattr(regalos, "ya_tiene_plus", lambda: False)
    assert c.post("/api/regalos/cumple", json={"dia": 30, "mes": 2}).status_code == 422
    d = c.post("/api/regalos/cumple", json={"dia": 5, "mes": 11}).json()
    assert d["cumple"] == {"dia": 5, "mes": 11}
    assert c.get("/api/regalos").json()["instagram"]["disponible"] is True
    assert c.post("/api/regalos/instagram").status_code == 200
    assert c.post("/api/regalos/instagram").status_code == 409
    assert c.delete("/api/regalos/cumple").json()["cumple"] is None



def test_regalos_no_se_dan_si_ya_tienes_plus(db, monkeypatch):
    """v2.18.41: con Plus comprado (o la versión que lo trae) no hay semana de regalo."""
    import datetime as dt

    import plus
    import regalos
    monkeypatch.setattr(plus, "estado", lambda *a, **k: {"plus": True, "fuente": "store"})
    assert regalos.ya_tiene_plus()
    regalos.poner_cumple(dt.date.today().day, dt.date.today().month)
    e = regalos.estado()
    assert e["ya_plus"] and not e["instagram"]["disponible"] and not e["regalo_cumple"]["disponible"]
    assert regalos.regalo_instagram()["ok"] is False
    assert regalos.regalo_cumple()["ok"] is False
    # La prueba gratis no cuenta como «ya tiene Plus»: el regalo se suma
    monkeypatch.setattr(plus, "estado", lambda *a, **k: {"plus": True, "fuente": "prueba"})
    assert not regalos.ya_tiene_plus()


# ── v2.18.41 ─────────────────────────────────────────────────────────────────
def test_recomendados_no_trae_lo_que_ya_tienes(cliente, monkeypatch):
    """Cyberpunk: Edgerunners estaba en tu lista de anime y salía en «Recomendados para ti»."""
    c, main = cliente
    import database as db
    from routers import media as rm
    from scrapers import tmdb as ts
    monkeypatch.setattr(rm, "_tmdb_key", lambda: "k")
    db.guardar_anime({"nombre": "Cyberpunk: Edgerunners", "capitulos": 10, "estado_usuario": "completado"})
    db.guardar_media({"titulo": "Arcane", "tipo": "serie", "tmdb_id": 94605, "puntuacion": 9})
    recs = [ts.MediaData(titulo="Cyberpunk: Edgerunners", tipo="serie", tmdb_id=105248),
            ts.MediaData(titulo="Arcane", tipo="serie", tmdb_id=94605),
            ts.MediaData(titulo="Castlevania", tipo="serie", tmdb_id=89456)]
    monkeypatch.setattr(ts, "lista", lambda *a, **k: list(recs))
    monkeypatch.setattr(ts, "es_animacion_japonesa", lambda x: False)
    d = c.get("/api/media/recomendaciones").json()
    assert [x["titulo"] for x in d["items"]] == ["Castlevania"]


def test_total_trae_mas_cifras(cliente):
    c, main = cliente
    import database as db
    db.guardar_anime({"nombre": "Frieren", "capitulos": 28, "estado_usuario": "completado", "puntuacion": 9})
    db.actualizar_anime("Frieren", {"revisionados": 1})
    db.guardar_anime({"nombre": "Berserk", "capitulos": 380, "estado_usuario": "viendo", "episodios_vistos": 30, "tipo": "manga"})
    db.log_episode("Frieren", 1)
    d = c.get("/api/stats/total").json()
    assert {x["id"] for x in d["por_tipo"]} == {"anime", "manga", "series", "pelis"}
    assert d["notas"]["9"] == 1 and len(d["meses"]) == 12 and len(d["semana"]) == 7
    assert d["meses"][-1]["n"] >= 1 and sum(d["semana"]) >= 1
    assert d["mas_tiempo"][0]["nombre"] == "Frieren" and d["racha"]["actual"] >= 1
    assert d["revisiones"] == 1


# ── v2.18.42 ─────────────────────────────────────────────────────────────────
def test_valorar_tambien_por_dias_de_uso(db, monkeypatch):
    """Quien importa su lista y casi no pulsa +1 nunca llegaba a 10 episodios."""
    import datetime as dt

    import plus
    import valorar
    monkeypatch.setattr(plus, "empaquetado", lambda: True)
    for i in range(6):
        db.guardar_anime({"nombre": f"Serie {i}", "capitulos": 12})
    assert not valorar.toca()
    for d in (1, 2, 3):
        valorar.apuntar_dia(dt.date(2027, 1, d))
    valorar.apuntar_dia(dt.date(2027, 1, 3))           # el mismo día no cuenta dos veces
    assert len(valorar._leer()["dias"]) == 3
    assert valorar.toca()


def test_valorar_ahora_fuera_de_la_store_da_la_ficha(db, monkeypatch):
    import plus
    import valorar
    monkeypatch.setattr(plus, "empaquetado", lambda: False)
    assert valorar.pedir(forzar=True) == {"pedida": False, "url": valorar.FICHA}


def test_primera_vez_nunca_en_segundo_plano(tmp_path, monkeypatch):
    import bandeja
    monkeypatch.setattr(bandeja, "ES_WINDOWS", True)
    monkeypatch.setattr(bandeja, "en_paquete", lambda: True)
    monkeypatch.setattr(bandeja, "_segundos_desde_inicio_de_sesion", lambda: 30.0)
    monkeypatch.setattr(bandeja.sys, "argv", ["launcher.py"])
    monkeypatch.setenv("ANIME_DB_PATH", str(tmp_path / "no-existe.db"))
    assert bandeja.arrancado_con_windows() is False          # recién instalado: se abre
    (tmp_path / "no-existe.db").write_text("x")
    assert bandeja.arrancado_con_windows() is True            # sesión recién iniciada
    monkeypatch.setattr(bandeja, "_segundos_desde_inicio_de_sesion", lambda: 3600.0)
    assert bandeja.arrancado_con_windows() is False           # lo abres tú más tarde


def test_series_y_pelis_cuentan_en_el_ritmo_de_total(cliente):
    c, main = cliente
    import database as db
    db.guardar_media({"titulo": "Arcane", "tipo": "serie", "tmdb_id": 94605})
    db.guardar_media({"titulo": "Dune", "tipo": "pelicula", "tmdb_id": 438631})
    ids = {m["titulo"]: m["id"] for m in db.listar_media()}
    db.actualizar_media(ids["Arcane"], {"episodios_vistos": 3})
    db.actualizar_media(ids["Arcane"], {"episodios_vistos": 200})      # corregir un dato: no cuenta
    db.actualizar_media(ids["Dune"], {"estado_usuario": "completado"})
    d = c.get("/api/stats/total").json()
    assert d["meses"][-1]["n"] == 4 and sum(d["semana"]) == 4
