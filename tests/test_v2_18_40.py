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
    assert c.post("/api/regalos/cumple", json={"dia": 30, "mes": 2}).status_code == 422
    d = c.post("/api/regalos/cumple", json={"dia": 5, "mes": 11}).json()
    assert d["cumple"] == {"dia": 5, "mes": 11}
    assert c.get("/api/regalos").json()["instagram"]["disponible"] is True
    assert c.post("/api/regalos/instagram").status_code == 200
    assert c.post("/api/regalos/instagram").status_code == 409
    assert c.delete("/api/regalos/cumple").json()["cumple"] is None
