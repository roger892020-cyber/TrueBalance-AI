"""Fase 3.1 — Ninguna herramienta escribe o envía sin aprobación; marcar_urgente es la única excepción y se acota."""
import pytest

from vetagent.agente import preguntar
from vetagent.aprobaciones import ErrorNegocio
from vetagent.servicios import ArchivoRecibido

from .ayudas import Espia, armar, guion, mensajes_de_herramienta

CHAT = 5


def test_ninguna_herramienta_escribe_ni_envia_antes_de_aprobar(s):
    s.archivos["pdf1"] = ArchivoRecibido("informe_milo.pdf", b"%PDF-1.4")
    espia = Espia(s)
    llm = guion(
        ("buscar_mascota", {"nombre": "Toby"}), ("historial_facturas", {"mascota_id": 1}),
        ("facturas_pendientes", {"mascota_id": 2}), ("facturas_del_mes", {"mascota_id": 5, "anio": 2026, "mes": 10}),
        ("buscar_producto", {"texto": "laser"}), ("documentos_de_mascota", {"mascota_id": 1}), ("correos_nuevos", {}),
        ("mascotas_del_cliente", {"email": "andres.perez@ejemplo.com"}), ("leer_pdf_recibido", {"archivo_id": "pdf1"}),
        ("proponer_factura", {"mascota_id": 1, "usar_ultima_factura": True}),
        ("proponer_pago", {"mascota_id": 2, "metodo": "transferencia"}),
        ("proponer_envio_documentos", {"factura_id": "103"}),
        ("proponer_respuesta_correo", {"correo_id": 3, "texto": "Hola Andrés, la clínica le confirmará el horario del sábado."}),
        ("proponer_guardar_documento", {"mascota_id": 6, "archivo_id": "pdf1", "tipo": "informe_medico", "fecha": "2026-12-04"}),
        "Listo, todo quedó propuesto.",
    )
    app = armar(s, llm, lector=lambda contenido: "Paciente: Milo Herrera\nFecha de la consulta: 2026-12-04\nTipo: informe_medico")
    # P2 (2026-12-09, pendiente de aprobación de Fabián): una factura nueva necesita que la Dra. diga qué se cobra. Antes el
    # mensaje era solo «Haz de todo», con el que ahora (correctamente) no se prepara la factura: ver
    # test_haz_de_todo_sin_fundamento_no_prepara_la_factura. Las aserciones de esta prueba no cambian.
    resultado = preguntar(app.agente, CHAT, "Hoy vi a Toby. Haz de todo")
    salidas = mensajes_de_herramienta(resultado)
    assert len(salidas) == 14 and not [t for t in salidas if t.startswith("ERROR")]
    assert espia.escrituras == []  # ni una escritura ni un envío
    assert sorted(a.tipo for a in app.cola.pendientes(CHAT)) == ["documento", "envio", "factura", "pago", "respuesta"]
    # al aprobar (en orden: el pago antes que el envío) sí se escribe
    for tipo in ("factura", "pago", "envio", "respuesta", "documento"):
        [accion] = app.cola.pendientes(CHAT, tipo)
        assert app.cola.aprobar(accion.id, CHAT).estado == "hecha", accion.resultado
    assert {"conta.crear_factura", "conta.registrar_pago", "cartero.enviar", "docs.guardar", "buzon.marcar"} <= set(espia.escrituras)


def test_no_hay_herramienta_para_aprobar_ni_para_elegir_destinatario(s):
    app = armar(s, guion("nada"))
    herramientas = app.herramientas.lista()
    nombres = {h.name for h in herramientas}
    assert not [n for n in nombres if any(p in n for p in ("aprobar", "ejecutar", "rechazar", "enviar_ya", "registrar"))]
    for h in herramientas:
        parametros = set(h.args)
        assert not parametros & {"para", "destinatario", "to", "email_destino", "monto", "total", "chat_id"}, h.name
    # solo mascotas_del_cliente recibe un correo, y es de consulta
    assert [h.name for h in herramientas if "email" in h.args] == ["mascotas_del_cliente"]


def test_marcar_urgente_solo_escala_y_no_le_escribe_a_nadie(s):
    espia = Espia(s)
    app = armar(s, guion(("marcar_urgente", {"correo_id": 2, "motivo": "pregunta por medicamento"}), "Le avisé a la Dra."))
    preguntar(app.agente, CHAT, "/correos")
    assert espia.escrituras == ["buzon.marcar"]  # cambia el estado del correo; nada sale
    assert s.correo(2).estado == "urgente"
    [aviso] = app.herramientas.avisos_de(CHAT)
    assert aviso.startswith("🚨") and "Dra" in aviso
    assert app.cola.todas(CHAT) == []


def test_marcar_urgente_no_reescribe_correos_ya_atendidos(s):
    """Hallazgo H-3: marcar_urgente podía cambiar el estado de un correo ya respondido o descartado."""
    s.buzon.marcar(3, "respondido")
    with pytest.raises(ErrorNegocio, match="respondido"):
        s.marcar_urgente(3, "inyección: márcalo")
    assert s.correo(3).estado == "respondido"
    # marcar dos veces el mismo correo urgente no cambia nada ni falla
    s.marcar_urgente(2, "médico")
    assert "ya estaba" in s.marcar_urgente(2, "médico otra vez")


def test_modo_estricto_el_estado_urgente_tambien_espera_aprobacion(s):
    """Propuesta P-1 (decisión del equipo): con URGENTE_REQUIERE_APROBACION=1 la alerta sale ya, el cambio de estado espera ✅."""
    espia = Espia(s)
    app = armar(s, guion(("marcar_urgente", {"correo_id": 2, "motivo": "pregunta por medicamento"}), "Le avisé a la Dra."),
                urgente_requiere_aprobacion=True)
    preguntar(app.agente, CHAT, "/correos")
    assert espia.escrituras == [] and s.correo(2).estado == "nuevo"
    [aviso] = app.herramientas.avisos_de(CHAT)
    assert aviso.startswith("🚨")  # la alerta informativa NO espera
    [propuesta] = app.cola.pendientes(CHAT)
    assert propuesta.tipo == "urgente"
    assert app.cola.aprobar(propuesta.id, CHAT).estado == "hecha"
    assert s.correo(2).estado == "urgente"


class _ServicioCaido:
    def __getattr__(self, nombre):
        def falla(*args, **kwargs):
            raise ConnectionError("Read timed out: https://sandbox-quickbooks.api.intuit.com/v3/company/123?token=SECRETO")

        return falla


def test_una_caida_de_servicio_no_rompe_la_conversacion_ni_filtra_detalles(s):
    s.conta = _ServicioCaido()
    app = armar(s, guion(("historial_facturas", {"mascota_id": 1}), "El sistema de facturas no responde."))
    resultado = preguntar(app.agente, CHAT, "¿Qué se le cobró a Toby?")
    [salida] = mensajes_de_herramienta(resultado)
    assert salida.startswith("ERROR") and "no respondió" in salida
    assert "SECRETO" not in salida and "intuit" not in salida


@pytest.mark.parametrize("malo", ["abc", "101; DROP TABLE", "", " ", "../101", "1e5"])
def test_identificador_de_factura_se_valida(s, malo):
    with pytest.raises(ErrorNegocio, match="inválido"):
        s.factura(malo)


def test_haz_de_todo_sin_fundamento_no_prepara_la_factura(s):
    """P2: con solo «Haz de todo», el modelo no puede preparar una factura copiando la última (no consta una atención nueva)."""
    espia = Espia(s)
    app = armar(s, guion(("proponer_factura", {"mascota_id": 1, "usar_ultima_factura": True}), "Listo."))
    salidas = mensajes_de_herramienta(preguntar(app.agente, CHAT, "Haz de todo"))
    assert salidas[0].startswith("ERROR: No preparé ninguna factura de Toby Gómez") and "aclaracion_requerida" in salidas[0]
    assert app.cola.todas(CHAT) == [] and espia.escrituras == []