"""v2.18.36: portugués, noticias de cine y series, saludo traducido."""
import importlib
import re

import pytest
from fastapi.testclient import TestClient

import i18n
import i18n_pt
import i18n_ui


@pytest.fixture
def cliente(db):
    import main
    importlib.reload(main)
    with TestClient(main.app, client=("127.0.0.1", 1)) as c:
        yield c, main


def test_portugues_cubre_todo_lo_traducido():
    assert set(i18n_pt.T_PT) == set(i18n.TRANSLATIONS["es"])
    assert set(i18n_pt.UI_PT) == set(i18n_ui.UI)
    assert len(i18n_pt.PATTERNS_PT) == len(i18n_ui.PATTERNS)
    d = i18n_ui.ui_para("pt")
    assert d["map"]["Series y pelis"] == "Séries e filmes" and len(d["patterns"]) == len(i18n_ui.PATTERNS)


def test_portugues_respeta_marcadores():
    for es, pt in i18n_pt.UI_PT.items():
        for ph in re.findall(r"\{\w+\}", es):
            assert ph in pt, (es, pt)
    for (_rx, t), pt in zip(i18n_ui.PATTERNS, i18n_pt.PATTERNS_PT, strict=True):
        for g in set(re.findall(r"\$\d", t[0])):
            assert g in pt, (t, pt)


def test_ningun_patron_portugues_crece_al_reaplicarse():
    """«2 temp» → «2 temp.» volvía a casar y la página de Series y pelis se colgaba."""
    for _rx, tpl in i18n_ui.ui_para("pt")["patterns"]:
        ej = re.sub(r"\$\d", "3", tpl)
        for rx2, tpl2 in i18n_ui.ui_para("pt")["patterns"]:
            m = re.compile(rx2).fullmatch(ej)
            if m:
                out = re.compile(rx2).sub(lambda mm, t=tpl2: re.sub(r"\$(\d)", lambda g: mm.group(int(g.group(1))) or "", t), ej)
                assert len(out) <= len(ej) + 1, (tpl, tpl2, out)


def test_idioma_cambia_a_portugues(cliente):
    c, _main = cliente
    assert c.post("/api/lang", json={"lang": "pt"}).json()["ok"]
    assert c.get("/api/lang").json()["translations"]["watching"] == "Assistindo"
    assert c.get("/api/i18n/ui").json()["lang"] == "pt"
    c.post("/api/lang", json={"lang": "es"})


def test_generos_en_portugues():
    import generos
    assert generos.nombre("Slice of Life", "pt") == "Slice of life"
    assert generos.nombre("Comedia", "pt") == "Comédia"      # series y pelis guardadas en español
    assert generos.mapa("pt")["Action"] == "Ação"


def test_saludo_se_pinta_despues_del_idioma():
    from pathlib import Path
    s = Path(__file__).resolve().parent.parent.joinpath("templates", "menu.html").read_text(encoding="utf-8")
    ini = s.index("async function init()")
    assert "pintarSaludo(false)" in s[ini:ini + 900]
    assert "\npintarSaludo(false);\n" not in s          # ya no se pinta antes de init()
    assert 'pt:{bienvenido:"Boas-vindas"' in s


def test_noticias_de_series_y_pelis_desde_peliculas():
    from pathlib import Path
    raiz = Path(__file__).resolve().parent.parent
    assert 'href="/noticias?tipo=media"' in (raiz / "templates" / "peliculas.html").read_text(encoding="utf-8")
    assert "?tipo=media" in (raiz / "templates" / "novedades.html").read_text(encoding="utf-8")
