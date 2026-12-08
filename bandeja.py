"""Miraru en la bandeja de Windows (v2.18.12).

Miraru ya seguía funcionando al cerrar el navegador, pero no se veía en ningún
sitio ni avisaba si no había una pestaña abierta. Ahora:

- Icono junto al reloj: clic → abre Miraru; clic derecho → Abrir, lo que
  estás viendo, «Abrir al encender el PC» y «Salir de Miraru».
- Avisos de Windows (los de la esquina, que quedan en el centro de
  notificaciones) aunque no haya ninguna pestaña de Miraru abierta. Al pulsar
  uno se abre el panel de Avisos.
- Abrir al encender el PC: con la versión de la Store lo gestiona Windows
  («Aplicaciones de arranque»: el paquete declara la tarea); con la de
  siempre, una entrada en HKCU\\…\\Run con `--segundo-plano`.

Todo con ctypes, sin dependencias. Fuera de Windows no hace nada.
"""
from __future__ import annotations

import os
import sys
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Optional

ES_WINDOWS = sys.platform == "win32"
ARG_FONDO = "--segundo-plano"
WM_BANDEJA = 0x8000 + 21            # WM_APP + 21
CLAVE_RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
NOMBRE_RUN = "Miraru"

TEXTOS = {
    "es": {"abrir": "Abrir Miraru", "avisos": "Ver avisos", "arranque": "Abrir al encender el PC",
           "salir": "Salir de Miraru", "seguir": "Seguir viendo", "tip": "Miraru — sigue avisándote"},
    "en": {"abrir": "Open Miraru", "avisos": "See alerts", "arranque": "Open when the PC starts",
           "salir": "Quit Miraru", "seguir": "Keep watching", "tip": "Miraru — still alerting you"},
    "fr": {"abrir": "Ouvrir Miraru", "avisos": "Voir les alertes", "arranque": "Ouvrir au démarrage du PC",
           "salir": "Quitter Miraru", "seguir": "Reprendre", "tip": "Miraru — continue de t'alerter"},
    "de": {"abrir": "Miraru öffnen", "avisos": "Hinweise ansehen", "arranque": "Beim PC-Start öffnen",
           "salir": "Miraru beenden", "seguir": "Weiterschauen", "tip": "Miraru — meldet sich weiter"},
}

_estado: dict = {"hwnd": 0, "icono": 0, "url_aviso": "/app#avisos", "activa": False,
                 "abrir": None, "salir": None, "msg_taskbar": 0}
_cerrojo = threading.Lock()


def activa() -> bool:
    """¿Hay icono en la bandeja (y por tanto avisos de Windows)?"""
    return bool(_estado["activa"])


def _t(clave: str) -> str:
    try:
        import database as db
        idioma = (db.get_config("lang") or "es")[:2]
    except Exception:  # noqa: BLE001
        idioma = "es"
    return TEXTOS.get(idioma, TEXTOS["es"])[clave]


# ── Abrir al encender el PC ─────────────────────────────────────────────────
def en_paquete() -> bool:
    if not ES_WINDOWS:
        return False
    try:
        import ctypes
        n = ctypes.c_uint32(0)
        return ctypes.windll.kernel32.GetCurrentPackageFullName(ctypes.byref(n), None) != 15700
    except Exception:  # noqa: BLE001
        return False


def orden_arranque() -> str:
    """Lo que se apunta en Run: el .exe, o pythonw + launcher.py desde el código."""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" {ARG_FONDO}'
    exe = Path(sys.executable)
    w = exe.with_name("pythonw.exe")
    lanz = Path(__file__).resolve().parent / "launcher.py"
    return f'"{w if w.exists() else exe}" "{lanz}" {ARG_FONDO}'


def arranque_activo() -> Optional[bool]:
    """True/False con la versión de siempre; None con la de la Store (lo lleva Windows)."""
    if not ES_WINDOWS:
        return False
    if en_paquete():
        return None
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CLAVE_RUN) as k:
            winreg.QueryValueEx(k, NOMBRE_RUN)
            return True
    except OSError:
        return False


def poner_arranque(activar: bool) -> Optional[bool]:
    """Activa/quita «Abrir al encender el PC». None: hay que hacerlo en Windows (Store)."""
    if not ES_WINDOWS:
        return False
    if en_paquete():
        return None
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, CLAVE_RUN) as k:
        if activar:
            winreg.SetValueEx(k, NOMBRE_RUN, 0, winreg.REG_SZ, orden_arranque())
        else:
            try:
                winreg.DeleteValue(k, NOMBRE_RUN)
            except OSError:
                pass
    return arranque_activo()


def abrir_ajustes_arranque() -> None:
    """Store: «Configuración › Aplicaciones › Inicio», donde sale el interruptor de Miraru."""
    if ES_WINDOWS:
        os.startfile("ms-settings:startupapps")  # noqa: S606


def arrancado_con_windows() -> bool:
    """¿Se ha abierto solo al encender el PC? (`--segundo-plano`, o la tarea de
    arranque de la Store, que no lleva argumentos: el PC lleva < 4 min encendido)."""
    if ARG_FONDO in sys.argv[1:]:
        return True
    if not (ES_WINDOWS and en_paquete()):
        return False
    try:
        import ctypes
        ctypes.windll.kernel32.GetTickCount64.restype = ctypes.c_ulonglong
        return ctypes.windll.kernel32.GetTickCount64() < 4 * 60 * 1000
    except Exception:  # noqa: BLE001
        return False


# ── Win32 ────────────────────────────────────────────────────────────────────
if ES_WINDOWS:
    import ctypes
    from ctypes import wintypes

    class _GUID(ctypes.Structure):
        _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]

    class NOTIFYICONDATAW(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("hWnd", wintypes.HWND), ("uID", wintypes.UINT),
                    ("uFlags", wintypes.UINT), ("uCallbackMessage", wintypes.UINT), ("hIcon", wintypes.HICON),
                    ("szTip", wintypes.WCHAR * 128), ("dwState", wintypes.DWORD), ("dwStateMask", wintypes.DWORD),
                    ("szInfo", wintypes.WCHAR * 256), ("uVersion", wintypes.UINT),
                    ("szInfoTitle", wintypes.WCHAR * 64), ("dwInfoFlags", wintypes.DWORD),
                    ("guidItem", _GUID), ("hBalloonIcon", wintypes.HICON)]

    _shell = ctypes.windll.shell32
    _user = ctypes.windll.user32
    _shell.Shell_NotifyIconW.argtypes = [wintypes.DWORD, ctypes.POINTER(NOTIFYICONDATAW)]
    _user.LoadImageW.restype = wintypes.HANDLE
    _user.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_int, ctypes.c_int, wintypes.UINT]
    _user.CreatePopupMenu.restype = wintypes.HMENU
    _user.AppendMenuW.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_size_t, wintypes.LPCWSTR]
    _user.TrackPopupMenu.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                     wintypes.HWND, ctypes.c_void_p]

    def _datos(flags: int) -> NOTIFYICONDATAW:
        d = NOTIFYICONDATAW()
        d.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        d.hWnd = _estado["hwnd"]
        d.uID = 1
        d.uFlags = flags
        return d


def _ruta_icono() -> str:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    ico = base / "static" / "icon.ico"
    return str(ico) if ico.exists() else ""


def _anadir() -> bool:
    d = _datos(0x1 | 0x2 | 0x4 | 0x80)              # MESSAGE | ICON | TIP | SHOWTIP
    d.uCallbackMessage = WM_BANDEJA
    d.hIcon = _estado["icono"]
    d.szTip = _t("tip")[:127]
    if not _shell.Shell_NotifyIconW(0, ctypes.byref(d)):         # NIM_ADD
        return False
    d.uVersion = 4                                                # NOTIFYICON_VERSION_4
    _shell.Shell_NotifyIconW(4, ctypes.byref(d))                  # NIM_SETVERSION
    return True


def instalar(hwnd: int, abrir: Callable[[str], None], salir: Callable[[], None],
             log: Callable[[str], None] = lambda s: None) -> bool:
    """Pone el icono. Se llama desde el hilo de la ventana oculta (launcher)."""
    if not ES_WINDOWS or os.environ.get("MIRARU_SIN_BANDEJA") == "1":
        return False
    try:
        _estado.update(hwnd=hwnd, abrir=abrir, salir=salir)
        ico = _ruta_icono()
        cx = _user.GetSystemMetrics(49) or 16                     # SM_CXSMICON
        _estado["icono"] = (_user.LoadImageW(None, ico, 1, cx, cx, 0x10) if ico else 0) or \
            _user.LoadIconW(None, ctypes.c_void_p(32512))         # IDI_APPLICATION
        grande = _user.GetSystemMetrics(11) or 32                 # SM_CXICON: el del aviso
        _estado["icono_grande"] = _user.LoadImageW(None, ico, 1, grande, grande, 0x10) if ico else 0
        _estado["msg_taskbar"] = _user.RegisterWindowMessageW("TaskbarCreated")
        _estado["activa"] = _anadir()
        log("Bandeja: icono puesto" if _estado["activa"] else "Bandeja: Windows no dejó poner el icono")
        return _estado["activa"]
    except Exception as e:  # noqa: BLE001
        log(f"Bandeja: {e}")
        return False


def quitar() -> None:
    if ES_WINDOWS and _estado["activa"]:
        try:
            _shell.Shell_NotifyIconW(2, ctypes.byref(_datos(0)))     # NIM_DELETE
        except Exception:  # noqa: BLE001
            pass
        _estado["activa"] = False


def avisar(titulo: str, texto: str, url: str = "/app#avisos") -> bool:
    """Aviso de Windows (sale en la esquina y queda en el centro de notificaciones)."""
    if not (ES_WINDOWS and _estado["activa"]):
        return False
    with _cerrojo:
        _estado["url_aviso"] = url if url.startswith("/") else "/app#avisos"
        d = _datos(0x10)                                          # NIF_INFO
        d.szInfoTitle = (titulo or "Miraru")[:63]
        d.szInfo = (texto or " ")[:255]
        # Con el icono grande de Miraru (NIIF_USER | NIIF_LARGE_ICON); si Windows lo
        # rechaza (con uno pequeño falla), el aviso sale con el icono de información.
        if _estado.get("icono_grande"):
            d.dwInfoFlags = 0x4 | 0x20
            d.hBalloonIcon = _estado["icono_grande"]
            if _shell.Shell_NotifyIconW(1, ctypes.byref(d)):      # NIM_MODIFY
                return True
        d.dwInfoFlags = 0x1                                       # NIIF_INFO
        d.hBalloonIcon = None
        return bool(_shell.Shell_NotifyIconW(1, ctypes.byref(d)))


def _menu(x: int, y: int) -> None:
    hwnd = _estado["hwnd"]
    m = _user.CreatePopupMenu()
    _user.AppendMenuW(m, 0, 1, _t("abrir"))
    _user.AppendMenuW(m, 0, 2, _t("avisos"))
    seguir = []
    try:
        import database as db
        import jumplist
        with db.get_conn() as c:
            ult = {r[0]: r[1] for r in c.execute("SELECT nombre, MAX(fecha) FROM ep_log GROUP BY nombre")}
        seguir = jumplist.entradas(db.listar_animes_slim(), ult, maximo=3)
    except Exception:  # noqa: BLE001
        pass
    if seguir:
        _user.AppendMenuW(m, 0x800, 0, None)                      # separador
        _user.AppendMenuW(m, 0x1, 0, _t("seguir"))                 # MF_GRAYED: título
        for i, e in enumerate(seguir):
            nombre = e["nombre"] if len(e["nombre"]) <= 42 else e["nombre"][:41] + "…"
            _user.AppendMenuW(m, 0, 100 + i, f"   {nombre} · ep {e['siguiente']}")
    _user.AppendMenuW(m, 0x800, 0, None)
    act = arranque_activo()
    _user.AppendMenuW(m, 0x8 if act else 0, 3, _t("arranque"))    # MF_CHECKED
    _user.AppendMenuW(m, 0, 4, _t("salir"))
    _user.SetForegroundWindow(hwnd)
    elegido = _user.TrackPopupMenu(m, 0x100 | 0x2 | 0x20, x, y, 0, hwnd, None)  # RETURNCMD|RIGHTBUTTON|BOTTOMALIGN
    _user.PostMessageW(hwnd, 0, 0, 0)
    _user.DestroyMenu(m)
    abrir = _estado["abrir"] or (lambda r: None)
    if elegido == 1:
        abrir("")
    elif elegido == 2:
        abrir("/app#avisos")
    elif elegido == 3:
        if act is None:
            abrir_ajustes_arranque()
        else:
            poner_arranque(not act)
    elif elegido == 4:
        quitar()
        (_estado["salir"] or (lambda: None))()
    elif elegido >= 100 and seguir:
        import jumplist
        abrir(jumplist.ruta(seguir[elegido - 100]["nombre"]))


def manejar(msg: int, wparam: int, lparam: int) -> bool:
    """Mensajes de la ventana oculta que son de la bandeja. True si se atendió."""
    if not ES_WINDOWS:
        return False
    if msg == _estado["msg_taskbar"] and _estado["msg_taskbar"]:
        _estado["activa"] = _anadir()                             # el Explorador se reinició
        return True
    if msg != WM_BANDEJA:
        return False
    evento = lparam & 0xFFFF
    abrir = _estado["abrir"] or (lambda r: None)
    try:
        if evento in (0x400, 0x401, 0x203):                       # NIN_SELECT, NIN_KEYSELECT, doble clic
            abrir("")
        elif evento == 0x405:                                     # NIN_BALLOONUSERCLICK
            abrir(_estado["url_aviso"])
        elif evento in (0x7B, 0x205):                             # WM_CONTEXTMENU, botón derecho
            x = ctypes.c_short(wparam & 0xFFFF).value
            y = ctypes.c_short((wparam >> 16) & 0xFFFF).value
            if evento == 0x205 or (x == 0 and y == 0):
                pt = wintypes.POINT()
                _user.GetCursorPos(ctypes.byref(pt))
                x, y = pt.x, pt.y
            _menu(x, y)
    except Exception:  # noqa: BLE001
        pass
    return True
