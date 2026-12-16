"""Miraru en Windows: ventana de arranque y cierre ordenado (v2.17.9).

Por qué existe: la Microsoft Store marcaba «no responde» (hang) en casi todos
los equipos (19 de 19 en un mes, una vez por equipo). Miraru no tenía NINGUNA
ventana: un proceso sin ventanas no puede contestar cuando Windows pregunta a
las apps si pueden cerrarse (apagar o reiniciar el PC, cerrar sesión, o la
Store actualizando la app mientras está abierta: Miraru siempre lo está, de
fondo). Windows esperaba, no recibía respuesta y lo cerraba a la fuerza, y eso
cuenta como «no responde». Tampoco había ninguna señal visible al abrirlo
desde Inicio hasta que aparecía el navegador.

Ahora, en Windows:
1. `pantalla_de_arranque`: una ventanita «Abriendo Miraru…» mientras arranca
   el servidor (en su propio hilo; se cierra sola en cuanto está listo).
2. `bucle_de_mensajes`: una ventana oculta de nivel superior que atiende los
   mensajes de Windows en el hilo principal (WM_QUERYENDSESSION → «sí, puedo
   cerrar»; WM_ENDSESSION / WM_CLOSE → se cierra en orden). Mientras tanto
   comprueba cada segundo que el servidor sigue vivo.
Fuera de Windows no hace nada (las funciones vuelven sin más).
"""
from __future__ import annotations

import locale
import os
import sys
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Optional

ES_WINDOWS = sys.platform == "win32"

TEXTOS = {"es": "Abriendo Miraru…", "en": "Opening Miraru…",
          "fr": "Ouverture de Miraru…", "de": "Miraru wird geöffnet…", "pt": "Abrindo o Miraru…"}


def idioma_sistema() -> str:
    try:
        if ES_WINDOWS:
            import ctypes
            lang = locale.windows_locale.get(ctypes.windll.kernel32.GetUserDefaultUILanguage(), "")
        else:
            lang = (locale.getlocale()[0] or "")
    except Exception:  # noqa: BLE001
        lang = ""
    lang = (lang or "es")[:2].lower()
    return lang if lang in TEXTOS else "en" if lang else "es"


# ── 1. Pantalla de arranque ──────────────────────────────────────────────────
# v2.18.1: en un PROCESO aparte, no en un hilo. Con tkinter en un hilo, a veces
# el intérprete de Tcl se liberaba desde el hilo principal y Tcl abortaba el
# proceso entero (tcl86t.dll, excepción 0x80000003: «Miraru no pudo arrancar
# (código -2147483645)»). En otro proceso eso es imposible, y para cerrarla
# basta con terminar ese proceso.
ARG_SPLASH = "--miraru-splash"


def _orden_splash(logo: Optional[Path]) -> list[str]:
    logo_s = str(logo or "")
    padre = os.getpid()
    if getattr(sys, "frozen", False):
        return [sys.executable, ARG_SPLASH, logo_s, str(padre)]
    exe = Path(sys.executable)
    sin_consola = exe.with_name("pythonw.exe")
    exe = sin_consola if sin_consola.is_file() else exe
    carpeta = str(Path(__file__).resolve().parent)
    codigo = (f"import sys; sys.path.insert(0, {carpeta!r}); import ventana_windows as v; "
              f"v.splash_proceso({logo_s!r}, padre={padre})")
    return [str(exe), "-c", codigo]


def pantalla_de_arranque(listo: threading.Event, logo: Optional[Path] = None,
                         maximo: float = 45.0, log: Callable[[str], None] = lambda s: None) -> Optional[threading.Thread]:
    """Enseña «Abriendo Miraru…» hasta que `listo` se active (o `maximo` s)."""
    if not ES_WINDOWS or os.environ.get("MIRARU_SIN_DIALOGOS") == "1":
        return None
    import subprocess
    try:
        import tempfile
        # cwd fuera de la carpeta de Miraru: un proceso «dentro» impediría
        # borrarla al desinstalar.
        proc = subprocess.Popen(_orden_splash(logo), creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                                cwd=tempfile.gettempdir(), stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception as e:  # noqa: BLE001
        log(f"Pantalla de arranque: {e}")
        return None

    def _vigilar():
        listo.wait(maximo)
        try:
            proc.terminate()
        except Exception:  # noqa: BLE001
            pass

    t = threading.Thread(target=_vigilar, daemon=True, name="miraru-arranque")
    t.start()
    return t


def _vive(pid: int) -> bool:
    """¿Sigue vivo el proceso `pid`? (Windows: sin psutil)."""
    if not pid or not ES_WINDOWS:
        return True
    try:
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x00100000, False, int(pid))      # SYNCHRONIZE
        if not h:
            return False
        try:
            return k.WaitForSingleObject(h, 0) == 0x102      # WAIT_TIMEOUT = sigue
        finally:
            k.CloseHandle(h)
    except Exception:  # noqa: BLE001
        return True


PASOS = {
    "es": ["Abriendo Miraru…", "Preparando tu lista…", "Comprobando episodios nuevos…", "Casi listo…"],
    "en": ["Opening Miraru…", "Getting your list ready…", "Checking for new episodes…", "Almost there…"],
    "fr": ["Ouverture de Miraru…", "Préparation de ta liste…", "Recherche de nouveaux épisodes…", "Presque prêt…"],
    "de": ["Miraru wird geöffnet…", "Deine Liste wird vorbereitet…", "Neue Folgen werden geprüft…", "Gleich fertig…"],
    "pt": ["Abrindo o Miraru…", "Preparando sua lista…", "Verificando episódios novos…", "Quase pronto…"],
}


def _esquinas_redondas(root) -> None:
    """Windows 11: esquinas redondeadas y sombra del sistema en la ventana sin marco."""
    try:
        import ctypes
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id()) or root.winfo_id()
        pref = ctypes.c_int(2)                                  # DWMWCP_ROUND
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(pref), ctypes.sizeof(pref))
    except Exception:  # noqa: BLE001
        pass


def splash_proceso(logo: str = "", maximo: float = 45.0, padre: int = 0) -> None:
    """Lo que se ejecuta en el proceso de la pantalla de arranque (hilo principal).
    Se cierra sola si Miraru (el proceso `padre`) ya no está: con el Python de
    un venv, «terminar» el proceso que se lanzó no siempre cierra el que pinta.

    v2.18.12: rediseño. Logo grande, nombre, una frase que avanza con lo que
    está haciendo y una barra que se mueve (antes, una tira de 300×108 con
    «Abriendo Miraru…» quieto: parecía colgado si tardaba)."""
    try:
        import time
        import tkinter as tk
        root = tk.Tk()
        root.overrideredirect(True)
        root.attributes("-topmost", True)
        try:
            root.attributes("-alpha", 0.0)
        except Exception:  # noqa: BLE001
            pass
        fondo, borde, texto, gris, acento, pista = "#0d0a17", "#2c2445", "#f1effa", "#a7a0c4", "#8b5cf6", "#1f1933"
        root.configure(bg=fondo)
        ancho, alto = 380, 232
        x = (root.winfo_screenwidth() - ancho) // 2
        y = (root.winfo_screenheight() - alto) // 2 - 40
        root.geometry(f"{ancho}x{alto}+{x}+{y}")
        lienzo = tk.Canvas(root, width=ancho, height=alto, bg=fondo, highlightthickness=1,
                           highlightbackground=borde, bd=0)
        lienzo.pack(fill="both", expand=True)
        # Un halo muy suave detrás del logo (círculos concéntricos, sin imágenes).
        cx, cy = ancho // 2, 78
        for r, c in ((70, "#110d1e"), (54, "#151027"), (40, "#1a1331")):
            lienzo.create_oval(cx - r, cy - r, cx + r, cy + r, fill=c, outline="")
        img = None
        if logo and Path(logo).is_file():
            try:
                grande = Path(logo).with_name("128.png")
                img = tk.PhotoImage(file=str(grande if grande.is_file() else logo))
                if img.width() > 80:
                    paso = max(1, img.width() // 64)
                    img = img.subsample(paso, paso)
                lienzo.create_image(cx, cy, image=img)
            except Exception:  # noqa: BLE001
                img = None
        lienzo.create_text(cx, 142, text="Miraru", fill=texto, font=("Segoe UI Semibold", 17))
        idioma = idioma_sistema()
        pasos = PASOS.get(idioma, PASOS["es"])
        estado = lienzo.create_text(cx, 168, text=pasos[0], fill=gris, font=("Segoe UI", 10))
        # Barra: una pista y un tramo que la recorre (indeterminada).
        bx0, bx1, by = 110, ancho - 110, 198
        lienzo.create_line(bx0, by, bx1, by, fill=pista, width=4, capstyle="round")
        tramo = lienzo.create_line(bx0, by, bx0 + 50, by, fill=acento, width=4, capstyle="round")
        root.update_idletasks()
        _esquinas_redondas(root)
        inicio = time.monotonic()

        def animar():
            t = time.monotonic() - inicio
            # Aparece en 0,2 s
            try:
                root.attributes("-alpha", min(1.0, t / 0.2))
            except Exception:  # noqa: BLE001
                pass
            # El tramo va y viene con aceleración suave (seno), 1,4 s por pasada
            import math
            fase = (math.sin(t * math.pi / 1.4 - math.pi / 2) + 1) / 2
            largo = 70
            xa = bx0 + fase * (bx1 - bx0 - largo)
            lienzo.coords(tramo, xa, by, xa + largo, by)
            # La frase avanza: 0-2 s, 2-6 s, 6-12 s, después «Casi listo…»
            i = 0 if t < 2 else 1 if t < 6 else 2 if t < 12 else 3
            if lienzo.itemcget(estado, "text") != pasos[i]:
                lienzo.itemconfigure(estado, text=pasos[i])
            root.after(16, animar)
        root.after(0, animar)
        root.after(int(maximo * 1000), root.destroy)

        puerto = int(os.environ.get("MIRARU_PUERTO") or 0)

        def escucha() -> bool:
            if not puerto:
                return False
            import socket
            try:
                with socket.create_connection(("127.0.0.1", puerto), timeout=0.2):
                    return True
            except OSError:
                return False

        def vigilar_padre():
            # Se cierra en cuanto Miraru contesta o si Miraru ya no está.
            if not _vive(padre) or escucha():
                root.destroy()
                return
            root.after(400, vigilar_padre)
        root.after(300, vigilar_padre)
        root.mainloop()
    except Exception:  # noqa: BLE001
        pass


# ── 2. Ventana oculta: contestar a Windows y cerrarse en orden ──────────────
WM_CLOSE = 0x0010
WM_QUERYENDSESSION = 0x0011
WM_ENDSESSION = 0x0016
WM_TIMER = 0x0113
WM_DESTROY = 0x0002
WM_POWERBROADCAST = 0x0218
PBT_APMSUSPEND = 0x0004

# v2.18.25: lo que hay que hacer justo antes de apagar o suspender el PC (por
# ejemplo, dejar programados en ntfy los avisos de los próximos días). Cada
# función tiene como mucho 4 s: Windows no espera más.
antes_de_apagar: list = []


def avisar_apagado(log: Callable[[str], None] = lambda s: None) -> None:
    import threading
    for f in list(antes_de_apagar):
        h = threading.Thread(target=f, daemon=True, name="miraru-antes-de-apagar")
        h.start()
        h.join(4)
        if h.is_alive():
            log("Antes de apagar: no dio tiempo a terminar")


def decidir(msg: int, wparam: int) -> str:
    """Qué hacer con cada mensaje (separado para poder probarlo en cualquier sistema).
    «si» = contestar TRUE; «cerrar» = cerrarse en orden; «" = lo normal."""
    if msg == WM_QUERYENDSESSION:
        return "si"
    if msg == WM_ENDSESSION:
        return "cerrar" if wparam else ""
    if msg == WM_CLOSE:
        return "cerrar"
    return ""


def bucle_de_mensajes(sigue_vivo: Callable[[], bool], al_cerrar: Callable[[str], None],
                      log: Callable[[str], None] = lambda s: None,
                      abrir: Optional[Callable[[str], None]] = None) -> bool:
    """Ventana oculta + bucle de mensajes en el hilo actual. Vuelve cuando el
    servidor deja de estar vivo. False si no se pudo (fuera de Windows, o error):
    entonces quien llama sigue con su bucle de siempre."""
    if not ES_WINDOWS:
        return False
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        LRESULT = ctypes.c_ssize_t
        WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
        user32.DefWindowProcW.restype = LRESULT
        user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]

        class WNDCLASSW(ctypes.Structure):
            _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                        ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HICON),
                        ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                        ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR)]

        def wndproc(hwnd, msg, wparam, lparam):
            try:   # v2.18.12: el icono de la bandeja (bandeja.py)
                import bandeja
                if bandeja.manejar(msg, wparam, lparam):
                    return 0
            except Exception:  # noqa: BLE001
                pass
            if msg == WM_POWERBROADCAST and wparam == PBT_APMSUSPEND:
                log("El PC se va a suspender")
                avisar_apagado(log)
                return 1
            accion = decidir(msg, wparam)
            if accion == "si":
                log("Windows pregunta si Miraru puede cerrarse (apagar, reiniciar o actualizar): sí")
                avisar_apagado(log)
                return 1
            if accion == "cerrar":
                motivo = "fin de sesión" if msg == WM_ENDSESSION else "cierre pedido por Windows"
                log(f"Miraru se cierra en orden ({motivo})")
                try:
                    al_cerrar(motivo)
                finally:
                    _quitar_bandeja()
                    os._exit(0)
            if msg == WM_TIMER and not sigue_vivo():
                user32.PostQuitMessage(0)
                return 0
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

        proc = WNDPROC(wndproc)               # referencia viva mientras dure el bucle
        hinst = kernel32.GetModuleHandleW(None)
        clase = WNDCLASSW(lpfnWndProc=proc, hInstance=hinst, lpszClassName="MiraruVentanaOculta")
        user32.RegisterClassW(ctypes.byref(clase))
        user32.CreateWindowExW.restype = wintypes.HWND
        # De nivel superior (no «solo mensajes»): así le llegan WM_QUERYENDSESSION
        # y los avisos de cierre de la Store. Nunca se enseña.
        hwnd = user32.CreateWindowExW(0, "MiraruVentanaOculta", "Miraru", 0, 0, 0, 0, 0,
                                      None, None, hinst, None)
        if not hwnd:
            log("No se pudo crear la ventana oculta")
            return False
        global _HWND
        _HWND = int(hwnd)                    # v2.18: la Store la necesita para su ventana de compra
        user32.SetTimer(hwnd, 1, 1000, None)
        if abrir is not None:
            try:
                import bandeja

                def _salir():
                    log("Salir de Miraru (bandeja)")
                    try:
                        al_cerrar("salir desde la bandeja")
                    finally:
                        os._exit(0)
                bandeja.instalar(int(hwnd), abrir, _salir, log=log)
            except Exception as e:  # noqa: BLE001
                log(f"Bandeja: {e}")
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
        _quitar_bandeja()
        user32.DestroyWindow(hwnd)
        return True
    except Exception as e:  # noqa: BLE001
        log(f"Bucle de mensajes: {e}")
        return False


_HWND = 0


def _quitar_bandeja() -> None:
    try:
        import bandeja
        bandeja.quitar()
    except Exception:  # noqa: BLE001
        pass


def hwnd_principal() -> int:
    """v2.18: la ventana (oculta) de Miraru, para los diálogos de la Store. 0 si no hay."""
    return _HWND
