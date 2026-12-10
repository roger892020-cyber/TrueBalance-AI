"""Autoriza el SANDBOX de QuickBooks una vez y guarda los tokens en .qbo_tokens.json.

    python scripts/qbo_autorizar.py               # abre el navegador; no imprime la URL de autorización
    python scripts/qbo_autorizar.py --mostrar-url # solo si el navegador no se abre: imprime la URL (no la compartas)

Abre el navegador, entras con tu cuenta de Intuit Developer, eliges la compañía de sandbox y listo.
Usa QBO_CLIENT_ID / QBO_CLIENT_SECRET (claves de Development) y QBO_REDIRECT_URI, que debe estar registrado
EXACTAMENTE igual en la app de Intuit (p. ej. http://localhost:8765/callback).

Seguridad (revisión 2026-12-10): el flujo OAuth 2.0 es el mismo (código de autorización + «state» aleatorio comprobado
en el callback), pero la terminal ya no muestra la URL de autorización (lleva client_id, redirect_uri y state), ni el
ID completo de la compañía, ni el cuerpo de un error de Intuit. Los tokens solo se escriben en .qbo_tokens.json.
"""
from __future__ import annotations

import json
import secrets
import sys
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from vetagent.config import Config  # noqa: E402

AUTORIZAR = "https://appcenter.intuit.com/connect/oauth2"
TOKENS = "https://oauth.platform.intuit.com/oauth2/v1/tokens/bearer"
SCOPE = "com.intuit.quickbooks.accounting"


def url_autorizacion(config: Config, estado: str) -> str:
    return AUTORIZAR + "?" + urlencode({"client_id": config.qbo_client_id, "response_type": "code", "scope": SCOPE,
                                        "redirect_uri": config.qbo_redirect_uri, "state": estado})


def manejador(ruta: str, estado: str, resultado: dict) -> type[BaseHTTPRequestHandler]:
    class Callback(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            q = parse_qs(urlparse(self.path).query)
            if urlparse(self.path).path != ruta:
                self.send_response(404)
                self.end_headers()
                return
            ok = q.get("state", [""])[0] == estado and "code" in q and "realmId" in q
            if ok:
                resultado.update(code=q["code"][0], realm_id=q["realmId"][0])
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(("✅ Listo, ya puedes cerrar esta pestaña." if ok else "✖ Algo falló; vuelve a correr el script.").encode())

        def log_message(self, *args):  # el registro por defecto imprimiría la ruta con el código de autorización
            pass

    return Callback


def enmascarar(valor: str) -> str:
    return "…" + valor[-4:] if len(valor) > 4 else "…"


def main(argv: list[str] | None = None, config: Config | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    for flujo in (sys.stdout, sys.stderr):
        if hasattr(flujo, "reconfigure"):
            flujo.reconfigure(encoding="utf-8", errors="replace")
    config = config or Config.desde_entorno()
    if not config.qbo_client_id or not config.qbo_client_secret:
        print("✖ Faltan QBO_CLIENT_ID y QBO_CLIENT_SECRET en .env")
        return 2
    estado = secrets.token_urlsafe(16)
    redirect = urlparse(config.qbo_redirect_uri)
    resultado: dict = {}
    url = url_autorizacion(config, estado)

    print("Abriendo el navegador para autorizar el sandbox de QuickBooks…")
    abierto = webbrowser.open(url)
    if "--mostrar-url" in argv:
        print("URL de autorización (no la compartas; caduca al terminar este script):\n" + url)
    elif not abierto:
        print("No se pudo abrir el navegador. Vuelve a correr con  --mostrar-url  para ver el enlace en esta terminal.")
    print(f"Esperando la respuesta de Intuit en {redirect.hostname}:{redirect.port or 80}{redirect.path} (Ctrl+C para cancelar)…")

    servidor = HTTPServer((redirect.hostname or "localhost", redirect.port or 80), manejador(redirect.path, estado, resultado))
    try:
        while not resultado:
            servidor.handle_request()
    finally:
        servidor.server_close()

    r = httpx.post(TOKENS, auth=(config.qbo_client_id, config.qbo_client_secret),
                   data={"grant_type": "authorization_code", "code": resultado["code"], "redirect_uri": config.qbo_redirect_uri},
                   headers={"Accept": "application/json"}, timeout=30)
    if r.status_code != 200:
        try:
            codigo = str(r.json().get("error", ""))[:40]
        except ValueError:
            codigo = ""
        print(f"✖ Intuit rechazó el intercambio del código (HTTP {r.status_code}{', ' + codigo if codigo else ''}). "
              "Revisa QBO_CLIENT_ID, QBO_CLIENT_SECRET y que QBO_REDIRECT_URI coincida con la app de Intuit.")
        return 2
    t = r.json()
    config.qbo_tokens_file.write_text(json.dumps({"realm_id": resultado["realm_id"], "access_token": t["access_token"],
                                                  "refresh_token": t["refresh_token"], "expira": time.time() + t["expires_in"]},
                                                 indent=2))
    config.qbo_tokens_file.chmod(0o600)
    print(f"✅ Sandbox autorizado (compañía {enmascarar(resultado['realm_id'])}). Tokens guardados en "
          f"{config.qbo_tokens_file.name} (fuera de Git; no lo compartas).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
