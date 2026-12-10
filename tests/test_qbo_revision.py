"""Revisión de la integración de QuickBooks (2026-12-10): consulta desactivada, registro de la herramienta y script OAuth.
Sin red: ni Gemini, ni Telegram, ni Intuit (todo con objetos falsos)."""
from __future__ import annotations

import asyncio
import importlib.util
import io
import json
from pathlib import Path

import httpx
import pytest
from langchain_core.utils.function_calling import convert_to_openai_tool

from vetagent import fabrica
from vetagent.adaptadores.qbo_consultas import ConsultasQuickBooks
from vetagent.agente import INSTRUCCIONES_QBO
from vetagent.bot import Bot
from vetagent.config import Config
from vetagent.estado_turno import QBO_NO_DISPONIBLE, conversar, menciona_quickbooks

from .test_bot_acceso import _AgenteEspia, _update
from .test_qbo_consultas import QboFalso, _config
from .ayudas import guion

RAIZ = Path(__file__).resolve().parents[1]


def _app(s, qbo=None):
    app = fabrica.construir(Config(usuarios_permitidos=frozenset({111})), llm=guion("ok"), servicios=s)
    app.herramientas.qbo = qbo
    app.agente = _AgenteEspia()  # cuenta si se llamó al modelo
    return app


# ── 1. Consulta desactivada: nunca se sustituyen datos de QuickBooks por los de la demo ─────────────────────────
@pytest.mark.parametrize("texto", ["Consulta las facturas pendientes de QuickBooks", "¿qué dice quickbooks de los saldos?",
                                   "Muéstrame las facturas de Quick Books", "¿Cuánto debe la factura QBO-1037?",
                                   "Revisa en QBO las facturas", "facturas de quick-books"])
def test_desactivada_responde_que_no_esta_disponible_sin_llamar_al_modelo(s, texto):
    app = _app(s)
    estado = conversar(app, 111, texto, usuario_id=111)
    assert estado.respuesta == QBO_NO_DISPONIBLE and app.agente.llamadas == 0
    assert "Toby" not in estado.respuesta and "$" not in estado.respuesta  # ningún dato de la demo
    assert estado.llamadas == [] and estado.propuestas == [] and app.cola.pendientes(111) == []
    assert [e["evento"] for e in app.cola.auditoria][-1] == "qbo_no_disponible"


@pytest.mark.parametrize("texto", ["¿Cuál fue la última factura de Toby?", "Hoy vi a Toby, le hice acupuntura",
                                   "Luna pagó por transferencia", "¿Qué facturas tiene pendientes Luna Pérez?",
                                   "Busca libros de quickstart", "el paciente se llama Booker"])
def test_desactivada_no_afecta_las_consultas_normales_de_la_demo(s, texto):
    app = _app(s)
    conversar(app, 111, texto, usuario_id=111)
    assert app.agente.llamadas == 1 and not menciona_quickbooks(texto)


def test_activada_la_pregunta_si_llega_al_modelo(s, tmp_path):
    app = _app(s, qbo=QboFalso(tmp_path))
    conversar(app, 111, "Consulta las facturas pendientes de QuickBooks", usuario_id=111)
    assert app.agente.llamadas == 1


@pytest.mark.parametrize("alcance", ["correos", "documento", "sistema"])
def test_el_aviso_solo_responde_a_la_dra_no_a_textos_de_terceros(s, alcance):
    app = _app(s)
    conversar(app, 111, "Un cliente menciona QuickBooks en su correo", usuario_id=111, alcance=alcance)
    assert app.agente.llamadas == 1  # el turno sigue su curso normal (y la herramienta no existe)


def test_por_telegram_el_usuario_autorizado_recibe_el_aviso_y_el_intruso_nada(s):
    bot = Bot(_app(s))
    u = _update(111, 111, "Consulta las facturas pendientes de QuickBooks")
    asyncio.run(bot.texto(u, None))
    assert u.effective_chat.enviados == [QBO_NO_DISPONIBLE] and bot.app.agente.llamadas == 0
    intruso = _update(999, 999, "Consulta las facturas pendientes de QuickBooks")
    asyncio.run(bot.texto(intruso, None))
    assert intruso.effective_message.respuestas == ["Este asistente es privado."] and intruso.effective_chat.enviados == []


def test_ningun_caso_de_evaluacion_menciona_quickbooks():
    """El aviso no puede cambiar ningún resultado de la batería de 96 (ni de los 13 originales)."""
    for archivo in ("casos.json", "casos_ampliados.json"):
        texto = (RAIZ / "evals" / archivo).read_text(encoding="utf-8")
        assert not menciona_quickbooks(texto), archivo


# ── 3. La herramienta queda registrada para Gemini cuando se activa ──────────────────────────────────────────────
def test_activada_la_herramienta_queda_registrada_con_el_esquema_minimo_y_la_regla_11(s, tmp_path, monkeypatch):
    config = _config(tmp_path)  # qbo_consultas=True, tokens falsos en tmp_path; ConsultasQuickBooks no se conecta al crearse
    extras = []
    original = fabrica.crear_agente
    monkeypatch.setattr(fabrica, "crear_agente", lambda *a, **k: extras.append(k.get("extra")) or original(*a, **k))
    app = fabrica.construir(config, llm=guion("ok"), servicios=s)
    assert isinstance(app.herramientas.qbo, ConsultasQuickBooks)
    [h] = [h for h in app.herramientas.lista() if h.name == "consultar_facturas_quickbooks"]
    esquema = convert_to_openai_tool(h)["function"]
    assert set(esquema["parameters"]["properties"]) == {"solo_pendientes", "limite"}  # lo que ve Gemini
    assert extras == [INSTRUCCIONES_QBO]
    # el resto de las herramientas, intactas
    assert {"buscar_mascota", "historial_facturas", "proponer_factura", "proponer_pago", "proponer_envio_documentos"} <= {
        x.name for x in app.herramientas.lista()}


# ── 2. Script OAuth: no imprime la URL ni datos sensibles ────────────────────────────────────────────────────────
def _script():
    spec = importlib.util.spec_from_file_location("qbo_autorizar", RAIZ / "scripts" / "qbo_autorizar.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)  # solo define funciones: main() no corre al importar
    return modulo


CLIENTE, SECRETO, ESTADO, CODIGO, REALM = "ID-cliente-ABC", "secreto-XYZ", "estado-123", "codigo-456", "9130350000001234"


def _llamar(manejador_cls, ruta):
    h = manejador_cls.__new__(manejador_cls)
    h.path, h.wfile = ruta, io.BytesIO()
    h.send_response = h.send_header = h.end_headers = lambda *a, **k: None
    h.do_GET()
    return h.wfile.getvalue().decode()


def _preparar(monkeypatch, tmp_path, abre=True, respuesta=None):
    mod = _script()
    monkeypatch.setattr(mod.secrets, "token_urlsafe", lambda n: ESTADO)
    monkeypatch.setattr(mod.webbrowser, "open", lambda url: abre)

    class ServidorFalso:
        def __init__(self, direccion, manejador_cls):
            self.manejador_cls, self.vueltas = manejador_cls, 0

        def handle_request(self):  # primero un callback con «state» falso (ataque CSRF), luego el bueno
            self.vueltas += 1
            estado = "otro" if self.vueltas == 1 else ESTADO
            _llamar(self.manejador_cls, f"/callback?state={estado}&code={CODIGO}&realmId={REALM}")

        def server_close(self):
            pass

    monkeypatch.setattr(mod, "HTTPServer", ServidorFalso)
    enviados = []
    respuesta = respuesta or httpx.Response(200, json={"access_token": "AT-real", "refresh_token": "RT-real", "expires_in": 3600})
    monkeypatch.setattr(mod.httpx, "post", lambda url, **k: enviados.append((url, k["data"])) or respuesta)
    config = Config(qbo_client_id=CLIENTE, qbo_client_secret=SECRETO, qbo_redirect_uri="http://localhost:8765/callback",
                    qbo_tokens_file=tmp_path / ".qbo_tokens.json")
    return mod, config, enviados


def _sin_datos_sensibles(salida: str) -> None:
    for valor in (CLIENTE, SECRETO, ESTADO, CODIGO, REALM, "AT-real", "RT-real", "appcenter.intuit.com"):
        assert valor not in salida, valor


def test_el_script_oauth_no_imprime_url_ni_datos_sensibles_y_guarda_los_tokens(monkeypatch, tmp_path, capsys):
    mod, config, enviados = _preparar(monkeypatch, tmp_path)
    assert mod.main([], config) == 0
    salida = capsys.readouterr().out
    _sin_datos_sensibles(salida)
    assert "…1234" in salida  # solo los 4 últimos dígitos de la compañía
    guardado = json.loads(config.qbo_tokens_file.read_text())
    assert guardado["realm_id"] == REALM and guardado["refresh_token"] == "RT-real"
    # mismo flujo OAuth: intercambio del código con el redirect_uri configurado; el «state» falso se ignoró
    assert enviados == [(mod.TOKENS, {"grant_type": "authorization_code", "code": CODIGO, "redirect_uri": config.qbo_redirect_uri})]


def test_si_el_navegador_no_abre_sugiere_mostrar_url_y_solo_entonces_la_imprime(monkeypatch, tmp_path, capsys):
    mod, config, _ = _preparar(monkeypatch, tmp_path, abre=False)
    mod.main([], config)
    salida = capsys.readouterr().out
    _sin_datos_sensibles(salida)
    assert "--mostrar-url" in salida
    mod, config, _ = _preparar(monkeypatch, tmp_path, abre=False)
    mod.main(["--mostrar-url"], config)
    assert "appcenter.intuit.com" in capsys.readouterr().out  # solo cuando se pide explícitamente


def test_un_error_de_intuit_no_muestra_el_cuerpo_de_la_respuesta(monkeypatch, tmp_path, capsys):
    malo = httpx.Response(400, json={"error": "invalid_grant", "detalle": f"code={CODIGO} client={CLIENTE}"})
    mod, config, _ = _preparar(monkeypatch, tmp_path, respuesta=malo)
    assert mod.main([], config) == 2
    salida = capsys.readouterr().out
    _sin_datos_sensibles(salida)
    assert "invalid_grant" in salida and not config.qbo_tokens_file.exists()


def test_el_callback_rechaza_un_state_distinto_y_otras_rutas(monkeypatch, tmp_path):
    mod = _script()
    resultado: dict = {}
    cls = mod.manejador("/callback", ESTADO, resultado)
    assert "Algo falló" in _llamar(cls, f"/callback?state=otro&code={CODIGO}&realmId={REALM}") and resultado == {}
    assert "Listo" in _llamar(cls, f"/callback?state={ESTADO}&code={CODIGO}&realmId={REALM}")
    assert resultado == {"code": CODIGO, "realm_id": REALM}


# ── 4. Verificación de seguridad: archivos ignorados y sin secretos en lo nuevo ──────────────────────────────────
def test_env_y_tokens_oauth_estan_excluidos_de_git():
    import subprocess

    r = subprocess.run(["git", "check-ignore", ".env", ".qbo_tokens.json", "datos/estado.sqlite3"], cwd=RAIZ,
                       capture_output=True, text=True)
    if r.returncode == 128:
        pytest.skip("no es un repositorio git")
    assert r.stdout.split() == [".env", ".qbo_tokens.json", "datos/estado.sqlite3"]
