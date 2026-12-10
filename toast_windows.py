"""Avisos modernos de Windows, con botones (v2.18.23).

Los avisos de antes eran «globos» del icono del reloj: solo texto, y para
marcar el episodio había que pulsarlo, abrir Miraru y confirmar. Ahora son
notificaciones de Windows 10/11 de verdad:

- con la portada del anime a la izquierda y el logo y el nombre «Miraru»;
- con botones: «Marcar ep N como visto» (lo marca sin abrir nada) y
  «Abrir su ficha»;
- se quedan en el centro de notificaciones y Windows deja apagarlas solo para
  Miraru (Configuración › Notificaciones › Miraru).

Cómo, sin dependencias:

- Identidad: `HKCU\\Software\\Classes\\AppUserModelId\\Miraru.Avisos` con el
  nombre y el icono (lo mismo que hace el Windows App SDK con las apps que no
  son de la Store).
- Mostrar: PowerShell 5.1 (viene con Windows) con las clases WinRT de
  notificaciones, sin ventana.
- Botones: abren `miraru://…` (protocolo registrado en HKCU para este usuario),
  que lanza `miraru_url.py`, que se lo pasa a Miraru (127.0.0.1) con una clave
  aleatoria: una web no puede marcar episodios abriendo un enlace miraru://.

v2.18.25: también en la versión de la Store. Ahí la identidad es la del
paquete (`<familia>!Miraru`, sin tocar el registro) y el protocolo miraru:// lo
declara el manifiesto (build_msix.py); la portada no va (el paquete guarda los
archivos en su carpeta virtual, que el Windows que dibuja el aviso no ve).
Si algo falla, quien llama usa el aviso de antes.
"""
from __future__ import annotations

import base64
import hashlib
import logging
import os
import secrets
import subprocess
import sys
import threading
import urllib.parse
from pathlib import Path
from typing import Optional
from xml.sax.saxutils import escape

log = logging.getLogger("miraru.toast")

ES_WINDOWS = sys.platform == "win32"
AUMID = "Miraru.Avisos"
PROTOCOLO = "miraru"
CLAVE_CFG = "toast_clave"
_lock = threading.Lock()
_estado: dict = {"registrado": False}


def _db():
    import database as db
    return db


def clave() -> str:
    """La clave que llevan los enlaces miraru:// (se crea la primera vez)."""
    db = _db()
    k = db.get_config(CLAVE_CFG) or ""
    if len(k) < 20:
        k = secrets.token_urlsafe(24)
        db.set_config(CLAVE_CFG, k)
    return k


def clave_valida(k: str) -> bool:
    import hmac
    actual = _db().get_config(CLAVE_CFG) or ""
    return bool(actual) and hmac.compare_digest(str(k or ""), actual)


def _en_paquete() -> bool:
    try:
        import bandeja
        return bandeja.en_paquete()
    except Exception:  # noqa: BLE001
        return False


def aumid() -> str:
    """La identidad de los avisos: la del paquete en la Store; la nuestra si no."""
    if _en_paquete():
        try:
            import ctypes
            n = ctypes.c_uint32(0)
            ctypes.windll.kernel32.GetCurrentPackageFamilyName(ctypes.byref(n), None)
            buf = ctypes.create_unicode_buffer(n.value + 1)
            if ctypes.windll.kernel32.GetCurrentPackageFamilyName(ctypes.byref(n), buf) == 0 and buf.value:
                return f"{buf.value}!Miraru"
        except Exception:  # noqa: BLE001
            pass
    return AUMID


def disponible() -> bool:
    """¿Se usan los avisos modernos? (Windows, sin apagarlos a mano)."""
    if not ES_WINDOWS or os.environ.get("MIRARU_SIN_TOAST") == "1":
        return False
    try:
        return _db().get_config("avisos_modernos") != "0"
    except Exception:  # noqa: BLE001
        return False


def notificaciones_apagadas() -> Optional[str]:
    """¿Windows deja enseñar avisos? None = sí (o no se sabe); "todas" = el usuario
    apagó las notificaciones de todo el PC; "miraru" = solo las de Miraru."""
    if not ES_WINDOWS:
        return None
    try:
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\PushNotifications") as k:
                if int(winreg.QueryValueEx(k, "ToastEnabled")[0]) == 0:
                    return "todas"
        except OSError:
            pass
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Notifications\Settings" + "\\" + aumid()) as k:
                if int(winreg.QueryValueEx(k, "Enabled")[0]) == 0:
                    return "miraru"
        except OSError:
            pass
    except Exception:  # noqa: BLE001
        return None
    return None


def _ruta_logo() -> str:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    for nombre in ("static/logo.png", "static/icon-192.png"):
        p = base / nombre
        if p.is_file():
            return str(p)
    return ""


def orden_protocolo(puerto: int) -> str:
    """Lo que lanza Windows al pulsar un botón: miraru_url.py (o el .exe con --url)."""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --url "%1" --puerto {int(puerto)}'
    exe = Path(sys.executable)
    w = exe.with_name("pythonw.exe")
    script = Path(__file__).resolve().parent / "miraru_url.py"
    return f'"{w if w.exists() else exe}" "{script}" "%1" --puerto {int(puerto)}'


def registrar(puerto: int = 8765) -> bool:
    """Nombre e icono de los avisos y el protocolo miraru:// (solo este usuario)."""
    if not disponible():
        return False
    if _en_paquete():                 # la Store: identidad y protocolo los da el paquete
        clave()
        _estado["registrado"] = True
        return True
    try:
        import winreg
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\AppUserModelId" + "\\" + AUMID) as k:
            winreg.SetValueEx(k, "DisplayName", 0, winreg.REG_SZ, "Miraru")
            logo = _ruta_logo()
            if logo:
                winreg.SetValueEx(k, "IconUri", 0, winreg.REG_SZ, logo)
            winreg.SetValueEx(k, "IconBackgroundColor", 0, winreg.REG_SZ, "FF140A26")
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes" + "\\" + PROTOCOLO) as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, "URL:Miraru")
            winreg.SetValueEx(k, "URL Protocol", 0, winreg.REG_SZ, "")
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER,
                              r"Software\Classes" + "\\" + PROTOCOLO + r"\shell\open\command") as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, orden_protocolo(puerto))
        clave()
        _estado["registrado"] = True
        return True
    except Exception as e:  # noqa: BLE001
        log.warning("Avisos modernos: no se pudo registrar: %s", e)
        return False


# ── Construir el aviso ──────────────────────────────────────────────────────
def enlace(accion: str, **datos) -> str:
    """miraru://<accion>?…&k=<clave>"""
    q = urllib.parse.urlencode({**{k: v for k, v in datos.items() if v not in (None, "")}, "k": clave()})
    return f"{PROTOCOLO}://{accion}?{q}"


def xml_aviso(titulo: str, texto: str, al_pulsar: str, botones: list[tuple[str, str]] = (),
              imagen: str = "", atribucion: str = "") -> str:
    """El XML de Windows (ToastGeneric). `botones`: [(texto, enlace miraru://)], hasta 3."""
    a = lambda s: escape(str(s or ""), {'"': "&quot;"})   # noqa: E731
    partes = [f'<toast activationType="protocol" launch="{a(al_pulsar)}">',
              '<visual><binding template="ToastGeneric">',
              f"<text>{a((titulo or 'Miraru')[:120])}</text>",
              f"<text>{a((texto or '')[:250])}</text>"]
    if atribucion:
        partes.append(f'<text placement="attribution">{a(atribucion[:60])}</text>')
    if imagen:
        partes.append(f'<image placement="appLogoOverride" src="{a(Path(imagen).as_uri())}"/>')
    partes.append("</binding></visual>")
    if botones:
        partes.append("<actions>")
        for etiqueta, url in list(botones)[:3]:
            partes.append(f'<action content="{a(etiqueta[:40])}" activationType="protocol" arguments="{a(url)}"/>')
        partes.append("</actions>")
    partes.append("</toast>")
    return "".join(partes)


def _script(xml: str, etiqueta: str) -> str:
    b64 = base64.b64encode(xml.encode("utf-8")).decode()
    et = "".join(c for c in (etiqueta or "m") if c.isalnum() or c in "-_")[:60] or "m"
    return (
        "$ErrorActionPreference='Stop';"
        "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null;"
        "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null;"
        f"$x = New-Object Windows.Data.Xml.Dom.XmlDocument; $x.LoadXml([Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{b64}')));"
        f"$t = New-Object Windows.UI.Notifications.ToastNotification $x; $t.Tag='{et}'; $t.Group='miraru';"
        f"$n = [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('{aumid()}');"
        "if ($n.Setting -ne 'Enabled') { Write-Output ('apagado:' + $n.Setting); exit 3 };"
        "$n.Show($t); Write-Output 'ok'"
    )


def mostrar(titulo: str, texto: str, al_pulsar: str, botones: list[tuple[str, str]] = (),
            imagen: str = "", etiqueta: str = "") -> bool:
    """Enseña el aviso. False si no se pudo (quien llama usa el globo de antes)."""
    if not disponible():
        return False
    if not _estado["registrado"]:
        registrar(int(os.environ.get("MIRARU_PUERTO") or 8765))
    xml = xml_aviso(titulo, texto, al_pulsar, botones, "" if _en_paquete() else imagen)
    orden = ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
             "-EncodedCommand", base64.b64encode(_script(xml, etiqueta).encode("utf-16-le")).decode()]
    try:
        with _lock:
            r = subprocess.run(orden, capture_output=True, timeout=20, creationflags=0x08000000)  # CREATE_NO_WINDOW
        salida = (r.stdout or b"").decode("utf-8", "ignore").strip()
        if r.returncode == 0 and salida.endswith("ok"):
            return True
        log.info("Avisos modernos: Windows no lo enseñó (%s %s)", r.returncode,
                 salida[-120:] or (r.stderr or b"").decode("utf-8", "ignore")[-200:])
    except Exception as e:  # noqa: BLE001
        log.warning("Avisos modernos: %s", e)
    return False


def portada(url: str) -> str:
    """La portada del anime en un archivo (Windows no las baja de internet para
    estas apps). "" si no se puede: el aviso sale sin ella."""
    if not url or not url.startswith(("http://", "https://")):
        return ""
    try:
        carpeta = Path(os.environ.get("ANIME_APP_DIR") or Path(__file__).resolve().parent) / "cache" / "avisos"
        carpeta.mkdir(parents=True, exist_ok=True)
        ruta = carpeta / (hashlib.sha1(url.encode()).hexdigest()[:16] + ".jpg")
        if ruta.is_file() and ruta.stat().st_size > 500:
            return str(ruta)
        from scrapers import net
        r = net.make_session(total=1).get(url, timeout=6)
        if r.status_code == 200 and len(r.content) > 500 and len(r.content) < 3_000_000:
            ruta.write_bytes(r.content)
            return str(ruta)
    except Exception:  # noqa: BLE001
        pass
    return ""
