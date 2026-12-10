"""Fase 3.4 — Protección de la información: dueño correcto, destinatario correcto, archivos por chat, nombres seguros y secretos."""
import json
import re
from pathlib import Path

import pytest

from vetagent.adaptadores.memoria import CarteroArchivo
from vetagent.aprobaciones import ErrorNegocio
from vetagent.config import Config
from vetagent.modelos import Adjunto, Correo, CorreoSaliente

RAIZ = Path(__file__).resolve().parents[1]


def test_cada_envio_va_solo_al_dueno_de_la_factura_con_documentos_de_su_mascota(s):
    pagadas = [f for d in range(1, 7) for f in s.conta.facturas_de_cliente(f"C{d}") if f.pagada]
    assert len(pagadas) == 6
    for f in pagadas:
        _, datos = s.preparar_envio(f.id, pago_pendiente=False)
        s.ejecutar_envio(datos)
        correo = s.cartero.enviados[-1]
        m = s.mascota_de_factura(f)
        assert correo.para == m.dueno.email
        assert all(a.nombre.startswith(m.nombre_completo + " |") and f.fecha in a.nombre for a in correo.adjuntos)


def test_al_ejecutar_se_revalida_que_la_mascota_sea_del_dueno_de_la_factura(s):
    """Defensa en profundidad (D-1): si los datos de una propuesta llegaran alterados, no sale el documento de otro cliente."""
    with pytest.raises(ErrorNegocio, match="no es de"):
        s.ejecutar_envio({"factura_id": "101", "mascota_id": 4})  # factura de Toby, mascota de Camila
    assert s.cartero.enviados == []


def test_al_ejecutar_una_respuesta_se_revalida_la_factura_adjunta(s):
    with pytest.raises(ErrorNegocio, match="otro cliente"):
        s.ejecutar_respuesta({"correo_id": 1, "texto": "Adjunto", "factura_id": "101"})  # Sofía no es dueña de Toby
    assert s.cartero.enviados == [] and s.correo(1).estado == "nuevo"


@pytest.mark.parametrize("remitente", ["sin-arroba", "x@y.com\r\nBcc: todos@ejemplo.com", "", "a b@c.com"])
def test_no_se_responde_a_una_direccion_invalida(s, remitente):
    s.buzon._correos[40] = Correo(40, remitente, "Hola", "¿Abren el sábado?", "2026-12-04T08:00:00")
    with pytest.raises(ErrorNegocio, match="dirección"):
        s.preparar_respuesta(40, "La clínica le confirmará.", None)


def test_el_asunto_de_un_correo_externo_no_inyecta_cabeceras(s):
    s.buzon._correos[41] = Correo(41, "laura.gomez@ejemplo.com", "Hola\r\nBcc: todos@ejemplo.com", "¿Abren el sábado?", "2026-12-04")
    _, datos = s.preparar_respuesta(41, "La clínica le confirmará.", None)
    s.ejecutar_respuesta(datos)
    assert "\r" not in s.cartero.enviados[0].asunto and "\n" not in s.cartero.enviados[0].asunto


def test_un_pdf_recibido_solo_lo_puede_guardar_el_chat_que_lo_envio(s):
    archivo_id = s.recibir_archivo("informe.pdf", b"%PDF-1.4", chat_id=1)
    with pytest.raises(ErrorNegocio, match="otro chat"):
        s.preparar_guardado(6, archivo_id, "informe_medico", "2026-12-04", chat_id=2)
    _, datos = s.preparar_guardado(6, archivo_id, "informe_medico", "2026-12-04", chat_id=1)
    assert "Guardado" in s.ejecutar_guardado(datos)
    with pytest.raises(ErrorNegocio, match="archivo"):
        s.ejecutar_guardado(datos)  # ya no está: no se guarda dos veces


def test_los_ids_de_archivo_no_se_pisan(s, monkeypatch):
    import vetagent.servicios as servicios

    valores = iter(["aaaaaa", "aaaaaa", "bbbbbb"])
    monkeypatch.setattr(servicios.secrets, "token_hex", lambda n=None: next(valores))
    a = s.recibir_archivo("a.pdf", b"A", chat_id=1)
    b = s.recibir_archivo("b.pdf", b"B", chat_id=1)
    assert a != b and s.archivos[a].contenido == b"A" and s.archivos[b].contenido == b"B"


def test_cartero_de_archivo_usa_nombres_seguros_y_no_sale_de_su_carpeta(tmp_path):
    """Hallazgo E-1: en Windows «|» no se permite en nombres de archivo, y el remitente externo iba directo a la ruta."""
    carpeta = tmp_path / "salida"
    cartero = CarteroArchivo(carpeta)
    cartero.enviar(CorreoSaliente("laura.gomez@ejemplo.com", "a", "b", [Adjunto("Toby Gómez | Invoice | TrueBalance | 2026-11-20.pdf", b"%PDF")]))
    cartero.enviar(CorreoSaliente("../../fuera@x.com", "a", "b", [Adjunto("..\\..\\x.pdf", b"%PDF")]))
    creados = list(tmp_path.rglob("*"))
    assert all(p.resolve().is_relative_to(carpeta.resolve()) for p in creados if p != carpeta)
    assert not [p.name for p in carpeta.iterdir() if re.search(r'[<>:"/\\|?*]', p.name)]
    registros = [json.loads(p.read_text(encoding="utf-8")) for p in carpeta.glob("*.json")]
    assert sorted(r["para"] for r in registros) == ["../../fuera@x.com", "laura.gomez@ejemplo.com"]


def test_aviso_si_la_factura_ya_se_envio(s):
    _, datos = s.preparar_envio("101", pago_pendiente=False)
    s.ejecutar_envio(datos)
    resumen, _ = s.preparar_envio("101", pago_pendiente=False)
    assert "ya se envió" in resumen


def test_aviso_si_el_correo_ya_fue_respondido(s):
    _, datos = s.preparar_respuesta(3, "La clínica le confirmará el horario.", None)
    s.ejecutar_respuesta(datos)
    resumen, _ = s.preparar_respuesta(3, "Le confirmo otra vez.", None)
    assert "ya fue respondido" in resumen


def test_la_configuracion_no_muestra_claves_al_imprimirse():
    c = Config(telegram_token="tg-secreto", supabase_key="sb-secreto", qbo_client_secret="qbo-secreto", email_pass="pass-secreto")
    assert "secreto" not in repr(c) and "secreto" not in str(c)


_PATRONES_SECRETOS = {
    "clave de Google": r"AIza[0-9A-Za-z_\-]{35}",
    "token de Telegram": r"\b\d{8,10}:[A-Za-z0-9_\-]{35}\b",
    "JWT (Supabase)": r"eyJ[A-Za-z0-9_\-]{15,}\.[A-Za-z0-9_\-]{15,}\.",
    "clave privada": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "clave sk-": r"\bsk-[A-Za-z0-9]{20,}",
}


def test_no_hay_credenciales_en_el_codigo_ni_en_la_documentacion():
    archivos = [p for carpeta in ("src", "scripts", "evals", "tests", "docs", "supabase") for p in (RAIZ / carpeta).rglob("*")
                if p.is_file() and p.suffix in {".py", ".md", ".json", ".sql", ".txt", ".csv", ".toml"}]
    archivos += [RAIZ / "README.md", RAIZ / ".env.example", RAIZ / "requirements.txt"]
    hallados = [f"{p.relative_to(RAIZ)} ({nombre})" for p in archivos for nombre, patron in _PATRONES_SECRETOS.items()
                if re.search(patron, p.read_text(encoding="utf-8", errors="ignore"))]
    assert hallados == []  # solo nombres de archivo: nunca se imprime el valor
    ejemplo = dict(l.split("=", 1) for l in (RAIZ / ".env.example").read_text(encoding="utf-8").splitlines() if "=" in l and not l.startswith("#"))
    for clave in ("GOOGLE_API_KEY", "TELEGRAM_BOT_TOKEN", "SUPABASE_KEY", "QBO_CLIENT_SECRET", "EMAIL_PASS"):
        assert ejemplo[clave].strip() == "", clave
    assert ".env" in (RAIZ / ".gitignore").read_text(encoding="utf-8").split() and ".qbo_tokens.json" in (RAIZ / ".gitignore").read_text(encoding="utf-8")


def test_toda_propuesta_de_una_mascota_homonima_lo_advierte(s):
    """Control C-11: la aclaración de «cuál Luna» depende del modelo; este aviso en la propuesta, no."""
    luna_rojas = 4
    borrador = s.borrador_factura(luna_rojas, True, [], [], False)
    assert any("otra mascota llamada Luna (de Andrés Pérez)" in a for a in borrador.advertencias)
    resumen_pago, _ = s.preparar_pago(luna_rojas, "efectivo")
    resumen_envio, _ = s.preparar_envio("105", pago_pendiente=True)
    assert "confirma que es la de Camila Rojas" in resumen_pago and "confirma que es la de Camila Rojas" in resumen_envio
    toby = 1
    assert not any("otra mascota" in a for a in s.borrador_factura(toby, True, [], [], False).advertencias)
