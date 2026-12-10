"""Consultas de solo lectura a QuickBooks Sandbox (QBO_CONSULTAS_HABILITADAS). Todo con httpx.MockTransport:
ninguna prueba se conecta a Intuit, a Gemini ni a Telegram."""
from __future__ import annotations

import asyncio
import json
import time
from datetime import date
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from vetagent import fabrica
from vetagent.adaptadores.qbo_consultas import ConsultasQuickBooks, ErrorConsultaQBO, EscrituraBloqueada
from vetagent.agente import INSTRUCCIONES, INSTRUCCIONES_QBO
from vetagent.bot import SOLO_PRIVADO, Bot
from vetagent.config import Config
from vetagent.modelos import Linea

from .ayudas import HOY, Espia, armar, guion, mensajes_de_herramienta
from .test_bot_acceso import _update

AT, RT, SECRETO = "AT-acceso-secreto-123", "RT-renovacion-secreta-456", "cliente-secreto-789"

FACTURAS = [  # forma real de QueryResponse.Invoice (campos que se usan)
    {"Id": "130", "DocNumber": "1037", "TxnDate": "2026-12-01", "DueDate": "2026-12-31", "TotalAmt": 362.07, "Balance": 362.07,
     "CustomerRef": {"value": "8", "name": "Sonnenschein Family Store"}, "CurrencyRef": {"value": "USD"}},
    {"Id": "129", "DocNumber": "1036", "TxnDate": "2026-11-20", "DueDate": "2026-11-30", "TotalAmt": 100.0, "Balance": 40.0,
     "CustomerRef": {"value": "9", "name": "Freeman Sporting Goods"}, "CurrencyRef": {"value": "USD"}},
    {"Id": "128", "DocNumber": "1035", "TxnDate": "2026-11-10", "DueDate": "2027-01-10", "TotalAmt": 50.0, "Balance": 20.0,
     "CustomerRef": {"value": "10", "name": "Amy's Bird Sanctuary"}, "CurrencyRef": {"value": "USD"}},
    {"Id": "127", "DocNumber": "1034", "TxnDate": "2026-11-01", "DueDate": "2026-11-30", "TotalAmt": 75.0, "Balance": 0,
     "CustomerRef": {"value": "11", "name": "Bill's Windsurf Shop"}, "CurrencyRef": {"value": "USD"}},
]


class Sandbox:
    """Imita al sandbox: responde /query y la renovación del token, y registra cada petición que LLEGA."""

    def __init__(self, estado=200, renovar=200, excepcion=None):
        self.peticiones: list[httpx.Request] = []
        self.estado, self.renovar, self.excepcion = estado, renovar, excepcion

    def __call__(self, peticion: httpx.Request) -> httpx.Response:
        self.peticiones.append(peticion)
        if self.excepcion:
            raise self.excepcion
        if peticion.url.host == "oauth.platform.intuit.com":
            if self.renovar != 200:
                return httpx.Response(self.renovar, json={"error": "invalid_grant", "token": RT})
            return httpx.Response(200, json={"access_token": "AT-nuevo-secreto", "refresh_token": "RT-nuevo-secreto", "expires_in": 3600})
        if self.estado != 200:
            return httpx.Response(self.estado, text=f"Fault con datos del servidor {AT}")
        consulta = self.consulta(peticion)
        filas = [f for f in FACTURAS if "Balance > '0'" not in consulta or f["Balance"] > 0]
        if consulta.startswith("SELECT COUNT(*)"):
            return httpx.Response(200, json={"QueryResponse": {"totalCount": len(filas)}})
        maximo = int(consulta.rsplit("MAXRESULTS", 1)[1])
        return httpx.Response(200, json={"QueryResponse": {"Invoice": filas[:maximo]}})

    @staticmethod
    def consulta(peticion: httpx.Request) -> str:
        return parse_qs(urlparse(str(peticion.url)).query)["query"][0]

    def consultas(self) -> list[str]:
        return [self.consulta(p) for p in self.peticiones if p.url.path.endswith("/query")]


def _config(tmp_path, expira=None, **kw) -> Config:
    tokens = tmp_path / ".qbo_tokens.json"
    tokens.write_text(json.dumps({"access_token": AT, "refresh_token": RT, "realm_id": "4620816365",
                                  "expira": time.time() + 3600 if expira is None else expira}))
    return Config(qbo_client_id="id-de-prueba", qbo_client_secret=SECRETO, qbo_tokens_file=tokens, qbo_consultas=True, **kw)


def _consultas(tmp_path, sandbox=None, **kw):
    sandbox = sandbox or Sandbox()
    return ConsultasQuickBooks(_config(tmp_path, **kw), transport=httpx.MockTransport(sandbox)), sandbox


# ── Consultas ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_facturas_pendientes_filtra_por_saldo_y_trae_numero_importe_saldo_y_estado(tmp_path):
    qbo, sandbox = _consultas(tmp_path)
    r = qbo.facturas(solo_pendientes=True, limite=10, hoy=date(2026, 12, 10))
    assert sandbox.consultas() == ["SELECT COUNT(*) FROM Invoice WHERE Balance > '0'",
                                   "SELECT * FROM Invoice WHERE Balance > '0' ORDERBY TxnDate DESC STARTPOSITION 1 MAXRESULTS 10"]
    assert r.total == 3 and r.solo_pendientes
    assert [(f.numero, f.total, f.saldo, f.estado) for f in r.facturas] == [
        ("1037", 362.07, 362.07, "pendiente"), ("1036", 100.0, 40.0, "vencida"), ("1035", 50.0, 20.0, "pago parcial")]
    assert all(p.method == "GET" for p in sandbox.peticiones)


def test_todas_las_facturas_incluye_las_pagadas(tmp_path):
    qbo, sandbox = _consultas(tmp_path)
    r = qbo.facturas(solo_pendientes=False, limite=10, hoy=date(2026, 12, 10))
    assert "WHERE" not in sandbox.consultas()[1] and r.total == 4
    assert r.facturas[-1].estado == "pagada"


@pytest.mark.parametrize("pedido,esperado", [(2, 2), (500, 20), (0, 1), (-3, 1), ("abc", 10), ("5; DROP TABLE x", 10)])
def test_el_limite_se_acota_y_nada_del_modelo_llega_a_la_consulta(tmp_path, pedido, esperado):
    qbo, sandbox = _consultas(tmp_path)
    r = qbo.facturas(solo_pendientes=False, limite=pedido)
    assert sandbox.consultas()[1].endswith(f"MAXRESULTS {esperado}") and len(r.facturas) <= esperado
    assert all("DROP" not in c for c in sandbox.consultas())


# ── Errores ──────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("sandbox,codigo", [
    (Sandbox(estado=401), "qbo_autenticacion"),
    (Sandbox(estado=403), "qbo_autenticacion"),
    (Sandbox(estado=429), "qbo_limite"),
    (Sandbox(estado=500), "qbo_error"),
    (Sandbox(excepcion=httpx.ConnectError("sin red")), "qbo_conexion"),
    (Sandbox(excepcion=httpx.ReadTimeout("lento")), "qbo_conexion"),
])
def test_los_errores_se_traducen_sin_datos_del_servidor_ni_tokens(tmp_path, sandbox, codigo):
    qbo, _ = _consultas(tmp_path, sandbox)
    with pytest.raises(ErrorConsultaQBO) as e:
        qbo.facturas()
    assert e.value.codigo == codigo
    assert AT not in str(e.value) and RT not in str(e.value) and "Fault" not in str(e.value)


def test_token_vencido_se_renueva_con_un_post_al_endpoint_oauth_y_se_guarda(tmp_path):
    qbo, sandbox = _consultas(tmp_path, expira=0)
    qbo.facturas()
    assert [(p.method, p.url.host) for p in sandbox.peticiones][0] == ("POST", "oauth.platform.intuit.com")
    assert sandbox.peticiones[1].headers["Authorization"] == "Bearer AT-nuevo-secreto"
    assert json.loads((tmp_path / ".qbo_tokens.json").read_text())["refresh_token"] == "RT-nuevo-secreto"


def test_refresh_token_rechazado_pide_volver_a_autorizar(tmp_path):
    qbo, sandbox = _consultas(tmp_path, Sandbox(renovar=400), expira=0)
    with pytest.raises(ErrorConsultaQBO) as e:
        qbo.facturas()
    assert e.value.codigo == "qbo_autenticacion" and "qbo_autorizar.py" in str(e.value)
    assert RT not in str(e.value) and SECRETO not in str(e.value)
    assert not any(p.url.path.endswith("/query") for p in sandbox.peticiones)


def test_sin_tokens_o_sin_claves_no_se_puede_crear(tmp_path):
    with pytest.raises(ErrorConsultaQBO) as e:
        ConsultasQuickBooks(Config(qbo_client_id="x", qbo_client_secret="y", qbo_tokens_file=tmp_path / "no.json"))
    assert e.value.codigo == "qbo_sin_autorizar"
    with pytest.raises(ErrorConsultaQBO) as e:
        ConsultasQuickBooks(Config(qbo_tokens_file=tmp_path / "no.json"))
    assert e.value.codigo == "qbo_sin_configurar"
    (tmp_path / "danado.json").write_text("{no es json")
    with pytest.raises(ErrorConsultaQBO) as e:
        ConsultasQuickBooks(Config(qbo_client_id="x", qbo_client_secret="y", qbo_tokens_file=tmp_path / "danado.json"))
    assert e.value.codigo == "qbo_sin_autorizar"


# ── Solo lectura: las escrituras ni siquiera salen ───────────────────────────────────────────────────────────────
@pytest.mark.parametrize("escribir", [
    lambda qb: qb.crear_factura("8", "2026-12-10", "x", [Linea("1", "Servicio", 1, 10.0)]),
    lambda qb: qb.crear("Payment", {"TotalAmt": 1}),
    lambda qb: qb.enviar_factura("130", "a@b.com"),
    lambda qb: qb._pedir("POST", "/customer", json={"DisplayName": "x"}),
    lambda qb: qb._pedir("GET", "/invoice/130"),  # tampoco lecturas fuera de /query (p. ej. PDF de una factura)
])
def test_el_cliente_de_consultas_bloquea_toda_peticion_que_no_sea_una_consulta(tmp_path, escribir):
    qbo, sandbox = _consultas(tmp_path, correo_prueba="prueba@ejemplo.com")
    with pytest.raises(EscrituraBloqueada):
        escribir(qbo._qb)
    assert sandbox.peticiones == []  # nada llegó al «servidor»


# ── Configuración: desactivada por defecto ───────────────────────────────────────────────────────────────────────
def test_desactivada_por_defecto_no_hay_herramienta_ni_cambia_el_prompt(s):
    assert Config().qbo_consultas is False and fabrica.consultas_qbo(Config()) is None
    app = fabrica.construir(Config(), llm=guion("ok"), servicios=s)
    assert "consultar_facturas_quickbooks" not in [h.name for h in app.herramientas.lista()]


def test_activada_sin_tokens_no_arranca_y_dice_que_falta(tmp_path):
    config = Config(qbo_consultas=True, qbo_tokens_file=tmp_path / "no.json")
    assert {"QBO_CLIENT_ID", "QBO_CLIENT_SECRET", "no.json (corre scripts/qbo_autorizar.py)"} <= set(config.faltantes("consola"))
    with pytest.raises(SystemExit) as e:
        fabrica.consultas_qbo(config)
    assert "QBO_CONSULTAS_HABILITADAS=1" in str(e.value)


def test_la_variable_de_entorno_activa_la_consulta(monkeypatch):
    for valor, activa in (("1", True), ("true", True), ("sí", True), ("0", False), ("", False), ("no", False)):
        monkeypatch.setenv("QBO_CONSULTAS_HABILITADAS", valor)
        assert Config.desde_entorno().qbo_consultas is activa


# ── La herramienta dentro del agente ─────────────────────────────────────────────────────────────────────────────
class QboFalso:
    def __init__(self, tmp_path):
        self.real, _ = _consultas(tmp_path)
        self.llamadas = 0

    def facturas(self, *a, **k):
        self.llamadas += 1
        return self.real.facturas(*a, **k)


def _agente(s, qbo, *pasos):
    return armar(s, guion(*pasos), qbo=qbo)


def test_la_herramienta_devuelve_datos_del_sandbox_etiquetados_y_no_escribe_nada(s, tmp_path):
    qbo, espia = QboFalso(tmp_path), Espia(s)
    a = _agente(s, qbo, ("consultar_facturas_quickbooks", {"solo_pendientes": True, "limite": 2}), "Listo")
    from vetagent.agente import preguntar

    res = preguntar(a.agente, 1, "Consulta las facturas pendientes de QuickBooks", usuario_id=1)
    [salida] = mensajes_de_herramienta(res)
    assert "QuickBooks Online Sandbox" in salida and "no de los pacientes" in salida
    assert "QBO-1037" in salida and "$362.07" in salida and "PENDIENTE" in salida and "se muestran 2 de 3" in salida
    assert "id=" not in salida and "130" not in salida  # ni el Id interno de QuickBooks ni ids de clientes
    assert "CONTENIDO_EXTERNO" in salida  # los nombres de clientes vienen de un sistema externo
    assert espia.escrituras == [] and a.cola.pendientes(1) == []
    [evento] = [e for e in a.cola.auditoria if e["evento"] == "consulta_qbo"]
    assert evento["mostradas"] == 2 and evento["total"] == 3
    assert "Sonnenschein" not in json.dumps(evento) and "362" not in json.dumps(evento)  # auditoría sin clientes ni montos


def test_el_modelo_no_puede_mandar_sql_ni_texto_libre(s, tmp_path):
    [h] = armar(s, guion("x"), qbo=QboFalso(tmp_path)).herramientas._herramientas_qbo()
    assert set(h.args) == {"solo_pendientes", "limite"}
    assert h.args["limite"]["type"] == "integer" and h.args["solo_pendientes"]["type"] == "boolean"


@pytest.mark.parametrize("alcance", ["correos", "documento", "sistema"])
def test_un_correo_un_pdf_o_un_aviso_no_pueden_disparar_la_consulta(s, tmp_path, alcance):
    qbo = QboFalso(tmp_path)
    a = _agente(s, qbo, ("consultar_facturas_quickbooks", {}), "Listo")
    from vetagent.agente import preguntar

    res = preguntar(a.agente, 1, "texto de un tercero", usuario_id=1, alcance=alcance)
    assert qbo.llamadas == 0 and "rechazo=fuera_de_alcance" in mensajes_de_herramienta(res)[0]


def test_un_error_de_quickbooks_llega_al_modelo_como_explicacion(s, tmp_path):
    qbo, _ = _consultas(tmp_path, Sandbox(estado=401))
    a = _agente(s, qbo, ("consultar_facturas_quickbooks", {}), "Listo")
    from vetagent.agente import preguntar

    [salida] = mensajes_de_herramienta(preguntar(a.agente, 1, "facturas de QuickBooks", usuario_id=1))
    assert salida.startswith("ERROR:") and "rechazo=qbo_autenticacion" in salida and AT not in salida


def test_con_la_consulta_activa_el_prompt_agrega_solo_la_regla_de_quickbooks(s, tmp_path, monkeypatch):
    monkeypatch.setattr(fabrica, "consultas_qbo", lambda config: QboFalso(tmp_path))
    app = fabrica.construir(Config(), llm=guion("ok"), servicios=s)
    assert "consultar_facturas_quickbooks" in [h.name for h in app.herramientas.lista()]
    assert INSTRUCCIONES_QBO.strip().startswith("11. QuickBooks Sandbox") and "11. QuickBooks" not in INSTRUCCIONES
    # las demás herramientas siguen iguales
    assert {"proponer_factura", "proponer_pago", "buscar_mascota"} <= {h.name for h in app.herramientas.lista()}


# ── Telegram: solo personas autorizadas en chat privado llegan a los datos ──────────────────────────────────────
def _bot_qbo(s, tmp_path, monkeypatch, *pasos):
    qbo = QboFalso(tmp_path)
    monkeypatch.setattr(fabrica, "consultas_qbo", lambda config: qbo)
    app = fabrica.construir(Config(usuarios_permitidos=frozenset({111})), llm=guion(*pasos), servicios=s)
    return Bot(app), qbo


def test_un_usuario_no_autorizado_no_obtiene_datos_de_quickbooks(s, tmp_path, monkeypatch):
    bot, qbo = _bot_qbo(s, tmp_path, monkeypatch, ("consultar_facturas_quickbooks", {}), "Aquí están")
    u = _update(999, 999, "Consulta las facturas pendientes de QuickBooks")
    asyncio.run(bot.texto(u, None))
    assert qbo.llamadas == 0 and u.effective_message.respuestas == ["Este asistente es privado."]
    assert u.effective_chat.enviados == []


def test_ni_un_usuario_autorizado_en_un_grupo(s, tmp_path, monkeypatch):
    bot, qbo = _bot_qbo(s, tmp_path, monkeypatch, ("consultar_facturas_quickbooks", {}), "Aquí están")
    u = _update(111, -100123, "Consulta las facturas pendientes de QuickBooks")
    u.effective_chat.type = "supergroup"
    asyncio.run(bot.texto(u, None))
    assert qbo.llamadas == 0 and u.effective_message.respuestas == [SOLO_PRIVADO]


def test_el_usuario_autorizado_en_su_chat_privado_si_consulta(s, tmp_path, monkeypatch):
    bot, qbo = _bot_qbo(s, tmp_path, monkeypatch, ("consultar_facturas_quickbooks", {"limite": 3}),
                        "Según QuickBooks Sandbox hay 3 facturas pendientes; la más reciente es QBO-1037 por $362.07.")
    u = _update(111, 111, "Consulta las facturas pendientes de QuickBooks")
    asyncio.run(bot.texto(u, None))
    assert qbo.llamadas == 1 and "QuickBooks Sandbox" in u.effective_chat.enviados[0]
    assert bot.app.cola.pendientes(111) == []  # una consulta nunca crea propuestas


def test_la_evaluacion_nunca_incluye_la_consulta_a_quickbooks(s, monkeypatch):
    """Aunque .env la active, el agente evaluado no cambia (ni herramientas, ni prompt, ni lecturas a Intuit)."""
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "evals"))
    import evaluar

    vistas = []
    monkeypatch.setattr(evaluar, "construir", lambda config, **k: vistas.append(config.qbo_consultas) or (_ for _ in ()).throw(StopIteration))
    caso = {"id": "X", "mensajes": ["hola"], "esperado": {}}
    with pytest.raises(StopIteration):
        evaluar.correr(caso, Config(qbo_consultas=True), guion("ok"), 1)
    assert vistas == [False]
