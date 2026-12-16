"""«Continuar viendo» en la lista de accesos de Windows (v2.18.10).

Clic derecho en Miraru (barra de tareas o Inicio) → los últimos animes que
estás viendo, con el episodio que toca. Al pulsar uno se abre su ficha
(/app#anime=<nombre>); si Miraru estaba cerrado, se abre primero.

Se hace con la API de Windows (ICustomDestinationList) a mano con ctypes,
sin dependencias. Fuera de Windows no hace nada. Cualquier fallo se ignora:
es un extra, nunca puede romper el arranque.
"""
from __future__ import annotations

import ctypes
import sys
import threading
import time
from typing import Optional
from urllib.parse import quote

ES_WINDOWS = sys.platform == "win32"
MAXIMO = 5
CATEGORIA = {"es": "Continuar viendo", "en": "Continue watching",
             "fr": "Reprendre", "de": "Weiterschauen", "pt": "Continuar assistindo"}
EPISODIO = {"es": "ep {n}", "en": "ep {n}", "fr": "ép. {n}", "de": "Folge {n}", "pt": "ep {n}"}


def entradas(animes: list[dict], ultimos: dict[str, str], maximo: int = MAXIMO) -> list[dict]:
    """Los que estás viendo, el más reciente primero: [{nombre, siguiente}].

    `ultimos`: nombre → fecha del último episodio marcado (ep_log). Solo
    entran los que tienen algo marcado y les queda al menos un episodio."""
    out = []
    for a in animes:
        if (a.get("estado_usuario") or "").lower() != "viendo" or a.get("tipo") == "manga":
            continue
        nombre = a.get("nombre") or ""
        if nombre not in ultimos:
            continue
        vistos = _num(a.get("episodios_vistos"))
        total = _num(a.get("capitulos"))       # puede ser «9+» o «?» (en emisión)
        if total and vistos >= total:
            continue
        out.append({"nombre": nombre, "siguiente": vistos + 1, "_f": ultimos[nombre]})
    out.sort(key=lambda x: x["_f"], reverse=True)
    return [{"nombre": x["nombre"], "siguiente": x["siguiente"]} for x in out[:maximo]]


def _num(x) -> int:
    """«12» → 12, «9+» → 9, «?» / None → 0."""
    import re
    m = re.match(r"\s*(\d+)", str(x if x is not None else ""))
    return int(m.group(1)) if m else 0


def ruta(nombre: str) -> str:
    return "/app#anime=" + quote(nombre, safe="")


# ── Windows (COM a mano) ─────────────────────────────────────────────────────
if ES_WINDOWS:
    from ctypes import wintypes

    class GUID(ctypes.Structure):
        _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]

        def __init__(self, s: str):
            import uuid
            u = uuid.UUID(s)
            super().__init__(u.time_low, u.time_mid, u.time_hi_version,
                             (ctypes.c_ubyte * 8)(*u.bytes[8:]))

    class PROPERTYKEY(ctypes.Structure):
        _fields_ = [("fmtid", GUID), ("pid", wintypes.DWORD)]

    class PROPVARIANT(ctypes.Structure):
        _fields_ = [("vt", ctypes.c_ushort), ("r1", ctypes.c_ushort), ("r2", ctypes.c_ushort),
                    ("r3", ctypes.c_ushort), ("p", ctypes.c_void_p), ("p2", ctypes.c_void_p)]

    CLSID_ShellLink = "00021401-0000-0000-C000-000000000046"
    IID_IShellLinkW = "000214F9-0000-0000-C000-000000000046"
    IID_IPropertyStore = "886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"
    CLSID_DestinationList = "77F10CF0-3DB5-4966-B520-B7C54FD35ED6"
    IID_ICustomDestinationList = "6332DEBF-87B5-4670-90C0-5E57B408A49E"
    CLSID_EnumerableObjectCollection = "2D3468C1-36A7-43B6-AC24-D3F02FD9607A"
    IID_IObjectCollection = "5632B1A4-E38A-400A-928A-D4CD63230295"
    IID_IObjectArray = "92CA9DCD-5622-4BBA-A805-5E9F541BD8C9"
    PKEY_Title = ("F29F85E0-4FF9-1068-AB91-08002B27B3D9", 2)

    _ole = ctypes.OleDLL("ole32")

    def _crear(clsid: str, iid: str) -> ctypes.c_void_p:
        p = ctypes.c_void_p()
        _ole.CoCreateInstance(ctypes.byref(GUID(clsid)), None, 1,   # CLSCTX_INPROC_SERVER
                              ctypes.byref(GUID(iid)), ctypes.byref(p))
        return p

    def _llamar(obj, indice: int, *args, tipos=()):
        """Llama al método nº `indice` de la vtable de `obj` (HRESULT)."""
        vtbl = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        f = ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *tipos)(vtbl[indice])
        return f(obj, *args)

    def _soltar(obj) -> None:
        if obj:
            vtbl = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
            ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(vtbl[2])(obj)

    def _qi(obj, iid: str) -> ctypes.c_void_p:
        p = ctypes.c_void_p()
        _llamar(obj, 0, ctypes.byref(GUID(iid)), ctypes.byref(p), tipos=(ctypes.c_void_p, ctypes.c_void_p))
        return p

    def _enlace(exe: str, args: str, titulo: str, icono: str) -> ctypes.c_void_p:
        sl = _crear(CLSID_ShellLink, IID_IShellLinkW)
        W = ctypes.c_wchar_p
        _llamar(sl, 20, exe, tipos=(W,))                      # SetPath
        _llamar(sl, 11, args, tipos=(W,))                     # SetArguments
        _llamar(sl, 7, titulo, tipos=(W,))                    # SetDescription (tooltip)
        _llamar(sl, 17, icono or exe, 0, tipos=(W, ctypes.c_int))   # SetIconLocation
        ps = _qi(sl, IID_IPropertyStore)
        try:
            texto = ctypes.create_unicode_buffer(titulo)
            pv = PROPVARIANT(31, 0, 0, 0, ctypes.cast(texto, ctypes.c_void_p), None)   # VT_LPWSTR
            clave = PROPERTYKEY(GUID(PKEY_Title[0]), PKEY_Title[1])
            _llamar(ps, 6, ctypes.byref(clave), ctypes.byref(pv), tipos=(ctypes.c_void_p, ctypes.c_void_p))  # SetValue
            _llamar(ps, 7)                                    # Commit
        finally:
            _soltar(ps)
        return sl


def _lanzador() -> tuple[str, str]:
    """(exe, argumentos antes de --abrir). Con el .exe: él mismo; desde el
    código: pythonw + launcher.py."""
    if getattr(sys, "frozen", False):
        return sys.executable, ""
    from pathlib import Path
    exe = Path(sys.executable)
    w = exe.with_name("pythonw.exe")
    lanz = Path(__file__).resolve().parent / "launcher.py"
    return str(w if w.exists() else exe), f'"{lanz}" '


def actualizar(lista: list[dict], idioma: str = "es", icono: str = "") -> bool:
    """Escribe la lista «Continuar viendo». Vacía → se borra. True si se hizo."""
    if not ES_WINDOWS:
        return False
    if not icono:
        from pathlib import Path
        base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
        ico = base / "static" / "icon.ico"
        icono = str(ico) if ico.exists() else ""
    try:
        _ole.CoInitializeEx(None, 2)   # COINIT_APARTMENTTHREADED
        com = True
    except OSError:
        com = False
    dl = coll = arr = None
    enlaces = []
    try:
        dl = _crear(CLSID_DestinationList, IID_ICustomDestinationList)
        minimo = ctypes.c_uint()
        quitados = ctypes.c_void_p()
        _llamar(dl, 4, ctypes.byref(minimo), ctypes.byref(GUID(IID_IObjectArray)), ctypes.byref(quitados),
                tipos=(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p))          # BeginList
        _soltar(quitados)
        if lista:
            exe, pre = _lanzador()
            coll = _crear(CLSID_EnumerableObjectCollection, IID_IObjectCollection)
            fmt = EPISODIO.get(idioma, EPISODIO["es"])
            for e in lista:
                titulo = f"{e['nombre']} · {fmt.format(n=e['siguiente'])}"
                sl = _enlace(exe, f'{pre}--abrir "{ruta(e["nombre"])}"', titulo, icono)
                enlaces.append(sl)
                _llamar(coll, 5, sl, tipos=(ctypes.c_void_p,))                    # AddObject
            arr = _qi(coll, IID_IObjectArray)
            try:
                _llamar(dl, 5, CATEGORIA.get(idioma, CATEGORIA["es"]), arr,
                        tipos=(ctypes.c_wchar_p, ctypes.c_void_p))                # AppendCategory
            except OSError:
                # Si quitaste un elemento a mano, Windows rechaza la categoría: van como tareas.
                _llamar(dl, 7, arr, tipos=(ctypes.c_void_p,))                     # AddUserTasks
        _llamar(dl, 8)                                                             # CommitList
        return True
    except OSError:
        return False
    finally:
        for o in (arr, coll, *enlaces, dl):
            _soltar(o)
        if com:
            _ole.CoUninitialize()


# ── Lo que llama Miraru ──────────────────────────────────────────────────────
_ultima: Optional[list] = None
_cerrojo = threading.Lock()


def refrescar(idioma: str = "es", icono: str = "") -> None:
    """Recalcula y, si ha cambiado, reescribe la lista (en su propio hilo)."""
    if not ES_WINDOWS:
        return

    def _hacer():
        global _ultima
        try:
            import database as db
            with db.get_conn() as c:
                ultimos = {r[0]: r[1] for r in c.execute("SELECT nombre, MAX(fecha) FROM ep_log GROUP BY nombre")}
            lista = entradas(db.listar_animes_slim(), ultimos)
            with _cerrojo:
                if lista == _ultima:
                    return
                if actualizar(lista, idioma, icono):
                    _ultima = lista
        except Exception:  # noqa: BLE001
            pass
    threading.Thread(target=_hacer, daemon=True, name="jumplist").start()


_pendiente = threading.Event()


def avisar_cambio() -> None:
    """Tras marcar un episodio: se refresca a los pocos segundos (agrupa clics seguidos)."""
    import os
    if not ES_WINDOWS or not os.environ.get("MIRARU_PUERTO") or _pendiente.is_set():
        return
    _pendiente.set()

    def _luego():
        time.sleep(4)
        _pendiente.clear()
        refrescar(_idioma())
    threading.Thread(target=_luego, daemon=True).start()


def _idioma() -> str:
    try:
        import database as db
        return (db.get_config("lang") or "es")[:2]
    except Exception:  # noqa: BLE001
        return "es"
