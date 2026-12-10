"""scripts/telegram_preparar.py sin red: nunca muestra el token y solo devuelve remitentes de chats privados."""
import importlib.util
from pathlib import Path

_RUTA = Path(__file__).resolve().parents[1] / "scripts" / "telegram_preparar.py"
_spec = importlib.util.spec_from_file_location("telegram_preparar", _RUTA)
tp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tp)

TOKEN = "1234567890:AAH" + "x" * 32


def test_revisar_no_muestra_valores():
    lineas, listo = tp.revisar({"TELEGRAM_BOT_TOKEN": TOKEN, "TELEGRAM_USUARIOS_PERMITIDOS": "111, abc",
                                "GOOGLE_API_KEY": "clave-secreta-123", "MODO": "demo", "ENVIAR_CORREOS": "0"})
    texto = "\n".join(lineas)
    assert listo
    assert TOKEN not in texto and "clave-secreta-123" not in texto and "111" not in texto
    assert "1 ID(s)" in texto and "se IGNORAN" in texto and "demostración" in texto


def test_revisar_vacio_y_avisos():
    lineas, listo = tp.revisar({"MODO": "real", "ENVIAR_CORREOS": "1"})
    texto = "\n".join(lineas)
    assert not listo
    assert "VACÍO → pégalo" in texto and "nadie será atendido" in texto
    assert "NO es demo" in texto and "saldrían por SMTP" in texto


def test_ocultar_token_y_formas_de_token():
    msg = f"https://api.telegram.org/bot{TOKEN}/getMe falló; otro 987654321:{'B' * 35}"
    limpio = tp.ocultar(msg, TOKEN)
    assert TOKEN not in limpio and "B" * 35 not in limpio and limpio.count("<token oculto>") == 2


def test_solo_remitentes_de_chats_privados():
    upd = [
        {"message": {"chat": {"id": 7, "type": "private"}, "from": {"id": 7, "first_name": "Ana", "username": "ana"}}},
        {"message": {"chat": {"id": 7, "type": "private"}, "from": {"id": 7, "first_name": "Ana"}}},       # repetido
        {"message": {"chat": {"id": -100, "type": "supergroup"}, "from": {"id": 8, "first_name": "Grupo"}}},
        {"message": {"chat": {"id": 9, "type": "private"}, "from": {"id": 10, "first_name": "Raro"}}},     # no coincide
        {"message": {"chat": {"id": 11, "type": "private"}, "from": {"id": 11, "is_bot": True}}},
        {"callback_query": {"from": {"id": 12}}},
    ]
    assert [p["id"] for p in tp.remitentes_privados(upd)] == [7]


class _ClienteFalso:
    """Sustituye a httpx.Client: no hay red. Registra qué métodos de la API se pidieron."""
    pedidos: list = []

    def __init__(self, *a, **k): pass
    def __enter__(self): return self
    def __exit__(self, *a): return False

    def get(self, url, params=None):
        metodo = url.rsplit("/", 1)[-1]
        _ClienteFalso.pedidos.append(metodo)
        datos = {"getMe": {"ok": True, "result": {"username": "OtroBot_bot"}},
                 "getUpdates": {"ok": True, "result": [
                     {"message": {"chat": {"id": 55, "type": "private"}, "from": {"id": 55, "first_name": "Sara"}}}]}}[metodo]
        return type("R", (), {"json": lambda self: datos})()


def test_obtener_id_se_detiene_si_el_bot_no_es_el_esperado(monkeypatch, capsys):
    import httpx
    monkeypatch.setattr(httpx, "Client", _ClienteFalso)
    _ClienteFalso.pedidos = []
    assert tp.obtener_id(TOKEN, "@TrueBalanceVetAI_bot") == 2
    salida = capsys.readouterr().out
    assert _ClienteFalso.pedidos == ["getMe"] and TOKEN not in salida and "OtroBot_bot" in salida


def test_obtener_id_sin_username_esperado_muestra_el_id_sin_el_token(monkeypatch, capsys):
    import httpx
    monkeypatch.setattr(httpx, "Client", _ClienteFalso)
    _ClienteFalso.pedidos = []
    assert tp.obtener_id(TOKEN) == 0
    salida = capsys.readouterr().out
    assert _ClienteFalso.pedidos == ["getMe", "getUpdates"] and "ID 55" in salida and TOKEN not in salida
