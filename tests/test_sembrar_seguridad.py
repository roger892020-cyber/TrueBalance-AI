"""Hallazgo de seguridad (2026-12-10): «python scripts/sembrar.py --help» ejecutaba la carga COMPLETA (QuickBooks + Supabase)
porque la única comprobación era «if "--solo-supabase" not in argv». Estas pruebas fijan el comportamiento corregido y el
bloqueo de QuickBooks producción en el adaptador. Todo con falsos: nada se conecta a Supabase, QuickBooks ni internet."""
from __future__ import annotations

import importlib.util
import json
import time
from dataclasses import replace
from pathlib import Path

import httpx
import pytest

import vetagent.adaptadores.qbo as qbo_mod
import vetagent.adaptadores.supabase_repo as repo
from vetagent.adaptadores.qbo import ErrorQuickBooks, QuickBooksSandbox, solo_sandbox
from vetagent.config import Config

from .supabase_falso import SupabaseFalso

RAIZ = Path(__file__).resolve().parents[1]
SECRETA = "sb_secret_" + "x" * 30
CLAVE_QBO = "secreto-qbo-falso-123"
CONFIG_SUPABASE = Config(modo="supabase", supabase_url="https://proyecto-falso.supabase.co", supabase_key=SECRETA)


def _sembrar():
    spec = importlib.util.spec_from_file_location("sembrar_prueba", RAIZ / "scripts" / "sembrar.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


S = _sembrar()
CONFIRMACION = S.CONFIRMACION


@pytest.fixture
def aislado(monkeypatch):
    """Cualquier intento de leer el .env, crear clientes o abrir una conexión hace fallar la prueba."""
    monkeypatch.setattr(Config, "desde_entorno", classmethod(lambda cls: pytest.fail("no debe leer el .env")))
    monkeypatch.setattr(repo, "cliente", lambda config: pytest.fail("no debe crear el cliente de Supabase"))
    monkeypatch.setattr(qbo_mod, "QuickBooksSandbox", lambda *a, **k: pytest.fail("no debe crear el cliente de QuickBooks"))
    monkeypatch.setattr(httpx.Client, "send", lambda *a, **k: pytest.fail("no debe abrir conexiones"))
    return SupabaseFalso()


# ── Ayuda, sin argumentos, desconocidos e incompatibles: nada de .env, clientes, conexiones ni escrituras ──────────
@pytest.mark.parametrize("argv", [["--help"], ["-h"], ["--solo-supabase", "--help"], ["--quickbooks-sandbox", "-h"]])
def test_la_ayuda_solo_muestra_la_ayuda(argv, aislado, capsys):
    assert S.main(argv, sb=aislado) == 0
    salida = capsys.readouterr().out
    assert "--solo-supabase" in salida and "--quickbooks-sandbox" in salida and CONFIRMACION in salida
    assert aislado.operaciones == [] and aislado.subidas == []


def test_sin_argumentos_muestra_la_ayuda_y_no_hace_nada(aislado, capsys):
    assert S.main([], sb=aislado) == 0
    salida = capsys.readouterr().out
    assert "No se hizo nada" in salida and "--solo-supabase" in salida
    assert aislado.operaciones == []


@pytest.mark.parametrize("argv", [
    ["--helpp"], ["--ayuda"], ["--foo"], ["extra"], ["--solo"], ["--quick"],  # desconocidos y abreviaturas
    ["--solo-supabase", "--foo"], ["--solo-supabase", "extra"], ["--confirmar"],
])
def test_un_argumento_desconocido_se_rechaza_antes_de_todo(argv, aislado, capsys):
    assert S.main(argv, sb=aislado) == 2
    assert "error" in capsys.readouterr().err
    assert aislado.operaciones == []


@pytest.mark.parametrize("argv", [
    ["--solo-supabase", "--quickbooks-sandbox"],
    ["--solo-supabase", "--confirmar", CONFIRMACION],
    ["--confirmar", CONFIRMACION],
])
def test_las_combinaciones_incompatibles_se_rechazan(argv, aislado):
    assert S.main(argv, sb=aislado) == 2
    assert aislado.operaciones == []


# ── --solo-supabase ───────────────────────────────────────────────────────────────────────────────────────────────
def test_solo_supabase_carga_supabase_y_nunca_crea_quickbooks(monkeypatch, capsys):
    monkeypatch.setattr(qbo_mod, "QuickBooksSandbox", lambda *a, **k: pytest.fail("no debe crear el cliente de QuickBooks"))
    monkeypatch.setattr(S, "sembrar_qbo", lambda qbo: pytest.fail("no debe sembrar QuickBooks"))
    sb = SupabaseFalso(sembrado=False)
    assert S.main(["--solo-supabase", "--confirmar", "CARGAR-FICTICIOS-also"], CONFIG_SUPABASE, sb) == 0
    assert len(sb.tablas["duenos"]) == 6 and len(sb.tablas["documentos"]) == 7
    assert all(d.get("qbo_customer_id") is None for d in sb.tablas["duenos"])
    assert "QuickBooks no se tocó" in capsys.readouterr().out


# ── --quickbooks-sandbox: MODO=real + confirmación exacta + configuración completa ───────────────────────────────────
class _QboFalso:
    """Imita consulta/crear del adaptador; registra lo que se habría escrito en el sandbox."""

    def __init__(self) -> None:
        self.creados: list[str] = []

    def consulta(self, sql):
        return [{"Id": "1"}] if "FROM Account" in sql else []

    def crear(self, entidad, cuerpo, id_operacion=None):
        self.creados.append(entidad)
        return {"Id": str(len(self.creados)), "TotalAmt": 10.0}


def _config_real(tmp_path, **cambios):
    tokens = tmp_path / "tokens.json"
    tokens.write_text(json.dumps({"realm_id": "123", "access_token": "a", "refresh_token": "r", "expira": time.time() + 3600}))
    base = Config(modo="real", supabase_url="https://proyecto-falso.supabase.co", supabase_key=SECRETA,
                  qbo_client_id="id-falso", qbo_client_secret=CLAVE_QBO, qbo_tokens_file=tokens)
    return replace(base, **cambios)


def _sin_quickbooks(monkeypatch):
    monkeypatch.setattr(qbo_mod, "QuickBooksSandbox", lambda *a, **k: pytest.fail("no debe crear el cliente de QuickBooks"))


def test_quickbooks_bloqueado_con_modo_supabase(monkeypatch, capsys):
    _sin_quickbooks(monkeypatch)
    sb = SupabaseFalso()
    assert S.main(["--quickbooks-sandbox", "--confirmar", CONFIRMACION], CONFIG_SUPABASE, sb) == 2
    assert "exige MODO=real" in capsys.readouterr().out and sb.operaciones == []


@pytest.mark.parametrize("extra", [[], ["--confirmar", "si"], ["--confirmar", CONFIRMACION.lower()], ["--confirmar", ""]])
def test_quickbooks_bloqueado_sin_la_confirmacion_exacta(extra, tmp_path, monkeypatch, capsys):
    _sin_quickbooks(monkeypatch)
    sb = SupabaseFalso()
    assert S.main(["--quickbooks-sandbox", *extra], _config_real(tmp_path), sb) == 2
    assert "Falta la confirmación explícita" in capsys.readouterr().out and sb.operaciones == []


def test_quickbooks_bloqueado_con_configuracion_incompleta_sin_mostrar_valores(tmp_path, monkeypatch, capsys):
    _sin_quickbooks(monkeypatch)
    sb = SupabaseFalso()
    config = _config_real(tmp_path, qbo_client_id="", supabase_url="")
    assert S.main(["--quickbooks-sandbox", "--confirmar", CONFIRMACION], config, sb) == 2
    salida = capsys.readouterr().out
    assert "QBO_CLIENT_ID" in salida and "SUPABASE_URL" in salida and SECRETA not in salida and CLAVE_QBO not in salida
    assert sb.operaciones == []


def test_carga_completa_solo_con_todo_en_regla(tmp_path, monkeypatch, capsys):
    falso = _QboFalso()
    monkeypatch.setattr(qbo_mod, "QuickBooksSandbox", lambda config: falso)
    sb = SupabaseFalso(sembrado=False)
    assert S.main(["--quickbooks-sandbox", "--confirmar", CONFIRMACION], _config_real(tmp_path), sb) == 0
    assert {"Item", "Customer", "Invoice", "Payment"} <= set(falso.creados)
    assert all(d["qbo_customer_id"] for d in sb.tablas["duenos"])  # los dueños quedan enlazados al sandbox
    salida = capsys.readouterr().out
    assert SECRETA not in salida and CLAVE_QBO not in salida


# ── Adaptador QuickBooksSandbox: nunca producción (sin conexiones: MockTransport) ────────────────────────────────────
def _adaptador(tmp_path, realm="123"):
    enviadas: list[httpx.Request] = []

    def responder(peticion):
        enviadas.append(peticion)
        return httpx.Response(200, json={"QueryResponse": {"Customer": []}})

    tokens = tmp_path / "tokens.json"
    tokens.write_text(json.dumps({"realm_id": realm, "access_token": "a", "refresh_token": "r", "expira": time.time() + 3600}))
    qb = QuickBooksSandbox(Config(qbo_tokens_file=tokens), http=httpx.Client(transport=httpx.MockTransport(responder)))
    return qb, enviadas


def test_el_adaptador_usa_el_sandbox(tmp_path):
    qb, enviadas = _adaptador(tmp_path)
    assert qb.consulta("SELECT * FROM Customer") == []
    [peticion] = enviadas
    assert peticion.url.host == "sandbox-quickbooks.api.intuit.com" and peticion.url.scheme == "https"
    assert qbo_mod.HOST_SANDBOX in qbo_mod.API and "//quickbooks.api.intuit.com" not in qbo_mod.API


@pytest.mark.parametrize("api", [
    "https://quickbooks.api.intuit.com/v3/company/{realm}",              # producción
    "http://sandbox-quickbooks.api.intuit.com/v3/company/{realm}",       # sin https
    "https://sandbox-quickbooks.api.intuit.com.evil.example/v3/company/{realm}",
])
def test_el_adaptador_bloquea_produccion_y_otros_hosts_antes_de_enviar(api, tmp_path, monkeypatch):
    qb, enviadas = _adaptador(tmp_path)
    monkeypatch.setattr(qbo_mod, "API", api)
    with pytest.raises(ErrorQuickBooks) as error:
        qb.consulta("SELECT * FROM Customer")
    assert error.value.sin_efecto and "SANDBOX" in str(error.value) and enviadas == []


@pytest.mark.parametrize("realm", ["123@quickbooks.api.intuit.com", "123/../456", "", "abc"])
def test_el_adaptador_rechaza_un_realm_no_numerico(realm, tmp_path):
    qb, enviadas = _adaptador(tmp_path, realm)
    with pytest.raises(ErrorQuickBooks):
        qb.consulta("SELECT * FROM Customer")
    assert enviadas == []


def test_la_renovacion_del_token_tambien_queda_restringida(tmp_path, monkeypatch):
    qb, enviadas = _adaptador(tmp_path)
    qb.tokens["expira"] = 0  # obliga a renovar
    monkeypatch.setattr(qbo_mod, "TOKENS", "https://otro-servicio.example/oauth2/v1/tokens/bearer")
    with pytest.raises(ErrorQuickBooks):
        qb.consulta("SELECT * FROM Customer")
    assert enviadas == []


def test_el_gancho_se_agrega_una_vez_y_conserva_los_del_cliente_inyectado(tmp_path):
    propio = lambda peticion: None  # noqa: E731
    http = httpx.Client(transport=httpx.MockTransport(lambda p: httpx.Response(200)), event_hooks={"request": [propio]})
    tokens = tmp_path / "tokens.json"
    tokens.write_text(json.dumps({"realm_id": "1", "access_token": "a", "refresh_token": "r", "expira": time.time() + 3600}))
    QuickBooksSandbox(Config(qbo_tokens_file=tokens), http=http)
    QuickBooksSandbox(Config(qbo_tokens_file=tokens), http=http)
    assert http.event_hooks["request"] == [solo_sandbox, propio]
