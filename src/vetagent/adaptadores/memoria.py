"""Todo en memoria a partir de la semilla: el modo demo y las pruebas usan esto."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from .. import semilla
from ..dinero import redondear
from ..modelos import Correo, CorreoSaliente, Documento, Dueno, Factura, Linea, Mascota, Producto
from ..archivos import nombre_documento, ruta_documento
from ..pdf_simple import pdf_de_texto
from ..seguridad import nombre_archivo_seguro


def _duenos() -> dict[int, Dueno]:
    return {d["id"]: Dueno(d["id"], d["nombre"], d["apellido"], d["email"], d["telefono"], qbo_customer_id=f"C{d['id']}")
            for d in semilla.DUENOS}


class MascotasEnMemoria:
    def __init__(self) -> None:
        duenos = _duenos()
        cuenta = {d: sum(1 for m in semilla.MASCOTAS if m["dueno_id"] == d) for d in duenos}
        self._mascotas = {m["id"]: Mascota(m["id"], m["nombre"], m["especie"], duenos[m["dueno_id"]], tuple(m["alias"]), cuenta[m["dueno_id"]])
                          for m in semilla.MASCOTAS}

    def todas(self) -> list[Mascota]:
        return list(self._mascotas.values())

    def obtener(self, mascota_id: int) -> Mascota | None:
        return self._mascotas.get(mascota_id)


class ContabilidadEnMemoria:
    """Imita lo que hace QuickBooks: numera facturas, guarda saldos y registra envíos."""

    def __init__(self) -> None:
        self._productos = {f"I{i}": Producto(f"I{i}", p["nombre"], p["precio"], p["tipo"]) for i, p in enumerate(semilla.PRODUCTOS, 1)}
        por_clave = {p["clave"]: f"I{i}" for i, p in enumerate(semilla.PRODUCTOS, 1)}
        emails = {d["id"]: d["email"] for d in semilla.DUENOS}
        self._facturas: dict[str, Factura] = {}
        self.enviadas: list[tuple[str, str]] = []
        self.pagos: list[tuple[str, float, str]] = []
        # Idempotencia por id de operación (como el «requestid» de QuickBooks): repetir la misma operación no duplica.
        self._operaciones: dict[str, object] = {}
        for f in semilla.FACTURAS:
            lineas = [Linea(por_clave[c], self._productos[por_clave[c]].nombre, q, p) for c, q, p in f["lineas"]]
            fac = self.crear_factura(f"C{f['dueno_id']}", f["fecha"], f["memo"], lineas, email=emails[f["dueno_id"]])
            if f["pagada"]:
                self._facturas[fac.id] = Factura(**{**fac.__dict__, "saldo": 0.0})

    def productos(self) -> list[Producto]:
        return list(self._productos.values())

    def facturas_de_cliente(self, cliente_id: str) -> list[Factura]:
        return [f for f in self._facturas.values() if f.cliente_id == cliente_id]

    def factura(self, factura_id: str) -> Factura | None:
        return self._facturas.get(factura_id)

    def crear_factura(self, cliente_id: str, fecha: str, memo: str, lineas: list[Linea], email: str = "",
                      id_operacion: str | None = None) -> Factura:
        if id_operacion and id_operacion in self._operaciones:
            return self._facturas[self._operaciones[id_operacion]]
        n = len(self._facturas) + 1
        total = redondear(sum(l.importe for l in lineas))
        fac = Factura(str(100 + n), f"2026-{n:03d}", cliente_id, fecha, memo, tuple(lineas), total, total, email)
        self._facturas[fac.id] = fac
        if id_operacion:
            self._operaciones[id_operacion] = fac.id
        return fac

    def registrar_pago(self, factura: Factura, monto: float, nota: str, id_operacion: str | None = None) -> str:
        if id_operacion and id_operacion in self._operaciones:
            return str(self._operaciones[id_operacion])
        actual = self._facturas[factura.id]
        self._facturas[factura.id] = Factura(**{**actual.__dict__, "saldo": redondear(actual.saldo - monto)})
        self.pagos.append((factura.id, monto, nota))
        if id_operacion:
            self._operaciones[id_operacion] = f"P{len(self.pagos)}"
        return f"P{len(self.pagos)}"

    def enviar_factura(self, factura_id: str, email: str) -> None:
        self.enviadas.append((factura_id, email))

    def pdf_factura(self, factura_id: str) -> bytes:
        f = self._facturas[factura_id]
        lineas = [f"FACTURA {f.numero} - DATOS DE EJEMPLO", f"Fecha: {f.fecha}", f"Mascota: {f.memo}", ""]
        lineas += [f"{l.nombre}  x{l.cantidad:g}  ${l.importe:.2f}" for l in f.lineas]
        lineas += ["", f"Total: ${f.total:.2f}", "PAGADA" if f.pagada else f"Saldo: ${f.saldo:.2f}"]
        return pdf_de_texto(lineas)


class DocumentosEnMemoria:
    def __init__(self, mascotas: MascotasEnMemoria, empresa: str = "TrueBalance") -> None:
        self._archivos: dict[str, bytes] = {}
        self._docs: list[Documento] = []
        duenos = {d["id"]: d for d in semilla.DUENOS}
        datos = {m["id"]: m for m in semilla.MASCOTAS}
        for mascota_id, fecha in semilla.INFORMES:
            m = datos[mascota_id]
            texto = semilla.informe_medico(m, duenos[m["dueno_id"]], fecha)
            mascota = mascotas.obtener(mascota_id)
            assert mascota is not None
            self.guardar(mascota, "informe_medico", fecha, nombre_documento(mascota, "informe_medico", fecha, empresa), pdf_de_texto(texto))

    def de_mascota(self, mascota_id: int) -> list[Documento]:
        return [d for d in self._docs if d.mascota_id == mascota_id]

    def guardar(self, mascota: Mascota, tipo: str, fecha: str, nombre: str, contenido: bytes) -> Documento:
        ruta = ruta_documento(mascota, tipo, nombre)
        if ruta in self._archivos:
            raise FileExistsError(f"ya existe {ruta}")
        self._archivos[ruta] = contenido
        doc = Documento(mascota.id, tipo, fecha, ruta)
        self._docs.append(doc)
        return doc

    def leer(self, documento: Documento) -> bytes:
        return self._archivos[documento.ruta]


class BuzonEnMemoria:
    def __init__(self) -> None:
        self._correos = {c["id"]: Correo(c["id"], c["de"], c["asunto"], c["cuerpo"], c["recibido"]) for c in semilla.CORREOS}

    def nuevos(self) -> list[Correo]:
        return [c for c in self._correos.values() if c.estado == "nuevo"]

    def obtener(self, correo_id: int) -> Correo | None:
        return self._correos.get(correo_id)

    def marcar(self, correo_id: int, estado: str) -> None:
        c = self._correos[correo_id]
        self._correos[correo_id] = Correo(c.id, c.de, c.asunto, c.cuerpo, c.recibido, estado)


class CarteroArchivo:
    """No envía nada: guarda cada correo en salida_correos/ (o solo en memoria si carpeta es None)."""

    def __init__(self, carpeta: Path | None = None) -> None:
        self.carpeta = carpeta
        self.enviados: list[CorreoSaliente] = []

    def enviar(self, correo: CorreoSaliente) -> str:
        self.enviados.append(correo)
        if self.carpeta is None:
            return "simulado"
        # Auditoría: nombres válidos en Windows («|» no se permite) y sin separadores de carpeta (el remitente es externo).
        self.carpeta.mkdir(parents=True, exist_ok=True)
        marca = f"{datetime.now():%Y%m%d-%H%M%S}-{len(self.enviados):03d}"  # dos correos en el mismo segundo no se pisan
        registro = self.carpeta / nombre_archivo_seguro(f"{marca}-{correo.para}.json")
        registro.write_text(json.dumps({"para": correo.para, "asunto": correo.asunto, "cuerpo": correo.cuerpo,
                                        "adjuntos": [a.nombre for a in correo.adjuntos]}, ensure_ascii=False, indent=2), encoding="utf-8")
        for a in correo.adjuntos:
            (self.carpeta / nombre_archivo_seguro(f"{marca}-{a.nombre}")).write_bytes(a.contenido)
        return f"guardado en {registro.name} (no salió)"

