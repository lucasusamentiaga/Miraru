"""Miraru Plus (v2.18): la suscripción de pago, vendida en la Microsoft Store.

Sin servidor propio ni cuentas: la Store cobra, devuelve el dinero si hace
falta y paga los impuestos. Miraru solo le pregunta «¿este usuario tiene Plus?».

  - Instalado desde la Store (MSIX): se pregunta a la Store (Windows.Services.Store)
    si hay una licencia activa de alguno de los complementos de Plus, que se
    reconocen por su «token de oferta» (lo que se escribe al crearlos en
    Partner Center): OFERTAS.
  - Ejecutando el código fuente (quien desarrolla Miraru): Plus siempre activo,
    para poder usarlo y probarlo.
  - Instalador de GitHub (no es de la Store): no se puede comprar; la ventana
    de Plus lo explica y enlaza a la Store.

El resultado se guarda (config `plus_estado`) para no preguntar a la Store a
cada momento y para que Plus siga funcionando unos días sin internet.
"""
from __future__ import annotations

import ctypes
import json
import logging
import os
import sys
import threading
import time
import webbrowser

import database as db

log = logging.getLogger("miraru.plus")

# Tokens de oferta de los complementos en Partner Center (no cambian nunca).
OFERTAS = {"mensual": "miraru_plus_mensual", "anual": "miraru_plus_anual",
           "bienvenida": "miraru_plus_bienvenida"}
PRECIOS = {"mensual": "2,49 €/mes", "anual": "19,99 €/año", "bienvenida": "1,09 €"}

# v2.18.43: oferta de bienvenida. Las suscripciones de la Store no admiten
# rebajas, así que es otro complemento (duradero, 60 días, oculto en la Store:
# solo se compra desde Miraru). Se ofrece UNA vez por PC, durante 72 h, cuando
# acaba la prueba gratis (o una semana de regalo) sin haber pagado nunca Plus.
# No se renueva solo: una semana antes de acabar se avisa para pasar a un plan.
BIENVENIDA_DIAS = 60
OFERTA_HORAS = 72
CLAVE_OFERTA = "plus_oferta_bienvenida"
APP_STORE_ID = "9PJZK97ZG03G"
# v2.18.50: id de la Store de cada complemento (Partner Center). Se compra directamente
# por su id sin tener que buscarlo antes, y sirven para saber si ya está a la venta.
STORE_IDS = {"mensual": "9N2RDD29H823", "anual": "9PNNL8HC38L8", "bienvenida": "9P3VQS3NW0CF"}
# Planes que la Store ha confirmado que existen y se pueden comprar (la oferta de
# bienvenida no se enseña hasta que su complemento esté publicado).
CLAVE_EN_STORE = "plus_en_store"
# Si preguntar a la Store falla (sin internet), no se vuelve a intentar antes de esto.
REINTENTO = 15 * 60
_ultimo_intento = 0.0

CLAVE = "plus_estado"

# v2.18.1: mientras los complementos de Plus no estén a la venta en la Store
# (falta el perfil de cobros de la cuenta), Plus está abierto para todos: así se
# puede publicar sin dejar a nadie sin «Saltar opening» y sin poder comprarlo.
# Al abrir la venta: True, y la ventana de Plus pasa a enseñar los planes.
VENTA_ABIERTA = True        # v2.18.10: los dos complementos ya están en la Store
CADA = 6 * 3600          # se vuelve a preguntar a la Store cada 6 h
GRACIA = 7 * 86400       # sin poder preguntar (sin internet): 7 días más

# v2.18.8: tu suscripción. Donde se gestiona o cancela (la cuenta de Microsoft) y
# cuántos días antes de renovarse o terminar se avisa (en Miraru y, si tienes los
# avisos en el móvil, también allí). Sin correo: Miraru no tiene cuentas ni sabe
# tu email; el cobro y sus recibos los manda Microsoft.
GESTIONAR = "https://account.microsoft.com/services"
AVISAR_DIAS = {"mensual": 3, "anual": 7, "bienvenida": 7}
CLAVE_RECORDADO = "plus_recordado"          # caducidad ya avisada en Miraru
CLAVE_RECORDADO_MOVIL = "plus_recordado_movil"

# v2.18.10: prueba gratis de 7 días. Los complementos de la Store no pueden
# cambiar a «con prueba» una vez publicados, así que la da Miraru: empieza la
# primera vez que Miraru ve la venta abierta (también para quien venía del
# Plus gratis de lanzamiento, que así no lo pierde de golpe). Una vez por PC.
CLAVE_PRUEBA = "plus_prueba"
PRUEBA_DIAS = 7

# Lo que trae Plus (la ventana de Plus y la ficha lo enseñan así).
VENTAJAS = [
    {"id": "saltar", "icono": "⏭️", "titulo": "Saltar opening y siguiente automático",
     "texto": "En AnimeAV1, la extensión salta el opening y, al empezar el ending, marca el episodio y pasa al siguiente."},
    {"id": "sync", "icono": "🔄", "titulo": "Tu lista sincronizada entre PCs",
     "texto": "Lo que ves en un PC aparece en los demás, usando la misma carpeta de tu nube que la copia de seguridad."},
    {"id": "movil", "icono": "📲", "titulo": "Avisos en el móvil",
     "texto": "Cuando sale un episodio de lo que sigues, te llega al móvil con su portada y un botón para marcarlo como visto, aunque no estés en casa."},
    {"id": "stats", "icono": "📊", "titulo": "Estadísticas avanzadas",
     "texto": "A qué horas y qué días ves más anime, tu ritmo, cuánto te falta de lo que estás viendo y más."},
    {"id": "wrapped", "icono": "✨", "titulo": "«Mi año en anime» premium",
     "texto": "Más tarjetas en tu resumen del año: tu hora favorita, tu día de la semana y tu mes más fuerte."},
    {"id": "temas", "icono": "🎨", "titulo": "Temas exclusivos",
     "texto": "Colores que solo tiene Plus para darle a Miraru tu estilo. La extensión del navegador se viste igual que Miraru."},
]

_lock = threading.Lock()


# ── ¿Dónde se está ejecutando? ───────────────────────────────────────────────
def empaquetado() -> bool:
    """¿Es la versión de la Store (MSIX, con identidad de paquete)?"""
    if os.name != "nt":
        return False
    try:
        n = ctypes.c_uint32(0)
        r = ctypes.windll.kernel32.GetCurrentPackageFullName(ctypes.byref(n), None)
        return r != 15700          # APPMODEL_ERROR_NO_PACKAGE
    except Exception:  # noqa: BLE001
        return False


def venta_abierta() -> bool:
    """¿Se puede comprar Plus? MIRARU_VENTA=1 la abre para probar en desarrollo."""
    return VENTA_ABIERTA or os.environ.get("MIRARU_VENTA") == "1"


def desde_codigo() -> bool:
    """Ejecutando el código fuente (no el .exe compilado): quien desarrolla."""
    if os.environ.get("MIRARU_PLUS") == "0":
        return False                # para probar cómo lo ve alguien sin Plus
    return not getattr(sys, "frozen", False)


def _leer() -> dict:
    try:
        d = json.loads(db.get_config(CLAVE) or "{}")
        return d if isinstance(d, dict) else {}
    except ValueError:
        return {}


def _guardar(d: dict) -> None:
    db.set_config(CLAVE, json.dumps(d, ensure_ascii=False))


# ── Estado ───────────────────────────────────────────────────────────────────
def activo() -> bool:
    return estado()["plus"]


def estado(refrescar_si_toca: bool = True) -> dict:
    """{plus, fuente, plan, caduca, se_puede_comprar, precios, ventajas}."""
    abierta = venta_abierta()
    base = {"precios": precios(), "ventajas": VENTAJAS, "se_puede_comprar": empaquetado() and abierta,
            "venta_abierta": abierta, "gestionar": GESTIONAR, "recordatorio": None,
            "comprobado": 0, "termino": None}
    if os.environ.get("MIRARU_PLUS") == "1" or desde_codigo():
        return {**base, "plus": True, "fuente": "desarrollo", "plan": "", "caduca": 0}
    if not abierta and os.environ.get("MIRARU_PLUS") != "0":
        return {**base, "plus": True, "fuente": "lanzamiento", "plan": "", "caduca": 0}
    d = _leer()
    ahora = time.time()
    if (refrescar_si_toca and empaquetado() and ahora - float(d.get("comprobado", 0) or 0) > CADA
            and ahora - _ultimo_intento > REINTENTO):
        _lanzar_refresco(ahora)
    plus = bool(d.get("plus"))
    if plus:
        caduca = float(d.get("caduca", 0) or 0)
        # (se comprueba abajo)
        # Sin noticias de la Store durante más de la gracia: se apaga hasta poder comprobarlo.
        if caduca and ahora > caduca + GRACIA:
            plus = False
        if ahora - float(d.get("comprobado", 0) or 0) > CADA + GRACIA:
            plus = False
    caduca = float(d.get("caduca", 0) or 0)
    plan = d.get("plan", "")
    if not plus:
        pr = prueba(d, ahora)
        if pr and pr["activa"]:
            return {**base, "plus": True, "fuente": "prueba", "plan": "", "caduca": pr["fin"],
                    "prueba": pr, "comprobado": float(d.get("comprobado", 0) or 0)}
        if pr:
            base["prueba"] = pr
        # v2.18.40: una semana de regalo (cumpleaños, apoyar en Instagram)
        try:
            import regalos
            rg = regalos.activo(ahora)
        except Exception:  # noqa: BLE001
            rg = None
        if rg:
            return {**base, "plus": True, "fuente": "regalo", "plan": "", "caduca": float(rg["fin"]),
                    "regalo": rg, "comprobado": float(d.get("comprobado", 0) or 0)}
        if pr and not pr["activa"]:
            base["oferta"] = oferta(ahora)
    # Si ya no tienes Plus pero lo tuviste: cuándo terminó y qué plan era (para ofrecer volver).
    termino = d.get("termino") if not plus else None
    if not plus and not termino and d.get("plus") and caduca:
        termino = {"plan": plan, "fecha": caduca}
    return {**base, "plus": plus, "fuente": d.get("fuente", ""), "plan": plan, "caduca": caduca,
            "comprobado": float(d.get("comprobado", 0) or 0), "termino": termino,
            "recordatorio": recordatorio(plus, plan, caduca, ahora)}


def _lanzar_refresco(ahora: float) -> None:
    """Un solo intento cada REINTENTO: sin internet, cada llamada a estado() lanzaba
    antes un hilo nuevo que volvía a preguntar a la Store."""
    global _ultimo_intento
    with _lock_intento:
        if ahora - _ultimo_intento <= REINTENTO:
            return
        _ultimo_intento = ahora
    threading.Thread(target=refrescar, daemon=True, name="plus-store").start()


_lock_intento = threading.Lock()


# ── Prueba gratis ────────────────────────────────────────────────────────────
def prueba(d: dict | None = None, ahora: float | None = None) -> dict | None:
    """{activa, fin, dias} o None si no le toca (ya tuvo Plus de pago, o se
    está probando cómo lo ve alguien sin Plus)."""
    if os.environ.get("MIRARU_PLUS") == "0" and os.environ.get("MIRARU_PRUEBA") != "1":
        return None
    d = d if d is not None else _leer()
    if d.get("termino"):
        return None
    ahora = ahora or time.time()
    try:
        inicio = float(db.get_config(CLAVE_PRUEBA) or 0)
    except ValueError:
        inicio = 0.0
    if not inicio:
        inicio = ahora
        db.set_config(CLAVE_PRUEBA, str(int(inicio)))
    fin = inicio + PRUEBA_DIAS * 86400
    return {"activa": ahora < fin, "fin": fin, "dias": max(0, int(-(-(fin - ahora) // 86400)))}


# ── Precios en la moneda de cada país ───────────────────────────────────────
# v2.18.44: la Store cobra en la moneda del país (2,49 € pasa a ser p. ej. $2.99
# o R$ 12,90). Al preguntar a la Store se guarda su precio formateado y la
# ventana de Plus enseña ese; sin él (sin Store o sin red), el de España.
CLAVE_PRECIOS = "plus_precios_locales"
_SUFIJO = {"mensual": "/mes", "anual": "/año", "bienvenida": ""}


def precios() -> dict:
    try:
        loc = json.loads(db.get_config(CLAVE_PRECIOS) or "{}") or {}
    except (ValueError, TypeError):
        loc = {}
    out = dict(PRECIOS)
    for plan, txt in loc.items():
        if plan in out and isinstance(txt, str) and txt.strip():
            out[plan] = txt.strip() + _SUFIJO.get(plan, "")
    out["local"] = bool(loc)
    out["eur"] = all("€" in v for k, v in out.items() if k in PRECIOS)
    return out


def _guardar_precios_store() -> None:
    """Pide a la Store el precio de cada complemento en la moneda del usuario y
    apunta qué planes están de verdad a la venta (CLAVE_EN_STORE)."""
    ctx = _contexto()
    tokens = {v: k for k, v in OFERTAS.items()}
    ids = {v: k for k, v in STORE_IDS.items()}
    loc, vistos = {}, set()

    def _leer_productos(r):
        for sid, prod in (getattr(r, "products", None) or {}).items():
            plan = tokens.get(getattr(prod, "in_app_offer_token", "") or "") or ids.get(sid)
            if not plan:
                continue
            vistos.add(plan)
            precio = getattr(getattr(prod, "price", None), "formatted_price", "") or ""
            if precio:
                loc[plan] = precio

    _leer_productos(_esperar(ctx.get_associated_store_products_async(["Durable"])))
    faltan = [STORE_IDS[p] for p in OFERTAS if p not in vistos]
    if faltan and hasattr(ctx, "get_store_products_async"):
        # Los complementos ocultos («solo desde la app») se buscan también por su id.
        try:
            _leer_productos(_esperar(ctx.get_store_products_async(["Durable"], faltan)))
        except Exception as e:  # noqa: BLE001
            log.info("Plus: complementos por id: %s", e)
    if loc:
        db.set_config(CLAVE_PRECIOS, json.dumps(loc, ensure_ascii=False))
    db.set_config(CLAVE_EN_STORE, json.dumps(sorted(vistos)))


def a_la_venta(plan: str) -> bool:
    """¿La Store ha confirmado que este complemento existe y se puede comprar?"""
    if os.environ.get("MIRARU_OFERTA") == "1":
        return True
    try:
        return plan in (json.loads(db.get_config(CLAVE_EN_STORE) or "[]") or [])
    except (ValueError, TypeError):
        return False


# ── Oferta de bienvenida (60 días) ───────────────────────────────────────────
def _oferta_leer() -> dict:
    try:
        return json.loads(db.get_config(CLAVE_OFERTA) or "{}") or {}
    except (ValueError, TypeError):
        return {}


def oferta(ahora: float | None = None) -> dict | None:
    """{plan, precio, dias, fin, horas} mientras dure la ventana de la oferta, o None.
    Quien llama ya ha comprobado que no hay Plus, que la prueba terminó y que no
    hay un regalo activo. La ventana empieza la primera vez que se ofrece."""
    if not venta_abierta() or not (empaquetado() or os.environ.get("MIRARU_OFERTA") == "1"):
        return None     # sin Store no se puede comprar: no se gasta la ventana
    if not a_la_venta("bienvenida"):
        return None     # v2.18.50: el complemento aún no está publicado: tampoco se gasta
    ahora = ahora or time.time()
    o = _oferta_leer()
    if o.get("usada"):
        return None
    inicio = float(o.get("inicio") or 0)
    if not inicio:
        inicio = ahora
        db.set_config(CLAVE_OFERTA, json.dumps({**o, "inicio": int(inicio)}))
    fin = inicio + OFERTA_HORAS * 3600
    if ahora >= fin:
        return None
    return {"plan": "bienvenida", "precio": precios()["bienvenida"], "dias": BIENVENIDA_DIAS,
            "fin": fin, "horas": max(1, int(-(-(fin - ahora) // 3600)))}


def oferta_usada() -> None:
    db.set_config(CLAVE_OFERTA, json.dumps({**_oferta_leer(), "usada": int(time.time())}))


# ── Recordatorio antes de renovarse o terminar ───────────────────────────────
def _dias_para(caduca: float, ahora: float) -> float:
    return (caduca - ahora) / 86400


def recordatorio(plus: bool, plan: str, caduca: float, ahora: float | None = None,
                 clave: str = CLAVE_RECORDADO) -> dict | None:
    """{dias, fecha, plan} si toca avisar (y no se avisó ya de esta fecha)."""
    if not plus or not caduca:
        return None
    ahora = ahora or time.time()
    dias = _dias_para(caduca, ahora)
    if not (0 < dias <= AVISAR_DIAS.get(plan, 3)):
        return None
    if (db.get_config(clave) or "") == str(int(caduca)):
        return None
    return {"dias": max(1, int(-(-dias // 1))), "fecha": caduca, "plan": plan}


def recordatorio_visto() -> None:
    d = _leer()
    if d.get("caduca"):
        db.set_config(CLAVE_RECORDADO, str(int(float(d["caduca"]))))


def _avisar_movil(plan: str, caduca: float) -> None:
    """Con los avisos en el móvil activados, el recordatorio llega también allí (una vez)."""
    r = recordatorio(True, plan, caduca, clave=CLAVE_RECORDADO_MOVIL)
    if not r:
        return
    try:
        import datetime

        import avisos_movil
        fecha = datetime.datetime.fromtimestamp(caduca).strftime("%d/%m/%Y")
        if plan == "bienvenida":
            titulo = "Tus 60 días de Miraru Plus terminan pronto"
            txt = (f"Tus 60 días de Plus terminan el {fecha}. No se renuevan solos: "
                   "si quieres seguir, elige el plan mensual o el anual en Miraru.")
            clic = ""
        else:
            titulo = "Miraru Plus se renueva pronto"
            txt = (f"Tu Miraru Plus ({'anual' if plan == 'anual' else 'mensual'}) se renueva o termina el {fecha}. "
                   "Si no quieres renovarlo, cancélalo antes en tu cuenta de Microsoft.")
            clic = GESTIONAR
        if avisos_movil.enviar(titulo, txt, etiquetas="sparkles", clic=clic):
            db.set_config(CLAVE_RECORDADO_MOVIL, str(int(caduca)))
    except Exception as e:  # noqa: BLE001
        log.warning("Plus: recordatorio en el móvil: %s", e)


def refrescar() -> dict:
    """Pregunta a la Store. Nunca lanza: si falla, se queda lo que había."""
    if not empaquetado():
        return estado(refrescar_si_toca=False)
    with _lock:
        try:
            plus, plan, caduca = _licencia_store()
        except Exception as e:  # noqa: BLE001
            log.warning("Plus: no se pudo preguntar a la Store: %s", e)
            return estado(refrescar_si_toca=False)
        antes = _leer()
        nuevo = {"plus": plus, "plan": plan, "caduca": caduca, "fuente": "store", "comprobado": time.time()}
        if not plus:
            # Se acabó (o nunca lo tuvo): se recuerda cuándo terminó para ofrecer volver.
            if antes.get("plus") and antes.get("plan"):
                nuevo["termino"] = {"plan": antes["plan"], "fecha": float(antes.get("caduca") or time.time())}
            elif antes.get("termino"):
                nuevo["termino"] = antes["termino"]
        _guardar(nuevo)
        try:
            _guardar_precios_store()
        except Exception as e:  # noqa: BLE001
            log.info("Plus: precios de la Store: %s", e)
    if plus and plan == "bienvenida" and not _oferta_leer().get("usada"):
        oferta_usada()
    if plus and caduca:
        _avisar_movil(plan, caduca)
    return estado(refrescar_si_toca=False)


def _contexto():
    from winrt.windows.services.store import StoreContext
    ctx = StoreContext.get_default()
    # Las apps de escritorio tienen que decirle a la Store su ventana (para los diálogos).
    try:
        import ventana_windows
        hwnd = ventana_windows.hwnd_principal()
        if hwnd:
            from winrt._winrt import initialize_with_window  # type: ignore[import-not-found]
            initialize_with_window(ctx, hwnd)
    except Exception:  # noqa: BLE001
        pass
    return ctx


def _esperar(op):
    """Las llamadas de la Store son asíncronas (IAsyncOperation): aquí se espera."""
    import asyncio

    async def _f():
        return await op
    return asyncio.run(_f())


def _licencia_store() -> tuple[bool, str, float]:
    ctx = _contexto()
    lic = _esperar(ctx.get_app_license_async())
    tokens = {v: k for k, v in OFERTAS.items()}
    for _sid, al in (lic.add_on_licenses or {}).items():
        tok = getattr(al, "in_app_offer_token", "") or ""
        if tok in tokens and getattr(al, "is_active", False):
            caduca = 0.0
            try:
                caduca = al.expiration_date.timestamp()
            except Exception:  # noqa: BLE001
                pass
            return True, tokens[tok], caduca
    return False, "", 0.0


def _store_id(plan: str) -> str:
    """El id de la Store (9XXXXXXX) del complemento."""
    return STORE_IDS.get(plan, "")


# StorePurchaseStatus de Windows: 0 comprado, 1 ya lo tenías, 2 no comprado (cancelado
# por el usuario), 3 error de red, 4 error del servidor de la Store.
_CANCELADO = 2


def _activar_tras_pagar() -> dict:
    """Tras pagar, la licencia a veces tarda unos segundos en aparecer: se pregunta
    unas cuantas veces antes de rendirse (y el siguiente refresco lo recogerá)."""
    est = refrescar()
    for _ in range(4):
        if est.get("plus") and est.get("fuente") == "store":
            break
        time.sleep(3)
        est = refrescar()
    return est


def comprar(plan: str) -> dict:
    """Abre la compra de Plus. Primero con la ventana de compra de la Store
    dentro de Miraru; si no se puede, la página del complemento en la app de la
    Store; y si no es la versión de la Store, la página de Miraru en la Store."""
    if plan not in OFERTAS:
        return {"ok": False, "motivo": "plan desconocido"}
    if plan == "bienvenida" and not estado(refrescar_si_toca=False).get("oferta"):
        return {"ok": False, "motivo": "oferta terminada"}
    if not empaquetado():
        webbrowser.open(f"https://apps.microsoft.com/detail/{APP_STORE_ID}")
        return {"ok": True, "modo": "web"}
    sid = _store_id(plan)
    fallo = ""
    for por_token in (True, False):
        try:
            ctx = _contexto()
            if por_token:
                # Windows recientes: se compra directamente por el token de la oferta.
                if not hasattr(ctx, "request_purchase_by_in_app_offer_token_async"):
                    continue
                op = ctx.request_purchase_by_in_app_offer_token_async(OFERTAS[plan])
            else:
                if not sid:
                    break
                op = ctx.request_purchase_async(sid)
            res = _esperar(op)
            st = int(getattr(res, "status", 9))
            if st in (0, 1):
                # 0 = comprado, 1 = ya lo tenías
                if plan == "bienvenida":
                    oferta_usada()
                est = _activar_tras_pagar()
                log.info("Plus: compra %s (%s) → plus=%s", plan, st, est.get("plus"))
                return {"ok": True, "modo": "store", "comprado": True, "estado": est}
            if st == _CANCELADO:
                return {"ok": False, "modo": "store", "motivo": "cancelado"}
            # Error de red o de la Store: no se ha cobrado; se prueba la otra vía.
            fallo = f"estado {st} {getattr(res, 'extended_error', '')}"
            log.warning("Plus: compra (%s) sin terminar: %s", "token" if por_token else "id", fallo)
        except Exception as e:  # noqa: BLE001
            fallo = str(e)
            log.warning("Plus: compra dentro de la app (%s): %s", "token" if por_token else "id", e)
    try:
        os.startfile(f"ms-windows-store://pdp/?productid={sid or APP_STORE_ID}")  # type: ignore[attr-defined]
        return {"ok": True, "modo": "pdp"}
    except Exception:  # noqa: BLE001
        webbrowser.open(f"https://apps.microsoft.com/detail/{APP_STORE_ID}")
        return {"ok": True, "modo": "web"}
