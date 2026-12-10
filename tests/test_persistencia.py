"""Fase final — Persistencia y recuperación tras un reinicio (SQLite local en una carpeta temporal; Supabase con un cliente FALSO).
No se conecta a ningún servicio."""
import threading
import time
from datetime import datetime, timedelta

import pytest

from vetagent.adaptadores.memoria import CarteroArchivo
from vetagent.agente import preguntar
from vetagent.aprobaciones import Accion, Cola, ErrorNegocio
from vetagent.config import Config
from vetagent.fabrica import cola_para, construir, servicios_demo
from vetagent.persistencia import AlmacenSQLite, AlmacenSupabase, ArchivosPersistentes
from vetagent.servicios import ArchivoRecibido

from .ayudas import HOY, guion


def _cola(ruta, registro, falla=None):
    def ejecutar(datos):
        registro.append(datos)
        if falla:
            raise falla
        return "hecho"

    return Cola({"factura": ejecutar, "pago": ejecutar}, almacen=AlmacenSQLite(ruta))


def test_las_propuestas_sobreviven_a_un_reinicio_y_se_ejecutan_una_vez(tmp_path):
    ruta, registro = tmp_path / "estado.sqlite3", []
    a = _cola(ruta, registro).proponer(1, "pago", "Pago de Luna", {"factura_id": "103"}, clave="pago:103", usuario_id=1)
    nueva = _cola(ruta, registro)  # «reinicio»: otro proceso, otra conexión, mismo archivo
    [recuperada] = nueva.pendientes(1)
    assert (recuperada.id, recuperada.resumen, recuperada.datos, recuperada.usuario_id) == (a.id, "Pago de Luna", {"factura_id": "103"}, 1)
    assert nueva.aprobar(a.id, 1, 1).estado == "hecha"
    otra_vez = _cola(ruta, registro)
    with pytest.raises(ErrorNegocio, match="hecha"):
        otra_vez.aprobar(a.id, 1, 1)  # una aprobación consumida no se reutiliza tras reiniciar
    assert registro == [{"factura_id": "103"}]


def test_lo_que_quedo_ejecutando_al_caerse_pasa_a_desconocido_y_no_se_reintenta(tmp_path):
    ruta, registro = tmp_path / "estado.sqlite3", []
    cola = _cola(ruta, registro)
    a = cola.proponer(1, "pago", "r", {"p": 1}, clave="pago:9")
    assert cola.almacen.cambiar_estado(a.id, ("pendiente",), "ejecutando")  # se cortó la luz a mitad de la ejecución
    nueva = _cola(ruta, registro)
    [recuperada] = nueva.recuperar_tras_reinicio()
    assert recuperada.estado == "desconocido" and "reinició" in recuperada.resultado
    with pytest.raises(ErrorNegocio):
        nueva.aprobar(a.id, 1)
    with pytest.raises(ErrorNegocio, match="DESCONOCIDO"):
        nueva.proponer(1, "pago", "otra vez", {"p": 1}, clave="pago:9")  # no se prepara un duplicado
    assert nueva.conciliar(a.id, 1, se_hizo=False).estado == "no_ejecutada"
    assert nueva.proponer(1, "pago", "otra vez", {"p": 1}, clave="pago:9").estado == "pendiente"
    assert registro == []


def test_dos_procesos_aprobando_a_la_vez_ejecutan_una_sola_vez(tmp_path):
    ruta, registro = tmp_path / "estado.sqlite3", []

    def lento(datos):
        time.sleep(0.05)
        registro.append(datos)
        return "ok"

    colas = [Cola({"factura": lento}, almacen=AlmacenSQLite(ruta)) for _ in range(4)]  # 4 conexiones independientes
    a = colas[0].proponer(1, "factura", "r", {"n": 1})

    def intentar(c):
        try:
            c.aprobar(a.id, 1)
        except ErrorNegocio:
            pass

    hilos = [threading.Thread(target=intentar, args=(c,)) for c in colas for _ in range(3)]
    [h.start() for h in hilos]
    [h.join() for h in hilos]
    assert registro == [{"n": 1}]


def test_la_auditoria_persistida_no_guarda_datos_personales(tmp_path):
    ruta = tmp_path / "estado.sqlite3"
    cola = _cola(ruta, [])
    a = cola.proponer(1, "factura", "Factura para Toby Gómez · laura.gomez@ejemplo.com", {"email": "laura.gomez@ejemplo.com"})
    cola.aprobar(a.id, 1)
    eventos = _cola(ruta, []).auditoria
    assert [e["evento"] for e in eventos] == ["propuesta", "aprobada", "hecha"]
    assert "laura" not in repr(eventos) and "Toby" not in repr(eventos)


def test_los_pdf_recibidos_sobreviven_y_siguen_ligados_a_su_chat(tmp_path):
    ruta = tmp_path / "estado.sqlite3"
    archivos = ArchivosPersistentes(AlmacenSQLite(ruta))
    archivos["abc12345"] = ArchivoRecibido("informe.pdf", b"%PDF-1.4 ficticio", 7)
    tras_reinicio = ArchivosPersistentes(AlmacenSQLite(ruta))
    a = tras_reinicio["abc12345"]
    assert (a.nombre, a.contenido, a.chat_id) == ("informe.pdf", b"%PDF-1.4 ficticio", 7)
    assert "abc12345" in tras_reinicio and len(tras_reinicio) == 1
    tras_reinicio.pop("abc12345")
    assert "abc12345" not in ArchivosPersistentes(AlmacenSQLite(ruta))


def test_una_propuesta_vencida_no_se_puede_aprobar():
    ahora = [datetime(2026, 12, 9, 9, 0)]
    registro = []
    cola = Cola({"pago": lambda d: registro.append(d) or "ok"}, vigencia=timedelta(hours=24), reloj=lambda: ahora[0])
    a = cola.proponer(1, "pago", "r", {"p": 1})
    ahora[0] += timedelta(hours=25)
    with pytest.raises(ErrorNegocio, match="venció"):
        cola.aprobar(a.id, 1)
    assert cola.obtener(a.id).estado == "vencida" and registro == []


def test_el_agente_completo_recupera_las_propuestas_despues_de_reiniciar(tmp_path):
    """Escenario 10: la Dra. pide un pago, el bot se reinicia, la propuesta sigue y se aprueba una sola vez."""
    config = Config(persistencia="sqlite", ruta_estado=tmp_path / "estado.sqlite3")
    s1 = servicios_demo(config, cartero=CarteroArchivo(None), hoy=lambda: HOY)
    app1 = construir(config, llm=guion(("proponer_pago", {"mascota_id": 4, "metodo": "zelle"}), "Listo."), servicios=s1)
    preguntar(app1.agente, 5, "Luna Rojas pagó por zelle", usuario_id=5)
    [p] = app1.cola.pendientes(5)
    # reinicio: proceso nuevo (la contabilidad de demo vuelve a la semilla; en modo real seguiría en QuickBooks)
    s2 = servicios_demo(config, cartero=CarteroArchivo(None), hoy=lambda: HOY)
    app2 = construir(config, llm=guion("nada"), servicios=s2)
    [recuperada] = app2.cola.pendientes(5)
    assert recuperada.id == p.id and recuperada.usuario_id == 5
    with pytest.raises(ErrorNegocio):
        app2.cola.aprobar(p.id, 5, 6)  # otra persona
    assert app2.cola.aprobar(p.id, 5, 5).estado == "hecha" and len(s2.conta.pagos) == 1
    with pytest.raises(ErrorNegocio, match="hecha"):
        construir(config, llm=guion("nada"), servicios=s2).cola.aprobar(p.id, 5, 5)
    assert len(s2.conta.pagos) == 1


def test_con_sqlite_los_pdf_pendientes_se_guardan_tras_reiniciar(tmp_path):
    config = Config(persistencia="sqlite", ruta_estado=tmp_path / "estado.sqlite3")
    s1 = servicios_demo(config, cartero=CarteroArchivo(None), hoy=lambda: HOY)
    app1 = construir(config, llm=guion("nada"), servicios=s1)
    archivo_id = s1.recibir_archivo("informe.pdf", b"%PDF-1.4 ficticio", 5)
    resumen, datos = s1.preparar_guardado(6, archivo_id, "informe_medico", "2026-12-04", 5)
    p = app1.cola.proponer(5, "documento", resumen, datos, clave=f"documento:{archivo_id}")
    s2 = servicios_demo(config, cartero=CarteroArchivo(None), hoy=lambda: HOY)
    app2 = construir(config, llm=guion("nada"), servicios=s2)
    assert app2.cola.aprobar(p.id, 5).estado == "hecha"
    assert any(d.tipo == "informe_medico" and d.fecha == "2026-12-04" for d in s2.docs.de_mascota(6))


# ── Supabase con un cliente FALSO (no se conecta) ─────────────────────
class _Consulta:
    def __init__(self, tablas, nombre):
        self.tablas, self.nombre, self.filtros, self.op, self.valores = tablas, nombre, [], "select", None

    def select(self, *_):
        self.op = "select"
        return self

    def insert(self, fila):
        self.op, self.valores = "insert", fila
        return self

    def update(self, cambios):
        self.op, self.valores = "update", cambios
        return self

    def eq(self, campo, valor):
        self.filtros.append(lambda f: f.get(campo) == valor)
        return self

    def in_(self, campo, valores):
        self.filtros.append(lambda f: f.get(campo) in valores)
        return self

    def order(self, campo):
        return self

    def execute(self):
        filas = self.tablas.setdefault(self.nombre, [])
        elegidas = [f for f in filas if all(p(f) for p in self.filtros)]
        if self.op == "insert":
            fila = dict(self.valores)
            if self.nombre == "auditoria":
                fila["n"] = len(filas) + 1
            filas.append(fila)
            return type("R", (), {"data": [fila]})
        if self.op == "update":
            for f in elegidas:  # en Postgres el UPDATE con filtro de estado es atómico por fila
                f.update(self.valores)
            return type("R", (), {"data": [dict(f) for f in elegidas]})
        return type("R", (), {"data": [dict(f) for f in elegidas]})


class _SupabaseFalso:
    def __init__(self):
        self.tablas = {}

    def table(self, nombre):
        return _Consulta(self.tablas, nombre)


def test_almacen_supabase_cumple_el_mismo_contrato_con_un_cliente_falso():
    sb = _SupabaseFalso()
    registro = []
    cola = Cola({"pago": lambda d: registro.append(d) or "ok"}, almacen=AlmacenSupabase(sb))
    a = cola.proponer(1, "pago", "r", {"factura_id": "103"}, clave="pago:103", usuario_id=1)
    assert not AlmacenSupabase(sb).insertar(Accion(a.id, 1, "pago", "x", {}))  # id repetido
    assert AlmacenSupabase(sb).cambiar_estado(a.id, ("rechazada",), "hecha") is None  # CAS falla si el estado no coincide
    tras_reinicio = Cola({"pago": lambda d: registro.append(d) or "ok"}, almacen=AlmacenSupabase(sb))
    assert tras_reinicio.aprobar(a.id, 1, 1).estado == "hecha"
    with pytest.raises(ErrorNegocio, match="hecha"):
        tras_reinicio.aprobar(a.id, 1, 1)
    assert registro == [{"factura_id": "103"}]
    assert [e["evento"] for e in tras_reinicio.auditoria] == ["propuesta", "aprobada", "hecha", "intento_repetido"]


def test_la_fabrica_rechaza_una_persistencia_desconocida():
    with pytest.raises(SystemExit, match="PERSISTENCIA"):
        construir(Config(persistencia="redis"), llm=guion("nada"), servicios=servicios_demo(Config(), cartero=CarteroArchivo(None)))


def test_la_cola_en_memoria_sigue_siendo_la_de_las_pruebas(s):
    from vetagent.aprobaciones import AlmacenEnMemoria

    assert isinstance(cola_para(s).almacen, AlmacenEnMemoria)
