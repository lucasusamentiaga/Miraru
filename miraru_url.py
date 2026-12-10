"""Lo que abre Windows al pulsar un aviso moderno de Miraru (v2.18.23).

    pythonw miraru_url.py "miraru://visto?nombre=…&ep=5&k=…" --puerto 8765

Se lo pasa a Miraru (solo 127.0.0.1) y termina. Si Miraru está cerrado (el
aviso se quedó en el centro de notificaciones), lo abre en segundo plano y
espera a que conteste. Sin dependencias: tiene que arrancar en un momento.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ACCIONES = {"visto", "abrir", "ping"}


def leer(url: str) -> dict:
    """miraru://visto?nombre=X&ep=5&k=… → {"accion": "visto", "nombre": "X", "ep": "5", "k": "…"}"""
    u = urllib.parse.urlsplit((url or "").strip())
    if u.scheme.lower() != "miraru":
        return {}
    accion = (u.netloc or u.path.strip("/")).lower()
    if accion not in ACCIONES:
        return {}
    datos = {k: v[-1] for k, v in urllib.parse.parse_qs(u.query).items()}
    return {**datos, "accion": accion}


def _post(puerto: int, datos: dict, timeout: float = 8) -> dict:
    req = urllib.request.Request(f"http://127.0.0.1:{puerto}/api/toast/accion",
                                 data=json.dumps(datos).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:   # noqa: S310 (solo 127.0.0.1)
        return json.loads(r.read() or b"{}")


def _abrir_miraru() -> None:
    """Miraru estaba cerrado: se abre en segundo plano (como al encender el PC)."""
    aqui = Path(__file__).resolve().parent
    if getattr(sys, "frozen", False):
        orden = [sys.executable, "--segundo-plano"]
    else:
        exe = Path(sys.executable)
        w = exe.with_name("pythonw.exe")
        orden = [str(w if w.exists() else exe), str(aqui / "launcher.py"), "--segundo-plano"]
    subprocess.Popen(orden, cwd=str(aqui), close_fds=True,   # noqa: S603
                     creationflags=0x08000000 if sys.platform == "win32" else 0)


def main(argv: list[str]) -> int:
    url = next((a for a in argv if a.lower().startswith("miraru:")), "")
    puerto = 8765
    if "--puerto" in argv:
        try:
            puerto = int(argv[argv.index("--puerto") + 1])
        except (IndexError, ValueError):
            pass
    datos = leer(url)
    if not datos:
        return 2
    for intento in range(2):
        try:
            _post(puerto, datos)
            return 0
        except urllib.error.HTTPError:
            return 1                       # contestó (clave mala, anime que ya no está…)
        except (urllib.error.URLError, OSError):
            if intento:
                return 1
            _abrir_miraru()
            fin = time.time() + 40
            while time.time() < fin:
                time.sleep(1)
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{puerto}/api/health", timeout=2):   # noqa: S310
                        break
                except (urllib.error.URLError, OSError):
                    continue
    return 1


if __name__ == "__main__":
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    sys.exit(main(sys.argv[1:]))
