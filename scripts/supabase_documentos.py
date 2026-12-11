"""Estado de los documentos en Supabase — SOLO LECTURA (validación final, 2026-12-10).

    python scripts/supabase_documentos.py                                   # resumen: filas, archivos, duplicados, huérfanos
    python scripts/supabase_documentos.py --guardar datos/validacion/antes.json   # guarda una «foto» del estado
    python scripts/supabase_documentos.py --comparar datos/validacion/antes.json  # qué cambió desde esa foto

Lee la tabla documentos y lista las carpetas mascota-<id>/<tipo>/ del bucket privado. No escribe en Supabase, no
descarga archivos y no muestra la URL del proyecto, claves ni URLs firmadas. La foto se guarda en datos/ (fuera de git).
Códigos de salida: 0 = todo coherente; 1 = hay duplicados o huérfanos; 2 = no se pudo leer o configuración inválida.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from vetagent.config import RAIZ, Config  # noqa: E402

TIPOS = ("informe_medico", "factura")


def foto(sb, config: Config) -> dict:
    """Estado actual: filas de documentos y claves presentes en Storage (solo lecturas)."""
    filas = sb.table("documentos").select("id, mascota_id, tipo, fecha, ruta, archivo").order("id").execute().data
    mascotas = [m["id"] for m in sb.table("mascotas").select("id").execute().data]
    almacen = sb.storage.from_(config.supabase_bucket)
    archivos = []
    for mascota_id in sorted(mascotas):
        for tipo in TIPOS:
            carpeta = f"mascota-{mascota_id}/{tipo}"
            for objeto in almacen.list(carpeta) or []:
                nombre = objeto.get("name") if isinstance(objeto, dict) else getattr(objeto, "name", None)
                if nombre and nombre.endswith(".pdf"):
                    archivos.append(f"{carpeta}/{nombre}")
    return {"filas": filas, "archivos": sorted(archivos)}


def problemas(estado: dict) -> list[str]:
    salida = []
    repetidos = Counter((f["mascota_id"], f["tipo"], f["fecha"]) for f in estado["filas"])
    salida += [f"DUPLICADO: mascota {m} tiene {n} documentos «{t}» del {fe}" for (m, t, fe), n in repetidos.items() if n > 1]
    en_tabla, en_storage = {f["archivo"] for f in estado["filas"]}, set(estado["archivos"])
    salida += [f"HUÉRFANO en Storage (sin fila): {a}" for a in sorted(en_storage - en_tabla)]
    salida += [f"FILA SIN ARCHIVO en Storage: {a}" for a in sorted(en_tabla - en_storage)]
    return salida


def resumen(estado: dict) -> None:
    print(f"tabla documentos: {len(estado['filas'])} fila(s) · Storage: {len(estado['archivos'])} PDF")
    for f in estado["filas"]:
        print(f"  · id={f['id']} mascota={f['mascota_id']} {f['tipo']} {f['fecha']} → {f['archivo']}")


def comparar(antes: dict, ahora: dict) -> None:
    ids_antes = {f["id"] for f in antes["filas"]}
    nuevas = [f for f in ahora["filas"] if f["id"] not in ids_antes]
    quitadas = [f for f in antes["filas"] if f["id"] not in {x["id"] for x in ahora["filas"]}]
    cambiadas = [f for f in ahora["filas"] if f["id"] in ids_antes and f not in antes["filas"]]
    archivos_nuevos = sorted(set(ahora["archivos"]) - set(antes["archivos"]))
    archivos_quitados = sorted(set(antes["archivos"]) - set(ahora["archivos"]))
    if not (nuevas or quitadas or cambiadas or archivos_nuevos or archivos_quitados):
        print("Sin cambios desde la foto: ni filas nuevas en documentos ni archivos nuevos en Storage.")
        return
    for f in nuevas:
        print(f"✚ fila nueva: id={f['id']} mascota={f['mascota_id']} {f['tipo']} {f['fecha']} → {f['archivo']}")
    for a in archivos_nuevos:
        print(f"✚ archivo nuevo en Storage: {a}")
    for f in cambiadas:
        print(f"✎ fila MODIFICADA: id={f['id']}")
    for f in quitadas:
        print(f"✖ fila que YA NO está: id={f['id']}")
    for a in archivos_quitados:
        print(f"✖ archivo que YA NO está en Storage: {a}")


def main(argv: list[str] | None = None, config: Config | None = None, sb=None) -> int:
    for flujo in (sys.stdout, sys.stderr):
        if hasattr(flujo, "reconfigure"):
            flujo.reconfigure(encoding="utf-8", errors="replace")
    a = argparse.ArgumentParser(prog="python scripts/supabase_documentos.py", allow_abbrev=False,
                                description="Estado de documentos y Storage en Supabase (solo lectura).")
    grupo = a.add_mutually_exclusive_group()
    grupo.add_argument("--guardar", metavar="ARCHIVO.json", help="guarda una foto del estado (dentro de datos/)")
    grupo.add_argument("--comparar", metavar="ARCHIVO.json", help="compara el estado actual con una foto guardada")
    try:
        args = a.parse_args(sys.argv[1:] if argv is None else argv)
    except SystemExit as e:
        return int(e.code or 0)
    destino = Path(args.guardar or args.comparar or ".")
    destino = destino if destino.is_absolute() else RAIZ / destino
    if args.guardar and RAIZ / "datos" not in destino.resolve().parents:
        print("✖ La foto se guarda dentro de datos/ (fuera de git). Ejemplo: datos/validacion/antes.json")
        return 2
    if args.comparar and not destino.exists():
        print(f"✖ No existe la foto {args.comparar}. Primero: --guardar {args.comparar}")
        return 2
    config = config or Config.desde_entorno()
    from vetagent.adaptadores.supabase_repo import AYUDA_PERMISOS, ErrorSupabase, cliente, permiso_denegado

    try:
        sb = sb or cliente(config)
        estado = foto(sb, config)
    except ErrorSupabase as e:
        print(f"✖ {e}")
        return 2
    except Exception as e:  # noqa: BLE001 — nunca el texto completo (podría llevar la URL)
        print(f"✖ No se pudo leer Supabase ({AYUDA_PERMISOS if permiso_denegado(e) else type(e).__name__}).")
        return 2
    resumen(estado)
    if args.guardar:
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(json.dumps(estado, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Foto guardada en {args.guardar}")
    if args.comparar:
        comparar(json.loads(destino.read_text(encoding="utf-8")), estado)
    lista = problemas(estado)
    for p in lista:
        print(f"⚠ {p}")
    print("Coherencia: " + ("✔ sin duplicados ni huérfanos" if not lista else f"✖ {len(lista)} problema(s)"))
    return 0 if not lista else 1


if __name__ == "__main__":
    sys.exit(main())
