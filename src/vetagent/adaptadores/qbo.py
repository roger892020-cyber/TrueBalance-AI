"""QuickBooks Online — SOLO el sandbox (sandbox-quickbooks.api.intuit.com).

Los tokens los crea scripts/qbo_autorizar.py y se guardan en .qbo_tokens.json (fuera de git).
El access token dura 1 hora y el refresh token rota: cada renovación guarda el nuevo.

Fase final (copia de trabajo, NO validado contra el sandbox real):
- las escrituras (Invoice, Payment) mandan requestid = id de operación de la propuesta aprobada. QuickBooks documenta
  este parámetro para que una petición repetida con el mismo requestid no cree un duplicado. Hay que COMPROBARLO en el
  sandbox (docs/PRUEBAS_INTEGRACION_PENDIENTES.md); el código no supone «exactamente una vez».
- los errores se clasifican: sin conexión o rechazo 4xx → sin efecto (comprobado); timeout, 5xx o corte → desconocido.
- no hay reintentos automáticos de escrituras.
- enviar_factura solo envía a CORREO_PRUEBA (antes usaba el correo del cliente si CORREO_PRUEBA estaba vacío: L-4/P-6).
"""
from __future__ import annotations

import json
import time
from typing import Any

import httpx

from ..config import Config
from ..dinero import redondear
from ..modelos import Factura, Linea, Producto

API = "https://sandbox-quickbooks.api.intuit.com/v3/company/{realm}"
TOKENS = "https://oauth.platform.intuit.com/oauth2/v1/tokens/bearer"
VERSION = "75"
# Defensa contra conexiones accidentales a PRODUCCIÓN (quickbooks.api.intuit.com) — 2026-12-10. Los hosts se escriben
# literalmente (no se derivan de API): aunque alguien cambiara API o pasara otro cliente HTTP, el gancho solo_sandbox
# corta ANTES de enviar cualquier petición que no vaya por https al sandbox o al servicio de tokens de Intuit.
HOST_SANDBOX = "sandbox-quickbooks.api.intuit.com"
HOST_TOKENS = "oauth.platform.intuit.com"
HOSTS_PERMITIDOS = frozenset({HOST_SANDBOX, HOST_TOKENS})


class ErrorQuickBooks(RuntimeError):
    def __init__(self, mensaje: str, estado: int | None = None, sin_efecto: bool = False) -> None:
        super().__init__(mensaje)
        self.estado = estado
        self.sin_efecto = sin_efecto  # True solo si se puede afirmar que QuickBooks no aplicó la operación


def solo_sandbox(peticion: httpx.Request) -> None:
    """Gancho de httpx (se ejecuta antes de enviar): solo https hacia el sandbox o el servicio de tokens."""
    if peticion.url.scheme != "https" or peticion.url.host not in HOSTS_PERMITIDOS:
        raise ErrorQuickBooks(f"Bloqueado: este adaptador solo se conecta al SANDBOX de QuickBooks "
                              f"(host no permitido: {peticion.url.host}). No se envió nada.", sin_efecto=True)


class QuickBooksSandbox:
    def __init__(self, config: Config, http: httpx.Client | None = None) -> None:
        self.config = config
        self.http = http or httpx.Client(timeout=30)
        ganchos = self.http.event_hooks
        if solo_sandbox not in ganchos.get("request", []):  # también en un cliente inyectado (p. ej. el de solo lectura)
            ganchos["request"] = [solo_sandbox, *ganchos.get("request", [])]
            self.http.event_hooks = ganchos
        if not config.qbo_tokens_file.exists():
            raise ErrorQuickBooks("Falta autorizar el sandbox: corre  python scripts/qbo_autorizar.py")
        self.tokens = json.loads(config.qbo_tokens_file.read_text())
        self._productos: list[Producto] | None = None

    # ── HTTP ──────────────────────────────────────────────────────────
    def _token(self) -> str:
        if self.tokens.get("expira", 0) - 60 > time.time():
            return self.tokens["access_token"]
        r = self.http.post(TOKENS, auth=(self.config.qbo_client_id, self.config.qbo_client_secret),
                           data={"grant_type": "refresh_token", "refresh_token": self.tokens["refresh_token"]},
                           headers={"Accept": "application/json"})
        if r.status_code != 200:
            raise ErrorQuickBooks(f"No pude renovar el token del sandbox ({r.status_code}). Vuelve a correr scripts/qbo_autorizar.py",
                                  r.status_code, sin_efecto=True)
        nuevo = r.json()
        self.tokens.update(access_token=nuevo["access_token"], refresh_token=nuevo["refresh_token"], expira=time.time() + nuevo["expires_in"])
        self.config.qbo_tokens_file.write_text(json.dumps(self.tokens, indent=2))
        self.config.qbo_tokens_file.chmod(0o600)
        return self.tokens["access_token"]

    def _url(self, ruta: str) -> str:
        realm = str(self.tokens.get("realm_id", ""))
        if not realm.isdigit():  # el id de compañía de Intuit es numérico: nada de «/», «@» ni otros hosts
            raise ErrorQuickBooks("El realm_id de .qbo_tokens.json no es válido; vuelve a correr scripts/qbo_autorizar.py.",
                                  sin_efecto=True)
        return API.format(realm=realm) + ruta

    def _pedir(self, metodo: str, ruta: str, **kw) -> httpx.Response:
        kw["headers"] = {"Accept": "application/json", **kw.get("headers", {}), "Authorization": f"Bearer {self._token()}"}
        kw.setdefault("params", {})["minorversion"] = VERSION
        try:
            r = self.http.request(metodo, self._url(ruta), **kw)
        except httpx.ConnectError as e:  # no se llegó a conectar: la petición no salió
            raise ErrorQuickBooks(f"No hay conexión con QuickBooks ({type(e).__name__}).", sin_efecto=True) from e
        if r.status_code >= 400:
            # 4xx (salvo 408): QuickBooks rechazó la petición, no la aplicó. 5xx/408: no se puede afirmar nada.
            rechazo = 400 <= r.status_code < 500 and r.status_code != 408
            raise ErrorQuickBooks(f"QuickBooks {r.status_code}: {r.text[:300]}", r.status_code, sin_efecto=rechazo)
        return r

    def consulta(self, sql: str) -> list[dict[str, Any]]:
        """SELECT paginado (QuickBooks devuelve máximo 1000 por página)."""
        filas, inicio = [], 1
        while True:
            r = self._pedir("GET", "/query", params={"query": f"{sql} STARTPOSITION {inicio} MAXRESULTS 1000"}).json()["QueryResponse"]
            pagina = next((v for k, v in r.items() if isinstance(v, list)), [])
            filas += pagina
            if len(pagina) < 1000:
                return filas
            inicio += 1000

    def crear(self, entidad: str, cuerpo: dict, id_operacion: str | None = None) -> dict:
        params = {"requestid": id_operacion[:36]} if id_operacion else {}
        return self._pedir("POST", f"/{entidad.lower()}", json=cuerpo, params=params).json()[entidad]

    # ── Contabilidad ──────────────────────────────────────────────────
    def productos(self) -> list[Producto]:
        if self._productos is None:
            self._productos = [Producto(i["Id"], i["Name"], float(i.get("UnitPrice", 0) or 0), i.get("Type", "Service"))
                               for i in self.consulta("SELECT * FROM Item WHERE Active = true")]
        return self._productos

    @staticmethod
    def _factura(d: dict) -> Factura:
        lineas = tuple(
            Linea(l["SalesItemLineDetail"]["ItemRef"]["value"], l["SalesItemLineDetail"]["ItemRef"].get("name", ""),
                  float(l["SalesItemLineDetail"].get("Qty", 1) or 1), float(l["SalesItemLineDetail"].get("UnitPrice", l["Amount"]) or 0))
            for l in d.get("Line", []) if l.get("DetailType") == "SalesItemLineDetail"
        )
        return Factura(d["Id"], d.get("DocNumber", d["Id"]), d["CustomerRef"]["value"], d["TxnDate"],
                       (d.get("CustomerMemo") or {}).get("value", ""), lineas, float(d["TotalAmt"]), float(d["Balance"]),
                       (d.get("BillEmail") or {}).get("Address", ""))

    def facturas_de_cliente(self, cliente_id: str) -> list[Factura]:
        return [self._factura(d) for d in self.consulta(f"SELECT * FROM Invoice WHERE CustomerRef = '{int(cliente_id)}'")]

    def factura(self, factura_id: str) -> Factura | None:
        try:
            return self._factura(self._pedir("GET", f"/invoice/{int(factura_id)}").json()["Invoice"])
        except ErrorQuickBooks:
            return None

    def crear_factura(self, cliente_id: str, fecha: str, memo: str, lineas: list[Linea], id_operacion: str | None = None) -> Factura:
        cuerpo = {
            "CustomerRef": {"value": cliente_id},
            "TxnDate": fecha,
            "CustomerMemo": {"value": memo},
            "Line": [{"DetailType": "SalesItemLineDetail", "Amount": redondear(l.cantidad * l.precio), "Description": l.nombre,
                      "SalesItemLineDetail": {"ItemRef": {"value": l.producto_id}, "Qty": l.cantidad, "UnitPrice": l.precio}}
                     for l in lineas],
        }
        return self._factura(self.crear("Invoice", cuerpo, id_operacion))

    def registrar_pago(self, factura: Factura, monto: float, nota: str, id_operacion: str | None = None) -> str:
        pago = self.crear("Payment", {
            "CustomerRef": {"value": factura.cliente_id},
            "TotalAmt": monto,
            "PrivateNote": nota,
            "Line": [{"Amount": monto, "LinkedTxn": [{"TxnId": factura.id, "TxnType": "Invoice"}]}],
        }, id_operacion)
        return pago["Id"]

    def enviar_factura(self, factura_id: str, email: str) -> None:
        if not self.config.correo_prueba:  # los clientes son inventados: nunca al correo del cliente
            raise ErrorQuickBooks("enviar_factura necesita CORREO_PRUEBA (los clientes son inventados).", sin_efecto=True)
        destino = self.config.correo_prueba
        self._pedir("POST", f"/invoice/{int(factura_id)}/send", params={"sendTo": destino}, headers={"Content-Type": "application/octet-stream"})

    def pdf_factura(self, factura_id: str) -> bytes:
        return self._pedir("GET", f"/invoice/{int(factura_id)}/pdf", headers={"Accept": "application/pdf"}).content
