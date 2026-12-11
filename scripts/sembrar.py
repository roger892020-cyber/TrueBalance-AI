"""Siembra los datos INVENTADOS de src/vetagent/semilla.py en Supabase y, solo si se pide explícitamente, en el SANDBOX
de QuickBooks.

    python scripts/sembrar.py                       # sin opciones: muestra la ayuda. NO conecta ni escribe nada
    python scripts/sembrar.py -h | --help           # ayuda. NO conecta ni escribe nada
    python scripts/sembrar.py --solo-supabase       # sin confirmar: muestra el destino ENMASCARADO y la frase exacta.
                                                    #   No conecta ni escribe.
    python scripts/sembrar.py --solo-supabase --confirmar CARGAR-FICTICIOS-<últimos 4 del proyecto>
                                                    # SOLO Supabase: dueños, mascotas, correos y PDF de ejemplo.
                                                    #   Exige MODO=supabase. Nunca crea ni usa el cliente de QuickBooks.
    python scripts/sembrar.py --quickbooks-sandbox --confirmar ESCRIBIR-EN-QUICKBOOKS-SANDBOX
                                                    # carga COMPLETA: QuickBooks SANDBOX (ESCRIBE productos, clientes,
                                                    #   facturas y pagos) + Supabase. Exige MODO=real, la frase de
                                                    #   confirmación exacta y la configuración completa. Solo con
                                                    #   autorización del equipo.

Cualquier argumento desconocido, abreviado o combinación incompatible se rechaza ANTES de leer el .env, crear clientes o
conectar con nada.

Se puede correr varias veces: busca antes de crear (productos y clientes por nombre, facturas por cliente + fecha + memo;
en Supabase hace upsert por id y no duplica documentos). No borra nada.

Hallazgo de seguridad (2026-12-10): antes, la condición «if "--solo-supabase" not in argv» hacía la carga COMPLETA
(QuickBooks + Supabase) con cualquier otro argumento, incluido --help, y el cliente de Supabase se creaba antes de mirar
los argumentos. Ahora se usa argparse estricto y la carga completa necesita una opción y una confirmación explícitas.
Con --solo-supabase no se toca la columna qbo_customer_id (si ya tenía un valor, se conserva).

Riesgos residuales corregidos (2026-12-10):
- Destino: --solo-supabase exige MODO=supabase, una URL https://<ref>.supabase.co y una confirmación que incluye los
  últimos 4 caracteres del proyecto (se muestra solo enmascarado: «abcd…wxyz»). Antes de escribir, una comprobación de
  SOLO LECTURA rechaza un destino cuyos dueños 1–6 sean otras personas o cuyo bucket sea público.
- PDF: se suben con upsert=false (nunca se sobrescribe). Si el archivo ya está en Storage pero no en la tabla documentos,
  se descarga y, si es idéntico, solo se registra la fila; si es distinto, NO se toca ni se registra (conflicto que se
  revisa a mano). Nunca se borra nada.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from vetagent import semilla  # noqa: E402
from vetagent.archivos import clave_storage, nombre_documento, ruta_documento  # noqa: E402
from vetagent.config import Config  # noqa: E402
from vetagent.dinero import redondear  # noqa: E402
from vetagent.modelos import Dueno, Mascota  # noqa: E402
from vetagent.pdf_simple import pdf_de_texto  # noqa: E402


def comillas(texto: str) -> str:
    return texto.replace("'", "\\'")


def sembrar_qbo(qbo) -> dict[int, str]:
    """Productos, clientes, facturas y pagos en el SANDBOX de QuickBooks. Devuelve {id del dueño: Customer.Id}."""
    # 1. Productos (Items) — necesitan una cuenta de ingresos
    cuenta = qbo.consulta("SELECT * FROM Account WHERE AccountType = 'Income'")[0]["Id"]
    items = {}
    for p in semilla.PRODUCTOS:
        existente = qbo.consulta(f"SELECT * FROM Item WHERE Name = '{comillas(p['nombre'])}'")
        item = existente[0] if existente else qbo.crear("Item", {"Name": p["nombre"], "Type": p["tipo"], "UnitPrice": p["precio"],
                                                                 "IncomeAccountRef": {"value": cuenta}})
        items[p["clave"]] = item["Id"]
        print(("· ya estaba " if existente else "✚ producto ") + p["nombre"])
    # 2. Dueños → Customers del sandbox
    clientes = {}
    for d in semilla.DUENOS:
        nombre = f"{d['nombre']} {d['apellido']}"
        existente = qbo.consulta(f"SELECT * FROM Customer WHERE DisplayName = '{comillas(nombre)}'")
        c = existente[0] if existente else qbo.crear("Customer", {"DisplayName": nombre, "GivenName": d["nombre"], "FamilyName": d["apellido"],
                                                                  "PrimaryEmailAddr": {"Address": d["email"]}})
        clientes[d["id"]] = c["Id"]
        print(("· ya estaba " if existente else "✚ cliente ") + nombre)
    # 3. Facturas históricas (y su pago si estaba pagada)
    for f in semilla.FACTURAS:
        cid = clientes[f["dueno_id"]]
        ya = [x for x in qbo.consulta(f"SELECT * FROM Invoice WHERE CustomerRef = '{cid}' AND TxnDate = '{f['fecha']}'")
              if (x.get("CustomerMemo") or {}).get("value") == f["memo"]]
        if ya:
            print(f"· ya estaba la factura de {f['memo']} del {f['fecha']}")
            continue
        lineas = [{"DetailType": "SalesItemLineDetail", "Amount": redondear(q * precio),
                   "SalesItemLineDetail": {"ItemRef": {"value": items[clave]}, "Qty": q, "UnitPrice": precio}} for clave, q, precio in f["lineas"]]
        inv = qbo.crear("Invoice", {"CustomerRef": {"value": cid}, "TxnDate": f["fecha"], "CustomerMemo": {"value": f["memo"]}, "Line": lineas})
        if f["pagada"]:
            qbo.crear("Payment", {"CustomerRef": {"value": cid}, "TotalAmt": inv["TotalAmt"], "TxnDate": f["fecha"],
                                  "Line": [{"Amount": inv["TotalAmt"], "LinkedTxn": [{"TxnId": inv["Id"], "TxnType": "Invoice"}]}]})
        print(f"✚ factura #{inv.get('DocNumber', inv['Id'])} {f['memo']} {f['fecha']} {'(pagada)' if f['pagada'] else '(pendiente)'}")
    return clientes


def _ya_existe(error: Exception) -> bool:
    """¿Storage rechazó la subida porque la clave ya existe? (StorageApiError 409 «Duplicate» / «already exists»)."""
    texto = f"{getattr(error, 'status', '')} {getattr(error, 'code', '')} {error}".lower()
    return "409" in texto or "already exists" in texto or "duplicate" in texto


def sembrar_supabase(sb, config: Config, clientes: dict[int, str] | None = None) -> int:
    """Dueños, mascotas, correos e informes médicos de ejemplo (PDF generados localmente, sin datos reales).
    Devuelve cuántos conflictos quedaron sin resolver (archivos distintos ya presentes en Storage)."""
    for d in semilla.DUENOS:
        fila = {**d, "qbo_customer_id": clientes[d["id"]]} if clientes else dict(d)
        sb.table("duenos").upsert(fila).execute()
    sb.table("mascotas").upsert(semilla.MASCOTAS).execute()
    sb.table("correos").upsert([{**c, "estado": "nuevo"} for c in semilla.CORREOS]).execute()
    print(f"✚ Supabase: {len(semilla.DUENOS)} dueños, {len(semilla.MASCOTAS)} mascotas, {len(semilla.CORREOS)} correos")
    duenos = {d["id"]: d for d in semilla.DUENOS}
    datos = {m["id"]: m for m in semilla.MASCOTAS}
    almacen = sb.storage.from_(config.supabase_bucket)
    conflictos = 0
    for mascota_id, fecha in semilla.INFORMES:
        m = datos[mascota_id]
        d = duenos[m["dueno_id"]]
        mascota = Mascota(m["id"], m["nombre"], m["especie"], Dueno(d["id"], d["nombre"], d["apellido"], d["email"]))
        ruta = ruta_documento(mascota, "informe_medico", nombre_documento(mascota, "informe_medico", fecha, config.empresa))
        archivo = clave_storage(mascota, "informe_medico", fecha, "-semilla")
        # sin duplicados: ni la misma ruta visible ni la misma clave de Storage (p. ej. si cambió EMPRESA)
        if (sb.table("documentos").select("id").eq("ruta", ruta).execute().data
                or sb.table("documentos").select("id").eq("archivo", archivo).execute().data):
            print(f"· ya estaba {ruta}")
            continue
        contenido = pdf_de_texto(semilla.informe_medico(m, d, fecha))
        try:
            almacen.upload(archivo, contenido, {"content-type": "application/pdf", "upsert": "false"})  # nunca sobrescribe
            marca = "✚"
        except Exception as e:  # noqa: BLE001
            if not _ya_existe(e):
                raise
            # el archivo quedó de una carga anterior interrumpida (está en Storage, no en la tabla)
            if almacen.download(archivo) != contenido:
                print(f"✖ conflicto: ya hay un archivo DISTINTO en Storage con la clave {archivo}. "
                      "No se sobrescribe ni se registra: revísalo a mano.")
                conflictos += 1
                continue
            marca = "↺ (el archivo idéntico ya estaba en Storage: solo se registra)"
        sb.table("documentos").insert({"mascota_id": mascota_id, "tipo": "informe_medico", "fecha": fecha, "ruta": ruta, "archivo": archivo}).execute()
        print(f"{marca} {ruta}")
    return conflictos


_URL_SUPABASE = re.compile(r"https://([a-z0-9][a-z0-9-]{2,62})\.supabase\.co/?")


def referencia_proyecto(url: str) -> str | None:
    """«abcdefghijklmnopqrst» de https://abcdefghijklmnopqrst.supabase.co; None si la URL no tiene esa forma."""
    coincide = _URL_SUPABASE.fullmatch((url or "").strip())
    return coincide.group(1) if coincide else None


def enmascarar(ref: str) -> str:
    return f"{ref[:4]}…{ref[-4:]}" if len(ref) >= 10 else f"…{ref[-4:]}"


def frase_supabase(ref: str) -> str:
    return f"CARGAR-FICTICIOS-{ref[-4:]}"


def comprobar_destino(sb, config: Config) -> list[str]:
    """SOLO LECTURA, antes de escribir: tablas accesibles, dueños 1–6 compatibles con la demo y bucket privado."""
    from vetagent.adaptadores.supabase_repo import AYUDA_PERMISOS, permiso_denegado

    problemas: list[str] = []
    try:
        filas = sb.table("duenos").select("id, nombre, apellido, email").execute().data
        demo = {d["id"]: (d["nombre"], d["apellido"], d["email"].lower()) for d in semilla.DUENOS}
        ajenos = [f["id"] for f in filas if f["id"] in demo and (f["nombre"], f["apellido"], str(f["email"]).lower()) != demo[f["id"]]]
        if ajenos:
            problemas.append(f"los dueños con id {ajenos} son OTRAS personas: la carga los sobrescribiría")
        for tabla in ("mascotas", "documentos", "correos"):
            sb.table(tabla).select("id").execute()
        print(f"  · destino actual: {len(filas)} dueño(s)")
    except Exception as e:  # noqa: BLE001
        problemas.append(f"no se pudieron leer las tablas ({AYUDA_PERMISOS if permiso_denegado(e) else type(e).__name__})")
    try:
        if getattr(sb.storage.get_bucket(config.supabase_bucket), "public", True):
            problemas.append(f"el bucket {config.supabase_bucket} es PÚBLICO")
    except Exception as e:  # noqa: BLE001
        problemas.append(f"no se pudo leer el bucket {config.supabase_bucket} ({type(e).__name__})")
    return problemas


CONFIRMACION = "ESCRIBIR-EN-QUICKBOOKS-SANDBOX"


def analizador() -> argparse.ArgumentParser:
    a = argparse.ArgumentParser(
        prog="python scripts/sembrar.py", allow_abbrev=False,  # «--solo» o «--quick» no valen: solo nombres completos
        description="Carga los datos FICTICIOS de prueba. Sin opciones solo muestra esta ayuda y no escribe nada.",
        epilog="Solo Supabase (exige MODO=supabase; sin --confirmar muestra el destino enmascarado y la frase):\n"
               "  python scripts/sembrar.py --solo-supabase --confirmar CARGAR-FICTICIOS-<últimos 4 del proyecto>\n"
               f"Carga completa (escribe en QuickBooks SANDBOX y Supabase; exige MODO=real y autorización del equipo):\n"
               f"  python scripts/sembrar.py --quickbooks-sandbox --confirmar {CONFIRMACION}",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    destino = a.add_mutually_exclusive_group()
    destino.add_argument("--solo-supabase", action="store_true",
                         help="solo Supabase: 6 dueños, 7 mascotas, 3 correos y 7 informes PDF. Nunca usa QuickBooks")
    destino.add_argument("--quickbooks-sandbox", action="store_true",
                         help="carga completa: QuickBooks SANDBOX + Supabase. Exige MODO=real y --confirmar")
    a.add_argument("--confirmar", metavar="FRASE",
                   help=f"obligatoria: con --solo-supabase, CARGAR-FICTICIOS-<últimos 4 del proyecto> (el script la "
                        f"muestra); con --quickbooks-sandbox, exactamente {CONFIRMACION}")
    return a


def main(argv: list[str] | None = None, config: Config | None = None, sb=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    for flujo in (sys.stdout, sys.stderr):
        if hasattr(flujo, "reconfigure"):
            flujo.reconfigure(encoding="utf-8", errors="replace")
    # 1. Argumentos: lo PRIMERO. -h/--help, desconocidos e incompatibles terminan aquí, sin leer .env ni conectar.
    a = analizador()
    try:
        args = a.parse_args(argv)
    except SystemExit as e:  # argparse: 0 tras mostrar la ayuda, 2 si los argumentos no son válidos
        return int(e.code or 0)
    if args.confirmar is not None and not (args.solo_supabase or args.quickbooks_sandbox):
        a.print_usage(sys.stderr)
        print("✖ --confirmar necesita --solo-supabase o --quickbooks-sandbox. No se hizo nada.", file=sys.stderr)
        return 2
    if args.solo_supabase and args.confirmar is not None and not args.confirmar.startswith("CARGAR-FICTICIOS-"):
        a.print_usage(sys.stderr)
        print("✖ Esa confirmación no corresponde a --solo-supabase. No se hizo nada.", file=sys.stderr)
        return 2
    if not (args.solo_supabase or args.quickbooks_sandbox):
        a.print_help()
        print("\nNo se hizo nada: elige --solo-supabase o --quickbooks-sandbox.")
        return 0
    # 2. Comprobaciones de la carga completa, también antes de crear cualquier cliente.
    config = config or Config.desde_entorno()
    if args.quickbooks_sandbox:
        if config.modo != "real":
            print(f"✖ --quickbooks-sandbox exige MODO=real (ahora MODO={config.modo}). No se escribió nada.\n"
                  "  Para MODO=supabase usa --solo-supabase.")
            return 2
        if args.confirmar != CONFIRMACION:
            print(f"✖ Falta la confirmación explícita: añade  --confirmar {CONFIRMACION}  (exacto). No se escribió nada.")
            return 2
        faltan = config.faltantes("real")
        if faltan:  # solo nombres de variables o archivos, nunca valores
            print("✖ Configuración incompleta para la carga completa: " + ", ".join(faltan) + ". No se escribió nada.")
            return 2
    # 2b. Destino de Supabase (ambas modalidades escriben en él), aún sin conectar.
    ref = referencia_proyecto(config.supabase_url)
    if ref is None or not config.supabase_key:
        print("✖ SUPABASE_URL debe ser https://<proyecto>.supabase.co y SUPABASE_KEY no puede estar vacía. No se escribió nada.")
        return 2
    print(f"Destino: proyecto Supabase {enmascarar(ref)} · bucket {config.supabase_bucket}")
    if args.solo_supabase:
        if config.modo != "supabase":
            print(f"✖ --solo-supabase exige MODO=supabase (ahora MODO={config.modo}). No se escribió nada.")
            return 2
        if args.confirmar != frase_supabase(ref):
            print(f"✖ Falta la confirmación explícita de este destino. Si {enmascarar(ref)} es tu proyecto de DESARROLLO, "
                  f"repite con:  --confirmar {frase_supabase(ref)}\n  No se conectó ni se escribió nada.")
            return 2
    # 3. Recién ahora se crean los clientes. --solo-supabase nunca importa ni crea el de QuickBooks.
    from vetagent.adaptadores.supabase_repo import ErrorSupabase, cliente

    try:
        sb = sb or cliente(config)
    except ErrorSupabase as e:
        print(f"✖ {e}")
        return 2
    problemas = comprobar_destino(sb, config)  # solo lectura
    if problemas:
        print("✖ El destino no es apto: " + "; ".join(problemas) + ". No se escribió nada.")
        return 2
    clientes = None
    if args.quickbooks_sandbox:
        from vetagent.adaptadores.qbo import QuickBooksSandbox  # solo el host del sandbox (ver qbo.HOSTS_PERMITIDOS)

        clientes = sembrar_qbo(QuickBooksSandbox(config))
    conflictos = sembrar_supabase(sb, config, clientes)
    if conflictos:
        print(f"⚠ Datos cargados con {conflictos} conflicto(s) sin resolver (ver arriba). Nada se sobrescribió ni se borró.")
        return 1
    print("✅ Datos de prueba listos." + (" (QuickBooks no se tocó)" if clientes is None else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
