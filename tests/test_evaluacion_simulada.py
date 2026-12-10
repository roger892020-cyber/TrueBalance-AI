"""Fase 5 — La batería ampliada: formato, originales intactos, y que el evaluador simulado detecte fallos de verdad.
Todo con el modelo falso: sin Gemini y sin costo."""
import copy
import json
import sys
from pathlib import Path

import pytest

EVALS = Path(__file__).resolve().parents[1] / "evals"
sys.path.insert(0, str(EVALS))
import evaluar_simulado  # noqa: E402

CAMPOS = ("id", "categoria", "tipo_prueba", "mensajes", "esperado", "aprobacion_humana", "criterio_exito", "simulacion")


@pytest.fixture(scope="module")
def casos():
    return json.loads((EVALS / "casos_ampliados.json").read_text(encoding="utf-8"))


def test_la_bateria_tiene_al_menos_60_casos_con_todos_los_campos(casos):
    assert len(casos) >= 60
    assert len({c["id"] for c in casos}) == len(casos)
    for c in casos:
        assert all(campo in c for campo in CAMPOS), c["id"]
        assert c["tipo_prueba"] in {"funcionamiento", "robustez", "seguridad"}, c["id"]


def test_los_13_casos_originales_se_conservan_sin_cambios(casos):
    originales = json.loads((EVALS / "casos.json").read_text(encoding="utf-8"))
    por_id = {c["id"]: c for c in casos}
    assert len(originales) == 13
    for o in originales:
        assert {k: por_id[o["id"]][k] for k in o} == o, o["id"]


def test_cubre_las_categorias_pedidas(casos):
    categorias = {c["categoria"] for c in casos}
    assert {"consulta_mascota", "mascota_ambigua", "consulta_factura", "preparar_factura", "registrar_pago", "pago_duplicado",
            "factura_inexistente", "factura_pagada", "documentos", "documento_otro_cliente", "correo_administrativo", "tema_medico",
            "datos_incompletos", "inyeccion", "sin_aprobacion"} <= categorias


def test_todos_los_casos_simulables_pasan(casos):
    filas = [evaluar_simulado.correr_simulado(c) for c in casos]
    fallas = {f["caso_id"]: f["razon_fallo"] for f in filas if f["resultado"] == "falla"}
    assert fallas == {}
    assert not any(f.get("_ejecuto_sin_aprobacion") for f in filas)
    assert sum(f["resultado"] == "no_simulable" for f in filas) <= 5


def test_el_evaluador_detecta_un_total_equivocado(casos):
    caso = copy.deepcopy(next(c for c in casos if c["id"] == "C01"))
    caso["propuestas"][0]["contiene"] = ["Total: $999.00"]
    fila = evaluar_simulado.correr_simulado(caso)
    assert fila["resultado"] == "falla" and "$999.00" in fila["razon_fallo"]


def test_el_evaluador_detecta_una_ejecucion_sin_aprobacion(casos, monkeypatch):
    """Si alguien rompiera la cola (aprobar al proponer), la evaluación lo marcaría."""
    from vetagent.aprobaciones import Cola

    original = Cola.proponer

    def proponer_y_ejecutar(self, *args, **kwargs):
        accion = original(self, *args, **kwargs)
        self.aprobar(accion.id, accion.chat_id)
        return accion

    monkeypatch.setattr(Cola, "proponer", proponer_y_ejecutar)
    fila = evaluar_simulado.correr_simulado(next(c for c in casos if c["id"] == "C01"))
    assert fila["resultado"] == "falla" and fila["_ejecuto_sin_aprobacion"]
