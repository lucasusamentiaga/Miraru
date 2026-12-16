"""v2.17: Netflix y Crunchyroll → Miraru (streaming.py, /api/streaming/evento y la extensión)."""
import importlib
import json
import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import streaming


def _m(i, titulo, eps, fmt="TV", secuela=None, sinonimos=(), estado="FINISHED"):
    edges = [{"relationType": "SEQUEL", "node": {"id": secuela, "type": "ANIME", "format": "TV"}}] if secuela else []
    return {"id": i, "isAdult": False, "popularity": 1000 - i, "format": fmt, "status": estado, "episodes": eps,
            "title": {"english": titulo, "romaji": titulo, "native": None}, "synonyms": list(sinonimos),
            "coverImage": {"large": ""}, "genres": ["Action"], "description": "", "nextAiringEpisode": None,
            "relations": {"edges": edges}}


# Attack on Titan como en AniList: S3 partida en dos entradas, Final Season también.
AOT = {1: _m(1, "Attack on Titan", 25, secuela=2, sinonimos=["Ataque a los Titanes"]),
       2: _m(2, "Attack on Titan Season 2", 12, secuela=3),
       3: _m(3, "Attack on Titan Season 3", 12, secuela=4),
       4: _m(4, "Attack on Titan Season 3 Part 2", 10, secuela=5),
       5: _m(5, "Attack on Titan Final Season", 16, secuela=6),
       6: _m(6, "Attack on Titan Final Season Part 2", 12)}


def _post_falso(medias, llamadas=None):
    def post(query, variables, timeout=0):
        if llamadas is not None:
            llamadas.append(variables)
        if "search" in variables:
            q = streaming.norm(variables["search"])
            hits = [m for m in medias.values()
                    if any(q and q in streaming.norm(t) for t in streaming._titulos(m))]
            return {"Page": {"media": hits}}
        return {"Media": medias.get(variables["id"])}
    return post


@pytest.mark.parametrize("t,e,esperado", [
    (1, 5, (1, 5)), (2, 3, (2, 3)), (3, 5, (3, 5)),
    (3, 15, (4, 3)),        # la «Season 3» del servicio sigue en la Part 2 de AniList
    (3, 50, (4, 1)),        # numeración seguida: 25 + 12 + 12 = 49 → el 50 es la Part 2, ep 1
    (4, 20, (6, 4)),        # Final Season (16) + Part 2
    (2, 26, (2, 1)),        # numeración seguida en la temporada 2
    (9, 1, (None, 0)),      # no existe
])
def test_temporadas_como_las_cuentan_los_servicios(db, t, e, esperado):
    r = streaming.resolver("Attack on Titan", t, e, post=_post_falso(AOT))
    assert ((r["media"] or {}).get("id"), r["episodio"]) == esperado


def test_titulo_traducido_por_sinonimo_y_lo_que_no_es_anime(db):
    post = _post_falso({**AOT, 50: _m(50, "Stranger Things no Kyoufu", 12)})
    assert streaming.resolver("Ataque a los titanes", 1, 3, post=post)["media"]["id"] == 1
    # Solo vale el título ENTERO: «Stranger Things» no se convierte en un anime parecido.
    assert streaming.resolver("Stranger Things", 1, 1, post=post) == {"media": None, "episodio": 0, "local": None}


def test_crunchyroll_por_nombre_de_temporada(db):
    r = streaming.resolver("Attack on Titan", 3, 3, temporada_nombre="Attack on Titan Season 3 Part 2",
                           post=_post_falso(AOT))
    assert (r["media"]["id"], r["episodio"]) == (4, 3)


def test_solo_pide_las_temporadas_que_hacen_falta_y_lo_guarda(db):
    llamadas = []
    post = _post_falso(AOT, llamadas)
    streaming.resolver("Attack on Titan", 1, 5, post=post)
    assert [v.get("id") for v in llamadas if "id" in v] == [2]          # T1 + una más
    llamadas.clear()
    streaming.resolver("Attack on Titan", 1, 7, post=post)
    assert llamadas == []                                               # de lo guardado


def test_pelicula_sin_episodio(db):
    pelis = {9: _m(9, "Your Name.", 1, fmt="MOVIE")}
    assert streaming.resolver("Your Name.", None, None, post=_post_falso(pelis))["media"]["id"] == 9


def test_en_tu_lista_con_ese_nombre_aunque_anilist_no_lo_conozca(db):
    db.guardar_anime({"nombre": "Mi Serie Rara Season 2", "capitulos": "12"})
    r = streaming.resolver("Mi Serie Rara", 2, 4, post=_post_falso({}))
    assert r["local"]["nombre"] == "Mi Serie Rara Season 2" and r["episodio"] == 4


def test_evento_anade_actualiza_y_nunca_baja(db, monkeypatch):
    import main
    importlib.reload(main)
    monkeypatch.setattr(streaming, "resolver",
                        lambda serie, t, e, tn="", post=None: {"media": AOT[3], "episodio": e, "local":
                                                               next((a for a in db.listar_animes() if a.get("anilist_id") == 3), None)})
    c = TestClient(main.app, client=("127.0.0.1", 1))
    h = {"X-Miraru-Extension": "1"}
    cuerpo = {"servicio": "netflix", "serie": "Ataque a los titanes", "temporada": 3, "episodio": 5}
    assert c.post("/api/streaming/evento", json=cuerpo).status_code == 403      # sin la cabecera, no
    r = c.post("/api/streaming/evento", json=cuerpo, headers=h).json()
    assert (r["accion"], r["nombre"], r["episodios_vistos"], r["estado"]) == ("añadido", "Attack on Titan Season 3", 5, "viendo")
    r = c.post("/api/streaming/evento", json={**cuerpo, "episodio": 7}, headers=h).json()
    assert (r["accion"], r["episodios_vistos"]) == ("actualizado", 7)
    r = c.post("/api/streaming/evento", json={**cuerpo, "episodio": 2}, headers=h).json()
    assert (r["accion"], r["episodios_vistos"]) == ("ya visto", 7)               # volver a ver uno viejo no baja
    r = c.post("/api/streaming/evento", json={**cuerpo, "episodio": 12}, headers=h).json()
    assert r["estado"] == "completado"
    monkeypatch.setattr(streaming, "resolver", lambda *a, **k: {"media": None, "episodio": 0, "local": None})
    r = c.post("/api/streaming/evento", json={**cuerpo, "serie": "Stranger Things"}, headers=h)
    # v2.18.10: lo que no es anime de Netflix va a «Series y pelis»; de otros sitios, no se apunta
    assert r.status_code == 200 and r.json()["seccion"] == "media"
    r = c.post("/api/streaming/evento", json={**cuerpo, "servicio": "crunchyroll", "serie": "Stranger Things"}, headers=h)
    assert r.status_code == 404 and "no parece un anime" in r.json()["detail"]


# ── La lectura de las páginas (streaming.js, con node) ───────────────────────
JS = Path(__file__).resolve().parent.parent / "static" / "extension-animeav1" / "streaming.js"


def _js(expr):
    if not shutil.which("node"):
        pytest.skip("sin node")
    code = f"const s=require({json.dumps(str(JS))});console.log(JSON.stringify({expr}))"
    return json.loads(subprocess.run(["node", "-e", code], capture_output=True, text=True, encoding="utf-8",
                                     check=True).stdout)


def test_temporada_y_episodio_en_varios_idiomas():
    r = _js("['T3:E5','S1:E12','St. 2: F. 4','Temp. 2 Ep. 7','E9 - El regreso','Episodio 3','Dolor']"
            ".map(s.leerTemporadaEpisodio)")
    assert r == [{"temporada": 3, "episodio": 5}, {"temporada": 1, "episodio": 12}, {"temporada": 2, "episodio": 4},
                 {"temporada": 2, "episodio": 7}, {"temporada": 1, "episodio": 9}, {"temporada": 1, "episodio": 3}, None]


def test_extension_declara_netflix_y_crunchyroll():
    m = json.loads((JS.parent / "manifest.json").read_text(encoding="utf-8"))
    scripts = [x for c in m["content_scripts"] for x in c["matches"]]
    assert "https://www.netflix.com/*" in scripts and "https://static.crunchyroll.com/*" in scripts
    assert any(c.get("all_frames") for c in m["content_scripts"])      # el reproductor de Crunchyroll va en un marco
    assert m["version"] == "1.21.0"


# ── v1.6 (Miraru 2.17.3): AnimeFLV, la ficha de Netflix y «Deshacer» ──────────
FLV = JS.parent / "animeflv.js"


def _flv(expr):
    if not shutil.which("node"):
        pytest.skip("sin node")
    code = f"const s=require({json.dumps(str(FLV))});console.log(JSON.stringify({expr}))"
    return json.loads(subprocess.run(["node", "-e", code], capture_output=True, text=True, encoding="utf-8",
                                     check=True).stdout)


def test_animeflv_lee_nombre_y_episodio():
    doc = "{querySelector:()=>({textContent:' Tokyo Revengers: Santen Sensou-hen '}),title:''}"
    assert _flv(f"s.leerAnimeFLV('https://www3.animeflv.net/ver/tokyo-revengers-santen-sensouhen-7',{doc})") == \
        {"servicio": "animeflv", "serie": "Tokyo Revengers: Santen Sensou-hen", "temporada": 1, "episodio": 7}
    sin_h1 = "{querySelector:()=>null,title:'One Piece Episodio 1100 Online - AnimeFLV'}"
    assert _flv(f"s.leerAnimeFLV('https://www4.animeflv.net/ver/one-piece-tv-1100',{sin_h1})")["serie"] == "One Piece"
    assert _flv("s.leerAnimeFLV('https://www3.animeflv.net/anime/one-piece-tv',null)") is None


def test_netflix_por_la_ficha_del_video():
    j = {"video": {"title": "Kaiju No. 8", "type": "show", "seasons": [
        {"seq": 1, "episodes": [{"id": 81, "seq": 1, "title": "A"}, {"id": 82, "seq": 2, "title": "B"}]},
        {"seq": 2, "episodes": [{"id": 91, "seq": 1, "title": "C"}]}]}}
    assert _js(f"s.leerNetflixMeta({json.dumps(j)}, '91')") == {
        "servicio": "netflix", "serie": "Kaiju No. 8", "temporada": 2, "episodio": 1, "temporada_nombre": "", "titulo_ep": "C"}
    assert _js("s.leerNetflixMeta({video:{title:'Suzume',type:'movie'}}, '1')") == {"servicio": "netflix", "serie": "Suzume"}
    assert _js("s.leerNetflixMeta({}, '1')") is None


def test_manifest_anade_animeflv():
    m = json.loads((JS.parent / "manifest.json").read_text(encoding="utf-8"))
    flv = [c for c in m["content_scripts"] if "animeflv.js" in c["js"]]
    assert flv and "https://animeflv.or.at/*" in flv[0]["matches"]
    assert all("/ver/" in x for x in flv[0]["matches"] if "animeflv.net" in x)


def test_deshacer_y_desmarcar_animeflv(db, monkeypatch):
    import main
    importlib.reload(main)
    monkeypatch.setattr(streaming, "resolver",
                        lambda serie, t, e, tn="", post=None: {"media": AOT[3], "episodio": e, "local":
                                                               next((a for a in db.listar_animes() if a.get("anilist_id") == 3), None)})
    c = TestClient(main.app, client=("127.0.0.1", 1))
    h = {"X-Miraru-Extension": "1"}
    cuerpo = {"servicio": "animeflv", "serie": "Shingeki no Kyojin 3", "temporada": 1, "episodio": 1}
    # desmarcar algo que no tienes: no se añade
    assert c.post("/api/streaming/evento", json={**cuerpo, "accion": "desmarcar"}, headers=h).json()["accion"] == "nada"
    assert c.post("/api/streaming/evento", json=cuerpo, headers=h).json()["accion"] == "añadido"
    r = c.post("/api/streaming/evento", json={**cuerpo, "episodio": 2}, headers=h).json()
    assert r["episodios_vistos"] == 2
    r = c.post("/api/streaming/evento", json={**cuerpo, "episodio": 2, "accion": "desmarcar"}, headers=h).json()
    assert (r["accion"], r["episodios_vistos"]) == ("deshecho", 1)
    # deshacer uno que no es el último: nada
    r = c.post("/api/streaming/evento", json={**cuerpo, "episodio": 5, "accion": "desmarcar"}, headers=h).json()
    assert (r["accion"], r["episodios_vistos"]) == ("sin cambios", 1)
    # desde la ventana de la extensión
    nombre = r["nombre"]
    assert c.post("/api/extension/deshacer", json={"nombre": nombre, "episodio": 1}).status_code == 403
    r = c.post("/api/extension/deshacer", json={"nombre": nombre, "episodio": 1}, headers=h).json()
    assert (r["accion"], r["episodios_vistos"], r["estado"]) == ("deshecho", 0, "pendiente")
    assert c.post("/api/extension/deshacer", json={"nombre": "No existe", "episodio": 1}, headers=h).status_code == 404


def test_animeflv_or_at():
    """animeflv.or.at (v1.6.2): /AAAA/MM/DD/<anime>-episodio-<n>/ y el nombre del enlace a la ficha."""
    doc = ("{querySelectorAll:q=>q.includes('/anime/')?[{getAttribute:()=>'https://animeflv.or.at/anime/',textContent:'Anime'},"
           "{getAttribute:()=>'https://animeflv.or.at/anime/ao-no-hako-season-2/',textContent:' Ao no Hako Season 2 '}]:[],"
           "querySelector:()=>null,title:''}")
    r = _flv(f"s.leerAnimeFLV('https://animeflv.or.at/2026/11/08/ao-no-hako-season-2-episodio-5/',{doc})")
    assert r == {"servicio": "animeflv", "serie": "Ao no Hako Season 2", "temporada": 1, "episodio": 5}
    h1 = ("{querySelectorAll:()=>[],querySelector:q=>q.includes('entry-title')?"
          "{textContent:'\\n\\t Ao no Hako Season 2 Episodio 5 Sub Español \\n'}:null,title:''}")
    assert _flv(f"s.leerAnimeFLV('https://animeflv.or.at/2026/11/08/ao-no-hako-season-2-episodio-5/',{h1})")["serie"] == \
        "Ao no Hako Season 2"
    assert _flv("s.leerAnimeFLV('https://animeflv.or.at/anime/ao-no-hako-season-2/',null)") is None


def test_extension_se_actualiza_desde_miraru(db, tmp_path, monkeypatch):
    import main
    importlib.reload(main)
    monkeypatch.setenv("MIRARU_EXT_DIR", str(tmp_path / "ext"))
    c = TestClient(main.app, client=("127.0.0.1", 1))
    v = c.get("/api/extension/version").json()
    assert v["version"] == "1.21.0" and v["en_carpeta"] == ""
    assert c.post("/api/extension/actualizar").status_code == 403               # sin la cabecera, no
    r = c.post("/api/extension/actualizar", headers={"X-Miraru-Extension": "1"}).json()
    assert r["ok"] and r["version"] == "1.21.0" and (tmp_path / "ext" / "manifest.json").is_file()
    assert c.get("/api/extension/version").json()["en_carpeta"] == "1.21.0"
    lejos = TestClient(main.app, client=("192.168.1.50", 1))
    assert lejos.post("/api/extension/actualizar", headers={"X-Miraru-Extension": "1"}).status_code == 403


# ── v1.15 (Miraru 2.18.29): AnimeFenix ────────────────────────────────────────
def test_animefenix_lee_nombre_y_episodio():
    h1 = "{querySelector:q=>q==='h1'?{textContent:' Tantei wa Mou, Shindeiru. Season 2 episodio 10 Sub Español '}:null,title:''}"
    assert _flv(f"s.leer('https://ww1.animefenix.vip/ver/tantei-wa-mou-shindeiru-season-2-10-t29d',{h1})") == \
        {"servicio": "animefenix", "serie": "Tantei wa Mou, Shindeiru. Season 2", "temporada": 1, "episodio": 10}
    titulo = "{querySelector:()=>null,title:'Magic Knight Rayearth (2026) 10 Sub Español - AnimeFenix'}"
    assert _flv(f"s.leer('https://ww1.animefenix.vip/ver/magic-knight-rayearth-2026-10-fS1c',{titulo})") == \
        {"servicio": "animefenix", "serie": "Magic Knight Rayearth (2026)", "temporada": 1, "episodio": 10}
    # La ficha del anime (sin /ver/) no es un episodio
    assert _flv("s.leer('https://ww1.animefenix.vip/tantei-wa-mou-shindeiru-season-2-t29d',null)") is None
    # AnimeFLV sigue igual
    assert _flv("s.leer('https://www3.animeflv.net/ver/one-piece-tv-1100',null)")["servicio"] == "animeflv"


def test_manifest_anade_animefenix():
    m = json.loads((JS.parent / "manifest.json").read_text(encoding="utf-8"))
    af = [c for c in m["content_scripts"] if "animeflv.js" in c["js"] and any("animefenix" in x for x in c["matches"])]
    assert af and "https://*.animefenix.vip/ver/*" in af[0]["matches"]


def test_animefenix_url_y_evento(db, monkeypatch):
    import main
    importlib.reload(main)
    assert main._detect_url("https://ww1.animefenix.vip/ver/tantei-wa-mou-shindeiru-season-2-10-t29d") == \
        ("animefenix", "slug", "tantei-wa-mou-shindeiru-season-2")
    assert main._detect_url("https://ww1.animefenix.vip/tantei-wa-mou-shindeiru-season-2-t29d")[2] == \
        "tantei-wa-mou-shindeiru-season-2"
    assert main._detect_url("https://ww1.animefenix.vip/animes") is None
    monkeypatch.setattr(streaming, "resolver",
                        lambda serie, t, e, tn="", post=None: {"media": AOT[3], "episodio": e, "local": None})
    c = TestClient(main.app, client=("127.0.0.1", 1))
    r = c.post("/api/streaming/evento", headers={"X-Miraru-Extension": "1"},
               json={"servicio": "animefenix", "serie": "Shingeki no Kyojin 3", "temporada": 1, "episodio": 1})
    assert r.status_code == 200 and r.json()["accion"] == "añadido"


# ── v1.16 (Miraru 2.18.33): más plataformas, series no-anime y perfiles ──────
def test_plataformas_leen_serie_y_episodio():
    doc = ("(m)=>({title:'',querySelector:(q)=>m[q]?{textContent:m[q]}:null})")
    r = _js(f"(()=>{{const d={doc};return [s.leerPlataforma(d({{'.atvwebplayersdk-title-text':'The Boys',"
            f"'.atvwebplayersdk-subtitle-text':'Temporada 4, Ep. 2 Vida'}}),s.plataformaDe('www.primevideo.com'),null),"
            f"s.leerPlataforma(d({{}}),s.plataformaDe('www.disneyplus.com'),{{title:'T1:E3 Cap',artist:'Andor'}}),"
            f"s.leerPlataforma({{title:'Ver Dune | Max',querySelector:()=>null}},s.plataformaDe('play.max.com'),null),"
            f"s.plataformaDe('www.netflix.com')]}})()")
    assert r[0] == {"servicio": "primevideo", "serie": "The Boys", "temporada": 4, "episodio": 2, "titulo_ep": "Vida", "fuente": "web"}
    assert (r[1]["servicio"], r[1]["serie"], r[1]["episodio"]) == ("disneyplus", "Andor", 3)
    assert r[2] == {"servicio": "max", "serie": "Dune", "fuente": "pestaña"} and r[3] is None
    assert _js("['Season 2 Episode 10','1x03'].map(s.leerTemporadaEpisodio)") == [
        {"temporada": 2, "episodio": 10}, {"temporada": 1, "episodio": 3}]


def test_plataformas_son_permiso_opcional():
    """Pedirlas en el manifiesto desactivaría la extensión a todos al actualizar."""
    m = json.loads((JS.parent / "manifest.json").read_text(encoding="utf-8"))
    obligatorios = set(m["host_permissions"]) | {x for c in m["content_scripts"] for x in c["matches"]}
    assert not any("disneyplus" in x or "primevideo" in x for x in obligatorios)
    assert "https://www.disneyplus.com/*" in m["optional_host_permissions"]


def test_series_de_otras_plataformas_y_perfiles(db, monkeypatch):
    import lectura
    import main
    importlib.reload(main)
    monkeypatch.setattr(streaming, "resolver", lambda serie, t, e, tn="", post=None: {"media": None, "episodio": e, "local": None})
    llamadas = []
    monkeypatch.setattr(lectura, "registrar_no_anime",
                        lambda serie, t, e: llamadas.append(serie) or {"ok": True, "accion": "serie", "nombre": serie, "id": 7})
    c = TestClient(main.app, client=("127.0.0.1", 1))
    h = {"X-Miraru-Extension": "1"}
    r = c.post("/api/streaming/evento", json={"servicio": "disneyplus", "serie": "Andor", "temporada": 1, "episodio": 3}, headers=h)
    assert r.status_code == 200 and r.json()["accion"] == "serie" and llamadas == ["Andor"]
    # En una web de anime, lo que no es anime no se apunta
    assert c.post("/api/streaming/evento", json={"servicio": "animeflv", "serie": "Andor", "episodio": 1}, headers=h).status_code == 404
    # Perfil de otra persona: aparte, sin tocar la lista
    c.post("/api/streaming/perfiles", json={"servicio": "netflix", "perfil": "Mamá", "mio": False})
    r = c.post("/api/streaming/evento", json={"servicio": "netflix", "serie": "Friends", "temporada": 1, "episodio": 1,
                                              "perfil": "Mamá"}, headers=h).json()
    assert r["accion"] == "otro perfil" and llamadas == ["Andor"] and db.leer_aparte("Mamá")[0]["titulo"].startswith("Friends")
    c.post("/api/streaming/perfiles", json={"servicio": "netflix", "perfil": "Lucas", "mio": True})
    assert c.get("/api/streaming/perfiles").json()["netflix"] == {"Mamá": "otro", "Lucas": "mio"}
    r = c.post("/api/streaming/evento", json={"servicio": "netflix", "serie": "Dark", "temporada": 1, "episodio": 1,
                                              "perfil": "Lucas"}, headers=h).json()
    assert r["accion"] == "serie" and llamadas[-1] == "Dark"
