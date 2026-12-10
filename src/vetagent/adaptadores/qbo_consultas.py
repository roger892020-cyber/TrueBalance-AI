"""Consultas de SOLO LECTURA a QuickBooks Online Sandbox, para el agente (QBO_CONSULTAS_HABILITADAS=1).

Por qué un módulo aparte y no MODO=real:
- MODO=real cambia TODA la aplicación (Supabase + QuickBooks + SMTP), y Supabase aún no está configurado.
- Esto agrega una sola capacidad: leer facturas del sandbox. La demo (mascotas, facturas ficticias, aprobaciones)
  sigue igual, y los datos del sandbox nunca se mezclan con los de la clínica ficticia.

Garantías (en código, no en el prompt):
1. Solo existen dos consultas fijas (todas las facturas / con saldo). El modelo elige «solo pendientes» y un límite
   entero (1–20); nunca escribe SQL ni texto que llegue a QuickBooks.
2. El cliente HTTP rechaza ANTES de enviar cualquier petición que no sea GET /query al host del sandbox, salvo la
   renovación del token (POST al endpoint OAuth de Intuit). Aunque alguien llamara a los métodos de escritura del
   adaptador con este cliente, la petición no saldría (EscrituraBloqueada).
3. Los errores se traducen a mensajes sin datos de la respuesta del servidor, sin URL y sin tokens.
4. Se reutiliza el adaptador existente (QuickBooksSandbox) para tokens, renovación y URL del sandbox.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass
from datetime import date
from urllib.parse import urlparse

import httpx

from ..config import Config
from .qbo import API, TOKENS, ErrorQuickBooks, QuickBooksSandbox

HOST_API = urlparse(API).hostname  # sandbox-quickbooks.api.intuit.com (el adaptador no tiene URL de producción)
TOKENS_URL = urlparse(TOKENS)
LIMITE_MAXIMO = 20
FUENTE = "QuickBooks Online Sandbox"


class EscrituraBloqueada(RuntimeError):
    """Se intentó una petición que no es de lectura con el cliente de consultas."""


class ErrorConsultaQBO(RuntimeError):
    def __init__(self, mensaje: str, codigo: str) -> None:
        super().__init__(mensaje)
        self.codigo = codigo


def _solo_lectura(peticion: httpx.Request) -> None:
    """Gancho de httpx: se ejecuta antes de enviar cada petición."""
    url = peticion.url
    if peticion.method == "POST" and url.host == TOKENS_URL.hostname and url.path == TOKENS_URL.path:
        return  # renovar el access token (no toca datos contables)
    if peticion.method == "GET" and url.host == HOST_API and url.path.endswith("/query"):
        return
    raise EscrituraBloqueada(f"Petición bloqueada: el cliente de consultas de QuickBooks es de solo lectura ({peticion.method}).")


def cliente_solo_lectura(transport: httpx.BaseTransport | None = None) -> httpx.Client:
    return httpx.Client(timeout=20, event_hooks={"request": [_solo_lectura]}, transport=transport)


@dataclass(frozen=True)
class FacturaQBO:
    numero: str
    cliente: str
    fecha: str
    vencimiento: str
    total: float
    saldo: float
    moneda: str
    estado: str  # pagada | pendiente | pago parcial | vencida


@dataclass(frozen=True)
class ResultadoQBO:
    facturas: list[FacturaQBO]
    total: int  # cuántas hay en QuickBooks con ese filtro (se muestran como máximo «limite»)
    solo_pendientes: bool


def _estado(total: float, saldo: float, vencimiento: str, hoy: date) -> str:
    if saldo <= 0.005:
        return "pagada"
    if vencimiento and vencimiento < hoy.isoformat():
        return "vencida"
    return "pago parcial" if saldo < total - 0.005 else "pendiente"


def _num(valor) -> float:
    try:
        return round(float(valor or 0), 2)
    except (TypeError, ValueError):
        return 0.0


class ConsultasQuickBooks:
    """Lo único que el agente puede hacer con QuickBooks: leer facturas."""

    def __init__(self, config: Config, transport: httpx.BaseTransport | None = None) -> None:
        if not (config.qbo_client_id and config.qbo_client_secret):
            raise ErrorConsultaQBO("Faltan QBO_CLIENT_ID y QBO_CLIENT_SECRET en .env.", "qbo_sin_configurar")
        try:
            # el adaptador existente lee los tokens y sabe renovarlos; aquí solo recibe un cliente HTTP de solo lectura
            self._qb = QuickBooksSandbox(config, http=cliente_solo_lectura(transport))
        except ErrorQuickBooks as e:
            raise ErrorConsultaQBO("QuickBooks Sandbox no está autorizado: corre scripts/qbo_autorizar.py.", "qbo_sin_autorizar") from e
        except ValueError as e:  # .qbo_tokens.json ilegible
            raise ErrorConsultaQBO("El archivo de tokens de QuickBooks está dañado: vuelve a correr scripts/qbo_autorizar.py.",
                                   "qbo_sin_autorizar") from e
        self._candado = threading.Lock()  # una renovación de token a la vez (el refresh token rota)

    def _consulta(self, sql: str) -> dict:
        try:
            with self._candado:
                return self._qb._pedir("GET", "/query", params={"query": sql}).json().get("QueryResponse", {})
        except EscrituraBloqueada:
            raise
        except ErrorQuickBooks as e:
            if e.estado in (401, 403) or str(e).startswith("No pude renovar el token"):  # refresh rechazado o vencido
                raise ErrorConsultaQBO("La autorización de QuickBooks Sandbox expiró o fue revocada. Hay que volver a correr "
                                       "scripts/qbo_autorizar.py.", "qbo_autenticacion") from e
            if e.estado == 429:
                raise ErrorConsultaQBO("QuickBooks limitó las consultas por ahora; intenta en un minuto.", "qbo_limite") from e
            if e.estado is None:
                raise ErrorConsultaQBO("No hay conexión con QuickBooks Sandbox.", "qbo_conexion") from e
            raise ErrorConsultaQBO(f"QuickBooks Sandbox respondió con un error ({e.estado}).", "qbo_error") from e
        except KeyError as e:  # faltan campos en .qbo_tokens.json
            raise ErrorConsultaQBO("El archivo de tokens de QuickBooks está incompleto: vuelve a correr scripts/qbo_autorizar.py.",
                                   "qbo_sin_autorizar") from e
        except httpx.TimeoutException as e:
            raise ErrorConsultaQBO("QuickBooks Sandbox tardó demasiado en responder.", "qbo_conexion") from e
        except (httpx.HTTPError, ValueError) as e:
            raise ErrorConsultaQBO("No se pudo leer la respuesta de QuickBooks Sandbox.", "qbo_conexion") from e

    def facturas(self, solo_pendientes: bool = True, limite: int = 10, hoy: date | None = None) -> ResultadoQBO:
        try:
            limite = max(1, min(int(limite), LIMITE_MAXIMO))
        except (TypeError, ValueError):
            limite = 10
        # Consultas FIJAS: lo único variable es un entero ya acotado. Nada del modelo llega al texto de la consulta.
        filtro = " WHERE Balance > '0'" if solo_pendientes else ""
        cuantas = self._consulta(f"SELECT COUNT(*) FROM Invoice{filtro}")
        filas = self._consulta(f"SELECT * FROM Invoice{filtro} ORDERBY TxnDate DESC STARTPOSITION 1 MAXRESULTS {limite}")
        hoy = hoy or date.today()
        facturas = []
        for d in (filas.get("Invoice") or [])[:limite]:
            total, saldo, vence = _num(d.get("TotalAmt")), _num(d.get("Balance")), str(d.get("DueDate") or "")
            facturas.append(FacturaQBO(
                numero=str(d.get("DocNumber") or d.get("Id") or "?"),
                cliente=str((d.get("CustomerRef") or {}).get("name") or "(sin nombre)"),
                fecha=str(d.get("TxnDate") or ""), vencimiento=vence, total=total, saldo=saldo,
                moneda=str((d.get("CurrencyRef") or {}).get("value") or "USD"),
                estado=_estado(total, saldo, vence, hoy)))
        total = cuantas.get("totalCount")
        return ResultadoQBO(facturas, int(total) if isinstance(total, int) else len(facturas), solo_pendientes)
