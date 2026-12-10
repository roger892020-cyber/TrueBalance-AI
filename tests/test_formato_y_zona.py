"""Correcciones finales (2026-12-10): texto plano en Telegram (sin «**» de Gemini) y zona horaria de Florida con tzdata.
Sin red: ni Gemini, ni Telegram, ni QuickBooks."""
from __future__ import annotations

import asyncio
import re
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from langchain_core.messages import AIMessage

from vetagent import fabrica
from vetagent.bot import Bot, texto_plano
from vetagent.config import Config

from .ayudas import guion
from .test_bot_acceso import _update

RAIZ = Path(__file__).resolve().parents[1]


# ── 1. Texto plano en Telegram ───────────────────────────────────────────────────────────────────────────────────
RESPUESTA_GEMINI = ("Según **QuickBooks Sandbox** hay **20** facturas pendientes. Estas son 3:\n"
                    "* **QBO-1037** · cliente: Amy's Bird Sanctuary · total **$362.07** · saldo **$362.07** · **PENDIENTE**\n"
                    "*   **QBO-1036** · total $477.50 · __vencida__\n"
                    "- QBO-1035 · total $314.28\n"
                    "## Resumen\n"
                    "Usa `limite` para ver más.")


def test_quita_las_marcas_de_formato_sin_cambiar_los_datos():
    limpio = texto_plano(RESPUESTA_GEMINI)
    assert "**" not in limpio and "__" not in limpio and "`" not in limpio and "##" not in limpio
    assert limpio.splitlines()[1].startswith("• QBO-1037") and limpio.splitlines()[3] == "• QBO-1035 · total $314.28"
    # los datos quedan idénticos: mismos números, montos, códigos y estados, en el mismo orden
    datos = re.compile(r"QBO-\d+|\$[\d,]+\.\d{2}|\b\d+\b|PENDIENTE|vencida|Amy's Bird Sanctuary")
    assert datos.findall(limpio) == datos.findall(RESPUESTA_GEMINI)


@pytest.mark.parametrize("texto", [
    "2 * 3 = 6 y 4*5 = 20",                       # asteriscos sueltos de una operación
    "Archivo informe_medico_toby_2026-11-20.pdf",  # guiones bajos en un nombre
    "Fecha 2026-11-14, saldo -$5.00",              # guiones de fechas y signos
    "La propuesta 1a2b3c4d quedó pendiente.",
    "",
])
def test_no_toca_texto_sin_formato(texto):
    assert texto_plano(texto) == texto


def test_none_no_rompe():
    assert texto_plano(None) == ""


class _AgenteMarkdown:
    def __init__(self, texto):
        self.texto = texto

    def invoke(self, *args, **kwargs):
        return {"messages": [AIMessage(self.texto)]}


def test_el_bot_envia_la_respuesta_de_gemini_sin_asteriscos(s):
    app = fabrica.construir(Config(usuarios_permitidos=frozenset({111})), llm=guion("x"), servicios=s)
    app.agente = _AgenteMarkdown(RESPUESTA_GEMINI)
    u = _update(111, 111, "¿Cuántas facturas pendientes hay en QuickBooks?")
    app.herramientas.qbo = object()  # consulta «activada» para que el turno llegue al modelo (no se consulta nada)
    asyncio.run(Bot(app).texto(u, None))
    [enviado] = u.effective_chat.enviados
    assert enviado == texto_plano(RESPUESTA_GEMINI) and "**" not in enviado and "$362.07" in enviado


def test_las_propuestas_del_codigo_se_muestran_igual(s):
    """El resumen de una propuesta lo escribe el código, no el modelo: no se le aplica la limpieza."""
    app = fabrica.construir(Config(usuarios_permitidos=frozenset({111})), llm=guion("x"), servicios=s)
    resumen, datos = s.preparar_pago(4, "efectivo")
    accion = app.cola.proponer(111, "pago", resumen, datos)
    u = _update(111, 111)
    asyncio.run(Bot(app)._mostrar(u, accion))
    assert u.effective_chat.enviados == [accion.resumen]


# ── 2. Zona horaria de Florida ───────────────────────────────────────────────────────────────────────────────────
def test_tzdata_esta_declarada_e_instalada():
    assert re.search(r"^tzdata\b", (RAIZ / "requirements.txt").read_text(encoding="utf-8"), re.MULTILINE)
    ZoneInfo("America/New_York")  # sin tzdata, en Windows esto lanza ZoneInfoNotFoundError


@pytest.mark.parametrize("local,abreviatura,desfase", [
    (datetime(2026, 1, 15, 12), "EST", -5), (datetime(2026, 7, 15, 12), "EDT", -4),
    (datetime(2026, 3, 8, 3, 30), "EDT", -4),   # justo después del cambio de marzo
    (datetime(2026, 11, 1, 3, 0), "EST", -5),   # después del cambio de noviembre
])
def test_horario_de_verano_de_florida(local, abreviatura, desfase):
    t = local.replace(tzinfo=ZoneInfo("America/New_York"))
    assert t.tzname() == abreviatura and t.utcoffset().total_seconds() == desfase * 3600


class _Reloj(datetime):
    instante = datetime(2026, 1, 1, tzinfo=timezone.utc)

    @classmethod
    def now(cls, tz=None):
        return cls.instante.astimezone(tz)


@pytest.mark.parametrize("utc,hoy", [
    (datetime(2026, 12, 10, 3, 30), "2026-12-09"),  # 22:30 EST del día anterior en Florida
    (datetime(2026, 7, 15, 3, 30), "2026-07-14"),   # 23:30 EDT del día anterior
    (datetime(2026, 7, 15, 4, 30), "2026-07-15"),   # 00:30 EDT: con horario fijo de invierno (EST) aún sería el 14
])
def test_la_fecha_de_hoy_de_la_clinica_usa_la_zona_de_florida(monkeypatch, caplog, utc, hoy):
    monkeypatch.setattr(_Reloj, "instante", utc.replace(tzinfo=timezone.utc))
    monkeypatch.setattr(fabrica, "datetime", _Reloj)
    with caplog.at_level("WARNING"):
        assert fabrica._hoy(Config()).isoformat() == hoy
    assert "zona horaria" not in caplog.text  # ya no se usa la fecha local del equipo como respaldo
