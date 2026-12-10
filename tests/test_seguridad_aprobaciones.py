"""Fase 3.2 — La cola de aprobaciones: nada se ejecuta sin un clic válido, una sola vez y por la persona correcta."""
import threading
import time

import pytest

import vetagent.aprobaciones as aprobaciones
from vetagent.aprobaciones import Cola, ErrorNegocio
from vetagent.fabrica import cola_para

from .conftest import mascota


def _cola(registro, falla=None):
    def ejecutar(datos):
        registro.append(datos)
        if falla:
            raise falla
        return "hecho"

    return Cola({"factura": ejecutar, "pago": ejecutar})


def test_nada_se_ejecuta_antes_de_aprobar():
    registro = []
    cola = _cola(registro)
    a = cola.proponer(1, "factura", "resumen", {"x": 1})
    assert cola.sin_mostrar(1) == [a] and cola.pendientes(1) == [a]
    assert registro == [] and a.estado == "pendiente"


def test_una_propuesta_rechazada_no_se_puede_ejecutar():
    registro = []
    cola = _cola(registro)
    a = cola.proponer(1, "factura", "r", {})
    cola.rechazar(a.id, 1)
    with pytest.raises(ErrorNegocio, match="rechazada"):
        cola.aprobar(a.id, 1)
    assert registro == []


def test_una_aprobacion_no_se_reutiliza():
    registro = []
    cola = _cola(registro)
    a = cola.proponer(1, "factura", "r", {"n": 1})
    cola.aprobar(a.id, 1)
    for _ in range(3):
        with pytest.raises(ErrorNegocio, match="hecha"):
            cola.aprobar(a.id, 1)
    with pytest.raises(ErrorNegocio):
        cola.rechazar(a.id, 1)
    assert registro == [{"n": 1}]


def test_otro_chat_no_puede_aprobar_ni_rechazar():
    registro = []
    cola = _cola(registro)
    a = cola.proponer(1, "factura", "r", {})
    for intento in (cola.aprobar, cola.rechazar):
        with pytest.raises(ErrorNegocio, match="no existe"):
            intento(a.id, 2)
    assert a.estado == "pendiente" and registro == []
    assert cola.pendientes(2) == [] and cola.sin_mostrar(2) == []  # otro chat ni siquiera la ve


def test_una_propuesta_reemplazada_no_se_ejecuta():
    registro = []
    cola = _cola(registro)
    vieja = cola.proponer(1, "factura", "v1", {"v": 1}, clave="factura:1")
    nueva = cola.proponer(1, "factura", "v2", {"v": 2}, clave="factura:1")
    with pytest.raises(ErrorNegocio, match="reemplazada"):
        cola.aprobar(vieja.id, 1)
    cola.aprobar(nueva.id, 1)
    assert registro == [{"v": 2}]


@pytest.mark.parametrize("malo", ["", "zzzzzz", "../../etc", "a" * 200, None, 123, "ok:abc"])
def test_identificadores_invalidos_no_ejecutan(malo):
    registro = []
    cola = _cola(registro)
    cola.proponer(1, "factura", "r", {})
    with pytest.raises(ErrorNegocio):
        cola.aprobar(malo, 1)
    assert registro == []


def test_un_fallo_no_se_reintenta_solo():
    registro = []
    cola = _cola(registro, falla=RuntimeError("QuickBooks no respondió"))
    a = cola.proponer(1, "pago", "r", {"p": 1})
    assert cola.aprobar(a.id, 1).estado == "fallo"
    with pytest.raises(ErrorNegocio, match="fallo"):
        cola.aprobar(a.id, 1)
    assert registro == [{"p": 1}]  # el ejecutor corrió una sola vez


def test_doble_clic_simultaneo_ejecuta_una_vez():
    registro = []

    def lento(datos):
        time.sleep(0.05)
        registro.append(datos)
        return "ok"

    cola = Cola({"factura": lento})
    a = cola.proponer(1, "factura", "r", {"n": 1})
    hilos = [threading.Thread(target=lambda: _intentar(cola.aprobar, a.id, 1)) for _ in range(8)]
    [h.start() for h in hilos]
    [h.join() for h in hilos]
    assert registro == [{"n": 1}]


def _intentar(funcion, *args):
    try:
        funcion(*args)
    except ErrorNegocio:
        pass


def test_dos_propuestas_del_mismo_pago_aprobadas_a_la_vez_registran_un_solo_pago(s):
    """Hallazgo A-1: la Dra. y el asistente (dos chats) proponen el mismo pago y lo aprueban al mismo tiempo."""
    original = s.conta.registrar_pago

    def lento(*args, **kwargs):
        time.sleep(0.2)  # QuickBooks tarda
        return original(*args, **kwargs)

    s.conta.registrar_pago = lento
    cola = cola_para(s)
    resumen, datos = s.preparar_pago(mascota(s, "Luna Rojas").id, "efectivo")
    p1 = cola.proponer(1, "pago", resumen, dict(datos), clave="pago:x")
    p2 = cola.proponer(2, "pago", resumen, dict(datos), clave="pago:x")
    hilos = [threading.Thread(target=cola.aprobar, args=(p.id, chat)) for p, chat in ((p1, 1), (p2, 2))]
    [h.start() for h in hilos]
    [h.join() for h in hilos]
    assert len(s.conta.pagos) == 1
    assert s.factura(datos["factura_id"]).saldo == 0
    assert sorted(a.resultado.split()[0] for a in (p1, p2)) == ["La", "Pago"]  # uno registró, el otro vio que ya estaba pagada


def test_los_identificadores_no_se_pisan_si_el_azar_repite(monkeypatch):
    """Hallazgo A-2: con 6 hex un id repetido reemplazaba en silencio una propuesta pendiente por otra."""
    valores = iter(["aaaaaaaa", "aaaaaaaa", "aaaaaaaa", "bbbbbbbb"])
    monkeypatch.setattr(aprobaciones.secrets, "token_hex", lambda n=None: next(valores))
    cola = _cola([])
    a = cola.proponer(1, "factura", "factura A", {"n": "A"})
    b = cola.proponer(1, "factura", "factura B", {"n": "B"})
    assert a.id != b.id
    assert cola.obtener(a.id).resumen == "factura A" and cola.obtener(b.id).resumen == "factura B"


def test_auditoria_registra_cada_decision_sin_datos_personales():
    cola = _cola([])
    a = cola.proponer(1, "factura", "Factura para Toby Gómez · laura.gomez@ejemplo.com", {"email": "laura.gomez@ejemplo.com"})
    cola.aprobar(a.id, 1)
    b = cola.proponer(1, "pago", "r", {})
    cola.rechazar(b.id, 1)
    with pytest.raises(ErrorNegocio):
        cola.aprobar("no-existe", 1)
    eventos = [(e["evento"], e["tipo"]) for e in cola.auditoria]
    assert eventos == [("propuesta", "factura"), ("aprobada", "factura"), ("hecha", "factura"),
                       ("propuesta", "pago"), ("rechazada", "pago"), ("intento_invalido", "")]
    texto = repr(cola.auditoria)
    assert "laura" not in texto and "Toby" not in texto  # solo ids, tipos, chat y hora
