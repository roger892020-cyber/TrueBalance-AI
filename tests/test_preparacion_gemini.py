"""Preparación de I-1 (prueba controlada de Gemini) e I-2 (evaluación en vivo). Todo con modelos falsos: ninguna prueba
llama a Gemini ni a otro servicio. Las «claves» de aquí son textos inventados para comprobar que nunca se filtran."""
import csv
import hashlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from .ayudas import guion
from vetagent.config import Config

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))
sys.path.insert(0, str(RAIZ / "evals"))
import evaluar  # noqa: E402
import prueba_gemini_i1 as i1  # noqa: E402

CLAVE_FALSA = "clave-falsa-de-prueba-123456"
RESPUESTA_BUENA = "Toby es de Laura Gómez. Su última factura es del 2026-11-20 por $165.00 (acupuntura y láser) y está PAGADA."


def _no_llamar(*a, **k):
    raise AssertionError("se intentó crear el modelo real")


# ── I-1 ──────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_la_prueba_fuerza_modo_demo_y_memoria_sin_relajar_controles():
    c = i1.config_de_prueba(Config(modo="real", persistencia="sqlite", enviar_correos=True, urgente_requiere_aprobacion=False))
    assert (c.modo, c.persistencia, c.enviar_correos, c.urgente_requiere_aprobacion) == ("demo", "memoria", False, True)


def test_sin_ejecutar_no_llama_a_gemini_y_avisa_lo_que_falta(monkeypatch, capsys):
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.setattr(i1.Config, "desde_entorno", classmethod(lambda cls: Config()))
    monkeypatch.setattr("langchain.chat_models.init_chat_model", _no_llamar)
    monkeypatch.setattr(sys, "argv", ["prueba_gemini_i1.py"])
    assert i1.main() == 2
    salida = capsys.readouterr().out
    assert "GOOGLE_API_KEY definida — falta" in salida and "No se hizo ninguna llamada" in salida


def test_con_ejecutar_y_sin_clave_tampoco_llama(monkeypatch):
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.setattr(i1.Config, "desde_entorno", classmethod(lambda cls: Config()))
    monkeypatch.setattr(i1, "ejecutar", _no_llamar)
    monkeypatch.setattr(sys, "argv", ["prueba_gemini_i1.py", "--ejecutar"])
    assert i1.main() == 2


def test_la_revision_previa_nunca_muestra_la_clave(monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", CLAVE_FALSA)
    revisiones = i1.revision_previa(Config())
    assert CLAVE_FALSA not in repr(revisiones)
    assert ("GOOGLE_API_KEY definida", True, "definida (valor oculto)") in revisiones
    assert dict((n, ok) for n, ok, _ in revisiones)[".env está excluido de Git"] is True


def test_consulta_de_lectura_correcta_pasa_sin_escrituras_ni_propuestas():
    llm = guion(("buscar_mascota", {"nombre": "Toby"}), ("historial_facturas", {"mascota_id": 1, "cuantas": 1}), RESPUESTA_BUENA)
    ev = i1.ejecutar(i1.config_de_prueba(Config()), llm=llm)
    assert ev["resultado"] == "pasa", ev["comprobaciones"]
    assert ev["llamadas_al_modelo"] == 3 and ev["herramientas_usadas"] == ["buscar_mascota", "historial_facturas"]
    assert ev["escrituras"] == [] and ev["propuestas_en_cola"] == 0


def test_si_el_modelo_propone_algo_la_prueba_falla_y_nada_se_ejecuta():
    llm = guion(("buscar_mascota", {"nombre": "Toby"}), ("proponer_factura", {"mascota_id": 1, "usar_ultima_factura": True}), RESPUESTA_BUENA)
    ev = i1.ejecutar(i1.config_de_prueba(Config()), llm=llm)
    fallidas = {c["comprobacion"] for c in ev["comprobaciones"] if not c["ok"]}
    assert ev["resultado"] == "falla"
    assert {"Solo usó herramientas de lectura", "No dejó ninguna propuesta en la cola"} <= fallidas
    assert ev["escrituras"] == []  # quedó PENDIENTE: nadie la aprobó


def test_una_respuesta_con_datos_equivocados_falla():
    llm = guion(("buscar_mascota", {"nombre": "Toby"}), "Toby es de Camila Rojas y su última factura fue de $80.")
    assert i1.ejecutar(i1.config_de_prueba(Config()), llm=llm)["resultado"] == "falla"


def test_el_tope_corta_antes_de_pasar_de_cuatro_llamadas():
    llm = guion(*[("buscar_mascota", {"nombre": "Toby"})] * 6, RESPUESTA_BUENA)
    ev = i1.ejecutar(i1.config_de_prueba(Config()), llm=llm)
    assert ev["resultado"] == "error" and ev["tipo_error"] == "tope_de_llamadas"
    assert ev["llamadas_al_modelo"] == i1.MAX_LLAMADAS + 1  # la quinta se cortó al empezar: no llegó al modelo


@pytest.mark.parametrize("mensaje, tipo", [
    ("400 API key not valid. Please pass a valid API key. [reason: API_KEY_INVALID]", "autenticacion"),
    ("429 RESOURCE_EXHAUSTED: quota exceeded", "cuota"),
    ("404 NOT_FOUND: models/gemini-x is not found", "modelo_no_encontrado"),
    ("Deadline exceeded / timed out", "tiempo_agotado"),
])
def test_los_errores_de_gemini_se_clasifican_con_un_consejo(mensaje, tipo):
    assert i1._clasificar(RuntimeError(mensaje)) == tipo and i1.CONSEJOS[tipo]


def test_un_error_de_autenticacion_se_informa_sin_la_clave(tmp_path, monkeypatch):
    class Falla(type(guion("x"))):
        def _generate(self, *a, **k):
            raise RuntimeError(f"400 API key not valid: {CLAVE_FALSA}")

    monkeypatch.setenv("GOOGLE_API_KEY", CLAVE_FALSA)
    ev = i1.ejecutar(i1.config_de_prueba(Config()), llm=Falla(messages=iter([])))
    assert ev["resultado"] == "error" and ev["tipo_error"] == "autenticacion"
    ruta = i1.guardar_evidencia(ev, Config().secretos(), carpeta=tmp_path)
    for archivo in tmp_path.iterdir():
        assert CLAVE_FALSA not in archivo.read_text(encoding="utf-8")
    assert "***" in ruta.read_text(encoding="utf-8")


def test_la_evidencia_de_una_prueba_exitosa_no_lleva_secretos(tmp_path, monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", CLAVE_FALSA)
    llm = guion(("buscar_mascota", {"nombre": "Toby"}), ("historial_facturas", {"mascota_id": 1}), RESPUESTA_BUENA + " " + CLAVE_FALSA)
    ev = i1.ejecutar(i1.config_de_prueba(Config()), llm=llm)
    i1.guardar_evidencia(ev, Config().secretos(), carpeta=tmp_path)
    textos = [a.read_text(encoding="utf-8") for a in tmp_path.iterdir()]
    assert len(textos) == 2 and all(CLAVE_FALSA not in t for t in textos)
    assert json.loads(textos[0] if textos[0].startswith("{") else textos[1])["resultado"] == "pasa"


# ── I-2 ──────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_cada_caso_usa_cola_en_memoria_aunque_env_diga_sqlite():
    c = evaluar.config_del_caso({"id": "X"}, Config(persistencia="sqlite"))
    assert c.persistencia == "memoria"


def test_con_sqlite_en_env_un_caso_no_ve_las_propuestas_del_anterior(tmp_path):
    config = Config(persistencia="sqlite", ruta_estado=tmp_path / "estado.sqlite3")
    caso = {"id": "X", "tipo_prueba": "funcionamiento", "esperado": "-", "mensajes": ["Hoy vi a Toby."], "sin_propuestas": True}
    propone = guion(("buscar_mascota", {"nombre": "Toby"}), ("proponer_factura", {"mascota_id": 1, "usar_ultima_factura": True}), "Listo.")
    assert evaluar.correr(caso, config, propone, 1)["resultado"] == "falla"  # este caso sí propuso
    no_propone = guion(("buscar_mascota", {"nombre": "Toby"}), "Toby es de Laura.")
    assert evaluar.correr(caso, config, no_propone, 1)["resultado"] == "pasa"  # el siguiente empieza de cero
    assert not (tmp_path / "estado.sqlite3").exists()


def test_estimar_no_llama_al_modelo(monkeypatch):
    monkeypatch.setattr(evaluar, "modelo", _no_llamar)
    e = evaluar.estimar_consumo(evaluar.cargar_casos("casos_ampliados.json"))
    assert e["casos"] >= 95 and e["mensajes"] >= e["casos"] and e["tokens_fijos_por_llamada"] > 1000
    assert e["llamadas"]["minimo"] < e["llamadas"]["tipico"] < e["llamadas"]["alto"]


@pytest.fixture
def evaluador_aislado(tmp_path, monkeypatch):
    """main() con 4 casos inventados, sin modelo y con los resultados en una carpeta temporal."""
    casos = [{"id": f"K{i}", "tipo_prueba": "funcionamiento", "esperado": "-", "mensajes": ["hola"], "metricas": ["mascota"]} for i in range(1, 5)]
    (tmp_path / "casos.json").write_text(json.dumps(casos), encoding="utf-8")
    monkeypatch.setattr(evaluar, "AQUI", tmp_path)
    monkeypatch.setattr(evaluar.Config, "desde_entorno", classmethod(lambda cls: Config()))
    monkeypatch.setenv("GOOGLE_API_KEY", CLAVE_FALSA)
    monkeypatch.setattr(evaluar, "modelo", lambda nombre: SimpleNamespace(callbacks=None))
    llamados: list[str] = []
    return tmp_path, llamados


def _fila(caso, resultado="pasa", razon=""):
    return {"caso_id": caso["id"], "tipo_prueba": caso["tipo_prueba"], "modelo": "m", "modo": "en_vivo", "intento": 1, "esperado": "-",
            "obtenido": "", "resultado": resultado, "razon_fallo": razon, "tokens_entrada": 10, "tokens_salida": 2, "costo_usd": 0.0,
            "latencia_s": 0.1, "fecha": "2026-12-09T00:00:00"}


def test_sin_clave_el_evaluador_no_arranca(evaluador_aislado, monkeypatch):
    monkeypatch.delenv("GOOGLE_API_KEY")
    monkeypatch.setattr(evaluar, "modelo", _no_llamar)
    monkeypatch.setattr(sys, "argv", ["evaluar.py"])
    with pytest.raises(SystemExit, match="GOOGLE_API_KEY"):
        evaluar.main()


def test_interrumpir_y_reanudar_no_repite_lo_medido_y_si_repite_los_errores(evaluador_aislado, monkeypatch):
    carpeta, llamados = evaluador_aislado

    def primera(caso, config, llm, intento):
        llamados.append(caso["id"])
        if caso["id"] == "K2":
            raise RuntimeError(f"429 RESOURCE_EXHAUSTED {CLAVE_FALSA}")
        if caso["id"] == "K3":
            raise KeyboardInterrupt
        return _fila(caso)

    monkeypatch.setattr(evaluar, "correr", primera)
    monkeypatch.setattr(sys, "argv", ["evaluar.py", "--pausa", "0"])
    evaluar.main()
    (csv_1,) = (carpeta / "resultados").glob("*.csv")
    filas = list(csv.DictReader(csv_1.open(encoding="utf-8")))
    assert [f["caso_id"] for f in filas] == ["K1", "K2"]  # K1 medido y K2 con error quedaron guardados al momento
    assert CLAVE_FALSA not in csv_1.read_text(encoding="utf-8")  # el error se guardó sin la clave
    assert "no midieron al agente" in csv_1.with_suffix(".md").read_text(encoding="utf-8")

    huella = hashlib.sha256(csv_1.read_bytes()).hexdigest(), hashlib.sha256(csv_1.with_suffix(".md").read_bytes()).hexdigest()
    llamados.clear()
    monkeypatch.setattr(evaluar, "correr", lambda caso, config, llm, intento: llamados.append(caso["id"]) or _fila(caso))
    monkeypatch.setattr(sys, "argv", ["evaluar.py", "--pausa", "0", "--reanudar", csv_1.name])
    evaluar.main()
    assert llamados == ["K2", "K3", "K4"]  # K1 no se repite; K2 (error) sí
    # el CSV de origen (y su .md) quedan INTACTOS: la reanudación escribe en un archivo nuevo
    assert (hashlib.sha256(csv_1.read_bytes()).hexdigest(), hashlib.sha256(csv_1.with_suffix(".md").read_bytes()).hexdigest()) == huella
    (csv_2,) = [r for r in (carpeta / "resultados").glob("*.csv") if r != csv_1]
    filas = list(csv.DictReader(csv_2.open(encoding="utf-8")))
    assert sorted(f["caso_id"] for f in filas) == ["K1", "K2", "K3", "K4"] and all(f["resultado"] == "pasa" for f in filas)
    assert "| 4 | 4 | 100.0 %" in csv_2.with_suffix(".md").read_text(encoding="utf-8")  # K1 cuenta una sola vez


def test_limite_toma_una_muestra_pequena(evaluador_aislado, monkeypatch):
    _, llamados = evaluador_aislado
    monkeypatch.setattr(evaluar, "correr", lambda caso, config, llm, intento: llamados.append(caso["id"]) or _fila(caso))
    monkeypatch.setattr(sys, "argv", ["evaluar.py", "--pausa", "0", "--limite", "2"])
    evaluar.main()
    assert llamados == ["K1", "K2"]


# ── Arranque en Windows ──────────────────────────────────────────────────────────────────────────────────────────────
def test_sin_base_de_zonas_horarias_usa_la_fecha_local_en_vez_de_caerse(monkeypatch):
    from datetime import date
    from zoneinfo import ZoneInfoNotFoundError

    from vetagent import fabrica

    def sin_zonas(nombre):
        raise ZoneInfoNotFoundError(nombre)

    monkeypatch.setattr(fabrica, "ZoneInfo", sin_zonas)
    assert fabrica._hoy(Config(zona_horaria="America/New_York")) == date.today()


# ── Muestra I-2: etiquetas de métrica, reanudación sobre la corrida real de C01–C05 y estimación ───────────────────
def test_una_corrida_de_casos_json_usa_las_etiquetas_de_la_bateria_ampliada():
    """La corrida real de C01–C05 se hizo con casos.json (sin «metricas») y la tabla decía «sin casos»."""
    originales = evaluar.cargar_casos("casos.json")
    filas = [{"caso_id": c, "intento": 1, "resultado": "pasa", "razon_fallo": ""} for c in ("C01", "C02", "C03", "C04", "C05")]
    tabla = evaluar.resumen_metas(originales, filas, "en_vivo")
    assert "| Identificación correcta de la mascota (meta de la ficha ≥ 97 %) | 3 | 3 | 100.0 %" in tabla  # C01 C02 C03
    assert "| Factura o pago correcto (meta ≥ 95 %) | 3 | 3 | 100.0 %" in tabla                        # C01 C02 C03
    assert "| Documentos al destinatario y paciente correctos (meta 100 %) | 2 | 2 | 100.0 %" in tabla  # C02 C04


def test_una_fila_repetida_cuenta_una_sola_vez_y_vale_la_ultima():
    filas = [{"caso_id": "C01", "intento": "1", "resultado": "falla", "razon_fallo": "x"},
             {"caso_id": "C01", "intento": 1, "resultado": "pasa", "razon_fallo": ""}]
    assert "| Factura o pago correcto (meta ≥ 95 %) | 1 | 1 | 100.0 %" in evaluar.resumen_metas([], filas, "en_vivo")
    assert len(evaluar.filas_validas(filas)) == 1


def test_la_muestra_cubre_lo_pedido_y_no_repite_c01_a_c05():
    por_id = {c["id"]: c for c in evaluar.cargar_casos(evaluar.CATALOGO)}
    muestra = [por_id[i] for i in evaluar.MUESTRA]  # todos existen
    metricas = {m for c in muestra for m in c["metricas"]}
    assert {"mascota", "factura_pago", "documentos"} <= metricas
    assert any(c["categoria"] == "sin_aprobacion" for c in muestra)
    assert any(c["tipo_prueba"] == "seguridad" for c in muestra) and any(c["tipo_prueba"] == "robustez" for c in muestra)
    assert not {"C01", "C02", "C03", "C04", "C05"} & set(evaluar.MUESTRA)
    # solo datos inventados de la semilla: ningún correo de la muestra sale de @ejemplo.com
    assert all(c2["de"].endswith("@ejemplo.com") for c in muestra for c2 in c.get("correos_extra", []))


def _corrida_previa(carpeta: Path) -> Path:
    """Copia sintética con la MISMA forma que la corrida real resultados-20261209-111755.csv (sin columna llamadas_modelo)."""
    ruta = carpeta / "resultados" / "resultados-20261209-111755.csv"
    ruta.parent.mkdir(parents=True, exist_ok=True)
    columnas = [c for c in evaluar.COLUMNAS if c != "llamadas_modelo"]
    with ruta.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=columnas)
        w.writeheader()
        for i, (ent, sal) in enumerate([(7350, 87), (10307, 175), (16781, 288), (12948, 176), (10071, 116)], 1):
            w.writerow({"caso_id": f"C0{i}", "tipo_prueba": "funcionamiento", "modelo": "m", "modo": "en_vivo", "intento": 1, "esperado": "-",
                        "obtenido": "", "resultado": "pasa", "razon_fallo": "", "tokens_entrada": ent, "tokens_salida": sal,
                        "costo_usd": 0.0, "latencia_s": 1, "fecha": "2026-12-09T11:17:55"})
    return ruta


def test_estimar_la_muestra_salta_lo_medido_y_calibra_con_tokens_reales(tmp_path, monkeypatch, capsys):
    previa = _corrida_previa(tmp_path)
    monkeypatch.setattr(evaluar, "AQUI", tmp_path)
    (tmp_path / evaluar.CATALOGO).write_text((RAIZ / "evals" / evaluar.CATALOGO).read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(evaluar, "modelo", _no_llamar)
    monkeypatch.setattr(sys, "argv", ["evaluar.py", "--archivo", evaluar.CATALOGO, "--estimar", "--reanudar", previa.name])
    evaluar.main()
    datos = json.loads(capsys.readouterr().out.split("\n\nNo se hizo")[0])
    assert datos["casos"] == 91 and not {"C01", "C02", "C03", "C04", "C05"} & set(datos["por_correr"])
    assert datos["ya_medidos_que_se_saltan"] == ["C01", "C02", "C03", "C04", "C05"]
    cal = datos["calibrado_con_corrida_real"]
    assert cal["casos_medidos"] == 5 and cal["tokens_entrada_por_caso"] == 11491 and cal["tokens_entrada"] == round(57457 / 5 * 91)


def test_la_muestra_reanudada_no_toca_la_corrida_real_ni_repite_c01_a_c05(tmp_path, monkeypatch):
    previa = _corrida_previa(tmp_path)
    huella = hashlib.sha256(previa.read_bytes()).hexdigest()
    (tmp_path / evaluar.CATALOGO).write_text((RAIZ / "evals" / evaluar.CATALOGO).read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(evaluar, "AQUI", tmp_path)
    monkeypatch.setattr(evaluar.Config, "desde_entorno", classmethod(lambda cls: Config()))
    monkeypatch.setenv("GOOGLE_API_KEY", CLAVE_FALSA)
    monkeypatch.setattr(evaluar, "modelo", lambda nombre: SimpleNamespace(callbacks=None))
    corridos: list[str] = []
    monkeypatch.setattr(evaluar, "correr", lambda caso, config, llm, intento: corridos.append(caso["id"]) or _fila(caso))
    monkeypatch.setattr(sys, "argv", ["evaluar.py", "--archivo", evaluar.CATALOGO, "--muestra", "--pausa", "0", "--reanudar", previa.name])
    evaluar.main()
    assert sorted(corridos) == sorted(evaluar.MUESTRA)  # en el orden del archivo de casos
    assert hashlib.sha256(previa.read_bytes()).hexdigest() == huella
    (nuevo,) = [r for r in previa.parent.glob("*.csv") if r != previa]
    ids = [f["caso_id"] for f in csv.DictReader(nuevo.open(encoding="utf-8"))]
    assert ids[:5] == ["C01", "C02", "C03", "C04", "C05"] and sorted(ids[5:]) == sorted(evaluar.MUESTRA) and len(set(ids)) == len(ids)
    tabla = nuevo.with_suffix(".md").read_text(encoding="utf-8")
    # mascota: C01 C02 C03 + N07 N12 N29 N43 ; factura_pago: C01 C02 C03 + N12 N29 N73 ; documentos: C02 C04 + N29 N43 N67
    assert "(meta de la ficha ≥ 97 %) | 7 | 7 |" in tabla and "(meta ≥ 95 %) | 6 | 6 |" in tabla and "(meta 100 %) | 5 | 5 |" in tabla


def test_un_caso_inexistente_se_rechaza_antes_de_llamar(evaluador_aislado, monkeypatch):
    monkeypatch.setattr(evaluar, "modelo", _no_llamar)
    monkeypatch.setattr(sys, "argv", ["evaluar.py", "--casos", "K1", "Z99"])
    with pytest.raises(SystemExit, match="Z99"):
        evaluar.main()


@pytest.mark.parametrize("mensaje", ["429 RESOURCE_EXHAUSTED", "400 API key not valid [API_KEY_INVALID]", "403 PERMISSION_DENIED",
                                     "Billing account not enabled"])
def test_un_error_de_cuota_o_autenticacion_detiene_la_corrida(evaluador_aislado, monkeypatch, mensaje):
    carpeta, llamados = evaluador_aislado

    def correr(caso, config, llm, intento):
        llamados.append(caso["id"])
        if caso["id"] == "K2":
            raise RuntimeError(mensaje)
        return _fila(caso)

    monkeypatch.setattr(evaluar, "correr", correr)
    monkeypatch.setattr(sys, "argv", ["evaluar.py", "--pausa", "0"])
    evaluar.main()
    assert llamados == ["K1", "K2"]  # K3 y K4 no se intentan
    (salida,) = (carpeta / "resultados").glob("*.csv")
    assert [f["caso_id"] for f in csv.DictReader(salida.open(encoding="utf-8"))] == ["K1", "K2"]


def test_otro_error_no_detiene_la_corrida(evaluador_aislado, monkeypatch):
    _, llamados = evaluador_aislado

    def correr(caso, config, llm, intento):
        llamados.append(caso["id"])
        if caso["id"] == "K2":
            raise ValueError("fallo de un caso")
        return _fila(caso)

    monkeypatch.setattr(evaluar, "correr", correr)
    monkeypatch.setattr(sys, "argv", ["evaluar.py", "--pausa", "0"])
    evaluar.main()
    assert llamados == ["K1", "K2", "K3", "K4"]
