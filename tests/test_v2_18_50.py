"""v2.18.50: el cobro de Plus, a prueba de fallos (auditoría del 17-12)."""
from __future__ import annotations

import json
import subprocess
import time
import types


def _sin_plus_con_prueba_acabada(db, monkeypatch):
    import plus
    monkeypatch.setenv("MIRARU_PLUS", "0")
    monkeypatch.setenv("MIRARU_PRUEBA", "1")
    monkeypatch.setenv("MIRARU_VENTA", "1")
    monkeypatch.setattr(plus, "empaquetado", lambda: True)
    monkeypatch.setattr(plus, "refrescar", lambda: plus.estado(refrescar_si_toca=False))
    db.set_config(plus.CLAVE, json.dumps({"plus": False, "comprobado": time.time()}))
    db.set_config(plus.CLAVE_PRUEBA, str(int(time.time() - 8 * 86400)))
    return plus


def _prod(tok, precio):
    return types.SimpleNamespace(in_app_offer_token=tok, price=types.SimpleNamespace(formatted_price=precio))


# ── La oferta de bienvenida no sale hasta que su complemento esté en la Store ──
def test_sin_complemento_publicado_no_hay_oferta_ni_se_gasta(db, monkeypatch):
    plus = _sin_plus_con_prueba_acabada(db, monkeypatch)
    db.set_config(plus.CLAVE_EN_STORE, json.dumps(["anual", "mensual"]))
    assert not plus.estado(refrescar_si_toca=False).get("oferta")
    assert db.get_config(plus.CLAVE_OFERTA) in (None, "")
    db.set_config(plus.CLAVE_EN_STORE, json.dumps(["anual", "bienvenida", "mensual"]))
    assert plus.estado(refrescar_si_toca=False)["oferta"]["plan"] == "bienvenida"


def test_la_store_dice_que_planes_estan_a_la_venta(db, monkeypatch):
    import plus
    asociados = types.SimpleNamespace(products={
        "9N2RDD29H823": _prod("miraru_plus_mensual", "2,49 €"), "9PNNL8HC38L8": _prod("miraru_plus_anual", "19,99 €")})
    pedidos = []

    def por_id(tipos, ids):
        pedidos.append(list(ids))
        return types.SimpleNamespace(products={"9P3VQS3NW0CF": _prod("miraru_plus_bienvenida", "1,09 €")})
    ctx = types.SimpleNamespace(get_associated_store_products_async=lambda k: asociados,
                                get_store_products_async=por_id)
    monkeypatch.setattr(plus, "_contexto", lambda: ctx)
    monkeypatch.setattr(plus, "_esperar", lambda op: op)
    plus._guardar_precios_store()
    assert pedidos == [["9P3VQS3NW0CF"]]          # solo se busca por id lo que faltaba
    assert json.loads(db.get_config(plus.CLAVE_EN_STORE)) == ["anual", "bienvenida", "mensual"]
    assert plus.a_la_venta("bienvenida") and plus.precios()["bienvenida"] == "1,09 €"


def test_complemento_sin_publicar_no_cuenta(db, monkeypatch):
    import plus
    asociados = types.SimpleNamespace(products={"9N2RDD29H823": _prod("miraru_plus_mensual", "2,49 €")})
    ctx = types.SimpleNamespace(get_associated_store_products_async=lambda k: asociados,
                                get_store_products_async=lambda t, i: types.SimpleNamespace(products={}))
    monkeypatch.setattr(plus, "_contexto", lambda: ctx)
    monkeypatch.setattr(plus, "_esperar", lambda op: op)
    plus._guardar_precios_store()
    assert not plus.a_la_venta("bienvenida") and plus.a_la_venta("mensual")


# ── Comprar ──────────────────────────────────────────────────────────────────
def _tienda(monkeypatch, estados_token, estados_id=(0,)):
    """Store falsa: devuelve, en orden, el estado de cada intento de compra."""
    import plus
    llamadas = []
    tok, ids = list(estados_token), list(estados_id)

    def por_token(t):
        llamadas.append(("token", t))
        return types.SimpleNamespace(status=tok.pop(0), extended_error="")

    def por_id(sid):
        llamadas.append(("id", sid))
        return types.SimpleNamespace(status=ids.pop(0), extended_error="")
    ctx = types.SimpleNamespace(request_purchase_by_in_app_offer_token_async=por_token,
                                request_purchase_async=por_id)
    monkeypatch.setattr(plus, "empaquetado", lambda: True)
    monkeypatch.setattr(plus, "_contexto", lambda: ctx)
    monkeypatch.setattr(plus, "_esperar", lambda op: op)
    monkeypatch.setattr(plus.time, "sleep", lambda s: None)
    return plus, llamadas


def test_pagado_aunque_la_licencia_tarde(db, monkeypatch):
    plus, llamadas = _tienda(monkeypatch, [0])
    respuestas = [{"plus": False, "fuente": ""}, {"plus": False, "fuente": ""}, {"plus": True, "fuente": "store"}]
    monkeypatch.setattr(plus, "refrescar", lambda: respuestas.pop(0))
    r = plus.comprar("mensual")
    assert r["ok"] and r["comprado"] and r["estado"]["plus"] is True
    assert llamadas == [("token", "miraru_plus_mensual")]


def test_pagado_y_la_licencia_no_llega_avisa_de_que_esta_pagado(db, monkeypatch):
    plus, _ = _tienda(monkeypatch, [0])
    monkeypatch.setattr(plus, "refrescar", lambda: {"plus": False, "fuente": ""})
    r = plus.comprar("anual")
    assert r["ok"] is True and r["comprado"] is True and r["estado"]["plus"] is False


def test_cancelar_no_intenta_otra_via(db, monkeypatch):
    plus, llamadas = _tienda(monkeypatch, [2])
    assert plus.comprar("mensual") == {"ok": False, "modo": "store", "motivo": "cancelado"}
    assert len(llamadas) == 1


def test_error_de_red_prueba_por_id_conocido(db, monkeypatch):
    plus, llamadas = _tienda(monkeypatch, [3], [0])
    monkeypatch.setattr(plus, "refrescar", lambda: {"plus": True, "fuente": "store"})
    r = plus.comprar("anual")
    assert r["comprado"] and llamadas == [("token", "miraru_plus_anual"), ("id", "9PNNL8HC38L8")]


def test_ids_de_la_store_fijos():
    import plus
    assert plus.STORE_IDS == {"mensual": "9N2RDD29H823", "anual": "9PNNL8HC38L8", "bienvenida": "9P3VQS3NW0CF"}
    assert set(plus.STORE_IDS) == set(plus.OFERTAS)


# ── Sin internet no se lanza un hilo por cada consulta ─────────────────────────
def test_sin_store_un_solo_intento_cada_rato(db, monkeypatch):
    import plus
    monkeypatch.setenv("MIRARU_PLUS", "0")
    monkeypatch.setattr(plus, "empaquetado", lambda: True)
    monkeypatch.setattr(plus, "_ultimo_intento", 0.0)
    hilos = []
    monkeypatch.setattr(plus.threading, "Thread",
                        lambda **k: types.SimpleNamespace(start=lambda: hilos.append(k.get("name"))))
    db.set_config(plus.CLAVE, json.dumps({"plus": False, "comprobado": time.time() - plus.CADA - 10}))
    for _ in range(20):
        plus.estado()
    assert hilos == ["plus-store"]


def test_plus_js_espera_la_licencia():
    subprocess.run(["node", "--check", "static/plus.js"], check=True)
    from pathlib import Path
    s = Path("static/plus.js").read_text(encoding="utf-8")
    assert "r.d.comprado" in s and "function _esperarLicencia(" in s and "_miraruPlusLicInterval" in s
