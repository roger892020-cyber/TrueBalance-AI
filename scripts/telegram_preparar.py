"""Preparar Telegram sin mostrar el token (copia de trabajo; pendiente de revisión de Fabián).

    python scripts/telegram_preparar.py              # revisión LOCAL de .env: no se conecta a nada
    python scripts/telegram_preparar.py --obtener-id # consulta al PROPIO bot quién le escribió por chat privado

--obtener-id hace solo dos llamadas de lectura a la API de Telegram con el token de .env:
  getMe       → muestra de qué bot es el token; si TELEGRAM_BOT_USERNAME está en .env y no coincide, se detiene;
  getUpdates  → lista los mensajes recientes (sin «offset»: no los marca como leídos ni los consume).
No envía mensajes, no cambia el webhook, no llama a Gemini ni a ningún otro servicio.
El token nunca se imprime: cualquier error se muestra con el token reemplazado por <token oculto>.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
_FORMATO_TOKEN = re.compile(r"\d{6,12}:[A-Za-z0-9_-]{30,}")


def ocultar(texto: str, token: str) -> str:
    """Quita el token (y cualquier cosa con forma de token) de un texto antes de mostrarlo."""
    if token:
        texto = texto.replace(token, "<token oculto>")
    return _FORMATO_TOKEN.sub("<token oculto>", texto)


def revisar(entorno: dict[str, str]) -> tuple[list[str], bool]:
    """Revisión local: estado de cada variable SIN su valor. Devuelve (líneas, listo_para_obtener_id)."""
    token = entorno.get("TELEGRAM_BOT_TOKEN", "").strip()
    crudo = entorno.get("TELEGRAM_USUARIOS_PERMITIDOS", "")
    partes = [p for p in crudo.replace(" ", "").split(",") if p]
    ids = [p for p in partes if p.isdigit()]
    invalidos = len(partes) - len(ids)
    modo = entorno.get("MODO", "demo").strip().lower() or "demo"
    correos = entorno.get("ENVIAR_CORREOS", "0").strip()
    lineas = [
        "TELEGRAM_BOT_TOKEN: " + ("configurado, formato válido" if _FORMATO_TOKEN.fullmatch(token)
                                  else "configurado, pero el formato NO parece un token de BotFather" if token
                                  else "VACÍO → pégalo en .env"),
        "TELEGRAM_USUARIOS_PERMITIDOS: " + (f"{len(ids)} ID(s) numérico(s)" if ids else "VACÍO → nadie será atendido")
        + (f"; {invalidos} valor(es) no numérico(s) se IGNORAN" if invalidos else ""),
        "GOOGLE_API_KEY: " + ("configurada" if entorno.get("GOOGLE_API_KEY", "").strip() else "VACÍA (el bot no arrancará)"),
        f"MODO: {modo}" + (" (demostración: QuickBooks y Supabase NO se usan)" if modo == "demo"
                          else " ⚠ NO es demo: usaría Supabase y el sandbox de QuickBooks"),
        f"ENVIAR_CORREOS: {correos}" + (" (los correos quedan en salida_correos/, no salen)" if correos != "1"
                                       else " ⚠ saldrían por SMTP"),
        "PERSISTENCIA: " + (entorno.get("PERSISTENCIA", "memoria").strip().lower() or "memoria"),
    ]
    return lineas, bool(_FORMATO_TOKEN.fullmatch(token))


def remitentes_privados(actualizaciones: list[dict]) -> list[dict]:
    """De la respuesta de getUpdates, solo quien escribió al bot por CHAT PRIVADO (chat.id == from.id). Sin repetidos."""
    vistos: dict[int, dict] = {}
    for a in actualizaciones:
        m = a.get("message") or a.get("edited_message") or {}
        chat, de = m.get("chat") or {}, m.get("from") or {}
        if chat.get("type") != "private" or not de.get("id") or chat.get("id") != de.get("id") or de.get("is_bot"):
            continue
        vistos[de["id"]] = {"id": de["id"], "nombre": " ".join(x for x in (de.get("first_name"), de.get("last_name")) if x),
                            "usuario": de.get("username") or ""}
    return list(vistos.values())


def obtener_id(token: str, esperado: str = "") -> int:
    import httpx  # viene con python-telegram-bot

    base = f"https://api.telegram.org/bot{token}"
    try:
        with httpx.Client(timeout=20) as cliente:
            yo = cliente.get(f"{base}/getMe").json()
            if not yo.get("ok"):
                print("✖ Telegram rechazó el token (getMe):", ocultar(str(yo.get("description", "")), token))
                return 2
            nombre = yo["result"].get("username", "")
            esperado = esperado.strip().lstrip("@")
            if esperado and nombre.lower() != esperado.lower():
                print(f"✖ El token es del bot @{nombre}, no de @{esperado} (TELEGRAM_BOT_USERNAME). Revisa .env; no se consultó nada más.")
                return 2
            print(f"✔ El token corresponde a @{nombre}.")
            r = cliente.get(f"{base}/getUpdates", params={"timeout": 0}).json()
    except Exception as e:  # noqa: BLE001 - se muestra el error sin el token
        print("✖ No se pudo consultar Telegram:", type(e).__name__, ocultar(str(e), token))
        return 2
    if not r.get("ok"):
        desc = ocultar(str(r.get("description", "")), token)
        print("✖ getUpdates falló:", desc)
        if "webhook" in desc.lower():
            print("  El bot tiene un webhook activo. Este proyecto usa polling; no se cambió nada.")
        elif "conflict" in desc.lower():
            print("  Hay otra instancia leyendo el bot (¿el bot está corriendo?). Detenla y repite.")
        return 2
    personas = remitentes_privados(r.get("result", []))
    if not personas:
        print(f"ℹ No hay mensajes privados recientes. Abre @{nombre} en Telegram, pulsa Iniciar (o escribe «hola»)\n"
              "  y vuelve a correr este comando. Telegram guarda los mensajes pendientes unas 24 horas.")
        return 1
    print("Personas que escribieron al bot por chat privado:")
    for p in personas:
        print(f"  ID {p['id']}  ·  {p['nombre'] or '(sin nombre)'}" + (f"  ·  @{p['usuario']}" if p["usuario"] else ""))
    print("Copia TU número en .env → TELEGRAM_USUARIOS_PERMITIDOS=<id>  (varios: separados por coma).")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--obtener-id", action="store_true", help="consulta getMe y getUpdates del propio bot (red)")
    args = p.parse_args(argv)
    for flujo in (sys.stdout, sys.stderr):  # la consola de Windows (cp1252) no imprime ✔ ni →
        if hasattr(flujo, "reconfigure"):
            flujo.reconfigure(encoding="utf-8", errors="replace")

    from dotenv import dotenv_values
    entorno = {**{k: v or "" for k, v in dotenv_values(RAIZ / ".env").items()}}
    for k in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_USUARIOS_PERMITIDOS", "GOOGLE_API_KEY", "MODO", "ENVIAR_CORREOS", "PERSISTENCIA",
              "TELEGRAM_BOT_USERNAME"):
        if os.environ.get(k) and not entorno.get(k):
            entorno[k] = os.environ[k]
    lineas, listo = revisar(entorno)
    print("Revisión local de .env (sin valores):")
    for linea in lineas:
        print("  -", linea)
    if not args.obtener_id:
        return 0
    if not listo:
        print("✖ Primero completa TELEGRAM_BOT_TOKEN en .env con el token de @BotFather.")
        return 2
    return obtener_id(entorno["TELEGRAM_BOT_TOKEN"].strip(), entorno.get("TELEGRAM_BOT_USERNAME", ""))


if __name__ == "__main__":
    sys.exit(main())
