"""Fase final — Idempotencia, pagos y errores externos: «no se hizo» frente a «no se sabe».
Los servicios externos se simulan (httpx.MockTransport, SMTP falso): no hay conexiones reales."""
import json
import smtplib
import time

import httpx
import pytest

from vetagent.adaptadores.correo_smtp import CarteroSmtp, ErrorCorreo
from vetagent.adaptadores.qbo import ErrorQuickBooks, QuickBooksSandbox
from vetagent.aprobaciones import ErrorNegocio, operacion_actual
from vetagent.config import Config
from vetagent.fabrica import cola_para
from vetagent.modelos import CorreoSaliente, Linea

CHAT = 41


def _pago(s, cola, chat=CHAT, mascota=4):
    resumen, datos = s.preparar_pago(mascota, "efectivo")
    return cola.proponer(chat, "pago", resumen, datos, clave=f"pago:{datos['factura_id']}")


def test_timeout_al_registrar_el_pago_queda_desconocido_y_bloquea_reintentos(s):
    cola = cola_para(s)
    p = _pago(s, cola)
    otro_chat = _pago(s, cola, chat=CHAT + 1)  # el mismo pago propuesto desde otro chat

    def corte(*a, **k):
        raise httpx.ReadTimeout("sin respuesta de QuickBooks")

    s.conta.registrar_pago = corte
    hecho = cola.aprobar(p.id, CHAT)
    assert hecho.estado == "desconocido" and "NO se sabe" in hecho.resultado and "no se hizo" not in hecho.resultado
    with pytest.raises(ErrorNegocio):
        cola.aprobar(p.id, CHAT)  # nunca se reintenta
    with pytest.raises(ErrorNegocio, match="DESCONOCIDO"):
        cola.aprobar(otro_chat.id, CHAT + 1)  # ni siquiera desde otro chat
    with pytest.raises(ErrorNegocio, match="DESCONOCIDO"):
        _pago(s, cola)  # ni se prepara uno nuevo
    assert cola.obtener(otro_chat.id).estado == "pendiente"


def test_conciliar_si_se_hizo_cierra_sin_reejecutar(s):
    cola = cola_para(s)
    p = _pago(s, cola)
    original = s.conta.registrar_pago

    def escribe_y_se_corta(*a, **k):
        original(*a, **k)
        raise httpx.RemoteProtocolError("conexión cerrada antes de la respuesta")

    s.conta.registrar_pago = escribe_y_se_corta
    assert cola.aprobar(p.id, CHAT).estado == "desconocido"
    assert "Parece pagada" in s.revisar_operacion("pago", p.datos)
    assert cola.conciliar(p.id, CHAT, se_hizo=True).estado == "hecha"
    assert len(s.conta.pagos) == 1
    with pytest.raises(ErrorNegocio):
        cola.conciliar(p.id, CHAT, se_hizo=False)  # ya conciliada


def test_un_rechazo_comprobado_del_servicio_es_fallo_sin_efecto(s):
    cola = cola_para(s)
    p = _pago(s, cola)

    def rechazo(*a, **k):
        raise ErrorQuickBooks("QuickBooks 400: ValidationFault", 400, sin_efecto=True)

    s.conta.registrar_pago = rechazo
    hecho = cola.aprobar(p.id, CHAT)
    assert hecho.estado == "fallo" and "no se hizo nada" in hecho.resultado
    assert _pago(s, cola).estado == "pendiente"  # se puede volver a proponer


def test_el_id_de_operacion_evita_duplicar_si_el_adaptador_repite_la_peticion(s):
    """Si una biblioteca reintentara la misma petición, el mismo id de operación no duplica (como el requestid de QuickBooks)."""
    f = s.factura("105")
    ficha = operacion_actual.set("op-unica-1")
    try:
        s.conta.registrar_pago(f, f.saldo, "pago", id_operacion="op-unica-1")
        s.conta.registrar_pago(f, f.saldo, "pago", id_operacion="op-unica-1")
    finally:
        operacion_actual.reset(ficha)
    assert len(s.conta.pagos) == 1 and s.factura("105").saldo == 0


def test_cada_propuesta_lleva_un_id_de_operacion_que_llega_al_adaptador(s):
    cola = cola_para(s)
    p = _pago(s, cola)
    vistos = []
    original = s.conta.registrar_pago

    def espiar(*a, **k):
        vistos.append(k.get("id_operacion"))
        return original(*a, **k)

    s.conta.registrar_pago = espiar
    cola.aprobar(p.id, CHAT)
    assert vistos == [p.operacion_id] and len(p.operacion_id) == 32
    assert p.operacion_id[:12] in s.conta.pagos[0][2]  # queda en la nota del pago para conciliar


def test_el_pago_relee_el_saldo_y_no_paga_dos_veces(s):
    cola = cola_para(s)
    p1, p2 = _pago(s, cola), _pago(s, cola, chat=CHAT + 1)
    cola.aprobar(p1.id, CHAT)
    assert "ya estaba pagada" in cola.aprobar(p2.id, CHAT + 1).resultado
    assert len(s.conta.pagos) == 1


def test_un_corte_al_enviar_el_correo_queda_desconocido_y_no_cuenta_como_envio(s):
    cola = cola_para(s)
    resumen, datos = s.preparar_envio("101")
    p = cola.proponer(CHAT, "envio", resumen, datos, clave="envio:101")

    def corte(correo):
        raise smtplib.SMTPServerDisconnected("se cerró durante DATA")

    s.cartero.enviar = corte
    hecho = cola.aprobar(p.id, CHAT)
    assert hecho.estado == "desconocido" and s.envios_hechos == {}


def test_crear_factura_con_timeout_queda_desconocida_y_la_revision_lo_explica(s):
    cola = cola_para(s)
    b = s.borrador_factura(1, True, [], [], False)
    p = cola.proponer(CHAT, "factura", b.resumen(), s.datos_factura(b), clave="factura:1")
    s.conta.crear_factura = lambda *a, **k: (_ for _ in ()).throw(httpx.WriteTimeout("timeout"))
    assert cola.aprobar(p.id, CHAT).estado == "desconocido"
    assert "Facturas iguales encontradas" in s.revisar_operacion("factura", p.datos)


# ── Adaptador de QuickBooks con un transporte FALSO ───────────────────
def _qbo(tmp_path, manejador, **config):
    tokens = tmp_path / "tokens.json"
    tokens.write_text(json.dumps({"access_token": "a", "refresh_token": "r", "expira": time.time() + 3600, "realm_id": "1"}))
    return QuickBooksSandbox(Config(qbo_tokens_file=tokens, **config), http=httpx.Client(transport=httpx.MockTransport(manejador)))


def test_qbo_manda_requestid_en_las_escrituras(tmp_path):
    vistos = []

    def manejador(req):
        vistos.append(req.url.params.get("requestid"))
        return httpx.Response(200, json={"Payment": {"Id": "77"}})

    qbo = _qbo(tmp_path, manejador)
    from vetagent.modelos import Factura

    f = Factura("5", "5", "1", "2026-12-01", "Toby Gómez", (Linea("1", "x", 1, 10.0),), 10.0, 10.0)
    assert qbo.registrar_pago(f, 10.0, "nota", id_operacion="abc123") == "77" and vistos == ["abc123"]


@pytest.mark.parametrize("estado,sin_efecto", [(400, True), (401, True), (429, True), (408, False), (500, False), (503, False)])
def test_qbo_clasifica_los_errores_http(tmp_path, estado, sin_efecto):
    qbo = _qbo(tmp_path, lambda req: httpx.Response(estado, text="error"))
    with pytest.raises(ErrorQuickBooks) as e:
        qbo.crear("Invoice", {}, "op1")
    assert e.value.sin_efecto is sin_efecto and e.value.estado == estado


def test_qbo_sin_conexion_es_sin_efecto_y_un_timeout_no(tmp_path):
    def sin_red(req):
        raise httpx.ConnectError("no route")

    with pytest.raises(ErrorQuickBooks) as e:
        _qbo(tmp_path, sin_red).crear("Invoice", {}, "op1")
    assert e.value.sin_efecto is True

    def lento(req):
        raise httpx.ReadTimeout("timeout")

    with pytest.raises(httpx.ReadTimeout):  # se propaga: el servicio lo clasifica como DESCONOCIDO
        _qbo(tmp_path, lento).crear("Invoice", {}, "op1")


def test_qbo_enviar_factura_nunca_usa_el_correo_del_cliente(tmp_path):
    destinos = []

    def manejador(req):
        destinos.append(req.url.params.get("sendTo"))
        return httpx.Response(200, json={})

    with pytest.raises(ErrorQuickBooks, match="CORREO_PRUEBA"):
        _qbo(tmp_path, manejador).enviar_factura("5", "cliente@ejemplo.com")
    _qbo(tmp_path, manejador, correo_prueba="pruebas@ejemplo.org").enviar_factura("5", "cliente@ejemplo.com")
    assert destinos == ["pruebas@ejemplo.org"]


# ── SMTP con un servidor FALSO (nunca se conecta) ──────────────────────
class _SMTPFalso:
    falla_en = None
    enviados = []

    def __init__(self, *a, **k):
        if self.falla_en == "conectar":
            raise ConnectionRefusedError("rechazada")

    def starttls(self):
        pass

    def login(self, *a):
        if self.falla_en == "login":
            raise smtplib.SMTPAuthenticationError(535, b"bad")

    def send_message(self, msg):
        if self.falla_en == "enviar":
            raise smtplib.SMTPServerDisconnected("corte")
        _SMTPFalso.enviados.append(msg["To"])
        return {}

    def quit(self):
        pass


@pytest.mark.parametrize("falla,sin_efecto", [("conectar", True), ("login", True)])
def test_smtp_errores_antes_de_enviar_son_sin_efecto(monkeypatch, falla, sin_efecto):
    monkeypatch.setattr(smtplib, "SMTP", type("S", (_SMTPFalso,), {"falla_en": falla}))
    cartero = CarteroSmtp(Config(correo_prueba="pruebas@ejemplo.org", email_user="x@ejemplo.org"))
    with pytest.raises(ErrorCorreo) as e:
        cartero.enviar(CorreoSaliente("cliente@ejemplo.com", "a", "b"))
    assert e.value.sin_efecto is sin_efecto


def test_smtp_corte_durante_el_envio_no_se_declara_sin_efecto(monkeypatch):
    monkeypatch.setattr(smtplib, "SMTP", type("S", (_SMTPFalso,), {"falla_en": "enviar"}))
    with pytest.raises(smtplib.SMTPServerDisconnected):
        CarteroSmtp(Config(correo_prueba="pruebas@ejemplo.org")).enviar(CorreoSaliente("cliente@ejemplo.com", "a", "b"))


def test_smtp_solo_envia_a_correo_prueba(monkeypatch):
    _SMTPFalso.enviados = []
    monkeypatch.setattr(smtplib, "SMTP", type("S", (_SMTPFalso,), {"falla_en": None}))
    CarteroSmtp(Config(correo_prueba="pruebas@ejemplo.org")).enviar(CorreoSaliente("cliente@ejemplo.com", "a", "b"))
    assert _SMTPFalso.enviados == ["pruebas@ejemplo.org"]
    with pytest.raises(RuntimeError, match="CORREO_PRUEBA"):
        CarteroSmtp(Config())
