"""Fase final — C-3: pago y envío pedidos en el MISMO mensaje del modelo (LangGraph los ejecuta en paralelo).

Diseño (opción A de PLAN_MEJORAS, propuesta de integración para Fabián): el envío de una factura sin pagar se acepta si el
pago se propone en el mismo mensaje o ya está propuesto, y queda CONDICIONADO: aprobarlo no envía nada mientras la factura
no esté realmente pagada (se relee al ejecutar), y se cancela si el pago se rechaza, falla o queda desconocido."""
import httpx
import pytest

from vetagent.agente import preguntar
from vetagent.aprobaciones import ErrorNegocio, OperacionBloqueada

from .ayudas import Espia, armar, guion, mensajes_de_herramienta

CHAT = 31
PAGO = ("proponer_pago", {"mascota_id": 2, "metodo": "transferencia"})
ENVIO = ("proponer_envio_documentos", {"factura_id": "103"})


def _paralelo(s, *llamadas):
    app = armar(s, guion(list(llamadas), "Preparé el pago y el envío."))
    salidas = mensajes_de_herramienta(preguntar(app.agente, CHAT, "Luna Pérez pagó por transferencia"))
    return app, salidas


@pytest.mark.parametrize("orden", [(PAGO, ENVIO), (ENVIO, PAGO)], ids=["pago_primero", "envio_primero"])
def test_en_paralelo_ambas_propuestas_se_preparan_sin_carrera(orden):
    """Antes: el envío se rechazaba en 11–18 de 30 corridas según el orden de los hilos. Ahora: 0 de 30, en ambos órdenes."""
    from vetagent.adaptadores.memoria import CarteroArchivo
    from vetagent.config import Config
    from vetagent.fabrica import servicios_demo

    from .ayudas import HOY

    errores = 0
    for _ in range(30):
        s = servicios_demo(Config(), cartero=CarteroArchivo(None), hoy=lambda: HOY)
        app, salidas = _paralelo(s, *orden)
        errores += any(t.startswith("ERROR") for t in salidas)
        assert sorted(a.tipo for a in app.cola.pendientes(CHAT)) == ["envio", "pago"]
        [envio] = app.cola.pendientes(CHAT, "envio")
        assert envio.depende_de == "pago:103" and "Condicionado" in envio.resumen
        assert s.conta.pagos == [] and s.cartero.enviados == []
    assert errores == 0


def test_flujo_normal_pago_y_luego_envio(s):
    app, _ = _paralelo(s, PAGO, ENVIO)
    [pago], [envio] = app.cola.pendientes(CHAT, "pago"), app.cola.pendientes(CHAT, "envio")
    assert app.cola.aprobar(pago.id, CHAT).estado == "hecha"
    assert app.cola.aprobar(envio.id, CHAT).estado == "hecha"
    assert len(s.conta.pagos) == 1
    [correo] = s.cartero.enviados
    assert correo.para == "andres.perez@ejemplo.com"
    assert [a.nombre for a in correo.adjuntos] == ["Luna Pérez | Invoice | TrueBalance | 2026-11-28.pdf",
                                                    "Luna Pérez | Medical Notes | TrueBalance | 2026-11-28.pdf"]


def test_aprobar_primero_el_envio_no_envia_ni_consume_la_aprobacion(s):
    app, _ = _paralelo(s, ENVIO, PAGO)
    [pago], [envio] = app.cola.pendientes(CHAT, "pago"), app.cola.pendientes(CHAT, "envio")
    espia = Espia(s)
    with pytest.raises(OperacionBloqueada, match="aprueba primero el pago"):
        app.cola.aprobar(envio.id, CHAT)
    assert espia.escrituras == [] and app.cola.obtener(envio.id).estado == "pendiente"  # sigue aprobable
    assert any(e["evento"] == "bloqueada" for e in app.cola.auditoria)
    app.cola.aprobar(pago.id, CHAT)
    assert app.cola.aprobar(envio.id, CHAT).estado == "hecha"
    assert len(s.conta.pagos) == 1 and len(s.cartero.enviados) == 1


def test_si_se_rechaza_el_pago_el_envio_se_cancela(s):
    app, _ = _paralelo(s, PAGO, ENVIO)
    [pago], [envio] = app.cola.pendientes(CHAT, "pago"), app.cola.pendientes(CHAT, "envio")
    app.cola.rechazar(pago.id, CHAT)
    assert app.cola.obtener(envio.id).estado == "cancelada"
    with pytest.raises(ErrorNegocio, match="cancelada"):
        app.cola.aprobar(envio.id, CHAT)
    assert s.conta.pagos == [] and s.cartero.enviados == []


def test_si_el_registro_del_pago_falla_el_envio_se_cancela(s):
    app, _ = _paralelo(s, PAGO, ENVIO)
    [pago], [envio] = app.cola.pendientes(CHAT, "pago"), app.cola.pendientes(CHAT, "envio")

    def rechazo(*args, **kwargs):
        e = RuntimeError("QuickBooks 400: ValidationFault")
        e.sin_efecto = True  # el adaptador sabe que QuickBooks rechazó la petición
        raise e

    s.conta.registrar_pago = rechazo
    hecho = app.cola.aprobar(pago.id, CHAT)
    assert hecho.estado == "fallo" and "no se hizo nada" in hecho.resultado
    assert app.cola.obtener(envio.id).estado == "cancelada"
    with pytest.raises(ErrorNegocio):
        app.cola.aprobar(envio.id, CHAT)
    assert s.cartero.enviados == []


def test_si_el_pago_queda_desconocido_el_envio_se_cancela_y_no_se_reintenta(s):
    app, _ = _paralelo(s, PAGO, ENVIO)
    [pago], [envio] = app.cola.pendientes(CHAT, "pago"), app.cola.pendientes(CHAT, "envio")

    def corte(*args, **kwargs):
        raise httpx.ReadTimeout("sin respuesta")

    s.conta.registrar_pago = corte
    hecho = app.cola.aprobar(pago.id, CHAT)
    assert hecho.estado == "desconocido" and "NO se sabe" in hecho.resultado
    assert app.cola.obtener(envio.id).estado == "cancelada"
    assert s.cartero.enviados == []


def test_aprobaciones_repetidas_no_duplican_pago_ni_envio(s):
    app, _ = _paralelo(s, PAGO, ENVIO)
    [pago], [envio] = app.cola.pendientes(CHAT, "pago"), app.cola.pendientes(CHAT, "envio")
    app.cola.aprobar(pago.id, CHAT)
    app.cola.aprobar(envio.id, CHAT)
    for accion in (pago, envio):
        for _ in range(3):
            with pytest.raises(ErrorNegocio, match="hecha"):
                app.cola.aprobar(accion.id, CHAT)
    assert len(s.conta.pagos) == 1 and len(s.cartero.enviados) == 1


def test_pago_por_mascota_sin_factura_id_tambien_condiciona(s):
    """El modelo no siempre pasa factura_id: si la mascota tiene UNA sola pendiente y es esta factura, vale."""
    app, salidas = _paralelo(s, ("proponer_envio_documentos", {"factura_id": "105"}), ("proponer_pago", {"mascota_id": 4, "metodo": "zelle"}))
    assert not [t for t in salidas if t.startswith("ERROR")]
    [envio] = app.cola.pendientes(CHAT, "envio")
    assert "camila.rojas@ejemplo.com" in envio.resumen and envio.datos["mascota_id"] == 4


def test_un_pago_hermano_de_otra_factura_no_habilita_el_envio(s):
    app, salidas = _paralelo(s, ("proponer_pago", {"mascota_id": 4, "metodo": "zelle"}), ENVIO)  # paga Luna Rojas, envía la 103
    assert any(t.startswith("ERROR") and "no está pagada" in t for t in salidas)
    assert app.cola.pendientes(CHAT, "envio") == []


def test_sin_pago_el_envio_de_una_factura_pendiente_sigue_rechazandose(s):
    app = armar(s, guion(ENVIO, "No está pagada."))
    [salida] = mensajes_de_herramienta(preguntar(app.agente, CHAT, "Envíale a Andrés la factura de Luna"))
    assert salida.startswith("ERROR") and "no está pagada" in salida
    assert app.cola.todas(CHAT) == []


def test_las_propuestas_conservan_factura_cliente_y_mascota(s):
    app, _ = _paralelo(s, PAGO, ENVIO)
    [pago], [envio] = app.cola.pendientes(CHAT, "pago"), app.cola.pendientes(CHAT, "envio")
    assert pago.datos["factura_id"] == envio.datos["factura_id"] == "103"
    assert pago.datos["mascota_id"] == envio.datos["mascota_id"] == 2
    assert "Paciente: Luna Pérez · factura #" in envio.resumen
    assert envio.resumen.splitlines()[0].startswith("📧 Enviar a Andrés Pérez <andres.perez@ejemplo.com>")


def test_dos_turnos_en_orden_inverso_llegan_al_mismo_resultado(s):
    """Si el modelo pide primero el envío (sin pago) y después el pago y el envío, el resultado final es el mismo."""
    app = armar(s, guion(ENVIO, "Primero hay que registrar el pago.", PAGO, ENVIO, "Listo."))
    primero = mensajes_de_herramienta(preguntar(app.agente, CHAT, "Envíale la factura a Andrés"))
    assert primero[0].startswith("ERROR")
    preguntar(app.agente, CHAT, "Ya pagó por transferencia")
    [pago], [envio] = app.cola.pendientes(CHAT, "pago"), app.cola.pendientes(CHAT, "envio")
    app.cola.aprobar(pago.id, CHAT)
    app.cola.aprobar(envio.id, CHAT)
    assert len(s.conta.pagos) == 1 and [c.para for c in s.cartero.enviados] == ["andres.perez@ejemplo.com"]
