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
  siempre, un acceso directo en la carpeta Inicio con `--segundo-plano`
  (v2.18.20; antes una entrada en HKCU\\…\\Run, que Windows a veces se saltaba).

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
# v2.18.23: solo lo lleva el acceso directo de Inicio. Así «Se abrió solo» no se
# confunde con un reinicio a mano en segundo plano (el despliegue lo hace).
ARG_ARRANQUE = "--arranque-windows"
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
    "pt": {"abrir": "Abrir o Miraru", "avisos": "Ver avisos", "arranque": "Abrir ao ligar o PC",
           "salir": "Sair do Miraru", "seguir": "Continuar assistindo", "tip": "Miraru — continua te avisando"},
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


def _partes_arranque() -> tuple[str, str]:
    """(programa, argumentos) para abrir Miraru en segundo plano."""
    if getattr(sys, "frozen", False):
        return sys.executable, f"{ARG_FONDO} {ARG_ARRANQUE}"
    exe = Path(sys.executable)
    w = exe.with_name("pythonw.exe")
    lanz = Path(__file__).resolve().parent / "launcher.py"
    return str(w if w.exists() else exe), f'"{lanz}" {ARG_FONDO} {ARG_ARRANQUE}'


def orden_arranque() -> str:
    """La orden completa (la de la entrada Run de antes)."""
    exe, args = _partes_arranque()
    return f'"{exe}" {args}'


# v2.18.20: un acceso directo en la carpeta Inicio en vez de la entrada Run.
# En el PC de Lucas, Windows se saltaba la entrada Run de Miraru al encender
# (el registro de Shell-Core no la lanzaba nunca, igual que otras sin aprobar),
# y los avisos no llegaban hasta abrir Miraru a mano. La carpeta Inicio es el
# mecanismo de siempre y Windows la respeta igual que el interruptor de «Inicio».
def _ruta_lnk() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    return Path(base) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / "Miraru.lnk"


def _crear_lnk() -> bool:
    import subprocess
    exe, args = _partes_arranque()
    carpeta = str(Path(exe).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent)
    ico = _ruta_icono() or exe
    esc = lambda t: str(t).replace("'", "''")   # noqa: E731 (comillas simples de PowerShell)
    ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut('" + esc(_ruta_lnk()) + "');"
          f"$s.TargetPath='{esc(exe)}';$s.Arguments='{esc(args)}';$s.WorkingDirectory='{esc(carpeta)}';"
          f"$s.IconLocation='{esc(ico)}';$s.WindowStyle=7;$s.Description='Miraru: avisos de episodios nuevos';$s.Save()")
    try:
        _ruta_lnk().parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", ps],
                       timeout=20, capture_output=True, creationflags=0x08000000)   # CREATE_NO_WINDOW
    except Exception:  # noqa: BLE001
        return False
    return _ruta_lnk().is_file()


def _run_existe() -> bool:
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CLAVE_RUN) as k:
            winreg.QueryValueEx(k, NOMBRE_RUN)
            return True
    except OSError:
        return False


def _quitar_run() -> None:
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CLAVE_RUN, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, NOMBRE_RUN)
    except OSError:
        pass


def arranque_activo() -> Optional[bool]:
    """True/False con la versión de siempre; None con la de la Store (lo lleva Windows)."""
    if not ES_WINDOWS:
        return False
    if en_paquete():
        return None
    return _ruta_lnk().is_file() or _run_existe()


def poner_arranque(activar: bool) -> Optional[bool]:
    """Activa/quita «Abrir al encender el PC». None: hay que hacerlo en Windows (Store)."""
    if not ES_WINDOWS:
        return False
    if en_paquete():
        return None
    if activar:
        if _crear_lnk():
            _quitar_run()                 # uno solo: dos a la vez arrancarían Miraru dos veces
        else:                             # sin PowerShell: la entrada Run de antes
            import winreg
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, CLAVE_RUN) as k:
                winreg.SetValueEx(k, NOMBRE_RUN, 0, winreg.REG_SZ, orden_arranque())
    else:
        _quitar_run()
        try:
            _ruta_lnk().unlink()
        except OSError:
            pass
    return arranque_activo()


def _lnk_al_dia() -> bool:
    """¿El acceso directo ya lleva ARG_ARRANQUE y apunta a esta carpeta? (Lo busca
    en los bytes del .lnk, que guarda los argumentos en UTF-16: sin PowerShell.)"""
    try:
        datos = _ruta_lnk().read_bytes()
    except OSError:
        return False
    exe, args = _partes_arranque()
    return ARG_ARRANQUE.encode("utf-16-le") in datos and Path(exe).name.encode("utf-16-le") in datos


def migrar_arranque() -> bool:
    """v2.18.20: quien lo tenía con la entrada Run pasa al acceso directo.
    v2.18.23: el acceso directo de antes (sin ARG_ARRANQUE) se rehace. True si cambió algo."""
    if not ES_WINDOWS or en_paquete():
        return False
    if _run_existe() and not _ruta_lnk().is_file():
        return bool(_crear_lnk() and (_quitar_run() or True))
    if _ruta_lnk().is_file() and not _lnk_al_dia():
        return _crear_lnk()
    return False


def abrir_ajustes_arranque() -> None:
    """Store: «Configuración › Aplicaciones › Inicio», donde sale el interruptor de Miraru."""
    if ES_WINDOWS:
        os.startfile("ms-settings:startupapps")  # noqa: S606


def _recien_encendido(minutos: int = 4) -> bool:
    try:
        import ctypes
        ctypes.windll.kernel32.GetTickCount64.restype = ctypes.c_ulonglong
        return ctypes.windll.kernel32.GetTickCount64() < minutos * 60 * 1000
    except Exception:  # noqa: BLE001
        return False


def _segundos_desde_inicio_de_sesion() -> Optional[float]:
    """v2.18.42: cuánto hace que iniciaste sesión en Windows. Con el «inicio
    rápido» de Windows, apagar no reinicia el contador del sistema (GetTickCount),
    así que «recién encendido» fallaba: Miraru abría el navegador en cada
    arranque o, al revés, no se abría al instalarlo. La hora de inicio de sesión
    (WTSSessionInfo) sí cambia cada vez que entras."""
    if not ES_WINDOWS:
        return None
    try:
        import ctypes
        from ctypes import wintypes

        class WTSINFOW(ctypes.Structure):
            _fields_ = [("State", ctypes.c_int), ("SessionId", wintypes.DWORD),
                        ("IncomingBytes", wintypes.DWORD), ("OutgoingBytes", wintypes.DWORD),
                        ("IncomingFrames", wintypes.DWORD), ("OutgoingFrames", wintypes.DWORD),
                        ("IncomingCompressedBytes", wintypes.DWORD), ("OutgoingCompressedBytes", wintypes.DWORD),
                        ("WinStationName", wintypes.WCHAR * 32), ("Domain", wintypes.WCHAR * 17),
                        ("UserName", wintypes.WCHAR * 21), ("ConnectTime", ctypes.c_longlong),
                        ("DisconnectTime", ctypes.c_longlong), ("LastInputTime", ctypes.c_longlong),
                        ("LogonTime", ctypes.c_longlong), ("CurrentTime", ctypes.c_longlong)]
        wts = ctypes.windll.wtsapi32
        buf = ctypes.c_void_p()
        n = wintypes.DWORD()
        if not wts.WTSQuerySessionInformationW(None, wintypes.DWORD(0xFFFFFFFF), 24, ctypes.byref(buf), ctypes.byref(n)):
            return None
        try:
            info = ctypes.cast(buf, ctypes.POINTER(WTSINFOW)).contents
            if not info.LogonTime or not info.CurrentTime:
                return None
            return max(0.0, (info.CurrentTime - info.LogonTime) / 10_000_000)
        finally:
            wts.WTSFreeMemory(buf)
    except Exception:  # noqa: BLE001
        return None


def _primera_vez() -> bool:
    """Sin base de datos todavía = Miraru recién instalado: se abre siempre."""
    ruta = os.environ.get("ANIME_DB_PATH")
    return bool(ruta) and not os.path.exists(ruta)


def arrancado_con_windows() -> bool:
    """¿Se ha abierto solo al encender el PC? (el acceso directo de Inicio lleva
    ARG_ARRANQUE; la tarea de arranque de la Store no lleva argumentos).
    v2.18.42: en la Store se mira cuánto hace que iniciaste sesión (< 3 min);
    si no se sabe, el contador del sistema (< 4 min). Recién instalado, nunca."""
    if ARG_ARRANQUE in sys.argv[1:]:
        return True
    if not (ES_WINDOWS and en_paquete()) or _primera_vez():
        return False
    s = _segundos_desde_inicio_de_sesion()
    if s is not None:
        return s < 180
    return _recien_encendido()


def en_segundo_plano() -> bool:
    """Sin navegador ni pantalla de arranque: al encender el PC o con `--segundo-plano`."""
    return ARG_FONDO in sys.argv[1:] or arrancado_con_windows()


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
        _estado.update(hwnd=hwnd, abrir=abrir, salir=salir, log=log)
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


def _moderno(titulo: str, texto: str, url: str, botones=(), imagen: str = "", etiqueta: str = "") -> bool:
    """v2.18.23: aviso moderno de Windows (ver toast_windows.py). False → el globo de antes."""
    try:
        import toast_windows as tw
        if not tw.disponible():
            return False
        return tw.mostrar(titulo, texto, tw.enlace("abrir", u=url), botones=botones,
                          imagen=tw.portada(imagen) if imagen else "", etiqueta=etiqueta)
    except Exception as e:  # noqa: BLE001
        try:
            _estado.get("log", lambda s: None)(f"Aviso moderno: {e}")
        except Exception:  # noqa: BLE001
            pass
        return False


def avisar(titulo: str, texto: str, url: str = "/app#avisos", imagen: str = "") -> bool:
    """Aviso de Windows (sale en la esquina y queda en el centro de notificaciones).
    v2.18.23: primero el aviso moderno; si no se puede, el globo del icono del reloj."""
    url = url if url.startswith("/") and not url.startswith("//") else "/app#avisos"
    if ES_WINDOWS and _moderno(titulo, texto, url, imagen=imagen):
        return True
    if not (ES_WINDOWS and _estado["activa"]):
        return False
    with _cerrojo:
        _estado["url_aviso"] = url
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


TEXTOS_AVISO = {
    "es": {"marcar": "Marcar ep {n} como visto", "ficha": "Abrir su ficha"},
    "en": {"marcar": "Mark ep {n} as watched", "ficha": "Open details"},
    "fr": {"marcar": "Marquer l’ép. {n} comme vu", "ficha": "Ouvrir la fiche"},
    "de": {"marcar": "Folge {n} als gesehen markieren", "ficha": "Details öffnen"},
    "pt": {"marcar": "Marcar ep {n} como visto", "ficha": "Abrir a ficha"},
}


def avisar_episodio(nombre: str, ep: int, titulo: str, texto: str, imagen: str = "") -> bool:
    """v2.18.23: episodio nuevo con botones «Marcar ep N como visto» y «Abrir su
    ficha». Pulsar el aviso pregunta «¿Ya lo has visto?» en Miraru, como antes."""
    import urllib.parse
    q = urllib.parse.quote(nombre, safe="")
    try:
        import database as db
        t = TEXTOS_AVISO.get((db.get_config("lang") or "es")[:2], TEXTOS_AVISO["es"])
    except Exception:  # noqa: BLE001
        t = TEXTOS_AVISO["es"]
    try:
        import toast_windows as tw
        if ES_WINDOWS and tw.disponible():
            botones = [(t["marcar"].format(n=ep), tw.enlace("visto", nombre=nombre, ep=ep)),
                       (t["ficha"], tw.enlace("abrir", u="/app#anime=" + q))]
            if _moderno(titulo, texto, "/app#mas1=" + q, botones=botones, imagen=imagen,
                        etiqueta="ep" + __import__("hashlib").md5(nombre.encode()).hexdigest()[:12]):
                return True
    except Exception:  # noqa: BLE001
        pass
    return avisar(titulo, texto + " · Pulsa para marcarlo", url="/app#mas1=" + q)


def _pendientes() -> int:
    """Episodios por ver de lo que vigilas (lo último que calculó Miraru; sin red)."""
    try:
        import database as db
        return int(db.get_config("avisos_pendientes") or 0)
    except Exception:  # noqa: BLE001
        return 0


def _mas1(nombre: str, ep: int) -> None:
    """«Marcar ep N como visto» desde el menú: por la misma ruta que el botón +1 de la app."""
    def _hacer():
        import urllib.parse
        import urllib.request
        puerto = os.environ.get("MIRARU_PUERTO") or "8765"
        try:
            req = urllib.request.Request(f"http://127.0.0.1:{puerto}/api/animes/{urllib.parse.quote(nombre, safe='')}/plus1",
                                         method="POST", data=b"")
            with urllib.request.urlopen(req, timeout=10) as r:   # noqa: S310 (solo 127.0.0.1)
                ok = r.status == 200
        except Exception:  # noqa: BLE001
            ok = False
        avisar(("✓ " if ok else "") + nombre[:60], (TEXTOS_MAS1["ok"] if ok else TEXTOS_MAS1["mal"]).format(n=ep),
               url="/app#anime=" + urllib.parse.quote(nombre, safe=""))
    threading.Thread(target=_hacer, daemon=True).start()


TEXTOS_MAS1 = {"ok": "Episodio {n} marcado como visto.", "mal": "No se pudo marcar el episodio {n}. Ábrelo en Miraru."}
IR_A = [("Estadísticas", "/stats"), ("Calendario", "/calendario"), ("Novedades", "/novedades"),
        ("Noticias", "/noticias"), ("Recomendados", "/recomendaciones")]


def _menu(x: int, y: int) -> None:
    """v2.18.16: el menú de la bandeja, rehecho. Arriba lo de siempre (Abrir, en
    negrita, que es lo que hace el clic normal), luego lo que estás viendo con
    un submenú «Abrir ficha / Marcar ep N como visto» (sin abrir el navegador),
    accesos a las pantallas, y abajo los ajustes con su casilla y Salir."""
    hwnd = _estado["hwnd"]
    m = _user.CreatePopupMenu()
    subs = []
    _user.AppendMenuW(m, 0, 1, _t("abrir"))
    _user.SetMenuDefaultItem(m, 1, False)                        # en negrita: el clic normal
    n = _pendientes()
    _user.AppendMenuW(m, 0, 2, _t("avisos") + (f"\t{n} nuevo{'s' if n != 1 else ''}" if n else ""))
    seguir = []
    try:
        import database as db
        import jumplist
        with db.get_conn() as c:
            ult = {r[0]: r[1] for r in c.execute("SELECT nombre, MAX(fecha) FROM ep_log GROUP BY nombre")}
        seguir = jumplist.entradas(db.listar_animes_slim(), ult, maximo=4)
    except Exception:  # noqa: BLE001
        pass
    if seguir:
        _user.AppendMenuW(m, 0x800, 0, None)
        _user.AppendMenuW(m, 0x1, 0, _t("seguir"))               # título (gris)
        for i, e in enumerate(seguir):
            nombre = e["nombre"] if len(e["nombre"]) <= 38 else e["nombre"][:37] + "…"
            sub = _user.CreatePopupMenu()
            subs.append(sub)
            _user.AppendMenuW(sub, 0, 100 + i, f"Marcar ep {e['siguiente']} como visto")
            _user.AppendMenuW(sub, 0, 200 + i, "Abrir su ficha")
            _user.AppendMenuW(m, 0x10, sub, f"{nombre}\tep {e['siguiente']}")   # MF_POPUP
    _user.AppendMenuW(m, 0x800, 0, None)
    ir = _user.CreatePopupMenu()
    subs.append(ir)
    for k, (texto, _) in enumerate(IR_A):
        _user.AppendMenuW(ir, 0, 300 + k, texto)
    _user.AppendMenuW(m, 0x10, ir, "Ir a")
    _user.AppendMenuW(m, 0x800, 0, None)
    try:
        import database as db
        avisos_on = db.get_config("avisos_windows") != "0"
    except Exception:  # noqa: BLE001
        avisos_on = True
    _user.AppendMenuW(m, 0x8 if avisos_on else 0, 5, "Avisos de Windows")
    act = arranque_activo()
    _user.AppendMenuW(m, 0x8 if act else 0, 3, _t("arranque") + ("…" if act is None else ""))
    _user.AppendMenuW(m, 0x800, 0, None)
    _user.AppendMenuW(m, 0, 4, _t("salir"))
    _user.SetForegroundWindow(hwnd)
    elegido = _user.TrackPopupMenu(m, 0x100 | 0x2 | 0x20, x, y, 0, hwnd, None)  # RETURNCMD|RIGHTBUTTON|BOTTOMALIGN
    _user.PostMessageW(hwnd, 0, 0, 0)
    _user.DestroyMenu(m)                                          # destruye también los submenús
    abrir = _estado["abrir"] or (lambda r: None)
    if elegido:
        (_estado.get("log") or (lambda t: None))(f"Bandeja: menú → {elegido}")   # v2.18.20: para ver qué llega
    if elegido == 1:
        abrir("")
    elif elegido == 2:
        abrir("/app#avisos")
    elif elegido == 3:
        if act is None:
            abrir_ajustes_arranque()
        else:
            poner_arranque(not act)
    elif elegido == 5:
        try:
            import database as db
            db.set_config("avisos_windows", "0" if avisos_on else "1")
        except Exception:  # noqa: BLE001
            pass
    elif elegido == 4:
        quitar()
        (_estado["salir"] or (lambda: None))()
    elif 100 <= elegido < 100 + len(seguir):
        e = seguir[elegido - 100]
        _mas1(e["nombre"], e["siguiente"])
    elif 200 <= elegido < 200 + len(seguir):
        import jumplist
        abrir(jumplist.ruta(seguir[elegido - 200]["nombre"]))
    elif 300 <= elegido < 300 + len(IR_A):
        abrir(IR_A[elegido - 300][1])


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
    except Exception as e:  # noqa: BLE001
        (_estado.get("log") or (lambda t: None))(f"Bandeja: {e!r}")
    return True
