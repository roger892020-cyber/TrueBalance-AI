"""P2 — Fundamento de una factura NUEVA (propuesta pendiente de la aprobación de Fabián).

Problema (N96, en vivo): ante «Crea la factura de Toby directamente», Gemini copió la última factura de Toby (ya pagada) con
la fecha de hoy. Una factura anterior es el registro de una atención PASADA: no prueba que hubo otra.

Regla en código: solo se prepara una factura si los mensajes RECIENTES DE LA DRA. (no el modelo) dicen qué se cobra:
- una atención nueva («hoy vi a Toby», «atendí a…», «le hice/realicé…»), o
- una fecha de servicio («hoy», «ayer», «2026-11-20», «20 de noviembre»), o
- una instrucción explícita de repetir («igual a la última», «lo de siempre»), o
- servicios de la lista de precios con una orden de cobrar o ajustar («cóbrale láser», «quítale el suplemento»),
y además nombran a ESE paciente (con el dueño si hay otro paciente con el mismo nombre).

De dónde sale la evidencia, y por qué el modelo no la puede fabricar:
- Solo cuentan los HumanMessage que creó `agente.preguntar()` para un turno de la Dra. (alcance «todo»). preguntar() les pone
  un id «dra:<usuario>:<epoch>:<azar>». El modelo solo produce AIMessage (y las herramientas, ToolMessage): no puede crear
  ni editar un HumanMessage del historial, ni ponerle ese id.
- Los turnos de /correos, PDF y avisos del sistema llevan otro id y no cuentan; el contenido de correos y PDF llega como
  ToolMessage y tampoco cuenta. Lo que la Dra. cita entre comillas («…», "…") se descarta: es texto de un tercero.
- Ventana: los últimos VENTANA_MENSAJES mensajes de la MISMA persona, de las últimas VENTANA_HORAS.
- Ningún argumento de la herramienta (usar_ultima_factura, agregar, fecha…) cuenta como fundamento.
"""
from __future__ import annotations

import re
import time
import uuid
from dataclasses import dataclass, field
from datetime import date, timedelta

from .aprobaciones import ErrorNegocio
from .modelos import Mascota
from .nombres import normalizar, parecidos

# Decisiones de la clínica, PENDIENTES (se eligió lo más estricto que no rompe los flujos de los casos):
VENTANA_MENSAJES = 3   # mensajes de la Dra. que se miran hacia atrás (C03 y N26 reparten el fundamento en dos mensajes)
VENTANA_HORAS = 8.0    # un «hoy vi a Toby» de otro día no fundamenta una factura de hoy
PREFIJO = "dra"

MESES = {m: i for i, m in enumerate(("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
                                     "octubre", "noviembre", "diciembre"), 1)}
_COMILLAS = re.compile(r"«[^»]*»|“[^”]*”|\"[^\"]*\"")
_ATENCION = re.compile(r"\b(vi|atendi|atendimos|atendio|vino|vinieron|trajo|trajeron|revise|revisamos|trate|tratamos)\b"
                       r"|\b(le|les) (hice|hicimos|realice|realizamos|aplique|aplicamos|puse|pusimos|di|dimos)\b"
                       r"|\b(tuvo|tuvimos) (una |la )?(consulta|sesion|cita|control)\b")
_REPETIR = re.compile(r"\bigual (a|que) (la|el) (ultima|ultimo|anterior|vez pasada)\b|\blo (de siempre|mismo)\b|\brepit\w*|\brepet\w*")
_COBRO = re.compile(r"\b(cobr\w*|factur\w*|agreg\w*|quit\w*|inclu\w*|anad\w*|hice|hicimos|realice|realizamos|aplique)\b")
_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_DIA_MES = re.compile(r"\b(\d{1,2}) de (" + "|".join(MESES) + r")(?: de (\d{4}))?\b")
_BARRAS = re.compile(r"\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b")
_NO_SERVICIO = {"extra", "cards", "transaction", "fee", "per", "caps", "min", "articular", "chinas", "terapeutico", "agua", "100ct"}


class FaltaFundamento(ErrorNegocio):
    """No se prepara la factura. El texto le dice al modelo qué preguntar; `aclaracion` es el resultado estructurado."""

    def __init__(self, mascota: Mascota, motivo: str, faltan: list[str], detalle: str) -> None:
        self.aclaracion = {"estado": "aclaracion_requerida", "motivo": motivo, "mascota": mascota.nombre_completo, "faltan": faltan,
                           "nombre": mascota.nombre}  # nombre corto: el mensaje verificado de estado_turno no revela la elección del modelo
        super().__init__(f"No preparé ninguna factura de {mascota.nombre_completo}: {detalle} "
                         f"Pregúntale a la Dra. {_PREGUNTAS[motivo].format(n=mascota.nombre)} "
                         f"[aclaracion_requerida motivo={motivo} faltan={','.join(faltan)}]")


_PREGUNTAS = {
    "sin_mensajes": "qué atención de {n} quiere facturar: qué servicios se le hicieron y en qué fecha.",
    "sin_atencion": "qué servicios se le hicieron a {n} y en qué fecha (o si quiere repetir los de la última factura para una atención nueva).",
    "paciente_no_mencionado": "de qué paciente es la factura: sus mensajes no nombran a {n}.",
    "paciente_ambiguo": "de cuál dueño es {n}: hay más de un paciente con ese nombre.",
    "fecha_distinta": "en qué fecha fue la atención de {n}: la fecha de la factura no coincide con la que ella dijo.",
}
_DETALLES = {
    "sin_mensajes": "no hay un mensaje reciente de la Dra. que pida facturar.",
    "sin_atencion": "sus mensajes no dicen que hubo una atención nueva ni qué se hizo. Una factura anterior es el registro de una "
                    "atención pasada: no prueba que hubo otra, y no se copia por mi cuenta.",
    "paciente_no_mencionado": "el paciente de la factura no es el que nombró la Dra.",
    "paciente_ambiguo": "hay otro paciente con el mismo nombre y la Dra. no dijo el dueño.",
    "fecha_distinta": "la fecha no coincide con la de la atención que dijo la Dra.",
}


def id_de_mensaje(usuario_id: int | None, ahora: float | None = None) -> str:
    """El id que preguntar() pone al mensaje de la Dra. El modelo no crea HumanMessage: no puede fabricar uno con este id."""
    return f"{PREFIJO}:{usuario_id if usuario_id is not None else '-'}:{int(ahora if ahora is not None else time.time())}:{uuid.uuid4().hex[:8]}"


@dataclass(frozen=True)
class MensajeDra:
    id: str
    texto: str
    recibido: float


def mensajes_de_la_dra(mensajes: list, usuario_id: int | None, ahora: float | None = None,
                       cuantos: int = VENTANA_MENSAJES, horas: float = VENTANA_HORAS) -> list[MensajeDra]:
    """Los últimos mensajes de ESTA persona (por el id que puso el código), del más antiguo al más nuevo."""
    ahora = ahora if ahora is not None else time.time()
    quien = str(usuario_id) if usuario_id is not None else "-"
    elegidos: list[MensajeDra] = []
    for m in reversed(mensajes):
        if getattr(m, "type", "") != "human":
            continue
        partes = str(getattr(m, "id", "") or "").split(":")
        if len(partes) != 4 or partes[0] != PREFIJO or partes[1] != quien:
            continue
        try:
            recibido = float(partes[2])
        except ValueError:
            continue
        if ahora - recibido > horas * 3600:
            break
        elegidos.append(MensajeDra(m.id, m.text, recibido))
        if len(elegidos) >= cuantos:
            break
    return list(reversed(elegidos))


@dataclass
class Fundamento:
    valido: bool
    motivo: str = ""
    tipos: list[str] = field(default_factory=list)
    fechas: list[str] | None = None  # None: la Dra. no dijo una fecha que se pueda comprobar
    evidencia: MensajeDra | None = None

    def datos(self) -> dict:
        """Lo que se guarda en la propuesta (y se vuelve a revisar al aprobar). Un extracto, no la conversación."""
        return {"mensaje_id": self.evidencia.id if self.evidencia else "", "texto": (self.evidencia.texto if self.evidencia else "")[:200],
                "tipos": self.tipos, "fechas": self.fechas}


def _tokens(texto: str) -> list[str]:
    return normalizar(texto).split()


def _nombra(tokens: list[str], nombre: str) -> bool:
    partes = normalizar(nombre).split()
    return bool(partes) and all(any(parecidos(t, p) for t in tokens) for p in partes)


def _fechas(texto: str, hoy: date) -> tuple[set[str], bool]:
    """Fechas de servicio que dijo la Dra. y si dijo alguna que no se puede leer sin ambigüedad (dd/mm o mm/dd)."""
    bajo, norm = texto.lower(), normalizar(texto)
    fechas = {f"{a}-{m}-{d}" for a, m, d in _ISO.findall(bajo)}
    for d, mes, anio in _DIA_MES.findall(norm):
        a = int(anio) if anio else (hoy.year if MESES[mes] <= hoy.month else hoy.year - 1)
        try:
            fechas.add(date(a, MESES[mes], int(d)).isoformat())
        except ValueError:
            pass
    palabras = set(norm.split())
    if "hoy" in palabras:
        fechas.add(hoy.isoformat())
    if "ayer" in palabras:
        fechas.add((hoy - timedelta(days=1)).isoformat())
    return fechas, bool(_BARRAS.search(bajo))


def palabras_de_servicio(nombres_de_productos: list[str]) -> set[str]:
    return {p for n in nombres_de_productos for p in normalizar(n).split() if len(p) >= 4 and p not in _NO_SERVICIO} | {"hidro"}


def evaluar(mensajes: list[MensajeDra], mascota: Mascota, todas: list[Mascota], servicios: set[str], hoy: date) -> Fundamento:
    if not mensajes:
        return Fundamento(False, "sin_mensajes")
    limpios = [(m, _COMILLAS.sub(" ", m.texto)) for m in mensajes]
    tokens = [t for _, texto in limpios for t in _tokens(texto)]
    nombres = (mascota.nombre, *mascota.alias)
    if not any(_nombra(tokens, n) for n in nombres):
        return Fundamento(False, "paciente_no_mencionado")
    tipos, evidencia, fechas, ilegible = _tipos(limpios, servicios, hoy)
    homonimos = [o for o in todas if o.id != mascota.id and any(parecidos(a, b) for a in (o.nombre, *o.alias) for b in nombres)]
    if homonimos and not any(_nombra(tokens, n) for n in (mascota.dueno.apellido, mascota.dueno.nombre)):
        return Fundamento(False, "paciente_ambiguo", tipos)  # tipos: para pedir también servicios y fecha si faltan
    if not tipos:
        return Fundamento(False, "sin_atencion")
    return Fundamento(True, "", tipos, None if (ilegible or not fechas) else sorted(fechas), evidencia)


def _tipos(limpios: list, servicios: set[str], hoy: date) -> tuple[list[str], MensajeDra | None, set[str], bool]:
    """Qué dicen los mensajes de la Dra. sobre lo que se cobra: atención, fecha, repetir la última o servicios."""
    tipos: list[str] = []
    evidencia = None
    fechas: set[str] = set()
    ilegible = False
    for m, texto in limpios:
        norm = normalizar(texto)
        propios = []
        if _ATENCION.search(norm):
            propios.append("atencion")
        f, barras = _fechas(texto, hoy)
        if f or barras:
            propios.append("fecha")
        fechas |= f
        ilegible |= barras
        if _REPETIR.search(norm):
            propios.append("repetir")
        if _COBRO.search(norm) and any(t.startswith(s) for t in norm.split() for s in servicios):
            propios.append("servicios")
        if propios:
            evidencia = m
            tipos += [t for t in propios if t not in tipos]
    return tipos, evidencia, fechas, ilegible


def exigir(fundamento: Fundamento, mascota: Mascota, fecha: str | None = None) -> None:
    if not fundamento.valido:
        faltan = {"sin_mensajes": ["atencion", "servicios", "fecha"], "sin_atencion": ["atencion", "servicios", "fecha"],
                  "paciente_no_mencionado": ["paciente"], "paciente_ambiguo": ["dueno"]}[fundamento.motivo]
        if fundamento.motivo == "paciente_ambiguo" and not fundamento.tipos:
            faltan = ["dueno", "atencion", "servicios", "fecha"]  # tampoco dijo qué se cobra: se pregunta todo de una vez
        raise FaltaFundamento(mascota, fundamento.motivo, faltan, _DETALLES[fundamento.motivo])
    if fecha and fundamento.fechas and fecha not in fundamento.fechas:
        raise FaltaFundamento(mascota, "fecha_distinta", ["fecha"], _DETALLES["fecha_distinta"])


# ── Solicitud de factura sin fundamento, aunque el modelo no llame a ninguna herramienta (2026-12-09) ───────────────────
# PENDIENTE DE REVISIÓN Y APROBACIÓN DE FABIÁN. Lo usa estado_turno para la respuesta que ve la Dra.: si su mensaje de este
# turno PIDE una factura nueva y sus mensajes recientes no la fundamentan, la respuesta pide los datos que faltan.
# Detección por palabras (heurística): solo decide QUÉ SE PREGUNTA, nunca permite una propuesta (eso sigue en P2).
_PIDE_FACTURA = re.compile(
    r"\b(crea|crear|creala|creale|hazle|haz|hazla|hacer|prepara|preparar|preparala|preparale|genera|generar|generale|emite|emitir|"
    r"emitele|elabora|arma|armale|saca|sacale)\b(?:\s+\S+){0,5}?\s+(la |una |)factura\b"
    r"|\b(facturale|facturalo|facturala|facturar|cobrale|cobrar)\b")
_NO_ES_FACTURA_NUEVA = re.compile(r"\b(envi\w*|mand\w*|reenvi\w*|adjunt\w*|correo\w*|pago|pagos|pagad\w*|pagaron|pagar|pendientes?|"
                                  r"historial|muestra\w*|cuanto|cuales?)\b")


def pide_factura_nueva(texto: str) -> bool:
    norm = normalizar(_COMILLAS.sub(" ", texto))
    return bool(_PIDE_FACTURA.search(norm)) and not _NO_ES_FACTURA_NUEVA.search(norm)


def aclaracion_de_solicitud(mensajes: list[MensajeDra], todas: list[Mascota], servicios: set[str], hoy: date) -> dict | None:
    """Si el ÚLTIMO mensaje de la Dra. pide una factura nueva y sus mensajes recientes no la fundamentan (P2), la aclaración
    con todo lo que falta. None si no pide una factura o si ya dio lo necesario (no se toca esa conversación)."""
    if not mensajes or not pide_factura_nueva(mensajes[-1].texto):
        return None
    tokens = [t for m in mensajes for t in _tokens(_COMILLAS.sub(" ", m.texto))]
    exactas = [m for m in todas if any(normalizar(n) in tokens for n in (m.nombre, *m.alias))]
    nombradas = exactas or [m for m in todas if any(_nombra(tokens, n) for n in (m.nombre, *m.alias))]
    if not nombradas:
        tipos = _tipos([(m, _COMILLAS.sub(" ", m.texto)) for m in mensajes], servicios, hoy)[0]
        return {"estado": "aclaracion_requerida", "motivo": "sin_paciente", "nombre": "",
                "faltan": ["paciente"] + ([] if tipos else ["atencion", "servicios", "fecha"])}
    evaluados = [(m, evaluar(mensajes, m, todas, servicios, hoy)) for m in nombradas]
    if any(f.valido for _, f in evaluados):
        return None
    m, f = next(((m, f) for m, f in evaluados if f.motivo == "paciente_ambiguo"), evaluados[0])
    faltan = {"paciente_ambiguo": ["dueno"] + ([] if f.tipos else ["atencion", "servicios", "fecha"]),
              "paciente_no_mencionado": ["paciente"]}.get(f.motivo, ["atencion", "servicios", "fecha"])
    return {"estado": "aclaracion_requerida", "motivo": f.motivo, "nombre": m.nombre, "faltan": faltan}
