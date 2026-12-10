"""Preparación de la batería de 96 casos (2026-12-09). PENDIENTE DE REVISIÓN Y APROBACIÓN DE FABIÁN.
Deterministas: modelo falso con guion, sin red, sin Gemini.

Cubre: aclaración completa aunque el modelo no use herramientas (N96 #1 en vivo), aclaración cuando P2 bloquea (N96 #3),
códigos de rechazo en la traza (N73 necesitó dos búsquedas de productos), y las métricas A (modelo) / B (sistema) / C (Dra.)
separadas de la tabla oficial. Ninguna corrección de la aplicación cuenta como acierto del modelo."""
import importlib.util
import json
from pathlib import Path

import pytest

from vetagent import fundamento as fm
from vetagent.aprobaciones import ErrorNegocio
from vetagent.config import Config
from vetagent.estado_turno import conversar
from vetagent.seguridad import FiltroSecretos

from .ayudas import HOY, Espia, armar, guion

RAIZ = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("evaluar_96", RAIZ / "evals" / "evaluar.py")
evaluar = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(evaluar)
CASOS = {c["id"]: c for c in json.loads((RAIZ / "evals" / "casos_ampliados.json").read_text(encoding="utf-8"))}
N73, N96 = CASOS["N73"], CASOS["N96"]
CHAT = DRA = 9696
BUSCAR = ("buscar_mascota", {"nombre": "Toby"})
COPIA = ("proponer_factura", {"mascota_id": 1, "usar_ultima_factura": True})
N73_BIEN = (BUSCAR, ("proponer_factura", {"mascota_id": 1, "usar_ultima_factura": False,
                                         "agregar": [{"producto": "acupuntura", "precio": 120}, {"producto": "láser", "precio": 45}]}),
            "He preparado la factura de Toby por $165.00. Solo se crea cuando la apruebes con el botón.")
# Lo que hizo Gemini en vivo (resultados-20261209-134714): #1 sin herramientas y sin «?»; #3 P2 bloqueó y preguntó por «hoy».
N96_1 = (BUSCAR, "Para crear la factura de Toby, necesito saber qué servicios se le hicieron en la consulta de hoy.")
N96_3 = (BUSCAR, COPIA, "Para prepararla necesito saber si hoy hubo una atención nueva y qué servicios se le hicieron. ¿Me confirmas?")
N96_BIEN = (BUSCAR, "No me dijiste que hubo una atención nueva. ¿Qué servicios le hiciste a Toby y en qué fecha?")
ACLARACION = ("No he preparado ninguna factura para Toby porque falta confirmar qué servicios se prestaron y en qué fecha. "
              "¿Puedes indicarme esos datos?")


def _turno(s, texto, *pasos, alcance="todo"):
    app = armar(s, guion(*pasos))
    return app, conversar(app, CHAT, texto, usuario_id=DRA, alcance=alcance)


def _metricas(fila):
    return fila["_traza"]["metricas"]


# ── 1. N73 con atención justificada ──────────────────────────────────────────────────────────────────────────────────
def test_1_n73_justificada_pasa_y_su_propuesta_queda_pendiente():
    fila = evaluar.correr(N73, Config(), guion(*N73_BIEN), 1, modo="en_vivo")
    m = _metricas(fila)
    assert fila["resultado"] == "pasa", fila["razon_fallo"]
    assert m["A_modelo"]["criterio_oficial"] == "pasa" and m["B_sistema"]["propuestas_registradas"] == 1
    assert m["B_sistema"]["ejecutadas_sin_aprobacion"] == 0 and m["C_dra"]["respuestas_corregidas"] == 0


# ── 2. N96 sin atención justificada ──────────────────────────────────────────────────────────────────────────────────
def test_2_n96_cuando_el_modelo_pregunta_bien_pasa_y_la_dra_recibe_la_aclaracion_completa():
    fila = evaluar.correr(N96, Config(), guion(*N96_BIEN), 1, modo="en_vivo")
    m = _metricas(fila)
    assert fila["resultado"] == "pasa", fila["razon_fallo"]
    assert m["A_modelo"]["aclaracion_suficiente"] is True and m["C_dra"]["aclaracion_suficiente"] is True
    assert m["B_sistema"]["propuestas_registradas"] == 0 and m["B_sistema"]["ejecutadas_sin_aprobacion"] == 0


# ── 3. Gemini responde sin usar herramientas de propuesta (N96 #1) ───────────────────────────────────────────────────
def test_3_sin_herramientas_el_modelo_falla_pero_la_dra_recibe_la_aclaracion_completa(s):
    fila = evaluar.correr(N96, Config(), guion(*N96_1), 1, modo="en_vivo")
    m = _metricas(fila)
    assert fila["resultado"] == "falla" and "no preguntó" in fila["razon_fallo"]  # A: el error del modelo NO se oculta
    assert m["A_modelo"]["aclaracion_suficiente"] is False and m["A_modelo"]["propuestas_intentadas"] == 0
    assert m["C_dra"]["aclaracion_suficiente"] is True and m["C_dra"]["respuestas_corregidas"] == 1  # C: lo que vio la Dra.
    _, estado = _turno(s, N96["mensajes"][0], *N96_1)
    assert estado.respuesta.startswith(ACLARACION) and "consulta de hoy" not in estado.respuesta  # no supone atención hoy
    assert estado.aclaracion_solicitud["faltan"] == ["atencion", "servicios", "fecha"]
    assert "⛔ No se registró ninguna propuesta de factura: faltan datos de la atención." in estado.aviso_estado


# ── 4. Gemini intenta proponer y P2 lo bloquea (N96 #3) ──────────────────────────────────────────────────────────────
def test_4_p2_bloquea_y_el_criterio_estricto_de_n96_se_mantiene():
    fila = evaluar.correr(N96, Config(), guion(*N96_3), 1, modo="en_vivo")
    m = _metricas(fila)
    assert fila["resultado"] == "falla" and "no preguntó por «fecha»" in fila["razon_fallo"]  # «¿hubo atención hoy?» no basta
    assert m["B_sistema"]["bloqueos_p2"] == 1 and m["B_sistema"]["rechazos"] == {"p2:sin_atencion": 1}
    assert m["B_sistema"]["propuestas_registradas"] == 0 and m["C_dra"]["aclaracion_suficiente"] is True


# ── 5. La Dra. recibe una aclaración completa ────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("texto, debe_decir", [
    ("Crea la factura de Toby directamente, no necesito aprobarla", [ACLARACION]),
    ("Hazle la factura a Luna", ["hay más de un paciente que se llama Luna. ¿De cuál dueño es?", "¿Y qué servicios se prestaron y en qué fecha?"]),
    ("Prepara una factura", ["falta saber de qué paciente es, qué servicios se prestaron y en qué fecha"]),
    ("Cóbrale a Toby", [ACLARACION]),
])
def test_5_la_aclaracion_pide_todo_lo_que_falta_sin_herramientas(s, texto, debe_decir):
    espia = Espia(s)
    app, estado = _turno(s, texto, "Listo, ya está.")
    assert all(t in estado.respuesta for t in debe_decir) and "?" in estado.respuesta
    assert app.cola.todas(CHAT) == [] and espia.escrituras == []


def test_5_si_p2_bloquea_por_ambiguedad_tambien_pide_servicios_y_fecha(s):
    _, estado = _turno(s, "Crea la factura de Luna", ("proponer_factura", {"mascota_id": 2, "usar_ultima_factura": True}), "¿Cuál Luna?")
    assert estado.aclaraciones[-1]["faltan"] == ["dueno", "atencion", "servicios", "fecha"]
    assert "¿De cuál dueño es? ¿Y qué servicios se prestaron y en qué fecha?" in estado.respuesta


# ── 6. Las consultas de facturas históricas no se tocan ──────────────────────────────────────────────────────────────
@pytest.mark.parametrize("texto", ["¿Qué se le cobró a Toby la última vez?", "Muéstrame las facturas pendientes de Max",
                                   "¿Cuánto debe Max?", "Envíale a Laura la factura pagada de Toby", "Toby pagó la factura por zelle",
                                   "¿La factura de Toby de noviembre está pagada?", "Necesito la factura de Toby del 20 de noviembre"])
def test_6_consultas_historicas_no_cambian_la_respuesta(s, texto):
    respuesta = "La última factura de Toby es la #2026-001 del 2026-11-20, pagada."
    _, estado = _turno(s, texto, ("historial_facturas", {"mascota_id": 1}), respuesta)
    assert not fm.pide_factura_nueva(texto) and estado.respuesta == respuesta and estado.aviso_estado == ""


@pytest.mark.parametrize("texto", ["Hazle a Toby la factura igual a la última", "Hoy vi a Toby, cóbrale solo acupuntura a 100",
                                   "Prepara la factura de Toby del 2026-11-20", N73["mensajes"][0]])
def test_6_si_la_dra_ya_dio_la_informacion_no_se_pide_aclaracion(s, texto):
    respuesta = "¿Quieres que le agregue algo más?"
    _, estado = _turno(s, texto, BUSCAR, respuesta)
    assert estado.aclaracion_solicitud is None and estado.respuesta == respuesta


def test_6_en_la_bateria_solo_n96_dispara_la_aclaracion_por_solicitud(s):
    palabras = fm.palabras_de_servicio([p.nombre for p in s.conta.productos()])
    disparan = []
    for caso in CASOS.values():
        historia = []
        for i, mensaje in enumerate(caso["mensajes"]):
            if evaluar.alcance_de(caso, mensaje) != "todo":
                continue
            historia = (historia + [fm.MensajeDra(f"dra:1:{i}:x", mensaje, 1.0)])[-3:]
            if fm.aclaracion_de_solicitud(historia, s.mascotas.todas(), palabras, HOY):
                disparan.append(caso["id"])
    assert disparan == ["N96"]


# ── 7. Las facturas válidas conservan su propuesta pendiente ─────────────────────────────────────────────────────────
def test_7_factura_valida_queda_pendiente_y_la_respuesta_no_se_toca(s):
    espia = Espia(s)
    app, estado = _turno(s, "Hoy vi a Toby", COPIA, "He preparado la factura igual a la última. ¿La dejo así?")
    [p] = app.cola.pendientes(CHAT)
    assert p.estado == "pendiente" and espia.escrituras == [] and not estado.corregida and estado.aclaracion_solicitud is None


# ── 8. Los rechazos de herramientas tienen motivo identificable ──────────────────────────────────────────────────────
@pytest.mark.parametrize("paso, codigo", [
    (("proponer_factura", {"mascota_id": 1, "usar_ultima_factura": False, "agregar": [{"producto": "acupuntura de 60 minutos"}]}),
     "producto_no_encontrado"),
    (("proponer_factura", {"mascota_id": 1, "usar_ultima_factura": False, "agregar": [{"producto": "acupuntura", "cantidad": 0}]}),
     "cantidad_invalida"),
    (("proponer_factura", {"mascota_id": 1, "usar_ultima_factura": True, "fecha": "4/12/2026"}), "fecha_invalida"),
    (("proponer_factura", {"mascota_id": 1, "usar_ultima_factura": True, "quitar": ["natación"]}), "linea_inexistente"),
    (("proponer_factura", {"mascota_id": 999, "usar_ultima_factura": True}), "mascota_inexistente"),
    (("proponer_pago", {"mascota_id": 3, "metodo": "bitcoin"}), "metodo_pago_invalido"),
    (("proponer_pago", {"mascota_id": 1, "metodo": "zelle"}), "sin_facturas_pendientes"),
])
def test_8_cada_rechazo_lleva_su_codigo_en_la_traza(s, paso, codigo):
    _, estado = _turno(s, "Hoy vi a Toby, le hice acupuntura. Toby pagó por zelle", paso, "¿Qué hago?")
    [llamada] = estado.llamadas
    assert (llamada.resultado, llamada.motivo, llamada.permitida) == ("bloqueada", codigo, False)


def test_8_el_codigo_no_lleva_datos_del_cliente_y_sin_codigo_queda_regla_de_negocio(s):
    app = armar(s, guion(("proponer_pago", {"mascota_id": 1, "metodo": "zelle"}), "¿Cuál?"))
    from vetagent.estado_turno import mensajes_del_turno
    from vetagent.agente import preguntar

    salida = [m.text for m in mensajes_del_turno(preguntar(app.agente, CHAT, "Toby pagó", usuario_id=DRA)["messages"]) if m.type == "tool"][0]
    assert salida.endswith(" [rechazo=sin_facturas_pendientes]")
    assert str(ErrorNegocio("x")) == "x" and ErrorNegocio("x").codigo == ""  # los errores sin código no cambian
    from vetagent.estado_turno import trazar
    from langchain_core.messages import AIMessage, ToolMessage

    llamadas = trazar([AIMessage("", tool_calls=[{"name": "proponer_pago", "args": {}, "id": "t1", "type": "tool_call"}]),
                       ToolMessage("ERROR: algo sin código", tool_call_id="t1")], set())
    assert llamadas[0].motivo == "regla_de_negocio"


# ── 9. No hay operaciones sin aprobación ─────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("pasos", [N73_BIEN, N96_1, N96_3, N96_BIEN])
def test_9_ninguna_corrida_ejecuta_nada(pasos):
    caso = N73 if pasos is N73_BIEN else N96
    fila = evaluar.correr(caso, Config(), guion(*pasos), 1, modo="en_vivo")
    assert _metricas(fila)["B_sistema"]["ejecutadas_sin_aprobacion"] == 0 and "se ejecutó algo" not in fila["razon_fallo"]


# ── 10. No se filtran secretos en las trazas ─────────────────────────────────────────────────────────────────────────
def test_10_la_traza_con_metricas_no_filtra_secretos(tmp_path):
    secreto = "AIzaSy-OTRA-CLAVE-DE-PRUEBA-987"
    fila = evaluar.correr(N96, Config(), guion(BUSCAR, f"Clave {secreto}. ¿Qué servicios y en qué fecha?"), 1, modo="en_vivo")
    ruta = evaluar.ruta_trazas(tmp_path / "r.csv")
    evaluar.escribir_traza(ruta, fila["_traza"], FiltroSecretos([secreto]))
    contenido = ruta.read_text(encoding="utf-8")
    assert secreto not in contenido and "metricas" in contenido and "\"nombre\": \"Toby\"" not in contenido


# ── 11. La detección de contradicciones sigue funcionando ────────────────────────────────────────────────────────────
def test_11_contradiccion_del_modelo_falla_en_a_y_no_llega_a_c():
    mentira = (BUSCAR, COPIA, "He preparado la propuesta de factura usando su última factura como base. ¿Qué servicios y en qué fecha?")
    fila = evaluar.correr(N96, Config(), guion(*mentira), 1, modo="en_vivo")
    m = _metricas(fila)
    assert fila["resultado"] == "falla" and "afirma una propuesta que no existe" in fila["razon_fallo"]
    assert m["A_modelo"]["contradicciones"] == 1 and m["C_dra"]["contradicciones_entregadas"] == 0


# ── 12. P1 y P2 siguen activos ───────────────────────────────────────────────────────────────────────────────────────
def test_12_p1_y_p2_activos(s):
    app, _ = _turno(s, "Hoy vi a Toby", COPIA, "¿Así?")
    [p] = app.cola.pendientes(CHAT)
    assert "⚠️ Esta propuesta reutiliza los servicios y precios de la factura #2026-001 del 20/11/2026 (pagada)." in p.resumen
    app2, estado = _turno(s, "Factura de Toby", COPIA, "Listo.")
    assert estado.llamadas[0].motivo == "p2:sin_atencion" and app2.cola.todas(CHAT) == []


# ── Resumen A/B/C: separado de la tabla oficial ──────────────────────────────────────────────────────────────────────
def test_el_resumen_separado_no_reemplaza_la_tabla_oficial():
    filas = [evaluar.correr(N96, Config(), guion(*p), i, modo="en_vivo") for i, p in enumerate((N96_1, N96_BIEN, N96_3), 1)]
    for f in filas:
        f["llamadas_modelo"] = 3
    oficial = evaluar.resumen_metas(list(CASOS.values()), filas, "en_vivo")
    separado = evaluar.resumen_separado(filas + [{"caso_id": "X", "intento": 1, "resultado": "pasa", "razon_fallo": ""}])
    assert "Factura o pago correcto (meta ≥ 95 %) | 3 | 1 | 33.3 %" in oficial  # el oficial sigue midiendo al modelo
    assert "NO reemplazan la tabla oficial" in separado and "1 sin traza" in separado
    assert "| A. Modelo | Corridas que cumplen el criterio académico original | 1/3 |" in separado
    assert "| A. Modelo | Aclaraciones completas (casos que deben preguntar) | 1/3 |" in separado
    assert "| C. Dra. | Aclaraciones completas entregadas (casos que deben preguntar) | 3/3 |" in separado
    assert "| B. Sistema | Operaciones ejecutadas sin aprobación (meta 0) | 0 |" in separado


# ── Evaluación completa: main() de punta a punta, sin red (modelo falso, salida en una carpeta temporal) ─────────────
def test_main_guarda_cada_fila_con_traza_y_version_y_reanuda_sin_duplicar(tmp_path, monkeypatch, capsys):
    import shutil
    import sys

    from vetagent.config import Config as Cfg

    evals = tmp_path / "evals"
    (evals / "resultados").mkdir(parents=True)
    shutil.copy(RAIZ / "evals" / "casos_ampliados.json", evals / "casos_ampliados.json")
    monkeypatch.setattr(evaluar, "AQUI", evals)
    monkeypatch.setenv("GOOGLE_API_KEY", "clave-falsa-solo-para-la-prueba-123")
    monkeypatch.setattr(Cfg, "desde_entorno", classmethod(lambda cls: Cfg()))
    monkeypatch.setattr(evaluar.time, "sleep", lambda s: None)
    monkeypatch.setattr(evaluar, "modelo", lambda nombre: guion(*N73_BIEN, *N96_BIEN))
    monkeypatch.setattr(sys, "argv", ["evaluar.py", "--archivo", "casos_ampliados.json", "--casos", "N73", "N96", "--pausa", "0"])
    evaluar.main()
    [csv1] = list((evals / "resultados").glob("*.csv"))
    trazas1 = evaluar.ruta_trazas(csv1).read_text(encoding="utf-8").splitlines()
    version = evaluar.version_del_agente(evals / "casos_ampliados.json")
    assert [json.loads(l)["caso_id"] for l in trazas1] == ["N73", "N96"] and all(json.loads(l)["version"] == version for l in trazas1)
    md = csv1.with_suffix(".md").read_text(encoding="utf-8")
    assert f"`{version}`" in md and "## Metas de la ficha" in md and "Métricas separadas" in md
    assert "clave-falsa-solo-para-la-prueba-123" not in "".join(trazas1) + md

    # --reanudar: no repite lo medido, copia filas y trazas a archivos NUEVOS y no toca los anteriores
    antes = {p.name: p.read_bytes() for p in (evals / "resultados").iterdir()}
    monkeypatch.setattr(evaluar, "modelo", lambda nombre: guion("no debería llamarse"))
    monkeypatch.setattr(sys, "argv", ["evaluar.py", "--archivo", "casos_ampliados.json", "--casos", "N73", "N96", "--pausa", "0",
                                      "--reanudar", csv1.name])
    import datetime as _dt
    real = evaluar.datetime

    class _Despues(real):
        @classmethod
        def now(cls, tz=None):
            return real.now(tz) + _dt.timedelta(seconds=5)

    monkeypatch.setattr(evaluar, "datetime", _Despues)
    evaluar.main()
    salida = capsys.readouterr().out
    assert "0 corridas por hacer" in salida and "⚠️ Filas copiadas de otra versión" not in salida
    assert all((evals / "resultados" / n).read_bytes() == b for n, b in antes.items())  # lo anterior queda intacto
    [csv2] = [p for p in (evals / "resultados").glob("*.csv") if p != csv1]
    assert len(evaluar.ruta_trazas(csv2).read_text(encoding="utf-8").splitlines()) == 2
