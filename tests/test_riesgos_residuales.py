"""Regresión de los tres riesgos residuales corregidos el 2026-12-10. Todo con falsos: nada se conecta a ningún servicio.

1. sembrar.py --solo-supabase: exige MODO=supabase, valida y enmascara el destino, pide una confirmación ligada a él y
   comprueba (solo lectura) el destino antes de escribir.
2. PDF de la siembra: nunca se sobrescriben; un archivo huérfano idéntico solo se registra; uno distinto es un conflicto.
3. Recepción por Telegram: se valida el CONTENIDO del PDF (firma, estructura, tamaño real) antes del agente."""
from __future__ import annotations

import asyncio
import importlib.util
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

import vetagent.adaptadores.qbo as qbo_mod
import vetagent.adaptadores.supabase_repo as repo
from vetagent import fabrica, semilla
from vetagent.adaptadores.memoria import CarteroArchivo
from vetagent.bot import Bot
from vetagent.config import Config
from vetagent.pdf_simple import pdf_de_texto
from vetagent.validacion_pdf import motivo_pdf_invalido

from .ayudas import HOY, guion
from .supabase_falso import ErrorFalso, SupabaseFalso
from .test_telegram_privacidad import _update

RAIZ = Path(__file__).resolve().parents[1]
REF = "abcdefghijklmnopwxyz"  # forma real de una referencia de proyecto (20 letras); inventada
SECRETA = "sb_secret_" + "x" * 30
CONFIG = Config(modo="supabase", supabase_url=f"https://{REF}.supabase.co", supabase_key=SECRETA,
                usuarios_permitidos=frozenset({111}))
FRASE = "CARGAR-FICTICIOS-wxyz"
MB = 1024 * 1024


def _sembrar():
    spec = importlib.util.spec_from_file_location("sembrar_riesgos", RAIZ / "scripts" / "sembrar.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


S = _sembrar()


@pytest.fixture(autouse=True)
def sin_red(monkeypatch):
    monkeypatch.setattr(httpx.Client, "send", lambda *a, **k: pytest.fail("conexión de red no permitida"))
    monkeypatch.setattr(qbo_mod, "QuickBooksSandbox", lambda *a, **k: pytest.fail("no debe usar QuickBooks"))


@pytest.fixture
def sin_cliente(monkeypatch):
    monkeypatch.setattr(repo, "cliente", lambda config: pytest.fail("no debe crear el cliente de Supabase"))


# ══ Riesgo 1: destino de --solo-supabase ═══════════════════════════════════════════════════════════════════════
def test_r1_sin_confirmar_muestra_el_destino_enmascarado_y_no_conecta(sin_cliente, capsys):
    sb = SupabaseFalso(sembrado=False)
    assert S.main(["--solo-supabase"], CONFIG, sb) == 2
    salida = capsys.readouterr().out
    assert "abcd…wxyz" in salida and FRASE in salida
    assert REF not in salida and SECRETA not in salida and "supabase.co" not in salida  # nunca el destino completo
    assert sb.operaciones == []


@pytest.mark.parametrize("modo", ["demo", "real"])
def test_r1_exige_modo_supabase(modo, sin_cliente, capsys):
    sb = SupabaseFalso(sembrado=False)
    assert S.main(["--solo-supabase", "--confirmar", FRASE], replace(CONFIG, modo=modo), sb) == 2
    assert "exige MODO=supabase" in capsys.readouterr().out and sb.operaciones == []


@pytest.mark.parametrize("frase", ["CARGAR-FICTICIOS-abcd", "CARGAR-FICTICIOS-WXYZ", "CARGAR-FICTICIOS-", "CARGAR-FICTICIOS-wxyz "])
def test_r1_una_confirmacion_de_otro_destino_no_vale(frase, sin_cliente):
    sb = SupabaseFalso(sembrado=False)
    assert S.main(["--solo-supabase", "--confirmar", frase], CONFIG, sb) == 2
    assert sb.operaciones == []


def test_r1_la_frase_de_quickbooks_es_incompatible_y_se_rechaza_antes_de_leer_el_env(monkeypatch, sin_cliente):
    monkeypatch.setattr(Config, "desde_entorno", classmethod(lambda cls: pytest.fail("no debe leer el .env")))
    assert S.main(["--solo-supabase", "--confirmar", S.CONFIRMACION], sb=SupabaseFalso()) == 2


@pytest.mark.parametrize("url", [
    "http://abcdefghijklmnopwxyz.supabase.co",          # sin https
    "https://abcdefghijklmnopwxyz.supabase.co.evil.example",
    "https://otro-servidor.example.com",
    "https://abcdefghijklmnopwxyz.supabase.co/rest/v1",  # con ruta
    "",
])
def test_r1_una_url_que_no_es_un_proyecto_supabase_se_rechaza_sin_conectar(url, sin_cliente, capsys):
    sb = SupabaseFalso(sembrado=False)
    assert S.main(["--solo-supabase", "--confirmar", FRASE], replace(CONFIG, supabase_url=url), sb) == 2
    assert "No se escribió nada" in capsys.readouterr().out and sb.operaciones == []


def test_r1_sin_clave_no_conecta(sin_cliente):
    sb = SupabaseFalso(sembrado=False)
    assert S.main(["--solo-supabase", "--confirmar", FRASE], replace(CONFIG, supabase_key=""), sb) == 2
    assert sb.operaciones == []


def test_r1_un_destino_con_otras_personas_no_se_sobrescribe(capsys):
    sb = SupabaseFalso()
    sb.tablas["duenos"][0] = {**sb.tablas["duenos"][0], "nombre": "Persona", "apellido": "Distinta", "email": "otra@ejemplo.com"}
    assert S.main(["--solo-supabase", "--confirmar", FRASE], CONFIG, sb) == 2
    assert "OTRAS personas" in capsys.readouterr().out
    assert sb.escrituras() == [] and sb.tablas["duenos"][0]["nombre"] == "Persona"


def test_r1_un_bucket_publico_detiene_la_carga(capsys):
    sb = SupabaseFalso(sembrado=False)
    sb.bucket_publico = True
    assert S.main(["--solo-supabase", "--confirmar", FRASE], CONFIG, sb) == 2
    assert "PÚBLICO" in capsys.readouterr().out and sb.escrituras() == [] and sb.subidas == []


def test_r1_sin_permisos_en_la_base_no_escribe(capsys):
    sb = SupabaseFalso(sembrado=False)
    sb.denegar = {"duenos"}
    assert S.main(["--solo-supabase", "--confirmar", FRASE], CONFIG, sb) == 2
    salida = capsys.readouterr().out
    assert "42501" in salida and sb.escrituras() == []


def test_r1_con_todo_en_regla_carga_y_solo_muestra_el_destino_enmascarado(capsys):
    sb = SupabaseFalso(sembrado=False)
    assert S.main(["--solo-supabase", "--confirmar", FRASE], CONFIG, sb) == 0
    salida = capsys.readouterr().out
    assert "abcd…wxyz" in salida and REF not in salida and SECRETA not in salida
    assert [len(sb.tablas[t]) for t in ("duenos", "mascotas", "documentos", "correos")] == [6, 7, 7, 3]


def test_r1_la_carga_completa_tambien_comprueba_el_destino_antes_de_tocar_quickbooks(tmp_path, monkeypatch):
    import json
    import time

    creados = []
    monkeypatch.setattr(qbo_mod, "QuickBooksSandbox", lambda config: creados.append("cliente QBO"))
    tokens = tmp_path / "tokens.json"
    tokens.write_text(json.dumps({"realm_id": "1", "access_token": "a", "refresh_token": "r", "expira": time.time() + 3600}))
    config = replace(CONFIG, modo="real", qbo_client_id="id", qbo_client_secret="s", qbo_tokens_file=tokens)
    sb = SupabaseFalso()
    sb.tablas["duenos"][0] = {**sb.tablas["duenos"][0], "email": "otra@ejemplo.com"}
    assert S.main(["--quickbooks-sandbox", "--confirmar", S.CONFIRMACION], config, sb) == 2
    assert creados == [] and sb.escrituras() == []  # ni QuickBooks ni Supabase


def test_r1_enmascarar_nunca_devuelve_la_referencia_completa():
    assert S.enmascarar(REF) == "abcd…wxyz" and S.enmascarar("corto") == "…orto"
    assert S.referencia_proyecto(f"https://{REF}.supabase.co/") == REF and S.referencia_proyecto("https://x.example") is None


# ══ Riesgo 2: PDF de la siembra sin sobrescribir ═══════════════════════════════════════════════════════════════
def _primera_clave() -> tuple[str, bytes]:
    """Clave y contenido del primer informe de la siembra (Toby, 2026-11-20)."""
    from vetagent.archivos import clave_storage
    from vetagent.modelos import Dueno, Mascota

    mascota_id, fecha = semilla.INFORMES[0]
    m = next(x for x in semilla.MASCOTAS if x["id"] == mascota_id)
    d = next(x for x in semilla.DUENOS if x["id"] == m["dueno_id"])
    mascota = Mascota(m["id"], m["nombre"], m["especie"], Dueno(d["id"], d["nombre"], d["apellido"], d["email"]))
    return clave_storage(mascota, "informe_medico", fecha, "-semilla"), pdf_de_texto(semilla.informe_medico(m, d, fecha))


def test_r2_todas_las_subidas_usan_upsert_false_y_nada_se_borra():
    sb = SupabaseFalso(sembrado=False)
    assert S.main(["--solo-supabase", "--confirmar", FRASE], CONFIG, sb) == 0
    assert len(sb.subidas) == 7 and all(o["upsert"] == "false" for _, o in sb.subidas)
    assert not [op for op in sb.operaciones if op[0] in ("delete", "remove")]


def test_r2_repetir_la_carga_no_sube_ni_registra_nada_nuevo():
    sb = SupabaseFalso(sembrado=False)
    assert S.main(["--solo-supabase", "--confirmar", FRASE], CONFIG, sb) == 0
    subidas, filas = len(sb.subidas), len(sb.tablas["documentos"])
    assert S.main(["--solo-supabase", "--confirmar", FRASE], CONFIG, sb) == 0
    assert len(sb.subidas) == subidas == 7 and len(sb.tablas["documentos"]) == filas == 7


def test_r2_un_archivo_huerfano_identico_solo_se_registra(capsys):
    clave, contenido = _primera_clave()
    sb = SupabaseFalso(sembrado=False)
    sb.archivos["documentos"] = {clave: contenido}  # quedó en Storage de una carga interrumpida, sin fila
    assert S.main(["--solo-supabase", "--confirmar", FRASE], CONFIG, sb) == 0
    assert clave not in [r for r, _ in sb.subidas]  # no se volvió a subir
    assert sb.archivos["documentos"][clave] == contenido
    assert [f["archivo"] for f in sb.tablas["documentos"]].count(clave) == 1
    assert "solo se registra" in capsys.readouterr().out


def test_r2_un_archivo_distinto_no_se_sobrescribe_ni_se_registra(capsys):
    clave, _ = _primera_clave()
    ajeno = pdf_de_texto(["OTRO DOCUMENTO FICTICIO"])
    sb = SupabaseFalso(sembrado=False)
    sb.archivos["documentos"] = {clave: ajeno}
    assert S.main(["--solo-supabase", "--confirmar", FRASE], CONFIG, sb) == 1  # termina avisando del conflicto
    assert sb.archivos["documentos"][clave] == ajeno  # intacto
    assert clave not in [f["archivo"] for f in sb.tablas["documentos"]]
    assert len(sb.tablas["documentos"]) == 6  # los demás sí se cargaron
    assert "conflicto" in capsys.readouterr().out


def test_r2_una_fila_con_la_misma_clave_y_otra_ruta_no_se_duplica():
    clave, _ = _primera_clave()
    sb = SupabaseFalso(sembrado=False)
    assert S.main(["--solo-supabase", "--confirmar", FRASE], CONFIG, sb) == 0
    otra = replace(CONFIG, empresa="Otra Clínica")  # cambia el nombre visible (ruta), no la clave de Storage
    assert S.main(["--solo-supabase", "--confirmar", FRASE], otra, sb) == 0
    assert [f["archivo"] for f in sb.tablas["documentos"]].count(clave) == 1 and len(sb.tablas["documentos"]) == 7


def test_r2_otro_error_de_storage_no_registra_la_fila():
    sb = SupabaseFalso(sembrado=False)
    sb.fallar = {"storage"}
    with pytest.raises(ErrorFalso):
        S.main(["--solo-supabase", "--confirmar", FRASE], CONFIG, sb)
    assert sb.tablas["documentos"] == []


@pytest.mark.parametrize("error,esperado", [
    (SimpleNamespace(status=409, code="Duplicate"), True),
    (ErrorFalso("The resource already exists"), True),
    (ErrorFalso("Bucket not found"), False),
    (ErrorFalso("fallo simulado de Storage"), False),
])
def test_r2_reconoce_cuando_el_archivo_ya_existe(error, esperado):
    assert S._ya_existe(error) is esperado


# ══ Riesgo 3: contenido del PDF ════════════════════════════════════════════════════════════════════════════════
VALIDO = pdf_de_texto(["INFORME MEDICO FICTICIO"])
LARGO = pdf_de_texto([f"Linea ficticia numero {i} del informe de prueba" for i in range(200)])


def _con_puntero(pdf: bytes, valor: int) -> bytes:
    inicio = pdf.rindex(b"startxref")
    return pdf[:inicio] + f"startxref\n{valor}\n%%EOF\n".encode()


def _con_flujo_xref() -> bytes:
    """Como los PDF 1.5+ de Word/Chrome: startxref apunta a un OBJETO (flujo /XRef), no a una tabla «xref»."""
    cuerpo = b"%PDF-1.7\n1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n2 0 obj\n<< /Type /Pages /Kids [] /Count 0 >>\nendobj\n"
    xref = len(cuerpo)
    return cuerpo + b"3 0 obj\n<< /Type /XRef /Size 4 /Root 1 0 R /W [1 2 1] /Length 0 >>\nstream\n\nendstream\nendobj\n" \
        + f"startxref\n{xref}\n%%EOF\r\n".encode()


def _actualizacion_incremental() -> bytes:
    """Un PDF editado: se añade una sección nueva con su propia tabla y un segundo %%EOF (vale el último)."""
    inicio = len(VALIDO)
    extra = b"6 0 obj\n<< /Producer (ficticio) >>\nendobj\n"
    xref = inicio + len(extra)
    return VALIDO + extra + f"xref\n6 1\n{inicio:010d} 00000 n \ntrailer\n<< /Size 7 /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()


@pytest.mark.parametrize("contenido", [VALIDO, VALIDO + b"\x00\x00\n", VALIDO.replace(b"%PDF-1.4", b"%PDF-2.0", 1),
                                       VALIDO.replace(b"\n", b"\r\n"), _con_flujo_xref(), _actualizacion_incremental()],
                         ids=["simple", "ceros-al-final", "pdf-2.0", "crlf", "flujo-xref", "incremental"])
def test_r3_un_pdf_valido_pasa(contenido):
    assert motivo_pdf_invalido(contenido, 10 * MB) is None


@pytest.mark.parametrize("contenido,texto", [
    (b"", "vacío"),
    (b"Hola, soy un .txt renombrado", "texto"),
    (b"\x89PNG\r\n\x1a\n....", "PNG"),
    (b"\xff\xd8\xff\xe0....", "JPEG"),
    (b"PK\x03\x04....", "ZIP"),
    (b"<!DOCTYPE html><html>", "HTML"),
    (b"MZ\x90\x00", "programa"),
    (b"%PDF-", "no es un PDF"),                      # solo la firma
    (b"%PDF-1.4 ficticio", "incompleto"),             # firma sin estructura
    (VALIDO[: len(VALIDO) // 2], "incompleto"),       # cortado a la mitad
    (_con_puntero(VALIDO, 10 ** 9), "fuera del archivo"),
    (_con_puntero(LARGO, len(LARGO) // 2), "no está donde dice"),  # apunta al medio del texto, no a la tabla
    (VALIDO.replace(b"/Root", b"/Xoot").replace(b"/Catalog", b"/Xatalog"), "catálogo"),
    (b"%PDF-1.4\nxref\ntrailer\nstartxref\n9\n%%EOF\n", "objetos"),
])
def test_r3_lo_invalido_se_rechaza_con_un_motivo_claro(contenido, texto):
    motivo = motivo_pdf_invalido(contenido, 10 * MB)
    assert motivo and texto in motivo


def test_r3_el_tamano_se_comprueba_antes_de_analizar():
    enorme = b"%PDF-1.4\n" + b"0" * (11 * MB)
    assert "MB" in motivo_pdf_invalido(enorme, 10 * MB)


# — por Telegram: nada inválido llega al agente, a la cola ni a Supabase —
DRA = 111


class _ModeloEspia:
    def __init__(self):
        self.llamadas = 0

    def invoke(self, *a, **k):
        self.llamadas += 1
        raise AssertionError("no debe llamar al modelo")


def _bot():
    sb = SupabaseFalso()
    s = fabrica.servicios_supabase(CONFIG, sb=sb, cartero=CarteroArchivo(None), hoy=lambda: HOY)
    bot = Bot(fabrica.construir(CONFIG, llm=guion("nada"), servicios=s))
    bot.app.agente = _ModeloEspia()
    sb.operaciones.clear()
    return bot, sb


def _recibir(bot, contenido, mime="application/pdf", nombre="informe.pdf", declarado=None):
    u = _update(DRA, DRA)
    u.effective_message.document = SimpleNamespace(mime_type=mime, file_id="f1", file_name=nombre,
                                                   file_size=len(contenido) if declarado is None else declarado)

    async def descargar():
        return bytearray(contenido)

    class _TelegramFalso:
        async def get_file(self, _):
            return SimpleNamespace(download_as_bytearray=descargar)

    asyncio.run(bot.documento(u, SimpleNamespace(bot=_TelegramFalso())))
    return u


@pytest.mark.parametrize("contenido,nombre,declarado,texto", [
    (b"texto plano renombrado", "notas.pdf", None, "no es un PDF"),
    (b"\x89PNG\r\n\x1a\n....", "foto.pdf", None, "PNG"),
    (b"PK\x03\x04....", "informe.docx.pdf", None, "ZIP"),
    (VALIDO[:-40], "cortado.pdf", None, "incompleto"),
    (b"", "vacio.pdf", 0, "vacío"),
    (b"", "vacio_sin_tamano.pdf", None, "vacío"),
    (b"%PDF-1.4\n" + b"0" * (11 * MB), "grande.pdf", 1000, "MB"),  # declara 1 KB pero descarga 11 MB
])
def test_r3_por_telegram_un_archivo_invalido_no_llega_a_ninguna_parte(contenido, nombre, declarado, texto):
    bot, sb = _bot()
    u = _recibir(bot, contenido, nombre=nombre, declarado=declarado)
    [respuesta] = u.effective_message.respuestas
    assert texto in respuesta
    assert bot.app.agente.llamadas == 0 and bot.app.servicios.archivos == {} and bot.app.cola.todas(DRA) == []
    assert sb.operaciones == []


def test_r3_por_telegram_un_pdf_valido_si_llega_al_agente():
    bot, sb = _bot()
    _recibir(bot, VALIDO)
    assert bot.app.agente.llamadas == 1  # el espía confirma que el PDF válido sí llegó al agente
    assert len(bot.app.servicios.archivos) == 1 and sb.escrituras() == []


# ══ Herramienta de la validación final: scripts/supabase_documentos.py (solo lectura) ══════════════════════════════
def _documentos():
    spec = importlib.util.spec_from_file_location("supabase_documentos", RAIZ / "scripts" / "supabase_documentos.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def _sembrado():
    sb = SupabaseFalso(sembrado=False)
    assert S.main(["--solo-supabase", "--confirmar", FRASE], CONFIG, sb) == 0
    return sb


def test_documentos_resumen_es_de_solo_lectura_y_no_muestra_el_destino(capsys):
    sb = _sembrado()
    sb.operaciones.clear()
    assert _documentos().main([], CONFIG, sb) == 0
    salida = capsys.readouterr().out
    assert "7 fila(s)" in salida and "7 PDF" in salida and "sin duplicados ni huérfanos" in salida
    assert REF not in salida and SECRETA not in salida
    assert all(op in ("select", "list") for op, _ in sb.operaciones)  # ni subidas, ni descargas, ni escrituras


def test_documentos_foto_antes_y_despues_muestra_solo_lo_nuevo(tmp_path, monkeypatch, capsys):
    modulo = _documentos()
    monkeypatch.setattr(modulo, "RAIZ", tmp_path)
    sb = _sembrado()
    assert modulo.main(["--guardar", "datos/validacion/antes.json"], CONFIG, sb) == 0
    assert modulo.main(["--comparar", "datos/validacion/antes.json"], CONFIG, sb) == 0
    assert "Sin cambios desde la foto" in capsys.readouterr().out
    # lo que haría la aprobación del 10d (simulado aquí con el adaptador, no con una aprobación humana)
    from vetagent.adaptadores.supabase_repo import DocumentosSupabase

    toby = fabrica.servicios_supabase(CONFIG, sb=sb, cartero=CarteroArchivo(None), hoy=lambda: HOY).mascota(1)
    DocumentosSupabase(sb, "documentos").guardar(toby, "informe_medico", "2026-12-01", "Toby.pdf", VALIDO)
    assert modulo.main(["--comparar", "datos/validacion/antes.json"], CONFIG, sb) == 0
    salida = capsys.readouterr().out
    assert salida.count("✚ fila nueva") == 1 and salida.count("✚ archivo nuevo en Storage: mascota-1/informe_medico/2026-12-01-") == 1


def test_documentos_detecta_duplicados_y_huerfanos(capsys):
    sb = _sembrado()
    fila = dict(sb.tablas["documentos"][0])
    sb.tablas["documentos"].append({**fila, "id": 999, "ruta": "otra", "archivo": "mascota-1/informe_medico/2026-11-20-x.pdf"})
    sb.archivos["documentos"]["mascota-2/informe_medico/2026-01-01-huerfano.pdf"] = VALIDO
    assert _documentos().main([], CONFIG, sb) == 1
    salida = capsys.readouterr().out
    assert "DUPLICADO" in salida and "HUÉRFANO" in salida and "FILA SIN ARCHIVO" in salida


def test_documentos_solo_guarda_la_foto_dentro_de_datos(tmp_path, monkeypatch):
    modulo = _documentos()
    monkeypatch.setattr(modulo, "RAIZ", tmp_path)
    sb = _sembrado()
    sb.operaciones.clear()
    assert modulo.main(["--guardar", "docs/antes.json"], CONFIG, sb) == 2
    assert sb.operaciones == [] and not (tmp_path / "docs").exists()
