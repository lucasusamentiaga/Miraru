"""
launcher.py — Punto de entrada del .exe.

Fix crítico: importa main.py con importlib.util.spec_from_file_location
en lugar de 'from main import app', para evitar el error
'No module named main' en PyInstaller --onedir.
"""
from __future__ import annotations

import multiprocessing
import sys

multiprocessing.freeze_support()

# v2.18.1: el propio .exe hace de «Abriendo Miraru…» en un proceso aparte
# (ver ventana_windows.pantalla_de_arranque). Antes de nada más: ni log ni BD.
if len(sys.argv) >= 2 and sys.argv[1] == "--miraru-splash":
    import ventana_windows as _vw
    _vw.splash_proceso(sys.argv[2] if len(sys.argv) > 2 else "",
                       padre=int(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[3].isdigit() else 0)
    sys.exit(0)

import io
import os
import socket
import sqlite3 as _sqlite3
import sys
import threading
import time
import traceback
import webbrowser
from pathlib import Path

# ── Rutas ─────────────────────────────────────────────────────────────────────
FROZEN     = getattr(sys, "frozen", False)
FROZEN_DIR = Path(sys._MEIPASS) if FROZEN else Path(__file__).parent


def _en_paquete_msix() -> bool:
    """¿Se ejecuta instalado desde Microsoft Store (paquete MSIX)? Ahí la carpeta del
    programa (WindowsApps) es de solo lectura: los datos van a %LOCALAPPDATA%\\Miraru."""
    if not FROZEN or os.name != "nt":
        return False
    try:
        import ctypes
        largo = ctypes.c_uint32(0)
        # APPMODEL_ERROR_NO_PACKAGE (15700) = proceso sin identidad de paquete
        return ctypes.windll.kernel32.GetCurrentPackageFullName(ctypes.byref(largo), None) != 15700
    except Exception:
        return "\\WindowsApps\\" in str(sys.executable)


EMPAQUETADO = _en_paquete_msix()
if EMPAQUETADO:
    APP_DIR = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "Miraru"
    APP_DIR.mkdir(parents=True, exist_ok=True)
else:
    APP_DIR = Path(sys.executable).parent if FROZEN else Path(__file__).parent


def _traer_datos_de_otra_instalacion(destino: Path, origenes: list[Path]) -> Path | None:
    """Primera vez desde Microsoft Store: si el usuario ya tenía Miraru instalado con el
    comando (%LOCALAPPDATA%\\Miraru ya es el mismo sitio) o con el instalador .exe
    antiguo (%LOCALAPPDATA%\\AnimeTracker), copia su lista. Nunca sobrescribe."""
    import shutil
    if (destino / "anime_tracker.db").exists():
        return None
    for origen in origenes:
        if (origen / "anime_tracker.db").exists() and origen.resolve() != destino.resolve():
            for nombre in ("anime_tracker.db", "anime_tracker.db-wal", "anime_tracker.db-shm", "credentials.json"):
                if (origen / nombre).exists():
                    shutil.copy2(origen / nombre, destino / nombre)
            return origen
    return None


if EMPAQUETADO:
    try:
        _traer_datos_de_otra_instalacion(
            APP_DIR, [Path(os.environ.get("LOCALAPPDATA", "")) / "AnimeTracker"])
    except Exception:
        pass

LOG_FILE = APP_DIR / "anime_tracker.log"

# CWD = APP_DIR (donde están DB, credentials, config)
os.chdir(APP_DIR)

# sys.path: FROZEN_DIR primero para que los imports funcionen
for p in [str(FROZEN_DIR), str(FROZEN_DIR / "scrapers")]:
    if p not in sys.path:
        sys.path.insert(0, p)

# protobuf (Google Sheets) en Python puro: su módulo nativo es otra DLL sin firma
# que el Control inteligente de aplicaciones de Windows podría bloquear.
os.environ.setdefault("PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION", "python")

# Env vars para todos los módulos
os.environ.update({
    "ANIME_FROZEN_DIR": str(FROZEN_DIR),
    "ANIME_APP_DIR":    str(APP_DIR),
    "ANIME_DB_PATH":    str(APP_DIR / "anime_tracker.db"),
    "ANIME_EMPAQUETADO": "1" if EMPAQUETADO else "",
})

HOST_LOCAL   = "127.0.0.1"   # solo PC
HOST_NETWORK = "0.0.0.0"    # red local (móvil)
# Host con el que SIEMPRE nos conectamos como cliente (comprobar puerto, abrir
# navegador). Aunque uvicorn escuche en 0.0.0.0 (modo móvil), 0.0.0.0 no es una
# dirección válida para *conectar* desde el navegador en Windows — hay que usar
# loopback. Antes se usaba HOST (0.0.0.0) y eso provocaba timeout falso de 40s
# y abría http://0.0.0.0:8765 (que no carga).
CONNECT_HOST = "127.0.0.1"
PORT = 8765

def _get_host() -> str:
    """Si el usuario activó el acceso móvil, escuchar en todas las interfaces."""
    # Leer directamente del fichero config (antes de que main.py cargue la BD)
    db_path = APP_DIR / "anime_tracker.db"
    if not db_path.exists():
        return HOST_LOCAL
    try:
        con = _sqlite3.connect(str(db_path), timeout=3)
        row = con.execute("SELECT value FROM config WHERE key='mobile_enabled'").fetchone()
        con.close()
        return HOST_NETWORK if (row and row[0] == "1") else HOST_LOCAL
    except Exception:
        return HOST_LOCAL

HOST = HOST_LOCAL  # se actualiza en main() antes de arrancar

# ── Stdout/stderr seguros (son None en --noconsole) ───────────────────────────
if sys.stdout is None:
    sys.stdout = io.StringIO()
if sys.stderr is None:
    sys.stderr = io.StringIO()


# ── Logging ───────────────────────────────────────────────────────────────────
def log(msg: str):
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


# ── Red ───────────────────────────────────────────────────────────────────────
def puerto_en_uso(port: int) -> bool:
    # Siempre por loopback: aunque el server escuche en 0.0.0.0, conectamos por
    # 127.0.0.1 (0.0.0.0 no es conectable como cliente en Windows).
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex((CONNECT_HOST, port)) == 0



# ── Servidor ──────────────────────────────────────────────────────────────────
_server_error: str = ""
_server_ready  = threading.Event()   # señal cuando uvicorn está listo
_server_failed = threading.Event()   # señal cuando falla al arrancar


def _load_app():
    """
    Carga la FastAPI app desde main.py usando importlib.
    Esto funciona aunque main.py esté en FROZEN_DIR/_internal/ o en FROZEN_DIR.
    """
    import importlib.util

    # Buscar main.py en posibles ubicaciones
    # En PyInstaller --onedir, FROZEN_DIR ya ES _internal/
    # así que main.py debería estar directamente en FROZEN_DIR
    candidates = [
        FROZEN_DIR / "main.py",
        APP_DIR / "_internal" / "main.py",
        APP_DIR / "main.py",
        FROZEN_DIR.parent / "main.py",
    ]
    main_path = None
    for c in candidates:
        if c.exists():
            main_path = c
            break

    if main_path is None:
        raise FileNotFoundError(
            "No se encontró main.py.\n"
            "Buscado en:\n" + "\n".join(str(c) for c in candidates)
        )

    log(f"Candidatos buscados: {[str(c) for c in candidates]}")
    log(f"Cargando main.py desde: {main_path}")
    spec = importlib.util.spec_from_file_location("main", str(main_path))
    module = importlib.util.module_from_spec(spec)
    sys.modules["main"] = module
    spec.loader.exec_module(module)
    return module.app


def _run_server():
    global _server_error
    try:
        import logging
        logging.basicConfig(
            level=logging.WARNING,
            format="%(asctime)s %(levelname)s %(message)s",
            handlers=[logging.FileHandler(str(LOG_FILE), encoding="utf-8", mode="a")],
        )

        log("Importando uvicorn…")
        import uvicorn

        log("Cargando app FastAPI…")
        app = _load_app()
        _APP["app"] = app

        log(f"Arrancando servidor en {HOST}:{PORT}")
        _server_ready.set()   # señalizar que uvicorn está a punto de arrancar
        uvicorn.run(
            app,
            host=HOST,    # 127.0.0.1 o 0.0.0.0 según configuración
            port=PORT,
            log_config=None,
            log_level="warning",
            reload=False,
            access_log=False,
        )
    except Exception:
        _server_error = traceback.format_exc()
        log(f"ERROR en servidor:\n{_server_error}")
        print(f"[SERVER ERROR]\n{_server_error}", file=sys.stderr)
        _server_failed.set()   # señalizar fallo para que main() no espere timeout


# v2.18.48: dirección corta «http://miraru.localhost/app» (sin «:8765»). El
# navegador lleva *.localhost a este PC; sin puerto va al 80. Si el 80 está
# libre, Miraru escucha también ahí (solo en este PC, misma app, sin repetir el
# arranque); si no, todo sigue en el 8765 como siempre. No hace falta ser
# administrador ni tocar el archivo hosts (eso sí lo pediría «miraru.local»).
PUERTO_CORTO = 80
_APP: dict = {}     # la app ya cargada (cargarla dos veces repetiría main.py)


def _run_servidor_corto():
    if os.environ.get("MIRARU_SIN_PUERTO_CORTO") == "1":
        return
    if puerto_en_uso(PUERTO_CORTO):
        log(f"Puerto {PUERTO_CORTO} ocupado: Miraru sigue en el {PORT}")
        return
    try:
        import uvicorn
        app = _APP.get("app")
        if app is None:
            return
        servidor = uvicorn.Server(uvicorn.Config(app, host=HOST_LOCAL, port=PUERTO_CORTO, lifespan="off",
                                                 log_config=None, log_level="warning", access_log=False))
        os.environ["MIRARU_PUERTO_CORTO"] = str(PUERTO_CORTO)
        log(f"Dirección corta: http://miraru.localhost/ (puerto {PUERTO_CORTO})")
        servidor.run()
    except BaseException as e:  # noqa: BLE001 (SystemExit si no puede abrir el puerto)
        os.environ.pop("MIRARU_PUERTO_CORTO", None)
        log(f"Dirección corta no disponible ({type(e).__name__}: {e}); sigue en el {PORT}")


def iniciar_servidor_corto():
    t = threading.Thread(target=_run_servidor_corto, daemon=True, name="uvicorn-80")
    t.start()
    return t


def iniciar_servidor_hilo():
    t = threading.Thread(target=_run_server, daemon=True, name="uvicorn")
    t.start()
    return t


# ── UI de error ───────────────────────────────────────────────────────────────
def mostrar_error(titulo: str, msg: str):
    # Siempre escribir a stderr para que arranque.log lo capture (VBS redirect)
    print(f"[ERROR] {titulo}: {msg}", file=sys.stderr)
    log(f"ERROR: {titulo}: {msg}")
    try:
        import tkinter as tk
        from tkinter import messagebox
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror(titulo, msg)
        root.destroy()
    except Exception:
        pass  # ya logueado arriba


# ── Desinstalación ─────────────────────────────────────────────────────────────
APP_NAME = "Miraru"
# Nombres antiguos: el instalador previo creaba los accesos como "Anime Tracker.lnk".
# Hay que borrarlos también o quedan huérfanos al desinstalar tras el rebrand.
APP_NAME_LEGACY = ["Anime Tracker"]
# EXE_NAME y REG_KEY conservan el identificador histórico a propósito: cambiarlos
# rompería la desinstalación de las instalaciones ya existentes.
EXE_NAME = "AnimeTracker.exe"
REG_KEY  = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\AnimeTracker"
# Instalación con install.ps1 (Python firmado + código, sin .exe propio): su clave
# de "Aplicaciones instaladas" y el archivo que la marca como instalación real.
REG_KEY_PS = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Miraru"
MARCA_INSTALACION = ".miraru-instalado"


def _confirm(msg: str, default: bool = True) -> bool:
    # MIRARU_SIN_DIALOGOS=1: pruebas automáticas (CI), responde "sí" sin ventana.
    if os.environ.get("MIRARU_SIN_DIALOGOS") == "1":
        log(f"(sin diálogos) {msg!r} -> sí")
        return True
    try:
        import tkinter as tk
        from tkinter import messagebox
        root = tk.Tk(); root.withdraw()
        ans = messagebox.askyesno(APP_NAME, msg)
        root.destroy()
        return bool(ans)
    except Exception:
        return default


def _info(msg: str):
    if os.environ.get("MIRARU_SIN_DIALOGOS") == "1":
        log(msg)
        return
    try:
        import tkinter as tk
        from tkinter import messagebox
        root = tk.Tk(); root.withdraw()
        messagebox.showinfo(APP_NAME, msg)
        root.destroy()
    except Exception:
        log(msg)


class _SinPantalla(Exception):
    """Arranque en segundo plano: sin «Abriendo Miraru…»."""


def _ruta_pedida() -> str:
    """v2.18.10: `--abrir /app#anime=…` (la lista «Continuar viendo» de Windows).
    Solo rutas de Miraru (empiezan por «/»), nunca otra web."""
    args = sys.argv[1:]
    if "--abrir" in args:
        i = args.index("--abrir")
        if i + 1 < len(args) and args[i + 1].startswith("/") and not args[i + 1].startswith("//"):
            return args[i + 1]
    return ""


def _en_segundo_plano() -> bool:
    """v2.18.12: abierto solo al encender el PC → ni navegador ni pantalla de arranque."""
    try:
        import bandeja
        return bandeja.en_segundo_plano()
    except Exception:  # noqa: BLE001
        return "--segundo-plano" in sys.argv[1:]


def _abrir_navegador(ruta: str | None = None, forzar: bool = False):
    """Abre Miraru en el navegador, salvo con MIRARU_NO_BROWSER=1 (pruebas del
    .exe, o arrancarlo en segundo plano solo para los avisos Web Push).
    v2.18.20: `forzar` (lo que pides tú desde el icono del reloj, el menú o un
    aviso) abre siempre: MIRARU_NO_BROWSER solo evita abrirlo al arrancar."""
    if os.environ.get("MIRARU_NO_BROWSER") == "1" and not forzar:
        log("MIRARU_NO_BROWSER=1 — no se abre el navegador")
        return
    ruta = _ruta_pedida() if ruta is None else ruta
    if ruta and (not ruta.startswith("/") or ruta.startswith("//")):
        ruta = ""
    url = f"http://{CONNECT_HOST}:{PORT}" + ruta
    # v2.17.7: en el navegador que elegiste (Más → Navegador); si no, el predeterminado.
    try:
        import navegadores
        con = navegadores.abrir(url)
        log(f"Navegador: {con or 'predeterminado'}")
    except Exception as e:  # noqa: BLE001
        log(f"navegadores: {e} — se usa el predeterminado")
        webbrowser.open(url)


def _pestana_ya_abierta(espera: float = 12.0, paso: float = 0.5,
                        espera_normal: float = 2.5) -> bool:
    """¿Hay ya una pestaña de Miraru esperando al servidor? Si la hay, no se abre otra.

    - Tras actualizar desde la app (MIRARU_TRAS_ACTUALIZAR=1), la pestaña que lo
      pidió se reconecta sola: se la espera hasta `espera` segundos.
    - v2.12, arranque normal: si quedó una pestaña abierta (p. ej. al apagar el
      PC sin cerrar el navegador), muestra «Miraru está cerrado» y consulta
      /api/actualizacion/espera cada 1,5 s; se la espera `espera_normal` s."""
    tras_actualizar = os.environ.pop("MIRARU_TRAS_ACTUALIZAR", None) == "1"
    limite = espera if tras_actualizar else espera_normal
    inicio = time.time()
    while time.time() - inicio < limite:
        modulo = sys.modules.get("main")
        marca = getattr(modulo, "_pestana_esperando", None) if modulo else None
        if marca and marca.get("ts", 0) >= inicio - 5:
            return True
        time.sleep(paso)
    return False


def _es_carpeta_instalada(carpeta: Path) -> bool:
    """¿Se puede borrar esta carpeta al desinstalar? Solo si es una instalación
    real: la del instalador .exe (AnimeTracker.exe + _internal) o la de
    install.ps1 (archivo de marca). Nunca una copia del código ni la raíz de un disco."""
    if len(carpeta.parts) < 3:
        return False
    exe = (carpeta / EXE_NAME).exists() and (carpeta / "_internal").exists()
    ps1 = (carpeta / MARCA_INSTALACION).exists() and (carpeta / "launcher.py").exists()
    return exe or ps1


def _uninstall():
    """Maneja `AnimeTracker.exe --uninstall` (lo registra el instalador como
    UninstallString). Antes esto abría la app por error: launcher ignoraba argv
    y arrancaba el servidor en vez de desinstalar."""
    log("Desinstalación solicitada (--uninstall)")
    if not _confirm("¿Desinstalar Miraru?\n\n"
                    "Se eliminarán la aplicación y tus datos locales "
                    "(lista de animes, configuración)."):
        log("Desinstalación cancelada por el usuario")
        return

    # 1) Accesos directos (best-effort)
    shortcut_dirs = [
        Path(os.path.expanduser("~")) / "Desktop",
        Path(os.environ.get("USERPROFILE", "")) / "Desktop",
        Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs",
    ]
    for d in shortcut_dirs:
        for nombre in [APP_NAME] + APP_NAME_LEGACY:
            try:
                lnk = d / f"{nombre}.lnk"
                if lnk.exists():
                    lnk.unlink()
            except Exception:
                pass

    # 2) Clave de registro (Agregar o quitar programas)
    for clave in (REG_KEY, REG_KEY_PS):
        try:
            import winreg
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, clave)
        except Exception:
            pass

    # 3) Carpeta de instalación. No podemos borrar el .exe en ejecución, así que
    #    lanzamos un .bat desacoplado que espera a que cerremos y hace rmdir.
    #    Guardas: solo si parece una instalación real (evita borrados accidentales).
    install_dir = APP_DIR
    safe = _es_carpeta_instalada(install_dir)
    if safe:
        try:
            import subprocess
            import tempfile
            bat = Path(tempfile.gettempdir()) / "_at_uninstall.bat"
            bat.write_text(
                "@echo off\r\n"
                # Salir de la carpeta antes de borrarla: si el proceso está
                # "dentro", Windows la deja vacía pero no la elimina.
                'cd /d "%TEMP%"\r\n'
                "ping 127.0.0.1 -n 3 >nul\r\n"          # esperar ~2s a que cierre
                f'rmdir /s /q "{install_dir}"\r\n'
                'del "%~f0"\r\n',
                encoding="utf-8",
            )
            DETACHED_PROCESS = 0x00000008
            subprocess.Popen(["cmd", "/c", str(bat)], cwd=tempfile.gettempdir(),
                             creationflags=DETACHED_PROCESS, close_fds=True)
        except Exception as e:
            log(f"No se pudo programar el borrado de la carpeta: {e}")
    else:
        log(f"Carpeta no parece instalación válida, no se borra: {install_dir}")

    _info("Miraru se ha desinstalado.")
    sys.exit(0)


# ── Main ──────────────────────────────────────────────────────────────────────
_FALLOS = None


def _vigilar_fallos():
    """v2.18.42: la Store contó 2 cierres y 5 cuelgues «sin categorizar» (sin
    detalles). Ahora, si Miraru se cae o un hilo falla, queda escrito en
    fallos.log, en tu carpeta de Miraru y solo ahí (no se manda a ningún sitio)."""
    global _FALLOS
    try:
        import faulthandler
        import threading as _th
        import traceback
        _FALLOS = open(APP_DIR / "fallos.log", "a", encoding="utf-8")  # noqa: SIM115
        if (APP_DIR / "fallos.log").stat().st_size > 2_000_000:
            _FALLOS.close()
            _FALLOS = open(APP_DIR / "fallos.log", "w", encoding="utf-8")  # noqa: SIM115
        # Cierres «duros» (C, memoria). En Windows no: faulthandler apunta también las
        # excepciones que Windows ya resuelve solo (al crear la ventana oculta salían
        # «access violation» en cada arranque sin que pasara nada) y llenaba el
        # archivo de falsas alarmas. Allí los cierres duros los cuenta la Store.
        if sys.platform != "win32":
            faulthandler.enable(_FALLOS)

        def _escribir(titulo, tipo, valor, tb):
            try:
                _FALLOS.write(f"\n[{time.strftime('%Y-%m-%d %H:%M:%S')}] {titulo}\n")
                _FALLOS.write("".join(traceback.format_exception(tipo, valor, tb)))
                _FALLOS.flush()
            except Exception:  # noqa: BLE001
                pass
        _anterior = sys.excepthook
        sys.excepthook = lambda t, v, tb: (_escribir("Error sin capturar", t, v, tb), _anterior(t, v, tb))
        _th.excepthook = lambda a: _escribir(f"Error en el hilo {getattr(a.thread, 'name', '?')}",
                                             a.exc_type, a.exc_value, a.exc_traceback)
    except Exception as e:  # noqa: BLE001
        log(f"fallos.log: {e}")


def main():
    global HOST   # debe declararse antes de cualquier lectura o escritura

    # v2.18.23: el .exe también atiende los botones de los avisos (miraru://…),
    # antes de tocar el log del Miraru que ya está abierto.
    # (v2.18.25: en la Store, Windows abre el .exe con la dirección miraru://… tal cual.)
    if "--url" in sys.argv[1:] or any(a.lower().startswith("miraru:") for a in sys.argv[1:]):
        import miraru_url
        sys.exit(miraru_url.main(sys.argv[1:]))

    # v2.18.52: el registro anterior se guarda como anime_tracker.log.1 (antes se
    # vaciaba al arrancar y se perdía lo que había pasado antes de reiniciar).
    try:
        if LOG_FILE.exists() and LOG_FILE.stat().st_size > 0:
            os.replace(LOG_FILE, LOG_FILE.with_name(LOG_FILE.name + ".1"))
        LOG_FILE.write_text("", encoding="utf-8")
    except Exception:
        pass

    # Desinstalación: el instalador registra `AnimeTracker.exe --uninstall`.
    if "--uninstall" in sys.argv[1:]:
        _uninstall()
        return

    log("Miraru iniciando…")
    _vigilar_fallos()
    log(f"FROZEN_DIR = {FROZEN_DIR}")
    log(f"APP_DIR    = {APP_DIR}")
    log(f"sys.path   = {sys.path[:4]}")

    # Si ya hay instancia corriendo, abrir navegador y salir
    segundo_plano = _en_segundo_plano()
    if puerto_en_uso(PORT):
        if segundo_plano:
            log("Ya estaba abierto y se pidió segundo plano: nada que hacer")
            return
        log("Puerto en uso — abriendo navegador")
        _abrir_navegador()
        return

    # v2.17: el servidor principal escucha siempre solo en este PC. Si el
    # acceso móvil está activado, main.py abre además la IP de la WiFi (y se
    # puede activar sin reiniciar): ver acceso_movil.py.
    HOST = HOST_LOCAL
    os.environ["MIRARU_PUERTO"] = str(PORT)
    log("Acceso móvil activado: se abrirá también en la WiFi" if _get_host() == HOST_NETWORK
        else "Modo local (solo PC)")

    hilo = iniciar_servidor_hilo()

    # v2.17.9 (Windows): «Abriendo Miraru…» mientras arranca (ver ventana_windows.py)
    listo = threading.Event()
    try:
        import ventana_windows
        if segundo_plano:
            # v2.18.31: antes decía «al encender el PC» también en un reinicio a mano.
            try:
                import bandeja as _b
                al_encender = _b.arrancado_con_windows()
            except Exception:  # noqa: BLE001
                al_encender = False
            log("En segundo plano (icono junto al reloj)" + (" · abierto al encender el PC" if al_encender else ""))
            raise _SinPantalla
        ventana_windows.pantalla_de_arranque(
            listo, FROZEN_DIR / "static" / "extension-animeav1" / "iconos" / "48.png", log=log)
    except _SinPantalla:
        pass
    except Exception as e:  # noqa: BLE001
        ventana_windows = None
        log(f"ventana_windows: {e}")

    # Esperar hasta que el servidor señalice inicio o fallo (máx 10s)
    # _server_ready se activa justo antes de uvicorn.run()
    # _server_failed se activa si hay una excepción (antes o después de _server_ready)
    started = _server_ready.wait(timeout=10)
    if not started or _server_failed.is_set():
        listo.set()
        mostrar_error(
            "Error al iniciar Miraru",
            f"El servidor no pudo arrancar:\n\n{_server_error[:600]}\n\n"
            f"Log completo:\n{LOG_FILE}"
        )
        sys.exit(1)

    # Esperar a que el puerto esté disponible, comprobando también _server_failed
    # (race condition: uvicorn puede fallar DESPUÉS de que _server_ready se active)
    fin = time.time() + 40
    puerto_listo = False
    while time.time() < fin:
        if _server_failed.is_set():
            listo.set()
            mostrar_error(
                "Error al iniciar Miraru",
                f"El servidor se cerró inesperadamente:\n\n{_server_error[:600]}\n\n"
                f"Log: {LOG_FILE}"
            )
            sys.exit(1)
        if puerto_en_uso(PORT):
            puerto_listo = True
            break
        time.sleep(0.3)

    if not puerto_listo:
        listo.set()
        mostrar_error(
            "Miraru — Tiempo agotado",
            f"El servidor no respondió en 40 segundos.\n\n"
            f"{_server_error[:400] or 'Sin detalles.'}\n\n"
            f"Log: {LOG_FILE}"
        )
        sys.exit(1)

    iniciar_servidor_corto()

    if segundo_plano:
        log("Servidor listo — en segundo plano, sin abrir el navegador")
    elif not _ruta_pedida() and _pestana_ya_abierta():
        log("Servidor listo — ya había una pestaña de Miraru abierta y se ha reconectado")
    else:
        log("Servidor listo — abriendo navegador")
        _abrir_navegador()

    listo.set()

    # v2.17.9 (Windows): ventana oculta que contesta a Windows al apagar, reiniciar
    # o actualizar desde la Store (antes, sin ventana, contaba como «no responde»).
    def _al_cerrar(motivo: str) -> None:
        try:
            import sqlite3
            con = sqlite3.connect(str(APP_DIR / "anime_tracker.db"), timeout=2)
            con.execute("PRAGMA wal_checkpoint(TRUNCATE)")   # la base de datos, entera en disco
            con.close()
        except Exception:  # noqa: BLE001
            pass
    try:
        if ventana_windows and ventana_windows.bucle_de_mensajes(hilo.is_alive, _al_cerrar, log=log,
                                                                 abrir=lambda r="": _abrir_navegador(r, forzar=True)):
            return
    except Exception as e:  # noqa: BLE001
        log(f"bucle de mensajes: {e}")
    try:
        while hilo.is_alive():
            time.sleep(1)
    except KeyboardInterrupt:
        log("Cerrando…")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        # Capturar cualquier crash inesperado para que arranque.log
        # (VBS redirect de stdout/stderr) NO quede vacío.
        err = traceback.format_exc()
        log(f"CRASH FATAL:\n{err}")
        print(f"CRASH FATAL:\n{err}", file=sys.stderr)
        sys.exit(1)
