"""v2.18.44: tabla «Gratis y Plus» y precios de Plus en la moneda de cada país."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path


def test_precios_de_espana_sin_store(db):
    import plus
    p = plus.precios()
    assert p["mensual"] == "2,49 €/mes" and p["anual"] == "19,99 €/año" and p["bienvenida"] == "1,09 €"
    assert p["local"] is False and p["eur"] is True


def test_precios_locales_de_la_store(db):
    import plus
    db.set_config(plus.CLAVE_PRECIOS, json.dumps({"mensual": "$2.99", "anual": "$23.99", "bienvenida": "$1.29"}))
    p = plus.precios()
    assert p["mensual"] == "$2.99/mes" and p["anual"] == "$23.99/año" and p["bienvenida"] == "$1.29"
    assert p["local"] is True and p["eur"] is False


def test_precios_store_se_guardan(db, monkeypatch):
    import types

    import plus
    prod = lambda tok, fp: types.SimpleNamespace(in_app_offer_token=tok, price=types.SimpleNamespace(formatted_price=fp))
    res = types.SimpleNamespace(products={"9A": prod("miraru_plus_mensual", "R$ 12,90"), "9B": prod("otro", "x")})
    monkeypatch.setattr(plus, "_contexto", lambda: types.SimpleNamespace(get_associated_store_products_async=lambda k: res))
    monkeypatch.setattr(plus, "_esperar", lambda op: op)
    plus._guardar_precios_store()
    assert json.loads(db.get_config(plus.CLAVE_PRECIOS)) == {"mensual": "R$ 12,90"}
    assert plus.precios()["mensual"] == "R$ 12,90/mes" and plus.precios()["anual"] == "19,99 €/año"


def test_tabla_gratis_y_plus_en_plus_js():
    subprocess.run(["node", "--check", "static/plus.js"], check=True)
    s = Path("static/plus.js").read_text(encoding="utf-8")
    assert "function comparar(" in s and "'Gratis y Plus'" in s and "function precio(" in s


def test_textos_de_la_tabla_traducidos():
    import i18n_pt
    import i18n_ui
    for t in ("Gratis y Plus", "Tu lista de anime, manga, series y pelis", "Copia de seguridad en tu nube", "año"):
        assert t in i18n_ui.UI and t in i18n_pt.UI_PT
