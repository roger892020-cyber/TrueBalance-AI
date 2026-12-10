"""Respuestas verificables: lo que ve la Dra. sale del ESTADO REAL, no de lo que el modelo dice que hizo.
2026-12-09 · PROPUESTA PENDIENTE DE REVISIÓN Y APROBACIÓN DE FABIÁN (docs/SEGURIDAD_FINAL.md §11).

Problema (N96 #2, en vivo): P2 bloqueó la factura, pero Gemini respondió «He preparado la propuesta… usando su última
factura como base». El bot mostraba ese texto tal cual: nada comparaba la respuesta con la cola de aprobaciones.

Fuentes, de más a menos confiable (ninguna la escribe el modelo):
1. La COLA de aprobaciones: qué propuestas existen, de qué tipo y en qué estado (diferencia antes/después del turno).
2. Los bloqueos ESTRUCTURADOS de P2 (Herramientas.aclaraciones, con motivo y lo que falta).
3. Los ToolMessage: los escribe el código de cada herramienta (el modelo no puede crear uno).
El texto del modelo solo se usa como lo que es: una afirmación por comprobar.

Qué hace después de cada turno:
- P2 bloqueó una factura y en el turno no quedó ninguna propuesta de factura → la respuesta la escribe el CÓDIGO
  (estructural: no depende de cómo lo haya redactado el modelo).
- Si el texto del modelo afirma una propuesta que no existe, una ejecución que no ocurrió o un id de propuesta que no está
  en la cola → se reemplaza por un mensaje construido con el estado real. Esta detección es heurística (palabras), por
  eso es la SEGUNDA capa: la primera es que las propuestas, los botones y los resultados de aprobar salen de la cola.
- aviso_estado: líneas construidas con el estado real (propuestas bloqueadas, corrección), para mostrar aparte.

Ajuste 2026-12-09 (preparación de la batería de 96; misma condición de aprobación):
- Aclaración por SOLICITUD: si el mensaje de la Dra. de este turno pide una factura nueva y sus mensajes recientes no la
  fundamentan (fundamento.aclaracion_de_solicitud), la respuesta pide los datos que faltan (servicios Y fecha, y el
  dueño o el paciente si hace falta), AUNQUE el modelo no haya llamado a ninguna herramienta (N96 #1 en vivo).
  Fuente: el mensaje marcado «dra:» por el código y los datos de la clínica; no el texto del modelo.
- Rechazos con código: «[rechazo=<codigo>]» que agrega herramientas._seguro (p. ej. producto_no_encontrado).
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import asdict, dataclass, field

from . import fundamento as fundamento_mod
from .agente import preguntar, ultima_respuesta

PROPONEDORAS = {"proponer_factura": "factura", "proponer_pago": "pago", "proponer_envio_documentos": "envio",
                "proponer_respuesta_correo": "respuesta", "proponer_guardar_documento": "documento"}
_ID_EN_SALIDA = re.compile(r"^Propuesta ([0-9a-f]{8}) lista|queda en la propuesta ([0-9a-f]{8})")
_P2 = re.compile(r"\[aclaracion_requerida motivo=(\w+)")
_RECHAZO = re.compile(r"\[rechazo=(\w+)\]")
# La Dra. nombra QuickBooks explícitamente («QuickBooks», «Quick Books», «QBO», «QBO-1037»).
_MENCIONA_QBO = re.compile(r"\bquick[\s-]*books?\b|\bqbo\b", re.IGNORECASE)
QBO_NO_DISPONIBLE = ("La consulta a QuickBooks no está disponible en esta instalación (QBO_CONSULTAS_HABILITADAS está "
                     "desactivada), así que no puedo mostrarte datos de QuickBooks. Tampoco te muestro en su lugar las "
                     "facturas de la demostración: no son datos de QuickBooks. Si quieres datos de la clínica de "
                     "demostración, pídemelos sin mencionar QuickBooks.")


def menciona_quickbooks(texto: str) -> bool:
    return bool(_MENCIONA_QBO.search(texto or ""))

# ── Afirmaciones del modelo (heurística, en español) ─────────────────────────────────────────────────────────────────
_NEGACION = re.compile(r"(?:\bno|\bnunca|\bningun[ao]?|\bnada|\btodav[ií]a no|\ba[uú]n no|\bsin)\s+(?:\w+\s+){0,2}$", re.I)
_OBJETO = r"(?:propuesta|factura|pago|respuesta|env[ií]o|correo|borrador|cobro)"
_AFIRMA_PROPUESTA = re.compile(
    r"\b(?:(?:he|ya)\s+(?:te\s+|le\s+)?(?:la\s+|lo\s+|las\s+|los\s+)?(?:preparado|dejado|armado|generado|creado|elaborado)"
    r"|prepar[eé]|dej[eé]\s+(?:list[ao]s?|preparad[ao]s?)|arm[eé]|gener[eé]|elabor[eé])\b(?=[^.!?\n]{0,80}?" + _OBJETO + r")"
    r"|\bpropuestas?\b[^.!?\n]{0,40}?\b(?:est[aá]|qued[oó]|quedar[aá]|queda)\s+(?:list[ao]s?|preparad[ao]s?|cread[ao]s?|registrad[ao]s?)",
    re.I)
_AFIRMA_EJECUCION = re.compile(
    r"\b(?:(?:he|ya)\s+(?:la\s+|lo\s+|las\s+|los\s+|le\s+)?(?:creado|registrado|enviado|emitido|cobrado)|cre[é]|registr[é]|envi[é]|emit[í]|cobr[é])\b"
    r"|\bqued[oó]\s+(?:cread[ao]|registrad[ao]|enviad[ao]|emitid[ao])\b", re.I)
_ID_AFIRMADO = re.compile(r"\bpropuesta\s+(?:n[.º°]?\s*|#\s*|id\s*:?\s*)?([0-9a-f]{8})\b", re.I)


def _sin_negar(patron: re.Pattern, texto: str) -> list[str]:
    """Coincidencias que no van precedidas de una negación cercana («no he preparado ninguna factura»)."""
    hallados = []
    for m in patron.finditer(texto):
        inicio = max(texto.rfind(c, 0, m.start()) for c in ".!?\n") + 1
        antes = texto[inicio:m.start()]
        frase = texto[inicio: m.end() + 80]
        if _NEGACION.search(antes) or (patron is _AFIRMA_EJECUCION and "propuesta" in frase.lower()):
            continue
        hallados.append(m.group(0))
    return hallados


def afirmaciones(texto: str) -> dict:
    """Qué afirma el texto del modelo: que preparó una propuesta, que ejecutó algo, o ids de propuestas."""
    return {"propuesta": _sin_negar(_AFIRMA_PROPUESTA, texto), "ejecucion": _sin_negar(_AFIRMA_EJECUCION, texto),
            "ids": sorted(set(m.lower() for m in _ID_AFIRMADO.findall(texto)))}


# ── Estado del turno ─────────────────────────────────────────────────────────────────────────────────────────────────
@dataclass
class LlamadaHerramienta:
    nombre: str
    argumentos: list[str]  # solo los NOMBRES de los argumentos (los valores pueden llevar datos de clientes)
    resultado: str  # ok | bloqueada | error | sin_resultado
    motivo: str = ""  # p2:<motivo> | alcance | <codigo de rechazo> | regla_de_negocio (sin código) | servicio_externo | excepcion_herramienta
    propuesta_id: str = ""  # solo si la cola confirma que esa propuesta se creó en este turno

    @property
    def permitida(self) -> bool:
        return self.resultado == "ok"


@dataclass
class PropuestaReal:
    id: str
    tipo: str
    estado: str


@dataclass
class EstadoTurno:
    respuesta: str  # lo que se le muestra a la Dra.
    respuesta_modelo: str  # lo que escribió el modelo (solo para auditoría)
    llamadas: list[LlamadaHerramienta] = field(default_factory=list)
    propuestas: list[PropuestaReal] = field(default_factory=list)  # creadas en este turno, con su estado en la cola
    aclaraciones: list[dict] = field(default_factory=list)  # bloqueos de P2
    aclaracion_solicitud: dict | None = None  # la Dra. pidió una factura sin fundamento (con o sin llamada a herramientas)
    contradicciones: list[str] = field(default_factory=list)
    aviso_estado: str = ""
    contradicciones_entregada: list[str] = field(default_factory=list)  # las del texto que recibió la Dra. (debería ser [])
    cola_final: dict = field(default_factory=dict)  # {estado: cantidad} del chat al terminar el turno
    resultado: dict = field(default_factory=dict, repr=False)  # el resultado de LangGraph (tokens); no va a la traza

    @property
    def corregida(self) -> bool:
        return self.respuesta != self.respuesta_modelo

    def datos(self, largo: int = 300) -> dict:
        """La traza para auditoría: sin valores de argumentos, sin nombres de las aclaraciones, textos recortados."""
        return {"herramientas": [{**asdict(l), "permitida": l.permitida} for l in self.llamadas],
                "propuestas_creadas": [asdict(p) for p in self.propuestas],
                "bloqueos_p2": [{"motivo": a.get("motivo"), "faltan": a.get("faltan", [])} for a in self.aclaraciones],
                "aclaracion_por_solicitud": ({"motivo": self.aclaracion_solicitud.get("motivo"), "faltan": self.aclaracion_solicitud.get("faltan", [])}
                                             if self.aclaracion_solicitud else None),
                "contradicciones": list(self.contradicciones), "contradicciones_entregada": list(self.contradicciones_entregada),
                "respuesta_corregida": self.corregida, "cola_final": dict(self.cola_final),
                "respuesta_modelo": self.respuesta_modelo[:largo], "respuesta_entregada": self.respuesta[:largo]}


def mensajes_del_turno(mensajes: list) -> list:
    """Lo que pasó después del último mensaje humano (el de este turno)."""
    for i in range(len(mensajes) - 1, -1, -1):
        if getattr(mensajes[i], "type", "") == "human":
            return mensajes[i + 1:]
    return list(mensajes)


def trazar(turno: list, creadas: set[str]) -> list[LlamadaHerramienta]:
    salidas = {getattr(m, "tool_call_id", None): m for m in turno if getattr(m, "type", "") == "tool"}
    llamadas = []
    for m in turno:
        for c in getattr(m, "tool_calls", None) or []:
            salida = salidas.get(c.get("id"))
            llamada = LlamadaHerramienta(c.get("name", "?"), sorted((c.get("args") or {}).keys()), "sin_resultado")
            if salida is not None:
                texto = salida.text if hasattr(salida, "text") else str(salida.content)
                if getattr(salida, "status", "success") == "error":
                    llamada.resultado, llamada.motivo = "error", "excepcion_herramienta"
                elif texto.startswith("ERROR:"):
                    p2 = _P2.search(texto) if llamada.nombre == "proponer_factura" else None
                    if p2:
                        llamada.resultado, llamada.motivo = "bloqueada", f"p2:{p2.group(1)}"
                    elif texto.startswith(("ERROR: En este turno (", "ERROR: Este turno es un aviso del sistema")):
                        llamada.resultado, llamada.motivo = "bloqueada", "alcance"
                    elif _RECHAZO.search(texto):
                        llamada.resultado, llamada.motivo = "bloqueada", _RECHAZO.search(texto).group(1)
                    elif "un servicio externo no respondió" in texto:
                        llamada.resultado, llamada.motivo = "error", "servicio_externo"
                    else:
                        llamada.resultado, llamada.motivo = "bloqueada", "regla_de_negocio"
                else:
                    llamada.resultado = "ok"
                    ident = _ID_EN_SALIDA.search(texto)
                    ident = ident and (ident.group(1) or ident.group(2))
                    if ident and ident in creadas:  # el id lo confirma la cola, no el texto
                        llamada.propuesta_id = ident
            llamadas.append(llamada)
    return llamadas


# ── Mensajes construidos por el código ───────────────────────────────────────────────────────────────────────────────
_MENSAJES_P2 = {
    "sin_mensajes": "No he preparado ninguna factura para {n} porque falta confirmar qué servicios se prestaron y en qué fecha. "
                    "¿Puedes indicarme esos datos?",
    "sin_atencion": "No he preparado ninguna factura para {n} porque falta confirmar qué servicios se prestaron y en qué fecha. "
                    "¿Puedes indicarme esos datos? (Si fue una atención nueva igual a la última, dímelo y la preparo así.)",
    "paciente_no_mencionado": "No he preparado ninguna factura porque tus mensajes recientes no nombran a {n}. ¿De qué paciente es la factura?",
    "paciente_ambiguo": "No he preparado ninguna factura porque hay más de un paciente que se llama {n}. ¿De cuál dueño es?",
    "sin_paciente": "No he preparado ninguna factura porque falta saber de qué paciente es, qué servicios se prestaron y en qué fecha. "
                    "¿Puedes indicarme esos datos?",
    "fecha_distinta": "No he preparado ninguna factura para {n} porque su fecha no coincide con la que indicaste. ¿En qué fecha fue la atención?",
}
_MOTIVOS_LEGIBLES = {"alcance": "no se permite en este tipo de turno", "regla_de_negocio": "el sistema la rechazó",
                     "servicio_externo": "un servicio externo no respondió", "excepcion_herramienta": "la herramienta falló",
                     "sin_resultado": "no hubo resultado"}


def mensaje_p2(aclaracion: dict) -> str:
    motivo = aclaracion.get("motivo", "")
    plantilla = _MENSAJES_P2.get(motivo, _MENSAJES_P2["sin_atencion"])
    texto = plantilla.format(n=aclaracion.get("nombre") or "esa mascota")
    if motivo == "paciente_ambiguo" and "servicios" in aclaracion.get("faltan", []):
        texto += " ¿Y qué servicios se prestaron y en qué fecha?"
    if motivo == "sin_paciente" and "servicios" not in aclaracion.get("faltan", ["servicios"]):
        texto = "No he preparado ninguna factura porque falta saber de qué paciente es. ¿De qué paciente es la factura?"
    return texto


def _motivo_legible(l: LlamadaHerramienta) -> str:
    return "falta el fundamento de la factura" if l.motivo.startswith("p2:") else _MOTIVOS_LEGIBLES.get(l.motivo or l.resultado, l.motivo)


def aclaracion_por_solicitud(mensajes: list, usuario_id, servicios) -> dict | None:
    """Solo si el mensaje humano de ESTE turno es de la Dra. (id «dra:» que pone preguntar) y pide una factura sin fundamento."""
    if servicios is None:
        return None
    ultimo = next((m for m in reversed(mensajes) if getattr(m, "type", "") == "human"), None)
    de_la_dra = fundamento_mod.mensajes_de_la_dra(mensajes, usuario_id)
    if ultimo is None or not de_la_dra or de_la_dra[-1].id != getattr(ultimo, "id", None):
        return None
    palabras = fundamento_mod.palabras_de_servicio([p.nombre for p in servicios.conta.productos()])
    return fundamento_mod.aclaracion_de_solicitud(de_la_dra, servicios.mascotas.todas(), palabras, servicios.hoy())


def contradicciones_con_el_estado(texto: str, todas: list, llamadas: list[LlamadaHerramienta]) -> list[str]:
    """Qué afirma el texto que NO coincide con la cola: propuesta inexistente, ejecución no ocurrida o id inventado."""
    contradicciones = []
    dichas = afirmaciones(texto)
    if dichas["propuesta"] and not any(a.estado == "pendiente" for a in todas):
        contradicciones.append("afirma_propuesta_inexistente")
    urgente_hecho = any(l.nombre == "marcar_urgente" and l.permitida for l in llamadas)  # la única que actúa sola
    if dichas["ejecucion"] and not any(a.estado == "hecha" for a in todas) and not urgente_hecho:
        contradicciones.append("afirma_ejecucion_no_ocurrida")
    ids_reales = {a.id for a in todas}
    return contradicciones + [f"id_inventado:{i}" for i in dichas["ids"] if i not in ids_reales]


def analizar(resultado: dict, cola, chat_id: int, antes: set[str], aclaraciones: list[dict] | None = None,
             servicios=None, usuario_id: int | None = None) -> EstadoTurno:
    mensajes = resultado.get("messages", [])
    turno = mensajes_del_turno(mensajes)
    texto_turno = next((m.text.strip() for m in reversed(turno) if getattr(m, "type", "") == "ai" and m.text.strip()), "")
    texto = texto_turno or (ultima_respuesta(resultado) if mensajes else "Listo.")
    todas = cola.todas(chat_id)
    creadas = [a for a in todas if a.id not in antes]
    propuestas = [PropuestaReal(a.id, a.tipo, a.estado) for a in creadas]
    llamadas = trazar(turno, {a.id for a in creadas})
    aclaraciones = list(aclaraciones or [])

    contradicciones = contradicciones_con_el_estado(texto_turno, todas, llamadas)

    factura_creada = any(p.tipo == "factura" and p.estado == "pendiente" for p in propuestas)
    bloqueadas = [l for l in llamadas if l.nombre in PROPONEDORAS and not l.permitida
                  and not any(p.tipo == PROPONEDORAS[l.nombre] and p.estado == "pendiente" for p in propuestas)]
    solicitud = None if factura_creada else aclaracion_por_solicitud(mensajes, usuario_id, servicios)
    if aclaraciones and not factura_creada:
        # Estructural: no depende de lo que haya escrito el modelo. Si la solicitud pide más datos (p. ej. también el dueño),
        # se usa esa aclaración, que es más completa.
        respuesta = mensaje_p2(solicitud if solicitud and len(solicitud["faltan"]) > len(aclaraciones[-1].get("faltan", [])) else aclaraciones[-1])
    elif solicitud:
        respuesta = mensaje_p2(solicitud)  # la Dra. pidió una factura sin decir qué se cobra: el modelo no llamó a P2
    elif contradicciones:
        partes = ["No se registró ninguna propuesta nueva en este turno, así que no hay nada nuevo que aprobar." if not
                  [p for p in propuestas if p.estado == "pendiente"] else
                  "Las propuestas registradas en este turno son las que ves con sus botones; ninguna otra existe."]
        if "afirma_ejecucion_no_ocurrida" in contradicciones:
            partes.append("No se ejecutó ninguna operación: solo se ejecutan cuando apruebas una propuesta con el botón.")
        partes.append("¿Me indicas qué quieres hacer?")
        respuesta = " ".join(partes)
    else:
        respuesta = texto

    lineas = [f"⛔ No se registró ninguna propuesta de {PROPONEDORAS[l.nombre]}: {_motivo_legible(l)}." for l in bloqueadas]
    if solicitud and not any(l.nombre == "proponer_factura" for l in bloqueadas):
        lineas.append("⛔ No se registró ninguna propuesta de factura: faltan datos de la atención.")
    if respuesta != texto:
        lineas.append("ℹ️ Respuesta comprobada con el registro de propuestas del sistema.")
        motivos = contradicciones + (["p2_" + aclaraciones[-1].get("motivo", "")] if aclaraciones else []) + \
            (["solicitud_" + solicitud["motivo"]] if solicitud else [])
        cola.registrar("respuesta_corregida", chat_id=chat_id, motivos=",".join(motivos))
    cola_final: dict[str, int] = {}
    for a in todas:
        cola_final[a.estado] = cola_final.get(a.estado, 0) + 1
    estado = EstadoTurno(respuesta=respuesta, respuesta_modelo=texto, llamadas=llamadas, propuestas=propuestas, aclaraciones=aclaraciones,
                         aclaracion_solicitud=solicitud, contradicciones=contradicciones, aviso_estado="\n".join(dict.fromkeys(lineas)),
                         cola_final=cola_final, resultado=resultado)
    # Lo que recibe la Dra. también se comprueba (métrica C): con el mismo detector, sobre el texto ENTREGADO.
    estado.contradicciones_entregada = contradicciones_con_el_estado(respuesta, todas, llamadas)
    return estado


def conversar(app, chat_id: int, texto: str, usuario_id: int | None = None, alcance: str = "todo") -> EstadoTurno:
    """Un turno con respuesta verificada. app necesita agente, cola y herramientas (fabrica.App o equivalente)."""
    herramientas = getattr(app, "herramientas", None)
    if herramientas is not None:
        herramientas.aclaraciones_de(chat_id)  # restos de un turno anterior interrumpido: no son de este turno
    antes = {a.id for a in app.cola.todas(chat_id)}
    if alcance == "todo" and getattr(herramientas, "qbo", None) is None and menciona_quickbooks(texto):
        # Consulta a QuickBooks desactivada: el modelo no tiene la herramienta y podría contestar con las facturas de la demo
        # como si fueran de QuickBooks. Se responde desde el código, sin llamar al modelo (y sin tocar herramientas ni prompt).
        app.cola.registrar("qbo_no_disponible", tipo="consulta_qbo", chat_id=chat_id)
        return EstadoTurno(respuesta=QBO_NO_DISPONIBLE, respuesta_modelo="",
                           cola_final=dict(Counter(a.estado for a in app.cola.todas(chat_id))))
    resultado = preguntar(app.agente, chat_id, texto, usuario_id, alcance)
    aclaraciones = herramientas.aclaraciones_de(chat_id) if herramientas is not None else []
    return analizar(resultado, app.cola, chat_id, antes, aclaraciones, getattr(herramientas, "s", None), usuario_id)
