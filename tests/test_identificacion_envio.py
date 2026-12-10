"""Fase final (7.1) — Antes de ENVIAR documentos, la asociación factura → cliente → mascota debe ser inequívoca.
Facturas antiguas o incompletas (sin memo, con dos mascotas, con una mascota de otro cliente) no se envían por suposición."""
import pytest

from vetagent.agente import preguntar
from vetagent.aprobaciones import ErrorNegocio
from vetagent.fabrica import cola_para
from vetagent.modelos import Linea

from .ayudas import armar, guion, mensajes_de_herramienta

CHAT = 51


def _factura(s, cliente, fecha, memo, pagada=True):
    f = s.conta.crear_factura(cliente, fecha, memo, [Linea("I1", "Acupuntura (60 min)", 1, 120.0)])
    if pagada:
        s.conta.registrar_pago(f, f.saldo, "pago antiguo")
    return s.factura(f.id)


def test_factura_antigua_sin_memo_no_se_envia_aunque_el_dueno_tenga_una_sola_mascota(s):
    f = _factura(s, "C1", "2025-03-02", "")
    with pytest.raises(ErrorNegocio, match="no dice de qué mascota es"):
        s.preparar_envio(f.id)


def test_si_la_dra_confirma_la_mascota_se_prepara_con_un_aviso_visible(s):
    f = _factura(s, "C1", "2025-03-02", "")
    resumen, datos = s.preparar_envio(f.id, mascota_id=1)
    assert "La factura NO dice de qué mascota es" in resumen and datos == {"factura_id": f.id, "mascota_id": 1, "asociacion": "confirmada"}
    cola = cola_para(s)
    a = cola.proponer(CHAT, "envio", resumen, datos)
    assert cola.aprobar(a.id, CHAT).estado == "hecha"
    assert [c.para for c in s.cartero.enviados] == ["laura.gomez@ejemplo.com"]


def test_no_se_acepta_una_mascota_de_otro_cliente_para_una_factura_sin_memo(s):
    f = _factura(s, "C1", "2025-03-02", "")
    with pytest.raises(ErrorNegocio, match="no es del cliente"):
        s.preparar_envio(f.id, mascota_id=4)


def test_factura_que_nombra_a_dos_mascotas_no_se_envia(s):
    f = _factura(s, "C2", "2025-05-05", "Luna y Max Pérez")
    with pytest.raises(ErrorNegocio, match="varias mascotas"):
        s.preparar_envio(f.id)


def test_factura_cuyo_memo_nombra_a_la_mascota_de_otro_cliente_no_se_envia(s):
    f = _factura(s, "C2", "2025-05-05", "Coco Martínez")
    for mascota_id in (None, 2):
        with pytest.raises(ErrorNegocio, match="OTRO cliente"):
            s.preparar_envio(f.id, mascota_id=mascota_id)


def test_no_se_puede_forzar_otra_mascota_si_el_memo_ya_dice_cual_es(s):
    with pytest.raises(ErrorNegocio, match="es de Toby Gómez"):
        s.preparar_envio("101", mascota_id=3)


def test_al_ejecutar_se_vuelve_a_verificar_la_asociacion(s):
    _, datos = s.preparar_envio("104", pago_pendiente=True)  # Max Pérez
    s.conta.registrar_pago(s.factura("104"), s.factura("104").saldo, "pago")
    for alterado in ({**datos, "mascota_id": 2}, {**datos, "mascota_id": 2, "asociacion": "confirmada"}):
        with pytest.raises(ErrorNegocio, match="no es de"):
            s.ejecutar_envio(alterado)
    assert s.cartero.enviados == []


def test_solo_se_adjunta_el_informe_de_esa_mascota_y_esa_fecha(s):
    cola = cola_para(s)
    s.conta.registrar_pago(s.factura("104"), s.factura("104").saldo, "pago")
    resumen, datos = s.preparar_envio("104")
    assert "Falta el informe médico de Max" in resumen
    cola.aprobar(cola.proponer(CHAT, "envio", resumen, datos).id, CHAT)
    [correo] = s.cartero.enviados
    assert [a.nombre for a in correo.adjuntos] == ["Max Pérez | Invoice | TrueBalance | 2026-11-28.pdf"]  # nunca el de Luna


def test_la_herramienta_pide_aclaracion_y_no_propone(s):
    f = _factura(s, "C1", "2025-03-02", "")
    app = armar(s, guion(("proponer_envio_documentos", {"factura_id": f.id}), "¿De qué mascota es?"))
    [salida] = mensajes_de_herramienta(preguntar(app.agente, CHAT, "Mándale a Laura la factura de marzo de 2025"))
    assert salida.startswith("ERROR") and "pregunta a la Dra." in salida
    assert app.cola.todas(CHAT) == []
