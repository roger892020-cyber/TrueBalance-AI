"""Verificación de Supabase de SOLO LECTURA (fase Supabase, 2026-12-10).

    python scripts/supabase_verificar.py            # revisión local de .env: no se conecta a nada
    python scripts/supabase_verificar.py --conectar # lee Supabase: cuenta filas, revisa el bucket y la identidad de la demo

--conectar solo hace SELECT y consulta los datos del bucket: no inserta, no actualiza, no borra y no sube archivos.
Nunca imprime la clave, la URL completa del proyecto ni datos de las filas (solo cantidades y comprobaciones).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from vetagent.config import Config  # noqa: E402

TABLAS_NEGOCIO = ("duenos", "mascotas", "documentos", "correos")
TABLAS_PERSISTENCIA = ("propuestas", "auditoria")


def tipo_de_clave(clave: str) -> str:
    from vetagent.adaptadores.supabase_repo import _rol_jwt

    if not clave:
        return "VACÍA"
    if clave.startswith("sb_secret_"):
        return "secret key (servidor) ✔"
    if clave.startswith("sb_publishable_"):
        return "publishable (PÚBLICA) ✖ — usa la secret key"
    rol = _rol_jwt(clave)
    if rol == "service_role":
        return "JWT service_role (servidor) ✔"
    if rol:
        return f"JWT «{rol}» (PÚBLICA) ✖ — usa la secret key o la service_role"
    return "formato desconocido ✖"


def revisar(config: Config) -> list[str]:
    url = config.supabase_url
    return [
        f"MODO: {config.modo}" + ("" if config.modo in ("supabase", "real") else "  (Supabase solo se usa con MODO=supabase o real)"),
        "SUPABASE_URL: " + ("configurada (https)" if url.startswith("https://") else "con formato inválido" if url else "VACÍA"),
        "SUPABASE_KEY: " + tipo_de_clave(config.supabase_key),
        f"SUPABASE_BUCKET: {config.supabase_bucket}",
        f"PERSISTENCIA: {config.persistencia}",
        f"ENVIAR_CORREOS: {'1 ⚠ (en MODO=supabase igual se guardan en salida_correos/)' if config.enviar_correos else '0'}",
    ]


def conectar(config: Config, sb=None) -> int:
    from vetagent import semilla
    from vetagent.adaptadores.supabase_repo import AYUDA_PERMISOS, ErrorSupabase, cliente, permiso_denegado

    def causa(e: Exception) -> str:  # nunca el texto completo del error: solo el tipo o la ayuda de permisos
        return AYUDA_PERMISOS if permiso_denegado(e) else type(e).__name__

    try:
        sb = sb or cliente(config)
    except ErrorSupabase as e:
        print(f"✖ {e}")
        return 2
    fallos = 0
    for tabla in TABLAS_NEGOCIO + TABLAS_PERSISTENCIA:
        try:
            n = len(sb.table(tabla).select("n" if tabla == "auditoria" else "id").execute().data)
            print(f"  ✔ tabla {tabla}: {n} fila(s)")
        except Exception as e:  # noqa: BLE001
            opcional = tabla in TABLAS_PERSISTENCIA and config.persistencia != "supabase"
            print(f"  {'·' if opcional else '✖'} tabla {tabla}: no se pudo leer ({causa(e)})"
                  + (" — solo hace falta con PERSISTENCIA=supabase" if opcional else ""))
            fallos += 0 if opcional else 1
    try:
        b = sb.storage.get_bucket(config.supabase_bucket)
        publico = getattr(b, "public", None)
        tipos = getattr(b, "allowed_mime_types", None)
        limite = getattr(b, "file_size_limit", None)
        print(f"  {'✖' if publico else '✔'} bucket {config.supabase_bucket}: {'PÚBLICO' if publico else 'privado'}"
              f" · tipos permitidos: {tipos or 'sin restricción'} · límite: {limite or 'sin límite'}")
        fallos += 1 if publico else 0
    except Exception as e:  # noqa: BLE001
        print(f"  ✖ bucket {config.supabase_bucket}: no se pudo leer ({causa(e)})")
        fallos += 1
    try:
        filas = sb.table("duenos").select("id, nombre, apellido, email").execute().data
        demo = {d["id"]: (d["nombre"], d["apellido"], d["email"].lower()) for d in semilla.DUENOS}
        distintos = [f["id"] for f in filas if f["id"] in demo and (f["nombre"], f["apellido"], str(f["email"]).lower()) != demo[f["id"]]]
        print(f"  {'✖' if distintos else '✔'} identidad con la demo: "
              + (f"los dueños {distintos} NO coinciden (MODO=supabase no arrancará)" if distintos else "coincide"))
        fallos += 1 if distintos else 0
    except Exception as e:  # noqa: BLE001
        print(f"  ✖ identidad con la demo: no se pudo comprobar ({causa(e)})")
        fallos += 1
    print("Resultado: " + ("✔ listo para MODO=supabase" if not fallos else f"✖ {fallos} problema(s)"))
    return 0 if not fallos else 1


def main(argv: list[str] | None = None, config: Config | None = None, sb=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    for flujo in (sys.stdout, sys.stderr):
        if hasattr(flujo, "reconfigure"):
            flujo.reconfigure(encoding="utf-8", errors="replace")
    config = config or Config.desde_entorno()
    print("Revisión local (sin valores):")
    for linea in revisar(config):
        print("  -", linea)
    if "--conectar" not in argv:
        return 0
    print("Lectura de Supabase (solo SELECT):")
    return conectar(config, sb)


if __name__ == "__main__":
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    sys.exit(main())
