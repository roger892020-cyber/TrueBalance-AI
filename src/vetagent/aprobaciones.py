"""La regla más importante del proyecto, en código: nada que escriba o envíe se ejecuta sin que una persona lo apruebe.

Las herramientas del agente solo PROPONEN (dejan una Accion pendiente). El bot muestra cada propuesta con
botones ✅ / ❌ y la ejecución la hace este módulo al aprobar, una sola vez, sin pasar por el modelo.

Cambios de la auditoría (copia de trabajo del grupo, ver docs/AUDITORIA_TECNICA.md):
- ids de 8 hex que nunca se repiten (antes 6 hex: un id repetido reemplazaba en silencio otra propuesta pendiente);
- se valida el formato del id que llega del botón;
- las ejecuciones aprobadas corren de a una (antes dos pagos de la misma factura aprobados a la vez se registraban los dos);
- registro de auditoría de cada decisión, sin datos personales.

Fase final (copia de trabajo; propuesta de integración para Fabián, ver docs/ESTADO_FINAL_DESARROLLO.md):
- almacenamiento intercambiable (memoria para pruebas, SQLite para la demo, Supabase preparado): las propuestas, su estado
  y la auditoría sobreviven a un reinicio; el paso pendiente → ejecutando es atómico (compare-and-set);
- la aprobación queda ligada al chat Y a la persona que pidió la propuesta;
- tres resultados distintos: «fallo» (verificado: no se escribió nada), «hecha» y «desconocido» (se cortó la comunicación
  durante una escritura). Un «desconocido» nunca se reintenta solo y bloquea operaciones sobre el mismo recurso hasta conciliar;
- «bloqueada»: si la condición de una propuesta todavía no se cumple (enviar una factura que aún no está pagada), aprobar no
  la consume: sigue pendiente (C-3);
- dependencias: un envío condicionado a un pago se cancela si ese pago se rechaza, falla o queda desconocido (C-3);
- vigencia opcional: una propuesta vieja no se puede aprobar;
- identificador de operación por propuesta (contextvar `operacion_actual`), para que los adaptadores pidan idempotencia
  al servicio externo cuando lo permita (QuickBooks: requestid). No garantiza «exactamente una vez».
"""
from __future__ import annotations

import contextvars
import logging
import re
import secrets
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Callable, Protocol

log = logging.getLogger("vetagent.auditoria")

_ID_VALIDO = re.compile(r"[0-9a-f]{6,16}")

# El id de operación de la acción que se está ejecutando (lo leen los servicios para pedir idempotencia al adaptador).
operacion_actual: contextvars.ContextVar[str | None] = contextvars.ContextVar("operacion_actual", default=None)

ESTADOS_CERRADOS = ("hecha", "fallo", "rechazada", "reemplazada", "cancelada", "vencida", "no_ejecutada")


class ErrorNegocio(Exception):
    """Algo que el agente debe explicar o corregir (mascota ambigua, producto que no existe, factura de otro cliente…).
    codigo (opcional, 2026-12-09): motivo estructurado para la traza («producto_no_encontrado», «precio_desconocido»…).
    No lleva datos del cliente: solo identifica la regla que rechazó la operación."""

    def __init__(self, *args, codigo: str = "") -> None:
        super().__init__(*args)
        self.codigo = codigo


class OperacionBloqueada(ErrorNegocio):
    """La condición de la propuesta todavía no se cumple (p. ej. la factura no está pagada). No se escribió nada y la
    propuesta sigue pendiente: se puede aprobar más tarde. Solo se lanza ANTES de cualquier escritura."""


class ResultadoDesconocido(Exception):
    """Se cortó la comunicación DURANTE una escritura externa: no se sabe si se hizo. Nunca se reintenta solo."""


@dataclass
class Accion:
    id: str
    chat_id: int
    tipo: str  # factura | pago | envio | respuesta | documento | urgente
    resumen: str
    datos: dict
    clave: str = ""  # el recurso: una propuesta nueva con la misma clave reemplaza a la anterior (la Dra. pidió un cambio)
    estado: str = "pendiente"  # pendiente | ejecutando | hecha | fallo | desconocido | rechazada | reemplazada | cancelada | vencida | no_ejecutada
    resultado: str = ""
    mostrada: bool = False
    creada: datetime = field(default_factory=datetime.now)
    usuario_id: int | None = None  # quién la pidió: solo esa persona la aprueba
    operacion_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    depende_de: str = ""  # clave de otra propuesta que debe ejecutarse antes (p. ej. «pago:103» para un envío)
    actualizada: datetime = field(default_factory=datetime.now)


class AlmacenPropuestas(Protocol):
    """Dónde viven las propuestas y la auditoría. Implementaciones: memoria (pruebas), SQLite (demo), Supabase (preparado)."""

    def insertar(self, accion: Accion) -> bool: ...  # False si el id ya existe
    def obtener(self, accion_id: str) -> Accion | None: ...
    def listar(self, chat_id: int | None = None) -> list[Accion]: ...
    def guardar(self, accion: Accion) -> None: ...
    def cambiar_estado(self, accion_id: str, desde: tuple[str, ...], hacia: str, **campos) -> Accion | None: ...
    def auditar(self, entrada: dict) -> None: ...
    def auditoria(self) -> list[dict]: ...


class AlmacenEnMemoria:
    """Todo en RAM (pruebas y modo original). Devuelve los mismos objetos: quien tiene una Accion ve su estado al día."""

    def __init__(self) -> None:
        self._acciones: dict[str, Accion] = {}
        self._auditoria: list[dict] = []
        self._candado = threading.Lock()

    def insertar(self, accion: Accion) -> bool:
        with self._candado:
            if accion.id in self._acciones:
                return False
            self._acciones[accion.id] = accion
            return True

    def obtener(self, accion_id: str) -> Accion | None:
        return self._acciones.get(accion_id)

    def listar(self, chat_id: int | None = None) -> list[Accion]:
        return [a for a in list(self._acciones.values()) if chat_id is None or a.chat_id == chat_id]

    def guardar(self, accion: Accion) -> None:
        with self._candado:
            accion.actualizada = datetime.now()
            self._acciones[accion.id] = accion

    def cambiar_estado(self, accion_id: str, desde: tuple[str, ...], hacia: str, **campos) -> Accion | None:
        with self._candado:
            a = self._acciones.get(accion_id)
            if a is None or a.estado not in desde:
                return None
            a.estado = hacia
            for k, v in campos.items():
                setattr(a, k, v)
            a.actualizada = datetime.now()
            return a

    def auditar(self, entrada: dict) -> None:
        self._auditoria.append(entrada)

    def auditoria(self) -> list[dict]:
        return self._auditoria


class Cola:
    def __init__(self, ejecutores: dict[str, Callable[[dict], str]], almacen: AlmacenPropuestas | None = None,
                 vigencia: timedelta | None = None, reloj: Callable[[], datetime] = datetime.now) -> None:
        self._ejecutores = ejecutores
        self._almacen = almacen or AlmacenEnMemoria()
        self._vigencia = vigencia
        self._reloj = reloj
        self._candado = threading.RLock()
        self._ejecucion = threading.Lock()  # una ejecución a la vez: la relectura del saldo o de duplicados no compite con otra

    @property
    def almacen(self) -> AlmacenPropuestas:
        return self._almacen

    @property
    def auditoria(self) -> list[dict]:
        return self._almacen.auditoria()

    # ── Auditoría ─────────────────────────────────────────────────────
    def registrar(self, evento: str, accion_id: str = "", tipo: str = "", chat_id: int | None = None, **extra) -> None:
        """Solo ids, tipo, chat y hora: nunca el resumen ni los datos (llevan nombres, correos y montos)."""
        entrada = {"fecha": datetime.now().isoformat(timespec="seconds"), "evento": evento, "accion_id": accion_id,
                   "tipo": tipo, "chat_id": chat_id, **extra}
        self._almacen.auditar(entrada)
        log.info("auditoria %s", entrada)

    def _nuevo_id(self) -> str:
        while True:
            candidato = secrets.token_hex(4)
            if self._almacen.obtener(candidato) is None:
                return candidato

    def sin_conciliar(self, clave: str) -> list[Accion]:
        """Acciones con resultado desconocido sobre el mismo recurso (en cualquier chat). Las que están «ejecutando» no
        bloquean: esperan al candado de ejecución y luego releen el estado real (A-1)."""
        return [a for a in self._almacen.listar() if clave and a.clave == clave and a.estado == "desconocido"]

    # ── Propuestas ────────────────────────────────────────────────────
    def proponer(self, chat_id: int, tipo: str, resumen: str, datos: dict, clave: str = "", usuario_id: int | None = None,
                 depende_de: str = "") -> Accion:
        if tipo not in self._ejecutores:
            raise ValueError(f"tipo de acción desconocido: {tipo}")
        with self._candado:
            if self.sin_conciliar(clave):
                self.registrar("propuesta_bloqueada", "", tipo, chat_id, motivo="recurso sin conciliar")
                raise ErrorNegocio("Hay una operación anterior sobre esto con resultado DESCONOCIDO (se cortó la comunicación). "
                                   "Primero hay que comprobarla y conciliarla (/pendientes); no preparo otra para no duplicarla.",
                                   codigo="operacion_sin_conciliar")
            if clave:
                for vieja in self._almacen.listar(chat_id):
                    if vieja.clave == clave and vieja.estado == "pendiente":
                        if self._almacen.cambiar_estado(vieja.id, ("pendiente",), "reemplazada"):
                            self.registrar("reemplazada", vieja.id, vieja.tipo, chat_id)
            while True:
                accion = Accion(self._nuevo_id(), chat_id, tipo, resumen, datos, clave, usuario_id=usuario_id,
                                depende_de=depende_de, creada=self._reloj())
                if self._almacen.insertar(accion):
                    break
            self.registrar("propuesta", accion.id, tipo, chat_id)
            return self._almacen.obtener(accion.id) or accion

    def sin_mostrar(self, chat_id: int) -> list[Accion]:
        """Las propuestas que el bot todavía no le mostró a la persona (las marca como mostradas)."""
        with self._candado:
            nuevas = [a for a in self._almacen.listar(chat_id) if a.estado == "pendiente" and not a.mostrada]
            for a in nuevas:
                a.mostrada = True
                self._almacen.guardar(a)
            return nuevas

    def pendientes(self, chat_id: int, tipo: str | None = None) -> list[Accion]:
        return [a for a in self._almacen.listar(chat_id) if a.estado == "pendiente" and (tipo is None or a.tipo == tipo)]

    def por_conciliar(self, chat_id: int) -> list[Accion]:
        return [a for a in self._almacen.listar(chat_id) if a.estado == "desconocido"]

    def todas(self, chat_id: int) -> list[Accion]:
        return self._almacen.listar(chat_id)

    def obtener(self, accion_id: str) -> Accion | None:
        return self._almacen.obtener(accion_id)

    def _tomar(self, accion_id, chat_id: int, decision: str, usuario_id: int | None = None, estado: str = "pendiente") -> Accion:
        """Valida id, chat, persona y estado. Debe llamarse con el candado tomado."""
        if not isinstance(accion_id, str) or not _ID_VALIDO.fullmatch(accion_id):
            self.registrar("intento_invalido", "", "", chat_id, decision=decision, motivo="id con formato inválido")
            raise ErrorNegocio("Esa propuesta no existe.")
        accion = self._almacen.obtener(accion_id)
        if accion is None or accion.chat_id != chat_id:
            self.registrar("intento_invalido", "", "", chat_id, decision=decision, motivo="id inexistente o de otro chat")
            raise ErrorNegocio("Esa propuesta no existe.")
        if accion.usuario_id is not None and accion.usuario_id != usuario_id:
            self.registrar("intento_invalido", accion.id, accion.tipo, chat_id, decision=decision, motivo="otra persona")
            raise ErrorNegocio("Esa propuesta no existe.")
        if accion.estado != estado:
            self.registrar("intento_repetido", accion.id, accion.tipo, chat_id, decision=decision, estado=accion.estado)
            raise ErrorNegocio(f"Esa propuesta ya está {accion.estado}.")
        return accion

    # ── Decisiones de la persona ──────────────────────────────────────
    def aprobar(self, accion_id: str, chat_id: int, usuario_id: int | None = None) -> Accion:
        """Ejecuta la acción. Un segundo clic (o un clic de otro chat o de otra persona) no hace nada."""
        with self._candado:
            accion = self._tomar(accion_id, chat_id, "aprobar", usuario_id)
            if self._vigencia is not None and self._reloj() - accion.creada > self._vigencia:
                self._almacen.cambiar_estado(accion.id, ("pendiente",), "vencida", resultado="La propuesta venció: pide una nueva.")
                self.registrar("vencida", accion.id, accion.tipo, chat_id)
                raise ErrorNegocio("Esa propuesta venció (es de hace demasiado tiempo). Pide que la preparen de nuevo.")
            if self.sin_conciliar(accion.clave):
                self.registrar("bloqueada", accion.id, accion.tipo, chat_id, motivo="recurso sin conciliar o en ejecución")
                raise OperacionBloqueada("Hay otra operación sobre esto con resultado DESCONOCIDO: compruébala y concíliala primero (/pendientes).")
            tomada = self._almacen.cambiar_estado(accion.id, ("pendiente",), "ejecutando")  # atómico: solo un clic gana
            if tomada is None:
                actual = self._almacen.obtener(accion.id)
                self.registrar("intento_repetido", accion.id, accion.tipo, chat_id, decision="aprobar", estado=actual.estado if actual else "?")
                raise ErrorNegocio(f"Esa propuesta ya está {actual.estado if actual else 'cerrada'}.")
            accion = tomada
            self.registrar("aprobada", accion.id, accion.tipo, chat_id)
        with self._ejecucion:
            ficha = operacion_actual.set(accion.operacion_id)
            try:
                resultado, estado = self._ejecutores[accion.tipo](accion.datos), "hecha"
            except OperacionBloqueada as e:
                # No se escribió nada: la propuesta vuelve a pendiente y se puede aprobar cuando se cumpla la condición.
                self._almacen.cambiar_estado(accion.id, ("ejecutando",), "pendiente")
                self.registrar("bloqueada", accion.id, accion.tipo, chat_id, motivo="condición no cumplida")
                raise OperacionBloqueada(str(e)) from e
            except ResultadoDesconocido as e:
                resultado, estado = str(e), "desconocido"
            except Exception as e:  # noqa: BLE001 — cualquier falla se le muestra a la persona, no se reintenta sola
                resultado, estado = str(e), "fallo"
            finally:
                operacion_actual.reset(ficha)
        accion = self._almacen.cambiar_estado(accion.id, ("ejecutando",), estado, resultado=resultado) or accion
        self.registrar(estado, accion.id, accion.tipo, chat_id)
        if estado in ("fallo", "desconocido"):
            self._cancelar_dependientes(accion, f"la propuesta {accion.id} ({accion.tipo}) de la que dependía quedó {estado}")
        return accion

    def rechazar(self, accion_id: str, chat_id: int, usuario_id: int | None = None) -> Accion:
        with self._candado:
            accion = self._tomar(accion_id, chat_id, "rechazar", usuario_id)
            accion = self._almacen.cambiar_estado(accion.id, ("pendiente",), "rechazada") or accion
            self.registrar("rechazada", accion.id, accion.tipo, chat_id)
            self._cancelar_dependientes(accion, f"se rechazó la propuesta {accion.id} ({accion.tipo}) de la que dependía")
            return accion

    def _cancelar_dependientes(self, previa: Accion, motivo: str) -> None:
        """C-3: un envío condicionado a un pago no puede quedar vivo si ese pago se rechaza, falla o queda desconocido."""
        if not previa.clave:
            return
        with self._candado:
            for a in self._almacen.listar(previa.chat_id):
                if a.depende_de == previa.clave and a.estado == "pendiente":
                    if self._almacen.cambiar_estado(a.id, ("pendiente",), "cancelada", resultado=f"Cancelada: {motivo}."):
                        self.registrar("cancelada", a.id, a.tipo, a.chat_id, motivo="dependencia")

    def conciliar(self, accion_id: str, chat_id: int, se_hizo: bool, usuario_id: int | None = None) -> Accion:
        """Una persona comprobó en el sistema externo qué pasó con una operación de resultado desconocido.
        Nunca re-ejecuta: solo cierra el estado. Si NO se hizo, hay que preparar una propuesta nueva."""
        with self._candado:
            accion = self._tomar(accion_id, chat_id, "conciliar", usuario_id, estado="desconocido")
            hacia = "hecha" if se_hizo else "no_ejecutada"
            nota = ("Conciliada: la persona comprobó que SÍ se hizo." if se_hizo else
                    "Conciliada: la persona comprobó que NO se hizo. Prepara una propuesta nueva si hace falta.")
            accion = self._almacen.cambiar_estado(accion.id, ("desconocido",), hacia, resultado=f"{accion.resultado} · {nota}") or accion
            self.registrar("conciliada", accion.id, accion.tipo, chat_id, resultado=hacia)
            return accion

    def recuperar_tras_reinicio(self) -> list[Accion]:
        """Al arrancar: lo que quedó «ejecutando» se cortó a mitad de camino → desconocido (nunca se reintenta solo)."""
        recuperadas = []
        with self._candado:
            for a in self._almacen.listar():
                if a.estado == "ejecutando":
                    hecha = self._almacen.cambiar_estado(
                        a.id, ("ejecutando",), "desconocido",
                        resultado="El agente se reinició mientras se ejecutaba: no se sabe si se completó. Compruébalo y concilia.")
                    if hecha:
                        recuperadas.append(hecha)
                        self.registrar("desconocido", a.id, a.tipo, a.chat_id, motivo="reinicio durante la ejecución")
        return recuperadas
