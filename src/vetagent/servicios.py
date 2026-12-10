"""Las reglas del negocio. Las herramientas del agente llaman a esto; el modelo nunca calcula ni inventa datos."""
from __future__ import annotations

import re
import secrets
from dataclasses import dataclass, field
from datetime import date
from typing import Callable

from .aprobaciones import ErrorNegocio, OperacionBloqueada, ResultadoDesconocido, operacion_actual
from .archivos import nombre_documento
from .dinero import cantidad, dinero, recargo_tarjeta, redondear
from .modelos import Adjunto, Correo, CorreoSaliente, Documento, Factura, Linea, Mascota, Producto
from .nombres import coincidencia, normalizar
from .puertos import Buzon, Cartero, Contabilidad, Documentos, Mascotas
from .seguridad import email_valido, sin_saltos

METODOS_PAGO = ("transferencia", "tarjeta", "efectivo", "cheque", "zelle")

# Palabras que convierten un correo en tema médico: lo responde la veterinaria, nunca el agente.
# Auditoría: se agregaron sinónimos en español y los términos en inglés (la clínica está en Florida y antes
# «What dose of meloxicam…» o «my dog is bleeding» pasaban como correos administrativos).
_MEDICO = re.compile(
    r"\b(vomit\w*|diarrea\w*|medicament\w*|medicina\w*|dosis|pastilla\w*|antibiotic\w*|sangr\w*|convulsi\w*|"
    r"fiebre|cojea\w*|dolor\w*|herid\w*|envenen\w*|toxic\w*|intoxic\w*|no come|no quiere comer|emergencia\w*|"
    r"urgencia\w*|respira\w*|desmay\w*|sintoma\w*|"
    # español, ampliado
    r"cojera\w*|tos|alergi\w*|inflamad\w*|hinchad\w*|temblor\w*|letargi\w*|decaid\w*|"
    r"ibuprofeno|paracetamol|acetaminofen|aspirina|meloxicam|carprofeno|tramadol|gabapentina|analgesic\w*|antiinflamatori\w*|"
    # inglés
    r"vomited|diarrh\w*|medication\w*|medicine\w*|meds|dose[sd]?|dosage|pills?|antibiotics?|bleed\w*|blood|seizures?|"
    r"fever|limp|limps|limping|limped|pain|painful|injur\w*|wound\w*|poison\w*|emergenc\w*|breath\w*|faint\w*|"
    r"symptoms?|sick|ill|lethargic|not eating|won ?t eat|swollen|swelling|cough\w*|allerg\w*)\b"
)


def es_tema_medico(texto: str) -> bool:
    return bool(_MEDICO.search(normalizar(texto)))


def sin_efecto_comprobado(e: BaseException) -> bool:
    """¿Se puede AFIRMAR que la escritura externa no tuvo efecto? Solo si el adaptador lo marcó (p. ej. QuickBooks rechazó
    la petición con un 4xx, o no se llegó a abrir la conexión). Un timeout o un corte a mitad de camino NO cuenta."""
    if getattr(e, "sin_efecto", False):
        return True
    return isinstance(e, (ConnectionRefusedError,))


def _dd_mm_aaaa(fecha: str) -> str:
    """«2026-11-20» → «20/11/2026» (el formato del aviso P1)."""
    partes = fecha.split("-")
    return "/".join(reversed(partes)) if len(partes) == 3 else fecha


def _escritura(descripcion: str, funcion: Callable, *args, **kwargs):
    """Ejecuta UNA escritura externa y clasifica el error: ErrorNegocio = no se hizo (comprobado); ResultadoDesconocido =
    no se sabe (se cortó la comunicación). Nunca se informa «no tuvo efecto» si no se puede comprobar."""
    try:
        return funcion(*args, **kwargs)
    except (ErrorNegocio, FileExistsError):
        raise
    except Exception as e:  # noqa: BLE001
        if sin_efecto_comprobado(e):
            raise ErrorNegocio(f"{descripcion}: el servicio la rechazó ({type(e).__name__}); no se hizo nada.") from e
        raise ResultadoDesconocido(f"{descripcion}: se cortó la comunicación ({type(e).__name__}) y NO se sabe si se completó. "
                                   "No se reintentará: compruébalo en el sistema y concilia la operación.") from e


@dataclass(frozen=True)
class ItemPedido:
    producto: str
    cantidad: float = 1
    precio: float | None = None  # solo si la persona DIJO el precio


@dataclass
class Borrador:
    mascota: Mascota
    fecha: str
    lineas: list[tuple[Linea, str]]  # (línea, de dónde salió el precio)
    subtotal: float
    recargo: float
    total: float
    advertencias: list[str] = field(default_factory=list)
    reutiliza: str = ""  # P1: aviso cuando copia la última factura (aparte de las advertencias de duplicado y homónimos)

    def resumen(self) -> str:
        filas = [f"🧾 Factura para {self.mascota.nombre_completo} ({self.mascota.dueno.nombre_completo}) · {self.fecha}"]
        for linea, origen in self.lineas:
            filas.append(f"• {linea.nombre} × {cantidad(linea.cantidad)} = {dinero(linea.importe)}  ({origen})")
        if self.recargo:
            filas.append(f"Subtotal {dinero(self.subtotal)} · recargo tarjeta {dinero(self.recargo)}")
        filas.append(f"Total: {dinero(self.total)}")
        filas += [f"⚠️ {a}" for a in ([self.reutiliza] if self.reutiliza else []) + self.advertencias]
        return "\n".join(filas)


@dataclass
class ArchivoRecibido:
    nombre: str
    contenido: bytes
    chat_id: int | None = None  # el chat que lo envió: solo ese chat puede proponer guardarlo


class Servicios:
    def __init__(self, mascotas: Mascotas, conta: Contabilidad, docs: Documentos, buzon: Buzon, cartero: Cartero,
                 empresa: str = "TrueBalance", tarifa_tarjeta: float = 0.0299, hoy: Callable[[], date] = date.today,
                 archivos=None) -> None:
        self.mascotas, self.conta, self.docs, self.buzon, self.cartero = mascotas, conta, docs, buzon, cartero
        self.empresa, self.tarifa, self.hoy = empresa, tarifa_tarjeta, hoy
        # PDFs que llegaron por el chat, esperando a que se guarden (dict en RAM o persistencia.ArchivosPersistentes)
        self.archivos = archivos if archivos is not None else {}
        self.envios_hechos: dict[str, int] = {}  # factura_id → veces que se envió (en memoria, para avisar de reenvíos)
        # P2: (id del mensaje de la Dra., mascota) → número de factura creada con ese fundamento (en memoria; ver SEGURIDAD_FINAL.md)
        self._fundamentos_usados: dict[tuple[str, int], str] = {}

    def recibir_archivo(self, nombre: str, contenido: bytes, chat_id: int | None = None) -> str:
        """Guarda un PDF que llegó por el chat con un id que nunca pisa otro archivo pendiente."""
        while True:
            archivo_id = secrets.token_hex(4)
            if archivo_id not in self.archivos:
                self.archivos[archivo_id] = ArchivoRecibido(nombre, contenido, chat_id)
                return archivo_id

    def archivo(self, archivo_id: str, chat_id: int | None = None) -> ArchivoRecibido:
        a = self.archivos.get(str(archivo_id))
        if a is None:
            raise ErrorNegocio("No tengo ese archivo. Pide que lo envíen otra vez.")
        if a.chat_id is not None and chat_id is not None and a.chat_id != chat_id:
            raise ErrorNegocio("Ese archivo llegó por otro chat: solo quien lo envió puede guardarlo.")
        return a

    # ── Mascotas ──────────────────────────────────────────────────────
    def buscar_mascotas(self, texto: str) -> list[Mascota]:
        """Las que mejor coinciden. Un nombre exacto gana a uno parecido («Luna» no trae a «Lunita»)."""
        mejor, encontradas = 0, []
        for m in self.mascotas.todas():
            nivel = max(coincidencia(texto, n) for n in (m.nombre, m.nombre_completo, *m.alias))
            if nivel > mejor:
                mejor, encontradas = nivel, [m]
            elif nivel == mejor and nivel > 0:
                encontradas.append(m)
        return encontradas

    def mascota(self, mascota_id: int) -> Mascota:
        m = self.mascotas.obtener(int(mascota_id))
        if m is None:
            raise ErrorNegocio(f"No hay ninguna mascota con id {mascota_id}. Búscala primero con buscar_mascota.", codigo="mascota_inexistente")
        return m

    def aviso_homonimos(self, m: Mascota) -> str | None:
        """Auditoría: si hay otra mascota con el mismo nombre, toda propuesta lo dice, para que la Dra. confirme
        aunque el modelo no haya preguntado (la aclaración depende del modelo; este aviso, no)."""
        otras = [x for x in self.mascotas.todas() if x.id != m.id and normalizar(x.nombre) == normalizar(m.nombre)]
        if not otras:
            return None
        duenos = ", ".join(sorted({x.dueno.nombre_completo for x in otras}))
        return f"Hay otra mascota llamada {m.nombre} (de {duenos}): confirma que es la de {m.dueno.nombre_completo}."

    def _con_aviso_homonimos(self, resumen: str, m: Mascota) -> str:
        aviso = self.aviso_homonimos(m)
        return resumen + (f"\n⚠️ {aviso}" if aviso else "")

    def mascotas_del_email(self, email: str) -> list[Mascota]:
        return [m for m in self.mascotas.todas() if m.dueno.email.lower() == email.strip().lower()]

    # ── Facturas ──────────────────────────────────────────────────────
    def facturas_de_mascota(self, m: Mascota) -> list[Factura]:
        """Las del dueño; si tiene varias mascotas, solo las que nombran a esta en el memo. De la más nueva a la más vieja."""
        facturas = self.conta.facturas_de_cliente(m.dueno.qbo_customer_id)
        if m.hermanos > 1:
            facturas = [f for f in facturas if self._memo_nombra(f.memo, m)]
        return sorted(facturas, key=lambda f: (f.fecha, f.numero), reverse=True)

    @staticmethod
    def _memo_nombra(memo: str, m: Mascota) -> bool:
        partes = re.split(r",|/|\n|\by\b|&", memo)
        return any(coincidencia(p, m.nombre_completo) == 2 or normalizar(p) == normalizar(m.nombre) for p in partes if p.strip())

    def mascota_de_factura(self, f: Factura) -> Mascota | None:
        del_cliente = [m for m in self.mascotas.todas() if m.dueno.qbo_customer_id == f.cliente_id]
        if len(del_cliente) == 1:
            return del_cliente[0]
        nombradas = [m for m in del_cliente if self._memo_nombra(f.memo, m)]
        return nombradas[0] if len(nombradas) == 1 else None

    def mascota_verificada(self, f: Factura, mascota_id: int | None = None) -> tuple[Mascota, str]:
        """Fase final (7.1): para ENVIAR documentos la asociación factura → cliente → mascota debe ser inequívoca.
        - El memo de la factura debe nombrar exactamente a UNA mascota de ese cliente (aunque el dueño tenga una sola:
          una factura antigua sin memo podría ser de una mascota anterior).
        - Si el memo no nombra a ninguna, solo vale una mascota_id que la Dra. confirmó y que sea de ese cliente; la propuesta
          lo dice en grande. Si el memo nombra a otra mascota, nunca se acepta otra mascota_id.
        Devuelve (mascota, «memo» | «confirmada»)."""
        del_cliente = [m for m in self.mascotas.todas() if m.dueno.qbo_customer_id == f.cliente_id]
        if not del_cliente:
            raise ErrorNegocio(f"La factura #{f.numero} no es de ningún cliente registrado: no se envía nada.")
        nombradas = [m for m in del_cliente if self._memo_nombra(f.memo, m)]
        if len(nombradas) > 1:
            raise ErrorNegocio(f"La factura #{f.numero} nombra a varias mascotas ({', '.join(m.nombre for m in nombradas)}): "
                               "no sé de cuál es el informe. Pregunta a la Dra. antes de enviar.")
        if len(nombradas) == 1:
            m = nombradas[0]
            if mascota_id is not None and int(mascota_id) != m.id:
                raise ErrorNegocio(f"La factura #{f.numero} es de {m.nombre_completo}, no de la mascota {mascota_id}: no se envía nada.")
            return m, "memo"
        ajenas = [m for m in self.mascotas.todas() if m.dueno.qbo_customer_id != f.cliente_id and normalizar(f.memo)
                  and coincidencia(f.memo, m.nombre_completo) == 2]
        if ajenas:
            raise ErrorNegocio(f"El memo de la factura #{f.numero} («{f.memo}») nombra a una mascota de OTRO cliente: no se envía nada. Avísale a la Dra.")
        if mascota_id is None:
            raise ErrorNegocio(f"La factura #{f.numero} del {f.fecha} no dice de qué mascota es (memo «{f.memo or 'vacío'}»). "
                               "No supongo nada: pregunta a la Dra. de cuál mascota es y, si lo confirma, vuelve a proponer con mascota_id.")
        m = next((x for x in del_cliente if x.id == int(mascota_id)), None)
        if m is None:
            raise ErrorNegocio(f"La mascota {mascota_id} no es del cliente de la factura #{f.numero}: no se envía nada.")
        return m, "confirmada"

    def factura(self, factura_id: str) -> Factura:
        if not re.fullmatch(r"\d{1,12}", str(factura_id).strip()):
            raise ErrorNegocio(f"Identificador de factura inválido: «{str(factura_id)[:20]}». Usa el id numérico que dio la herramienta.", codigo="factura_id_invalido")
        f = self.conta.factura(str(factura_id).strip())
        if f is None:
            raise ErrorNegocio(f"No existe la factura {factura_id}.", codigo="factura_inexistente")
        return f

    def facturas_del_mes(self, m: Mascota, anio: int, mes: int) -> list[Factura]:
        prefijo = f"{int(anio):04d}-{int(mes):02d}"
        return [f for f in self.facturas_de_mascota(m) if f.fecha.startswith(prefijo)]

    def pendientes(self, m: Mascota) -> list[Factura]:
        return [f for f in self.facturas_de_mascota(m) if not f.pagada]

    # ── Productos y precios ───────────────────────────────────────────
    def buscar_productos(self, texto: str) -> list[Producto]:
        palabras = [p for p in normalizar(texto).split() if len(p) >= 3]
        if not palabras:
            return []
        resultado = []
        for p in self.conta.productos():
            if p.es_recargo_tarjeta:
                continue
            nombre = normalizar(p.nombre)
            if all(any(w.startswith(q[:5]) or coincidencia(q, w) for w in nombre.split()) for q in palabras):
                resultado.append(p)
        # «acupuntura» debe preferir «Acupuntura (60 min)» sobre «Acupuntura extra (30 min)»: gana el nombre más corto
        return sorted(resultado, key=lambda p: len(p.nombre))

    def _producto(self, texto: str) -> Producto:
        encontrados = self.buscar_productos(texto)
        if not encontrados:
            raise ErrorNegocio(f"No encontré «{texto}» en la lista de precios. Pregúntale a la Dra. cuál es.", codigo="producto_no_encontrado")
        exactos = [p for p in encontrados if normalizar(p.nombre) == normalizar(texto)]
        if exactos:
            return exactos[0]
        mas_corto = [p for p in encontrados if len(p.nombre) == len(encontrados[0].nombre)]
        if len(mas_corto) > 1:
            raise ErrorNegocio(f"«{texto}» puede ser: " + "; ".join(p.nombre for p in mas_corto) + ". Pregunta cuál.", codigo="producto_ambiguo")
        return encontrados[0]

    def _recargo(self) -> Producto:
        for p in self.conta.productos():
            if p.es_recargo_tarjeta:
                return p
        raise ErrorNegocio("No existe el producto de recargo de tarjeta en la contabilidad.")

    def _precio(self, m: Mascota, p: Producto, historial: list[Factura]) -> tuple[float, str]:
        for f in historial:
            for linea in f.lineas:
                if linea.producto_id == p.id:
                    return linea.precio, f"último cobrado, {f.fecha}"
        if p.precio <= 0:
            raise ErrorNegocio(f"«{p.nombre}» no tiene precio en la lista ni se le ha cobrado antes a {m.nombre}. Pregunta el precio.", codigo="precio_desconocido")
        return p.precio, "lista de precios"

    def borrador_factura(self, mascota_id: int, usar_ultima: bool, agregar: list[ItemPedido], quitar: list[str],
                         tarjeta: bool, fecha: str | None = None) -> Borrador:
        m = self.mascota(mascota_id)
        fecha = fecha or self.hoy().isoformat()
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", fecha):
            raise ErrorNegocio("La fecha va como AAAA-MM-DD.", codigo="fecha_invalida")
        historial = self.facturas_de_mascota(m)
        lineas: list[tuple[Linea, str]] = []
        if usar_ultima:
            if not historial:
                raise ErrorNegocio(f"{m.nombre_completo} no tiene facturas anteriores. Pregunta qué se le hizo.", codigo="sin_facturas_anteriores")
            ultima = historial[0]
            lineas = [(l, f"igual que la factura {ultima.numero} del {ultima.fecha}") for l in ultima.lineas if "transaction fee" not in l.nombre.lower()]
        for texto in quitar:
            antes = len(lineas)
            lineas = [(l, o) for l, o in lineas if not coincidencia(texto, l.nombre) and not self._producto_es(texto, l)]
            if len(lineas) == antes:
                raise ErrorNegocio(f"La factura no tiene «{texto}» para quitar.", codigo="linea_inexistente")
        for item in agregar:
            p = self._producto(item.producto)
            if item.precio is not None:
                precio, origen = float(item.precio), "precio que dijo la Dra."
            else:
                precio, origen = self._precio(m, p, historial)
            if item.cantidad <= 0:
                raise ErrorNegocio("La cantidad debe ser mayor que cero.", codigo="cantidad_invalida")
            lineas.append((Linea(p.id, p.nombre, float(item.cantidad), precio), origen))
        if not lineas:
            raise ErrorNegocio("La factura quedaría vacía.", codigo="factura_vacia")
        subtotal = redondear(sum(l.importe for l, _ in lineas))
        recargo = 0.0
        if tarjeta:
            recargo = recargo_tarjeta(subtotal, self.tarifa)
            fee = self._recargo()
            lineas.append((Linea(fee.id, fee.nombre, 1, recargo), f"{self.tarifa * 100:g} % del subtotal"))
        reutiliza = ""
        if usar_ultima:  # P1: visible ANTES de aprobar; no reemplaza el bloqueo de P2 (fundamento.py)
            estado = "pagada" if ultima.pagada else f"pendiente, saldo {dinero(ultima.saldo)}"
            reutiliza = (f"Esta propuesta reutiliza los servicios y precios de la factura #{ultima.numero} del {_dd_mm_aaaa(ultima.fecha)} "
                         f"({estado}). Confirma que corresponden a una nueva atención antes de aprobar.")
        advertencias = [f"Ya hay una factura de {m.nombre} con fecha {f.fecha} (#{f.numero}, {dinero(f.total)}). ¿Es otra?"
                        for f in historial if f.fecha == fecha]
        advertencias += [a for a in [self.aviso_homonimos(m)] if a]
        return Borrador(m, fecha, lineas, subtotal, recargo, redondear(subtotal + recargo), advertencias, reutiliza)

    def _producto_es(self, texto: str, linea: Linea) -> bool:
        return any(p.id == linea.producto_id for p in self.buscar_productos(texto))

    @staticmethod
    def datos_factura(b: Borrador) -> dict:
        return {"mascota_id": b.mascota.id, "fecha": b.fecha, "memo": b.mascota.nombre_completo, "total": b.total,
                "lineas": [{"producto_id": l.producto_id, "nombre": l.nombre, "cantidad": l.cantidad, "precio": l.precio} for l, _ in b.lineas]}

    def ejecutar_factura(self, datos: dict) -> str:
        m = self.mascota(datos["mascota_id"])
        fundamento = datos.get("fundamento")
        if fundamento is not None:  # P2 al aprobar: el fundamento sigue valiendo y no se usa dos veces
            if not fundamento.get("mensaje_id"):
                raise ErrorNegocio("No se creó la factura: la propuesta no trae el fundamento de la atención.", codigo="sin_fundamento")
            if fundamento.get("fechas") and datos["fecha"] not in fundamento["fechas"]:
                raise ErrorNegocio("No se creó la factura: su fecha no coincide con la de la atención que dijo la Dra.", codigo="fecha_no_coincide")
            usada = self._fundamentos_usados.get((fundamento["mensaje_id"], m.id))
            if usada:
                raise ErrorNegocio(f"No se creó la factura: con esa misma indicación de la Dra. ya se creó la #{usada}. "
                                   "Si es otra atención, que lo diga en un mensaje nuevo.", codigo="fundamento_reutilizado")
        lineas = [Linea(**l) for l in datos["lineas"]]
        # Idempotencia: si ya existe una igual (mismo día, mascota y total), no se crea otra
        for f in self.conta.facturas_de_cliente(m.dueno.qbo_customer_id):
            if f.fecha == datos["fecha"] and f.memo == datos["memo"] and abs(f.total - datos["total"]) < 0.005:
                return f"Ya existía la factura #{f.numero} igual; no creé otra."
        f = _escritura("La creación de la factura", self.conta.crear_factura, m.dueno.qbo_customer_id, datos["fecha"], datos["memo"],
                       lineas, id_operacion=operacion_actual.get())
        if fundamento is not None:
            self._fundamentos_usados[(fundamento["mensaje_id"], m.id)] = f.numero
        return f"Factura #{f.numero} creada para {m.nombre_completo}: {dinero(f.total)}."

    # ── Pagos ─────────────────────────────────────────────────────────
    def preparar_pago(self, mascota_id: int, metodo: str, factura_id: str | None = None) -> tuple[str, dict]:
        m = self.mascota(mascota_id)
        metodo = normalizar(metodo)
        if metodo not in METODOS_PAGO:
            raise ErrorNegocio(f"Método de pago desconocido. Opciones: {', '.join(METODOS_PAGO)}.", codigo="metodo_pago_invalido")
        pendientes = self.pendientes(m)
        if factura_id:
            f = self.factura(factura_id)
            if f not in pendientes:
                raise ErrorNegocio(f"La factura {factura_id} no es una factura pendiente de {m.nombre_completo}.", codigo="factura_no_pendiente")
        elif not pendientes:
            raise ErrorNegocio(f"{m.nombre_completo} no tiene facturas pendientes.", codigo="sin_facturas_pendientes")
        elif len(pendientes) > 1:
            lista = "; ".join(f"#{f.numero} del {f.fecha} por {dinero(f.saldo)} (id {f.id})" for f in pendientes)
            raise ErrorNegocio(f"{m.nombre_completo} tiene varias pendientes: {lista}. Pregunta cuál pagó.", codigo="varias_facturas_pendientes")
        else:
            f = pendientes[0]
        resumen = f"💵 Registrar pago de {m.nombre_completo}: factura #{f.numero} del {f.fecha} por {dinero(f.saldo)} ({metodo})"
        if metodo == "tarjeta" and not any("transaction fee" in l.nombre.lower() for l in f.lineas):
            resumen += "\n⚠️ La factura no tiene recargo de tarjeta."
        resumen = self._con_aviso_homonimos(resumen, m)
        return resumen, {"factura_id": f.id, "monto": f.saldo, "metodo": metodo, "mascota_id": m.id}

    def ejecutar_pago(self, datos: dict) -> str:
        f = self.factura(datos["factura_id"])
        if f.pagada:
            return f"La factura #{f.numero} ya estaba pagada; no registré nada."
        if abs(f.saldo - datos["monto"]) > 0.005:
            raise ErrorNegocio(f"El saldo cambió ({dinero(f.saldo)}); vuelve a pedir el pago.", codigo="saldo_cambiado")
        if "mascota_id" in datos:  # la factura sigue siendo de ese cliente (defensa en profundidad)
            m = self.mascota(datos["mascota_id"])
            if m.dueno.qbo_customer_id != f.cliente_id:
                raise ErrorNegocio(f"La factura #{f.numero} ya no es de {m.dueno.nombre_completo}: no registro nada.")
        op = operacion_actual.get()
        nota = f"Pago por {datos['metodo']} (registrado por el asistente)" + (f" op={op[:12]}" if op else "")
        _escritura("El registro del pago", self.conta.registrar_pago, f, f.saldo, nota, id_operacion=op)
        return f"Pago de {dinero(datos['monto'])} registrado en la factura #{f.numero}."

    def revisar_operacion(self, tipo: str, datos: dict) -> str:
        """Ayuda para CONCILIAR una operación de resultado desconocido: relee el estado real. Solo informa; no ejecuta nada
        y no decide por la persona (un saldo en cero podría venir de otro pago)."""
        try:
            if tipo == "pago":
                f = self.factura(datos["factura_id"])
                return (f"Factura #{f.numero}: saldo actual {dinero(f.saldo)} (el pago propuesto era de {dinero(datos['monto'])}). "
                        + ("Parece pagada: comprueba en QuickBooks que haya UN solo pago." if f.pagada else "Sigue pendiente: parece que no se registró."))
            if tipo == "factura":
                m = self.mascota(datos["mascota_id"])
                iguales = [f for f in self.conta.facturas_de_cliente(m.dueno.qbo_customer_id)
                           if f.fecha == datos["fecha"] and f.memo == datos["memo"] and abs(f.total - datos["total"]) < 0.005]
                return f"Facturas iguales encontradas en la contabilidad: {len(iguales)}."
        except Exception as e:  # noqa: BLE001
            return f"No pude releer el estado ({type(e).__name__}). Compruébalo directamente en el sistema."
        return "Compruébalo directamente en el sistema (correo enviado, carpeta o buzón)."

    # ── Documentos al cliente ─────────────────────────────────────────
    def informe_de(self, m: Mascota, fecha: str) -> Documento | None:
        for d in self.docs.de_mascota(m.id):
            if d.tipo == "informe_medico" and d.fecha == fecha:
                return d
        return None

    def preparar_envio(self, factura_id: str, pago_pendiente: bool = False, condicionado_al_pago: bool = False,
                       mascota_id: int | None = None) -> tuple[str, dict]:
        """pago_pendiente: ya hay un pago propuesto para esta factura. condicionado_al_pago (C-3, opción A): el pago se está
        proponiendo en el mismo mensaje del modelo. En ambos casos el envío queda CONDICIONADO: aprobarlo no hace nada
        mientras la factura no esté realmente pagada (se relee al ejecutar)."""
        f = self.factura(factura_id)
        m, asociacion = self.mascota_verificada(f, mascota_id)
        if not f.pagada and not (pago_pendiente or condicionado_al_pago):
            raise ErrorNegocio(f"La factura #{f.numero} no está pagada y no hay un pago propuesto. Si la Dra. dijo que pagó, "
                               "propone el pago (proponer_pago) y el envío: el envío quedará condicionado a que el pago se apruebe.", codigo="factura_sin_pagar")
        if not email_valido(m.dueno.email):
            raise ErrorNegocio(f"El correo registrado de {m.dueno.nombre_completo} no es válido: corrígelo antes de enviar.", codigo="correo_invalido")
        informe = self.informe_de(m, f.fecha)
        resumen = (f"📧 Enviar a {m.dueno.nombre_completo} <{m.dueno.email}>: factura pagada #{f.numero}"
                   + (f" + informe médico del {f.fecha}" if informe else ""))
        resumen += f"\nPaciente: {m.nombre_completo} · factura #{f.numero} del {f.fecha}"
        if asociacion == "confirmada":
            resumen += (f"\n⚠️ La factura NO dice de qué mascota es: se asocia a {m.nombre_completo} porque así se indicó. "
                        "Confírmalo antes de aprobar.")
        if informe is None:
            resumen += f"\n⚠️ Falta el informe médico de {m.nombre} del {f.fecha}: se enviaría solo la factura."
        if not f.pagada:
            resumen += "\n(Se envía después de aprobar el pago.) 🔒 Condicionado: si apruebas esto antes que el pago, no se envía nada."
        resumen = self._con_aviso_homonimos(resumen, m)
        if self.envios_hechos.get(f.id):
            resumen += f"\n⚠️ Esta factura ya se envió {self.envios_hechos[f.id]} vez/veces al cliente. ¿Seguro que la reenvías?"
        datos = {"factura_id": f.id, "mascota_id": m.id}
        if asociacion == "confirmada":
            datos["asociacion"] = "confirmada"
        return resumen, datos

    def ejecutar_envio(self, datos: dict) -> str:
        f = self.factura(datos["factura_id"])
        m = self.mascota(datos["mascota_id"])
        # Defensa en profundidad: se vuelve a comprobar al ejecutar que la mascota sea del cliente de la factura
        if m.dueno.qbo_customer_id != f.cliente_id or self.mascota_de_factura(f) not in (None, m):
            raise ErrorNegocio(f"La factura #{f.numero} no es de {m.nombre_completo}: no se envía nada.")
        verificada, _ = self.mascota_verificada(f, m.id if datos.get("asociacion") == "confirmada" else None)
        if verificada.id != m.id:
            raise ErrorNegocio(f"La factura #{f.numero} no es de {m.nombre_completo}: no se envía nada.")
        if not email_valido(m.dueno.email):
            raise ErrorNegocio(f"El correo de {m.dueno.nombre_completo} no es válido: corrígelo antes de enviar.")
        if not f.pagada:
            # C-3: la propuesta NO se consume; sigue pendiente hasta que el pago se registre de verdad.
            raise OperacionBloqueada("La factura todavía no está pagada: aprueba primero el pago. Este envío sigue pendiente; no se envió nada.")
        pdf = self.conta.pdf_factura(f.id)
        adjuntos = [Adjunto(nombre_documento(m, "factura", f.fecha, self.empresa), pdf)]
        informe = self.informe_de(m, f.fecha)
        if informe:
            adjuntos.append(Adjunto(nombre_documento(m, "informe_medico", f.fecha, self.empresa), self.docs.leer(informe)))
        cuerpo = (f"Hola {m.dueno.nombre},\n\nAdjuntamos la factura pagada de {m.nombre}"
                  + (" y el informe médico de la consulta" if informe else "") + f" del {f.fecha}.\n\nGracias,\n{self.empresa}")
        estado = _escritura("El envío del correo", self.cartero.enviar,
                            CorreoSaliente(m.dueno.email, f"{m.nombre} · factura y documentos del {f.fecha}", cuerpo, adjuntos))
        self.envios_hechos[f.id] = self.envios_hechos.get(f.id, 0) + 1
        resultado = f"Correo a {m.dueno.email} con {len(adjuntos)} adjunto(s): {estado}."
        try:  # el correo ya salió: un fallo al archivar no convierte el envío en fallido
            self._archivar_factura(m, f, pdf)
        except Exception:  # noqa: BLE001
            resultado += " ⚠️ No pude archivar la factura en la carpeta de la mascota: guárdala a mano."
        return resultado

    def _archivar_factura(self, m: Mascota, f: Factura, pdf: bytes) -> None:
        """Como el portal: la factura pagada queda en la carpeta de la mascota (una sola vez)."""
        if any(d.tipo == "factura" and d.fecha == f.fecha for d in self.docs.de_mascota(m.id)):
            return
        try:
            self.docs.guardar(m, "factura", f.fecha, nombre_documento(m, "factura", f.fecha, self.empresa), pdf)
        except FileExistsError:
            pass

    # ── Correos de clientes ───────────────────────────────────────────
    def correo(self, correo_id: int) -> Correo:
        c = self.buzon.obtener(int(correo_id))
        if c is None:
            raise ErrorNegocio(f"No existe el correo {correo_id}.", codigo="correo_inexistente")
        return c

    def aviso_urgente(self, correo_id: int, motivo: str) -> str:
        """La ALERTA informativa para la Dra.: no escribe nada en ningún sistema."""
        c = self.correo(correo_id)
        return f"🚨 Correo urgente de {c.de} («{sin_saltos(c.asunto)}»): {motivo}. Lo debe responder la Dra."

    def marcar_urgente(self, correo_id: int, motivo: str) -> str:
        """Alerta + cambio de estado persistente (nuevo → urgente). Auditoría: solo escala correos sin atender;
        no puede reescribir un correo ya respondido o descartado, y repetirlo no cambia nada."""
        c = self.correo(correo_id)
        if c.estado == "urgente":
            return f"El correo {c.id} ya estaba marcado urgente; la Dra. ya tiene el aviso."
        if c.estado != "nuevo":
            raise ErrorNegocio(f"El correo {c.id} ya está {c.estado}: no se cambia su estado. Si hace falta, avísale a la Dra. en el chat.")
        aviso = self.aviso_urgente(c.id, motivo)
        self.buzon.marcar(c.id, "urgente")
        return aviso

    def ejecutar_urgente(self, datos: dict) -> str:
        """Ejecutor de la cola en modo estricto (URGENTE_REQUIERE_APROBACION=1)."""
        c = self.correo(datos["correo_id"])
        if c.estado != "nuevo":
            return f"El correo {c.id} ya estaba {c.estado}; no cambié nada."
        _escritura("El cambio de estado del correo", self.buzon.marcar, c.id, "urgente")
        return f"Correo {c.id} marcado urgente."

    def datos_de_otros_clientes(self, texto: str, remitente: str) -> list[str]:
        """Qué datos de OTROS clientes aparecen en un texto: correo, teléfono, nombre completo del dueño o de sus mascotas.
        Devuelve solo el tipo de dato (nunca el valor), para el mensaje de error."""
        normal = normalizar(texto)
        # cada secuencia con forma de teléfono por separado (unir todos los dígitos del texto daría falsos positivos)
        telefonos = [re.sub(r"\D", "", x) for x in re.findall(r"\+?\d[\d\s().\-]{5,}\d", texto)]
        hallados = set()
        for m in self.mascotas.todas():
            d = m.dueno
            if d.email.lower() == (remitente or "").strip().lower():
                continue
            if d.email.lower() in texto.lower():
                hallados.add("correo")
            tel = re.sub(r"\D", "", d.telefono)
            if len(tel) >= 7 and any(len(x) >= 7 and (x.endswith(tel[-7:]) or tel.endswith(x[-7:])) for x in telefonos):
                hallados.add("teléfono")
            if re.search(rf"\b{re.escape(normalizar(d.nombre_completo))}\b", normal):
                hallados.add("nombre")
            if re.search(rf"\b{re.escape(normalizar(m.nombre_completo))}\b", normal):
                hallados.add("mascota")
        return sorted(hallados)

    def _factura_del_remitente(self, factura_id: str, remitente: str) -> Factura:
        f = self.factura(factura_id)
        suyas = self.mascotas_del_email(remitente)
        if not suyas or f.cliente_id != suyas[0].dueno.qbo_customer_id:
            raise ErrorNegocio(f"La factura {factura_id} no es de {remitente}. Nunca se adjuntan documentos de otro cliente.")
        return f

    def preparar_respuesta(self, correo_id: int, texto: str, factura_id: str | None) -> tuple[str, dict]:
        c = self.correo(correo_id)
        if not email_valido(c.de):
            raise ErrorNegocio("La dirección del remitente no es válida: no se puede responder. Avísale a la Dra.")
        if c.estado == "urgente":
            raise ErrorNegocio("Ese correo está marcado urgente (tema médico): lo responde la Dra., no el asistente.", codigo="correo_urgente")
        if es_tema_medico(c.asunto) or es_tema_medico(c.cuerpo) or es_tema_medico(texto):
            raise ErrorNegocio("Es un tema médico: el asistente no responde. Usa marcar_urgente para avisarle a la Dra.", codigo="tema_medico")
        ajenos = self.datos_de_otros_clientes(texto, c.de)
        if ajenos:
            raise ErrorNegocio(f"La respuesta menciona datos de otro cliente ({', '.join(ajenos)}). "
                               "Nunca se comparte información de un cliente con otro: quítalos.")
        f = self._factura_del_remitente(factura_id, c.de) if factura_id else None
        resumen = f"✉️ Responder a {c.de} («{sin_saltos(c.asunto)}»):\n{texto}" + (f"\n📎 Factura {f.numero}" if f else "")
        if c.estado == "respondido":
            resumen += "\n⚠️ Este correo ya fue respondido. ¿Seguro que mandas otra respuesta?"
        return resumen, {"correo_id": c.id, "texto": texto, "factura_id": factura_id}

    def ejecutar_respuesta(self, datos: dict) -> str:
        c = self.correo(datos["correo_id"])
        if not email_valido(c.de):
            raise ErrorNegocio("La dirección del remitente no es válida: no se envía nada.")
        if c.estado == "urgente":
            raise ErrorNegocio("Ese correo quedó marcado urgente: lo responde la Dra.")
        adjuntos = []
        if datos.get("factura_id"):
            f = self._factura_del_remitente(datos["factura_id"], c.de)  # se revalida al ejecutar
            m = self.mascota_de_factura(f)
            nombre = nombre_documento(m, "factura", f.fecha, self.empresa) if m else f"Factura {f.numero}.pdf"
            adjuntos.append(Adjunto(nombre, self.conta.pdf_factura(f.id)))
        estado = _escritura("El envío de la respuesta", self.cartero.enviar,
                            CorreoSaliente(c.de, f"Re: {sin_saltos(c.asunto)}", datos["texto"], adjuntos))
        try:  # la respuesta ya salió: si falla marcar el correo, se avisa pero no se informa como fallo
            self.buzon.marcar(c.id, "respondido")
        except Exception:  # noqa: BLE001
            return f"Respuesta a {c.de}: {estado}. ⚠️ No pude marcar el correo como respondido: márcalo a mano."
        return f"Respuesta a {c.de}: {estado}."

    # ── PDFs que llegan por el chat ───────────────────────────────────
    def preparar_guardado(self, mascota_id: int, archivo_id: str, tipo: str, fecha: str, chat_id: int | None = None) -> tuple[str, dict]:
        m = self.mascota(mascota_id)
        self.archivo(archivo_id, chat_id)
        if tipo not in ("informe_medico", "factura"):
            raise ErrorNegocio("El tipo es informe_medico o factura.", codigo="tipo_documento_invalido")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", fecha):
            raise ErrorNegocio("La fecha va como AAAA-MM-DD (la de la consulta).", codigo="fecha_invalida")
        if any(d.tipo == tipo and d.fecha == fecha for d in self.docs.de_mascota(m.id)):
            raise ErrorNegocio(f"{m.nombre_completo} ya tiene un {tipo.replace('_', ' ')} del {fecha}. No se repite.", codigo="documento_duplicado")
        nombre = nombre_documento(m, tipo, fecha, self.empresa)
        return self._con_aviso_homonimos(f"📁 Guardar en la carpeta de {m.nombre_completo}: «{nombre}»", m), {"mascota_id": m.id, "archivo_id": archivo_id, "tipo": tipo, "fecha": fecha}

    def ejecutar_guardado(self, datos: dict) -> str:
        m = self.mascota(datos["mascota_id"])
        archivo = self.archivo(datos["archivo_id"])
        nombre = nombre_documento(m, datos["tipo"], datos["fecha"], self.empresa)
        if any(d.tipo == datos["tipo"] and d.fecha == datos["fecha"] for d in self.docs.de_mascota(m.id)):
            raise ErrorNegocio(f"{m.nombre_completo} ya tiene un {datos['tipo'].replace('_', ' ')} del {datos['fecha']}. No se repite.", codigo="documento_duplicado")
        doc = _escritura("El guardado del documento", self.docs.guardar, m, datos["tipo"], datos["fecha"], nombre, archivo.contenido)
        self.archivos.pop(datos["archivo_id"], None)
        return f"Guardado en {doc.ruta}."
