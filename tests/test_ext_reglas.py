"""Extensión 1.23: reglas de webs remotas (reglas.json, solo datos, validadas)."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

EXT = Path("static/extension-animeav1")
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="sin node")


def _node(js: str):
    r = subprocess.run(["node", "-e", js], capture_output=True, text=True, cwd=EXT, check=True)
    return json.loads(r.stdout)


DOC = """
const doc = (mapa) => ({querySelector: s => (s in mapa ? {textContent: mapa[s], getAttribute: () => ''} : null)});
"""


def test_reglas_json_de_la_extension_es_valido():
    datos = json.loads((EXT / "reglas.json").read_text(encoding="utf-8"))
    out = _node("const R=require('./reglas.js');console.log(JSON.stringify(R.validar("
                + json.dumps(datos) + ")))")
    assert out and out["esquema"] == 1 and out["version"] >= 1


def test_validar_tira_lo_peligroso():
    datos = {"esquema": 1, "version": 3, "codigo": "alert(1)",
             "plataformas": {"primevideo": {"serie": [".t", "<script>", "x" * 300], "ep": [".s"]},
                             "inventada": {"serie": [".a"]}},
             "lector": [
                 {"dominio": "lector.example.com", "titulo": ["h1"], "capitulo_url": "/cap-(\\d+)"},
                 {"dominio": "malo.com", "titulo": ["h1"], "capitulo_url": "(a+)+$"},
                 {"dominio": "javascript:alert(1)", "titulo": ["h1"], "capitulo": [".c"]},
                 {"dominio": "sincap.com", "titulo": ["h1"]},
             ]}
    out = _node("const R=require('./reglas.js');console.log(JSON.stringify(R.validar(" + json.dumps(datos) + ")))")
    assert "codigo" not in out
    assert out["plataformas"] == {"primevideo": {"serie": [".t"], "ep": [".s"]}}
    assert [r["dominio"] for r in out["lector"]] == ["lector.example.com"]
    assert _node("const R=require('./reglas.js');console.log(JSON.stringify(R.validar({esquema:2,version:1})))") is None


def test_regla_del_lector_lee_titulo_y_capitulo():
    js = DOC + """
const R=require('./reglas.js');
const reglas=R.validar({esquema:1,version:2,lector:[{dominio:'lector.example.com',titulo:['h1.t'],
  capitulo_url:'/capitulo-(\\\\d+(?:\\\\.\\\\d+)?)',capitulo:['.cap']}]});
const d1=R.leerConRegla(R.reglaLector(reglas,'www.lector.example.com'),doc({'h1.t':' Solo Leveling '}),
  'https://lector.example.com/obra/solo/capitulo-12.5');
const d2=R.leerConRegla(R.reglaLector(reglas,'lector.example.com'),doc({'h1.t':'Solo Leveling','.cap':'Capítulo 33'}),
  'https://lector.example.com/x');
const d3=R.reglaLector(reglas,'otro.com');
console.log(JSON.stringify([d1,d2,d3]));
"""
    d1, d2, d3 = _node(js)
    assert d1 == {"titulo": "Solo Leveling", "capitulo": 12.5, "lector": True}
    assert d2["capitulo"] == 33 and d3 is None


def test_lector_usa_la_regla_remota_antes_de_lo_generico():
    js = DOC + """
const L=require('./lector.js');const R=require('./reglas.js');
const reglas=R.validar({esquema:1,version:2,lector:[{dominio:'lector.example.com',titulo:['.nombre'],capitulo:['.cap']}]});
const d=doc({'.nombre':'Omniscient Reader','.cap':'Cap 80'}); d.title='Inicio'; d.images=[];
L.detectarTodo(d,'https://lector.example.com/a',"lector.example.com",reglas).then(x=>console.log(JSON.stringify(x)));
"""
    assert _node(js) == {"titulo": "Omniscient Reader", "capitulo": 80, "lector": True}


def test_plataformas_unen_selectores_remotos_primero():
    js = """const R=require('./reglas.js');
const reglas=R.validar({esquema:1,version:2,plataformas:{disneyplus:{serie:['.nuevo'],ep:[]}}});
console.log(JSON.stringify(R.selectoresPlataforma(reglas,'disneyplus',{id:'disneyplus',serie:['.viejo'],ep:['.e']})));"""
    out = _node(js)
    assert out["serie"] == [".nuevo", ".viejo"] and out["ep"] == [".e"]


def test_la_extension_carga_y_descarga_las_reglas():
    bg = (EXT / "background.js").read_text(encoding="utf-8")
    assert "importScripts('i18n.js', 'reglas.js')" in bg and "REGLAS_URL" in bg and "'reglas'" in bg
    assert "raw.githubusercontent.com/lucasusamentiaga/Miraru/main/static/extension-animeav1/reglas.json" in bg
    assert "JS_LECTOR = ['reglas.js', 'lector.js']" in bg and "updateContentScripts" in bg
    assert "platR" in (EXT / "streaming.js").read_text(encoding="utf-8")


# ── Tarjeta «Mi semana» (tarjeta.js) ─────────────────────────────────────────
def test_tarjeta_solo_lo_que_hay_y_en_singular():
    out = _node("const T=require('./tarjeta.js');console.log(JSON.stringify(["
                "T.filas({episodios:1,capitulos:0,series:3}),T.filas({}),T.W,T.H]))")
    filas, vacia, w, h = out
    assert filas == [{"n": 1, "txt": "episodio de anime"}, {"n": 3, "txt": "episodios y pelis"}]
    assert vacia == [] and (w, h) == (1080, 1350)


def test_tarjeta_rango_de_fechas_en_el_idioma():
    out = _node("const T=require('./tarjeta.js');const d=new Date('2026-12-17T12:00:00');"
                "console.log(JSON.stringify([T.rango('es',d),T.rango('de',d)]))")
    assert "11" in out[0] and "17" in out[0] and "dic" in out[0]
    assert "Dez" in out[1]


def test_popup_carga_la_tarjeta_y_textos_traducidos():
    html = (EXT / "popup.html").read_text(encoding="utf-8")
    assert html.index("tarjeta.js") < html.index('src="popup.js"')
    i18n = (EXT / "i18n.js").read_text(encoding="utf-8")
    for k in ("Mi semana", "Compartir", "episodios de anime", "Miraru, gratis en la Microsoft Store", "✓ Imagen copiada"):
        assert i18n.count(f'"{k}"') == 2, k        # en/fr/de y pt
