"""Hablar con el agente en la terminal, sin Telegram (necesita GOOGLE_API_KEY).

    python scripts/consola.py

Escribe como la Dra. Comandos: /ok <id> aprueba · /no <id> rechaza · /pendientes · /correos · /salir
Conciliar una operación de resultado desconocido: /sihecha <id> · /nohecha <id>
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from vetagent.estado_turno import conversar  # noqa: E402
from vetagent.aprobaciones import ErrorNegocio  # noqa: E402
from vetagent.config import Config  # noqa: E402
from vetagent.fabrica import construir  # noqa: E402

CHAT = 1
_config = Config.desde_entorno()
_faltan = _config.faltantes("consola")
if _faltan:
    raise SystemExit("✖ Faltan variables en .env: " + ", ".join(_faltan) + ". Ver docs/GUIA_INICIO_WINDOWS.md "
                     "(sin credenciales usa: python scripts/demo_sin_servicios.py).")
app = construir(_config)
print(f"Asistente en modo {app.config.modo} con {app.config.modelo}. /salir para terminar.\n")


def mostrar_propuestas() -> None:
    for a in app.cola.sin_mostrar(CHAT):
        print(f"\n┌─ propuesta {a.id} ─ /ok {a.id}  ·  /no {a.id}\n" + "\n".join(f"│ {l}" for l in a.resumen.splitlines()) + "\n└─")


while True:
    try:
        entrada = input("\nDra. › ").strip()
    except (EOFError, KeyboardInterrupt):
        break
    if not entrada:
        continue
    if entrada == "/salir":
        break
    if entrada.startswith(("/ok ", "/no ")):
        try:
            a = app.cola.aprobar(entrada[4:].strip(), CHAT) if entrada.startswith("/ok") else app.cola.rechazar(entrada[4:].strip(), CHAT)
            print(f"→ {a.estado}. {a.resultado}")
        except ErrorNegocio as e:
            print(f"→ {e}")
        continue
    if entrada.startswith(("/sihecha ", "/nohecha ")):
        try:
            a = app.cola.conciliar(entrada.split(maxsplit=1)[1].strip(), CHAT, entrada.startswith("/sihecha"))
            print(f"→ {a.estado}. {a.resultado}")
        except ErrorNegocio as e:
            print(f"→ {e}")
        continue
    if entrada == "/pendientes":
        for a in app.cola.pendientes(CHAT):
            print(f"· {a.id}: {a.resumen.splitlines()[0]}")
        for a in app.cola.por_conciliar(CHAT):
            print(f"❓ {a.id} (resultado desconocido): {a.resumen.splitlines()[0]} — {app.servicios.revisar_operacion(a.tipo, a.datos)}")
        continue
    alcance = "todo"
    if entrada == "/correos":
        entrada, alcance = "[Sistema] Revisa los correos nuevos de clientes y atiende cada uno según las reglas.", "correos"
    estado = conversar(app, CHAT, entrada, alcance=alcance)  # respuesta verificada con la cola (estado_turno)
    print(f"\nAsistente › {estado.respuesta}")
    if estado.aviso_estado:
        print(estado.aviso_estado)
    for aviso in app.herramientas.avisos_de(CHAT):
        print(aviso)
    mostrar_propuestas()
