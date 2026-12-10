"""Avisos en Telegram (Miraru Plus, v2.18.24).

Los avisos del móvil iban por ntfy: un icono pequeño, una línea de texto y, al
tocar, una búsqueda en AnimeAV1. En Telegram cada episodio llega como un
mensaje de tu propio bot:

- la portada del anime en grande, el nombre en negrita, el episodio y cuánto
  llevas de la temporada;
- botón «✅ Marcar ep N visto»: lo marca en Miraru (desde fuera de casa también:
  Miraru lee la respuesta del bot al conectarse, sin abrir puertos);
- botón «▶️ Ver ahora»: el episodio en AnimeAV1 (o su búsqueda, si aún no se sabe).

El bot es tuyo: lo creas en un minuto con @BotFather y pegas su token. Miraru
habla con Telegram por la API oficial (https://api.telegram.org) preguntando
cada poco (getUpdates): no hace falta servidor ni abrir nada en el router. Solo
acepta órdenes del chat que se conectó con el código de un solo uso.

Lo que viaja: el nombre del anime, el episodio y la portada pública. Nada más.
Limitación: Telegram no deja programar mensajes de un bot, así que (al revés
que ntfy) solo avisa con Miraru abierto; al encender el PC manda lo pendiente.
"""
from __future__ import annotations

import html
import json
import logging
import re
import secrets
import threading
import time
from collections.abc import Callable
from typing import Optional

import requests

import database as db

log = logging.getLogger("miraru.telegram")

API = "https://api.telegram.org"
CLAVE = "avisos_telegram"
_RE_TOKEN = re.compile(r"^\d{5,15}:[A-Za-z0-9_-]{30,60}$")
_lock = threading.Lock()
_hilo: dict = {"t": None, "parar": threading.Event(), "despertar": threading.Event()}
_marcar: dict = {"f": None}
_sesion = requests.Session()

TEXTOS = {
    "es": {"ep": "Episodio {n} ya disponible", "quedan": "Te quedan {n} por ver (hasta el {u})",
           "llevas": "Llevas {v} de {t}", "marcar": "✅ Marcar ep {n} visto", "ver": "▶️ Ver ahora",
           "visto": "✅ Visto", "hecho": "✓ Episodio {n} marcado como visto", "ya": "Ya lo tenías marcado",
           "otro": "Vas por el episodio {v}: márcalo en Miraru", "mal": "No se pudo marcar: {e}",
           "hola": "✨ <b>¡Conectado!</b>\nAquí te avisaré de cada episodio nuevo de lo que sigues. "
                   "Desde cada aviso podrás marcarlo como visto o ir a verlo.",
           "privado": "Este bot es de Miraru y solo habla con quien lo conectó.",
           "semana": "📅 <b>Tu semana en anime</b>", "dias": ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"],
           "corta": "Avisos de Miraru: los episodios nuevos de lo que sigues.",
           "larga": "Tu bot de avisos de Miraru. Pulsa Iniciar desde el enlace que te da Miraru para conectarlo."},
    "en": {"ep": "Episode {n} is out", "quedan": "{n} left to watch (up to {u})",
           "llevas": "You've watched {v} of {t}", "marcar": "✅ Mark ep {n} watched", "ver": "▶️ Watch now",
           "visto": "✅ Watched", "hecho": "✓ Episode {n} marked as watched", "ya": "It was already marked",
           "otro": "You're on episode {v}: mark it in Miraru", "mal": "Couldn't mark it: {e}",
           "hola": "✨ <b>Connected!</b>\nI'll tell you here about every new episode of what you follow. "
                   "From each alert you can mark it as watched or go watch it.",
           "privado": "This Miraru bot only talks to whoever connected it.",
           "semana": "📅 <b>Your anime week</b>", "dias": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
           "corta": "Miraru alerts: new episodes of what you follow.",
           "larga": "Your Miraru alerts bot. Press Start from the link Miraru gives you to connect it."},
    "fr": {"ep": "Épisode {n} disponible", "quedan": "{n} à voir (jusqu’au {u})",
           "llevas": "Tu en as vu {v} sur {t}", "marcar": "✅ Marquer l’ép. {n} vu", "ver": "▶️ Regarder",
           "visto": "✅ Vu", "hecho": "✓ Épisode {n} marqué comme vu", "ya": "Il était déjà marqué",
           "otro": "Tu en es à l’épisode {v} : marque-le dans Miraru", "mal": "Impossible de le marquer : {e}",
           "hola": "✨ <b>Connecté !</b>\nJe te préviendrai ici de chaque nouvel épisode de ce que tu suis.",
           "privado": "Ce bot Miraru ne parle qu’à la personne qui l’a connecté.",
           "semana": "📅 <b>Ta semaine anime</b>", "dias": ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche"],
           "corta": "Alertes Miraru : les nouveaux épisodes de ce que tu suis.",
           "larga": "Ton bot d’alertes Miraru. Appuie sur Démarrer depuis le lien donné par Miraru."},
    "de": {"ep": "Folge {n} ist da", "quedan": "Noch {n} offen (bis Folge {u})",
           "llevas": "{v} von {t} gesehen", "marcar": "✅ Folge {n} gesehen", "ver": "▶️ Jetzt ansehen",
           "visto": "✅ Gesehen", "hecho": "✓ Folge {n} als gesehen markiert", "ya": "War schon markiert",
           "otro": "Du bist bei Folge {v}: markiere sie in Miraru", "mal": "Konnte nicht markiert werden: {e}",
           "hola": "✨ <b>Verbunden!</b>\nHier sage ich dir Bescheid, wenn eine neue Folge erscheint.",
           "privado": "Dieser Miraru-Bot spricht nur mit der Person, die ihn verbunden hat.",
           "semana": "📅 <b>Deine Anime-Woche</b>", "dias": ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"],
           "corta": "Miraru-Hinweise: neue Folgen von dem, was du schaust.",
           "larga": "Dein Miraru-Hinweisbot. Tippe in dem Link von Miraru auf Starten."},
}


def _t() -> dict:
    try:
        return TEXTOS.get((db.get_config("lang") or "es")[:2], TEXTOS["es"])
    except Exception:  # noqa: BLE001
        return TEXTOS["es"]


# ── Configuración ───────────────────────────────────────────────────────────
def _leer() -> dict:
    try:
        d = json.loads(db.get_config(CLAVE) or "{}")
        return d if isinstance(d, dict) else {}
    except ValueError:
        return {}


def _guardar(d: dict) -> None:
    db.set_config(CLAVE, json.dumps(d, ensure_ascii=False))


def estado() -> dict:
    d = _leer()
    bot = d.get("bot") or ""
    conectado = bool(d.get("token") and d.get("chat"))
    return {"activo": bool(conectado and d.get("activo", True)), "conectado": conectado,
            "tiene_token": bool(d.get("token")), "bot": bot, "nombre": d.get("nombre_bot") or "",
            "enlace": f"https://t.me/{bot}?start={d.get('codigo')}" if bot and d.get("codigo") and not conectado else "",
            "error": d.get("error") or ""}


def activo() -> bool:
    return estado()["activo"]


def _api(token: str, metodo: str, _espera: float = 15, **params) -> dict:
    """Llamada a la API de bots. Devuelve `result` o lanza RuntimeError con la descripción."""
    r = _sesion.post(f"{API}/bot{token}/{metodo}", json=params, timeout=_espera)
    try:
        datos = r.json()
    except ValueError:
        datos = {}
    if not datos.get("ok"):
        raise RuntimeError(f"{r.status_code}: {datos.get('description') or 'sin respuesta'}")
    return datos.get("result")


def configurar(token: str) -> dict:
    """Comprueba el token (getMe), lo guarda con un código de un solo uso y
    arranca la escucha. Devuelve estado() con el enlace para pulsar «Iniciar»."""
    token = (token or "").strip()
    if not _RE_TOKEN.match(token):
        raise ValueError("Eso no parece un token de BotFather (es como 123456789:AAH…)")
    try:
        yo = _api(token, "getMe")
    except RuntimeError as e:
        raise ValueError("Telegram no reconoce ese token. Cópialo otra vez de @BotFather.") from e
    except requests.RequestException as e:
        raise ConnectionError("No se pudo hablar con Telegram. ¿Hay internet?") from e
    t = _t()
    for metodo, campo, texto in (("setMyShortDescription", "short_description", t["corta"]),
                                 ("setMyDescription", "description", t["larga"])):
        try:
            _api(token, metodo, **{campo: texto})
        except Exception:  # noqa: BLE001 — opcional
            pass
    _guardar({"token": token, "bot": yo.get("username") or "", "nombre_bot": yo.get("first_name") or "",
              "codigo": secrets.token_urlsafe(9).replace("-", "x").replace("_", "y"), "chat": 0,
              "activo": True, "offset": 0})
    iniciar()
    _hilo["despertar"].set()
    return estado()


def desconectar() -> dict:
    _guardar({})
    _hilo["despertar"].set()
    return estado()


# ── Enviar ──────────────────────────────────────────────────────────────────
def _registrar(titulo: str, texto: str, ok: bool) -> None:
    try:
        import avisos_movil
        avisos_movil.registrar("telegram", titulo, texto, ok)
    except Exception:  # noqa: BLE001
        pass


def _barra(v: int, total: int) -> str:
    if total <= 0:
        return ""
    llenos = max(0, min(10, round(10 * v / total)))
    return "▰" * llenos + "▱" * (10 - llenos)


def texto_episodio(nombre: str, ep: int, vistos: int, total: int = 0, ultimo: int = 0) -> str:
    t = _t()
    partes = [f"<b>{html.escape(nombre)}</b>", "📺 " + t["ep"].format(n=ep)]
    quedan = (ultimo or ep) - vistos
    if quedan > 1:
        partes.append(t["quedan"].format(n=quedan, u=ultimo or ep))
    if total > 0:
        partes.append(f"<code>{_barra(vistos, total)}</code> " + html.escape(t["llevas"].format(v=vistos, t=total)))
    return "\n".join(partes)


def teclado(anime_id: int, ep: int, url_ver: str, marcar: bool = True) -> dict:
    t = _t()
    fila = []
    if marcar and anime_id:
        fila.append({"text": t["marcar"].format(n=ep), "callback_data": f"v|{int(anime_id)}|{int(ep)}"})
    if url_ver.startswith("https://"):
        fila.append({"text": t["ver"], "url": url_ver})
    return {"inline_keyboard": [fila]} if fila else {}


def enviar_episodio(anime: dict, ep: int, url_ver: str = "", ultimo: int = 0, silencioso: bool = False) -> bool:
    """Un episodio nuevo con portada y botones. Nunca lanza."""
    d = _leer()
    if not (d.get("token") and d.get("chat") and d.get("activo", True)):
        return False
    nombre = anime.get("nombre") or ""
    try:
        m = re.match(r"(\d+)", str(anime.get("capitulos") or ""))
        total = int(m.group(1)) if m else 0
    except ValueError:
        total = 0
    texto = texto_episodio(nombre, ep, int(anime.get("episodios_vistos") or 0), total, ultimo)
    comun = {"chat_id": d["chat"], "parse_mode": "HTML", "disable_notification": bool(silencioso)}
    botones = teclado(int(anime.get("id") or 0), ep, url_ver)
    if botones:                     # Telegram rechaza un teclado vacío
        comun["reply_markup"] = botones
    ok = False
    foto = anime.get("imagen") or ""
    try:
        if foto.startswith("https://"):
            try:
                _api(d["token"], "sendPhoto", photo=foto, caption=texto, **comun)
                ok = True
            except RuntimeError as e:          # portada que Telegram no puede bajar: sin ella
                log.info("Telegram: sin portada (%s)", e)
        if not ok:
            _api(d["token"], "sendMessage", text=texto, link_preview_options={"is_disabled": True}, **comun)
            ok = True
    except Exception as e:  # noqa: BLE001
        log.warning("Telegram: %s", e)
    _registrar(nombre, f"Episodio {ep}", ok)
    return ok


def enviar_texto(texto_html: str, titulo_registro: str = "Miraru", silencioso: bool = False) -> bool:
    d = _leer()
    if not (d.get("token") and d.get("chat")):
        return False
    try:
        _api(d["token"], "sendMessage", chat_id=d["chat"], text=texto_html, parse_mode="HTML",
             disable_notification=bool(silencioso), link_preview_options={"is_disabled": True})
        ok = True
    except Exception as e:  # noqa: BLE001
        log.warning("Telegram: %s", e)
        ok = False
    _registrar(titulo_registro, re.sub(r"<[^>]+>", "", texto_html)[:120], ok)
    return ok


def texto_semana(salen: list[tuple[float, str, int]]) -> str:
    """[(cuando, nombre, ep)] → el resumen del lunes, por días."""
    import datetime
    t = _t()
    por_dia: dict[int, list[str]] = {}
    for at, nombre, ep in sorted(salen):
        por_dia.setdefault(datetime.datetime.fromtimestamp(at).weekday(), []).append(
            f"• {html.escape(nombre)} · ep {ep}")
    bloques = [t["semana"]]
    for dia, lineas in sorted(por_dia.items()):
        bloques.append(f"<b>{t['dias'][dia]}</b>\n" + "\n".join(lineas))
    return "\n\n".join(bloques)


# ── Escuchar (botones y conexión) ───────────────────────────────────────────
def procesar(u: dict) -> None:
    """Una actualización de Telegram (mensaje o pulsación de botón)."""
    d = _leer()
    token = d.get("token")
    if not token:
        return
    t = _t()
    msg = u.get("message") or {}
    if msg:
        chat = (msg.get("chat") or {}).get("id")
        texto = (msg.get("text") or "").strip()
        if texto.startswith("/start"):
            codigo = texto[6:].strip()
            if d.get("codigo") and codigo == d["codigo"] and not d.get("chat"):
                d.update(chat=chat, codigo="")
                _guardar(d)
                _api(token, "sendMessage", chat_id=chat, text=t["hola"], parse_mode="HTML")
            elif chat == d.get("chat"):
                _api(token, "sendMessage", chat_id=chat, text=t["hola"], parse_mode="HTML")
            elif chat:
                _api(token, "sendMessage", chat_id=chat, text=t["privado"])
        return
    cb = u.get("callback_query") or {}
    if not cb:
        return
    chat = ((cb.get("message") or {}).get("chat") or {}).get("id")
    if not d.get("chat") or chat != d.get("chat"):
        _api(token, "answerCallbackQuery", callback_query_id=cb.get("id"), text=t["privado"])
        return
    partes = str(cb.get("data") or "").split("|")
    if len(partes) != 3 or partes[0] != "v":
        _api(token, "answerCallbackQuery", callback_query_id=cb.get("id"))
        return
    try:
        aid, ep = int(partes[1]), int(partes[2])
    except ValueError:
        return
    anime = next((a for a in db.listar_animes() if int(a.get("id") or 0) == aid), None)
    res: dict = {"ok": False, "detalle": "no está en tu lista"} if not anime else \
        ((_marcar["f"] or (lambda n, e: {"ok": False, "detalle": "Miraru no está listo"}))(anime["nombre"], ep))
    if res.get("ya"):
        aviso = t["ya"]
    elif res.get("ok"):
        aviso = t["hecho"].format(n=ep)
    elif "episodios_vistos" in res:
        aviso = t["otro"].format(v=res["episodios_vistos"])
    else:
        aviso = t["mal"].format(e=res.get("detalle") or "?")
    _api(token, "answerCallbackQuery", callback_query_id=cb.get("id"), text=aviso[:190])
    if res.get("ok") or res.get("ya"):
        # El botón de marcar se va; queda «✅ Visto» (sin acción) y «Ver ahora».
        viejo = ((cb.get("message") or {}).get("reply_markup") or {}).get("inline_keyboard") or [[]]
        fila = [{"text": t["visto"], "callback_data": "x"}] + [b for b in viejo[0] if b.get("url")]
        try:
            _api(token, "editMessageReplyMarkup", chat_id=chat, message_id=(cb.get("message") or {}).get("message_id"),
                 reply_markup={"inline_keyboard": [fila]})
        except Exception:  # noqa: BLE001
            pass


def _bucle() -> None:
    espera = 2.0
    while not _hilo["parar"].is_set():
        d = _leer()
        if not d.get("token"):
            _hilo["despertar"].wait(60)
            _hilo["despertar"].clear()
            continue
        try:
            ups = _api(d["token"], "getUpdates", _espera=70, timeout=50, offset=int(d.get("offset") or 0),
                       allowed_updates=["message", "callback_query"])
            espera = 2.0
        except RuntimeError as e:
            if str(e).startswith("401"):
                d["error"] = "El token ya no vale: vuelve a conectarlo."
                d["token"] = ""
                _guardar(d)
            log.info("Telegram: %s", e)
            time.sleep(min(60, espera))
            espera *= 2
            continue
        except Exception as e:  # noqa: BLE001 — sin internet: reintentar con calma
            log.info("Telegram (red): %s", e)
            time.sleep(min(60, espera))
            espera *= 2
            continue
        for u in ups or []:
            try:
                procesar(u)
            except Exception as e:  # noqa: BLE001
                log.warning("Telegram (actualización): %s", e)
            d2 = _leer()
            if d2.get("token") == d["token"]:
                d2["offset"] = int(u.get("update_id") or 0) + 1
                _guardar(d2)


def iniciar(marcar: Optional[Callable[[str, int], dict]] = None) -> None:
    """Arranca la escucha (una sola vez). `marcar(nombre, ep)` → dict como /api/toast/accion."""
    if marcar is not None:
        _marcar["f"] = marcar
    with _lock:
        if _hilo["t"] and _hilo["t"].is_alive():
            return
        _hilo["parar"].clear()
        _hilo["t"] = threading.Thread(target=_bucle, daemon=True, name="miraru-telegram")
        _hilo["t"].start()
