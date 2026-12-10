"""Fase final — Preparación para las integraciones, SIN conectarse: importaciones, credenciales faltantes, secretos fuera de
los registros, modo demo sin servicios externos y política por defecto de la copia."""
import importlib
import logging

import pytest

import vetagent.config as config_mod
from vetagent.config import Config
from vetagent.seguridad import FiltroSecretos


@pytest.mark.parametrize("modulo", ["vetagent.bot", "vetagent.adaptadores.qbo", "vetagent.adaptadores.supabase_repo",
                                    "vetagent.adaptadores.correo_smtp", "vetagent.persistencia", "vetagent.fabrica", "vetagent.agente"])
def test_todos_los_modulos_se_importan_con_las_dependencias_instaladas(modulo):
    importlib.import_module(modulo)


def _entorno(monkeypatch, **variables):
    monkeypatch.setattr(config_mod, "load_dotenv", lambda *a, **k: None)  # no leer un .env real
    for nombre in ("GOOGLE_API_KEY", "TELEGRAM_BOT_TOKEN", "URGENTE_REQUIERE_APROBACION", "PERSISTENCIA", "MODO", "SUPABASE_URL",
                   "SUPABASE_KEY", "QBO_CLIENT_ID", "QBO_CLIENT_SECRET", "ENVIAR_CORREOS", "CORREO_PRUEBA"):
        monkeypatch.delenv(nombre, raising=False)
    for k, v in variables.items():
        monkeypatch.setenv(k, v)
    return Config.desde_entorno()


def test_la_copia_de_demo_usa_por_defecto_urgente_con_aprobacion(monkeypatch):
    assert _entorno(monkeypatch).urgente_requiere_aprobacion is True
    assert _entorno(monkeypatch, URGENTE_REQUIERE_APROBACION="0").urgente_requiere_aprobacion is False  # modo original
    assert Config().urgente_requiere_aprobacion is True


def test_faltantes_nombra_variables_y_nunca_valores(monkeypatch):
    c = _entorno(monkeypatch)
    assert c.faltantes("bot") == ["GOOGLE_API_KEY", "TELEGRAM_BOT_TOKEN"]
    c = _entorno(monkeypatch, MODO="real", GOOGLE_API_KEY="clave-falsa-123", TELEGRAM_BOT_TOKEN="tok-falso-123")
    faltan = c.faltantes("bot")
    assert {"SUPABASE_URL", "SUPABASE_KEY", "QBO_CLIENT_ID", "QBO_CLIENT_SECRET"} <= set(faltan)
    assert not any("falso" in f for f in faltan)
    c = _entorno(monkeypatch, ENVIAR_CORREOS="1")
    assert "CORREO_PRUEBA" in c.faltantes("bot")


def test_el_bot_se_niega_a_arrancar_sin_credenciales_con_un_mensaje_claro(monkeypatch):
    import vetagent.bot as bot

    _entorno(monkeypatch)
    monkeypatch.setattr(bot, "construir", lambda *a, **k: pytest.fail("no debe construir el modelo sin credenciales"))
    with pytest.raises(SystemExit, match="GOOGLE_API_KEY, TELEGRAM_BOT_TOKEN"):
        bot.main()


def test_los_secretos_no_aparecen_en_los_registros(caplog):
    token = "123456:AA-token-de-prueba-falso"
    registro = logging.getLogger("prueba.secretos")
    filtro = FiltroSecretos([token, "clave-supabase-falsa"])
    registro.addFilter(filtro)
    try:
        with caplog.at_level(logging.INFO, logger="prueba.secretos"):
            registro.info("GET https://api.telegram.org/bot%s/getUpdates", token)
            try:
                raise RuntimeError(f"fallo con clave-supabase-falsa en {token}")
            except RuntimeError:
                registro.exception("error")
        texto = caplog.text
        assert token not in texto and "clave-supabase-falsa" not in texto and "***" in texto
    finally:
        registro.removeFilter(filtro)


def test_los_secretos_configurados_se_recogen_sin_imprimirse(monkeypatch):
    c = _entorno(monkeypatch, TELEGRAM_BOT_TOKEN="tok-falso-123456", GOOGLE_API_KEY="gkey-falsa-123456")
    assert set(c.secretos()) == {"tok-falso-123456", "gkey-falsa-123456"}
    assert "tok-falso" not in repr(c)


def test_el_modo_demo_no_necesita_quickbooks_ni_supabase_y_no_envia_correos(tmp_path, monkeypatch):
    import sys

    from vetagent.adaptadores.memoria import CarteroArchivo
    from vetagent.fabrica import servicios_demo

    for m in ("vetagent.adaptadores.qbo", "vetagent.adaptadores.supabase_repo", "vetagent.adaptadores.correo_smtp"):
        monkeypatch.delitem(sys.modules, m, raising=False)
    import smtplib

    monkeypatch.setattr(smtplib, "SMTP", lambda *a, **k: pytest.fail("no se debe abrir SMTP en modo demo"))
    s = servicios_demo(Config(), cartero=CarteroArchivo(tmp_path / "salida"))
    s.ejecutar_envio(s.preparar_envio("101")[1])
    assert list((tmp_path / "salida").glob("*.json"))  # el correo quedó en un archivo local, no salió
    assert "vetagent.adaptadores.qbo" not in sys.modules and "vetagent.adaptadores.supabase_repo" not in sys.modules


def test_el_esquema_de_persistencia_de_supabase_tiene_lo_que_usa_el_adaptador():
    from pathlib import Path

    sql = (Path(config_mod.RAIZ) / "supabase" / "esquema_persistencia.sql").read_text(encoding="utf-8")
    for columna in ("operacion_id", "depende_de", "usuario_id", "estado", "clave"):
        assert columna in sql
    assert "enable row level security" in sql


def test_la_carpeta_de_estado_y_los_secretos_estan_fuera_de_git():
    from pathlib import Path

    ignorado = (Path(config_mod.RAIZ) / ".gitignore").read_text(encoding="utf-8").split()
    assert {"datos/", ".env", ".qbo_tokens.json", "salida_correos/"} <= set(ignorado)
