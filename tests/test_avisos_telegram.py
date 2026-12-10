"""v2.18.24: avisos en Telegram (portada, botones «Marcar visto» / «Ver ahora»)."""
from __future__ import annotations

import pytest

TOKEN = "123456789:" + "A" * 35


@pytest.fixture
def tg(db, monkeypatch):
    """avisos_telegram con la API de Telegram de mentira (guarda cada llamada)."""
    import avisos_telegram as t
    llamadas = []
    fallar = set()

    def api(token, metodo, _espera=15, **params):
        llamadas.append((metodo, params))
        if metodo in fallar:
            raise RuntimeError("400: Bad Request: wrong file identifier")
        if metodo == "getMe":
            return {"id": 1, "username": "miraru_prueba_bot", "first_name": "Miraru"}
        return {"message_id": 7}
    monkeypatch.setattr(t, "_api", api)
    monkeypatch.setattr(t, "iniciar", lambda marcar=None: None)
    t.llamadas, t.fallar = llamadas, fallar
    return t


def _conectar(tg):
    e = tg.configurar(TOKEN)
    codigo = e["enlace"].split("start=")[1]
    tg.procesar({"update_id": 1, "message": {"chat": {"id": 555}, "text": f"/start {codigo}"}})
    return codigo


def test_conectar_con_el_codigo_de_un_solo_uso(tg):
    with pytest.raises(ValueError):
        tg.configurar("hola")
    e = tg.configurar(TOKEN)
    assert e["tiene_token"] and not e["conectado"] and e["enlace"].startswith("https://t.me/miraru_prueba_bot?start=")
    # Otro que encuentre el bot y pulse Iniciar sin el código no se conecta
    tg.procesar({"message": {"chat": {"id": 999}, "text": "/start"}})
    assert not tg.estado()["conectado"]
    assert tg.llamadas[-1][1]["chat_id"] == 999 and "solo habla" in tg.llamadas[-1][1]["text"]
    codigo = e["enlace"].split("start=")[1]
    tg.procesar({"message": {"chat": {"id": 555}, "text": f"/start {codigo}"}})
    e = tg.estado()
    assert e["conectado"] and e["activo"] and e["enlace"] == ""
    assert tg.llamadas[-1][0] == "sendMessage" and "Conectado" in tg.llamadas[-1][1]["text"]
    # El código ya no vale para nadie más
    tg.procesar({"message": {"chat": {"id": 999}, "text": f"/start {codigo}"}})
    assert tg._leer()["chat"] == 555


def test_token_que_telegram_no_conoce(tg):
    def api(token, metodo, _espera=15, **p):
        raise RuntimeError("401: Unauthorized")
    tg._api = api
    with pytest.raises(ValueError):
        tg.configurar(TOKEN)


def test_aviso_con_portada_progreso_y_botones(tg):
    _conectar(tg)
    tg.llamadas.clear()
    anime = {"id": 42, "nombre": "Frieren <& co>", "capitulos": "28", "episodios_vistos": 7,
             "imagen": "https://s4.anilist.co/x.jpg"}
    assert tg.enviar_episodio(anime, 8, url_ver="https://animeav1.com/media/frieren/8", ultimo=9)
    metodo, p = tg.llamadas[0]
    assert metodo == "sendPhoto" and p["photo"] == anime["imagen"] and p["parse_mode"] == "HTML"
    assert "<b>Frieren &lt;&amp; co&gt;</b>" in p["caption"]
    assert "Episodio 8 ya disponible" in p["caption"] and "Te quedan 2 por ver" in p["caption"]
    assert "▰" in p["caption"] and "Llevas 7 de 28" in p["caption"]
    fila = p["reply_markup"]["inline_keyboard"][0]
    assert fila[0] == {"text": "✅ Marcar ep 8 visto", "callback_data": "v|42|8"}
    assert fila[1]["url"] == "https://animeav1.com/media/frieren/8"


def test_sin_portada_que_valga_va_como_texto(tg):
    _conectar(tg)
    tg.llamadas.clear()
    tg.fallar.add("sendPhoto")
    assert tg.enviar_episodio({"id": 1, "nombre": "X", "imagen": "https://mala/x.jpg"}, 1)
    assert [m for m, _ in tg.llamadas] == ["sendPhoto", "sendMessage"]


def test_sin_conectar_no_manda_nada(tg):
    assert tg.enviar_episodio({"id": 1, "nombre": "X"}, 1) is False
    assert tg.llamadas == []


def test_boton_marcar_visto(tg, db):
    _conectar(tg)
    db.guardar_anime({"nombre": "Frieren", "capitulos": "28", "episodios_vistos": 4})
    aid = db.obtener_anime("Frieren")["id"]
    pedidos = []
    tg._marcar["f"] = lambda n, e: pedidos.append((n, e)) or {"ok": True, "episodios_vistos": e}
    teclado = {"inline_keyboard": [[{"text": "✅ Marcar ep 5 visto", "callback_data": f"v|{aid}|5"},
                                    {"text": "▶️ Ver ahora", "url": "https://animeav1.com/media/f/5"}]]}
    tg.llamadas.clear()
    tg.procesar({"callback_query": {"id": "c1", "data": f"v|{aid}|5",
                                    "message": {"message_id": 9, "chat": {"id": 555}, "reply_markup": teclado}}})
    assert pedidos == [("Frieren", 5)]
    respuesta = next(p for m, p in tg.llamadas if m == "answerCallbackQuery")
    assert "Episodio 5 marcado" in respuesta["text"]
    cambio = next(p for m, p in tg.llamadas if m == "editMessageReplyMarkup")
    assert cambio["reply_markup"]["inline_keyboard"][0][0]["text"] == "✅ Visto"
    assert cambio["reply_markup"]["inline_keyboard"][0][1]["url"].endswith("/5")


def test_boton_desde_otro_chat_no_marca(tg, db):
    _conectar(tg)
    db.guardar_anime({"nombre": "Frieren", "episodios_vistos": 4})
    aid = db.obtener_anime("Frieren")["id"]
    pedidos = []
    tg._marcar["f"] = lambda n, e: pedidos.append(n) or {"ok": True}
    tg.procesar({"callback_query": {"id": "c", "data": f"v|{aid}|5", "message": {"chat": {"id": 1}}}})
    assert pedidos == []


def test_resumen_de_la_semana_por_dias(tg):
    import datetime
    lunes = datetime.datetime(2026, 12, 14, 18, 0).timestamp()
    t = tg.texto_semana([(lunes + 86400, "Dan Da Dan", 9), (lunes, "Frieren", 12), (lunes, "A & B", 1)])
    assert t.index("<b>Lunes</b>") < t.index("<b>Martes</b>")
    assert "• Frieren · ep 12" in t and "A &amp; B" in t


def test_se_manda_una_vez_por_episodio(db, monkeypatch):
    import avisos_telegram
    import main
    mandados = []
    monkeypatch.setattr(avisos_telegram, "enviar_episodio",
                        lambda a, ep, url_ver="", ultimo=0, silencioso=False: mandados.append((ep, url_ver)) or True)
    a = {"nombre": "Frieren", "episodios_vistos": 4, "id": 1}
    assert main._telegram_episodio(a, 5, 5)
    assert not main._telegram_episodio(a, 5, 5)          # el mismo episodio no se repite
    assert main._telegram_episodio(a, 5, 6)              # sale otro: sí
    assert len(mandados) == 2 and "catalogo?search=Frieren" in mandados[0][1]


def test_ver_ahora_va_al_episodio_si_se_sabe_la_direccion(db):
    import animeav1_sync as s
    assert s.url_ver("Frieren", 5).startswith("https://animeav1.com/catalogo?search=")
    s.apuntar_slug("Frieren", "sousou-no-frieren")
    s.apuntar_slug("Otro", "../../malo")                  # nada raro
    assert s.url_ver("Frieren", 5) == "https://animeav1.com/media/sousou-no-frieren/5"
    assert "Otro" not in s._slugs()


def test_resumen_semanal_solo_el_lunes_y_una_vez(db, monkeypatch):
    import datetime

    import avisos_telegram
    import main
    enviados = []
    monkeypatch.setattr(avisos_telegram, "enviar_texto", lambda t, *a, **k: enviados.append(t) or True)
    monkeypatch.setattr(main, "_semana_en_emision", lambda *a: [(0, "Frieren", 12)])
    martes = datetime.datetime(2026, 12, 15, 10, 0).timestamp()
    lunes = datetime.datetime(2026, 12, 14, 10, 0).timestamp()
    assert not main._semana_telegram([], {}, martes)
    assert main._semana_telegram([], {}, lunes)
    assert not main._semana_telegram([], {}, lunes + 3600)
    assert len(enviados) == 1


def test_endpoints_piden_plus(db, monkeypatch):
    from fastapi.testclient import TestClient

    import main
    import plus
    monkeypatch.setattr(plus, "activo", lambda: False)
    c = TestClient(main.app, client=("127.0.0.1", 1))
    assert c.get("/api/plus/telegram").json()["conectado"] is False
    assert c.post("/api/plus/telegram/token", json={"token": TOKEN}).status_code == 402
    monkeypatch.setattr(plus, "activo", lambda: True)
    assert c.post("/api/plus/telegram/token", json={"token": "nada"}).status_code == 400
    assert c.post("/api/plus/telegram/probar").status_code == 409


def test_ordenes_del_bot(tg, db):
    """v2.18.25: /pendientes, /queveo, /buscar, /semana, /calendario y lo demás → ayuda."""
    _conectar(tg)
    tg._ordenes.update({
        "pendientes": lambda: [{"nombre": "Frieren", "id": 3, "ep": 12, "quedan": 2}],
        "queveo": lambda: [{"nombre": "Dan Da Dan", "id": 4, "ep": 9, "motivos": ["Ya salió el episodio 9"],
                            "imagen": "https://x/p.jpg", "url_ver": "https://animeav1.com/media/dandadan/9"},
                           {"nombre": "Otro", "id": 5, "ep": 1, "motivos": []}],
        "semana": lambda: [],
        "buscar": lambda q: {"nombre": "Kaiju No. 8", "anilist_id": 99, "imagen": "", "sinopsis": "Monstruos.",
                             "detalle": "En emisión · 12 eps", "en_lista": False},
        "calendario": lambda: b"BEGIN:VCALENDAR\r\nEND:VCALENDAR\r\n",
    })
    archivos = []
    tg._mandar_archivo = lambda chat, nombre, datos, texto: archivos.append((nombre, datos))

    def ultimo(orden):
        tg.llamadas.clear()
        tg.procesar({"message": {"chat": {"id": 555}, "text": orden}})
        return tg.llamadas[-1] if tg.llamadas else None
    m, p = ultimo("/pendientes")
    assert "Frieren — ep 12 · 2 eps" in p["text"] and p["reply_markup"]["inline_keyboard"][0][0]["callback_data"] == "v|3|12"
    m, p = ultimo("/queveo")
    assert m == "sendPhoto" and "Dan Da Dan" in p["caption"] and "Ya salió el episodio 9" in p["caption"]
    assert "También: Otro" in p["caption"]
    m, p = ultimo("/semana@miraru_prueba_bot")
    assert "no sale nada" in p["text"]
    m, p = ultimo("/buscar kaiju")
    assert "Kaiju No. 8" in p["text"] and p["reply_markup"]["inline_keyboard"][0][0]["callback_data"] == "a|99"
    assert ultimo("/calendario") is None and archivos[0][0] == "miraru-estrenos.ics"
    m, p = ultimo("hola")
    assert "Lo que puedo hacer" in p["text"]
    # Desde otro chat: nada de órdenes
    m, p = (tg.llamadas.clear(), tg.procesar({"message": {"chat": {"id": 1}, "text": "/pendientes"}}), tg.llamadas[-1])[2]
    assert "solo habla" in p["text"]


def test_anadir_desde_el_bot(tg, db):
    _conectar(tg)
    tg._ordenes["anadir"] = lambda aid: "Kaiju No. 8"
    tg.llamadas.clear()
    tg.procesar({"callback_query": {"id": "q", "data": "a|99", "message": {"message_id": 3, "chat": {"id": 555}}}})
    assert any(m == "editMessageReplyMarkup" for m, _ in tg.llamadas)
    assert "añadido" in next(p for m, p in tg.llamadas if m == "answerCallbackQuery")["text"]


def test_que_veo_hoy_elige_con_motivo(db):
    import time

    import que_veo
    ahora = time.time()
    hace = lambda dias: time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(ahora - dias * 86400))  # noqa: E731
    animes = [
        {"nombre": "Casi acabada", "estado_usuario": "viendo", "capitulos": "12", "episodios_vistos": 10},
        {"nombre": "Olvidada", "estado_usuario": "viendo", "capitulos": "24", "episodios_vistos": 3},
        {"nombre": "Al día", "estado_usuario": "viendo", "capitulos": "12", "episodios_vistos": 12},
        {"nombre": "Pendiente", "estado_usuario": "pendiente", "capitulos": "12", "episodios_vistos": 0},
        {"nombre": "En emisión", "estado_usuario": "viendo", "capitulos": "8+", "estado_anime": "En emisión",
         "eps_emitidos": 8, "episodios_vistos": 7},
    ]
    c = que_veo.candidatos(animes, {"Olvidada": hace(30), "En emisión": hace(1)}, ahora)
    nombres = [x["nombre"] for x in c]
    assert set(nombres) == {"Casi acabada", "Olvidada", "En emisión"}         # ni lo visto ni lo pendiente
    assert nombres[0] == "En emisión" and "Ya salió el episodio 8" in c[0]["motivos"]
    assert "Te quedan 2 para acabarla" in next(x for x in c if x["nombre"] == "Casi acabada")["motivos"]
    assert "Hace 4 semanas que no la ves" in next(x for x in c if x["nombre"] == "Olvidada")["motivos"]


def test_calendario_ics_valido():
    import calendario_ics
    ics = calendario_ics.generar([(1796900000, "Frieren; parte 2, «especial»", 12)],
                                 url_de=lambda n, e: f"https://animeav1.com/media/frieren/{e}").decode()
    assert ics.startswith("BEGIN:VCALENDAR\r\n") and ics.endswith("END:VCALENDAR\r\n")
    assert "SUMMARY:Frieren\\; parte 2\\, «especial» · ep 12" in ics.replace("\r\n ", "")
    assert all(len(linea.encode()) <= 75 for linea in ics.split("\r\n"))
    assert "DTSTART:2026" in ics and "URL:https://animeav1.com/media/frieren/12" in ics


def test_endpoint_que_veo_y_calendario(db, monkeypatch):
    from fastapi.testclient import TestClient

    import main
    monkeypatch.setattr(main, "_proximos_estrenos", lambda dias=7: [(1796900000, "Frieren", 12)])
    db.guardar_anime({"nombre": "Frieren", "estado_usuario": "viendo", "capitulos": "28", "episodios_vistos": 3})
    c = TestClient(main.app, client=("127.0.0.1", 1))
    r = c.get("/api/que-veo/hoy").json()["recomendaciones"]
    assert r[0]["nombre"] == "Frieren" and r[0]["ep"] == 4 and r[0]["url_ver"].startswith("https://animeav1.com/")
    ics = c.get("/api/calendario.ics")
    assert ics.headers["content-type"].startswith("text/calendar") and b"Frieren" in ics.content


def test_respaldo_ntfy_al_apagar(db, monkeypatch):
    """v2.18.25: con Telegram, ntfy solo programa al apagar/suspender (y Telegram no repite)."""
    import avisos_movil
    import main
    import plus
    import ventana_windows
    monkeypatch.setattr(plus, "activo", lambda: True)
    monkeypatch.setattr(main, "_telegram_activo", lambda: True)
    avisos_movil.activar()
    programados = []
    monkeypatch.setattr(main, "_programar_movil", lambda act, info, prog, now: programados.append(dict(info)) or [("Frieren", 13)])
    main._ULTIMA_INFO.clear()
    assert main._respaldo_movil() == 0                       # sin datos aún, nada
    main._ULTIMA_INFO.update({"Frieren": {"next_ep": 13, "next_at": 1}})
    assert main._respaldo_movil() == 1 and programados[-1]["Frieren"]["next_ep"] == 13
    # El gancho de Windows corre lo registrado sin colgarse (como mucho 4 s cada uno)
    hechos = []
    monkeypatch.setattr(ventana_windows, "antes_de_apagar", [lambda: hechos.append(1)])
    ventana_windows.avisar_apagado()
    assert hechos == [1]


def test_con_telegram_ntfy_no_manda_al_momento(db, monkeypatch):
    import time

    import avisos_movil
    import main
    import plus
    monkeypatch.setattr(plus, "activo", lambda: True)
    monkeypatch.setattr(main, "_telegram_activo", lambda: True)
    monkeypatch.setattr(main, "_avisos_windows", lambda: False)
    monkeypatch.setattr(main, "_en_silencio", lambda t: False)
    monkeypatch.setattr(main, "_programar_telegram", lambda *a: None)
    monkeypatch.setattr(main, "_semana_telegram", lambda *a: None)
    avisos_movil.activar()
    db.guardar_anime({"nombre": "Frieren", "episodios_vistos": 4, "notif_activa": 1, "anilist_id": 1})
    db.actualizar_anime("Frieren", {"notif_activa": 1})
    monkeypatch.setattr(main, "_fetch_ultimos_episodios", lambda act: {"Frieren": {"ultimo": 5}})
    monkeypatch.setattr(main, "_ultimo_emitido", lambda meta, now: 5)
    ntfy, tg = [], []
    monkeypatch.setattr(avisos_movil, "enviar", lambda *a, **k: ntfy.append(a) or True)
    monkeypatch.setattr(main, "_telegram_episodio", lambda a, ep, ult=0, **k: tg.append(ep) or True)
    main._comprobar_nuevos_episodios()
    assert tg == [5] and ntfy == []
    assert time.time()
