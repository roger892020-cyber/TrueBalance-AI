"""Escenario 10 (10c–10h) de docs/GUIA_PRUEBAS_EQUIPO.md automatizado de punta a punta POR TELEGRAM en MODO=supabase.

Todo es simulado y se dice así en cada prueba:
- Supabase FALSO (tests/supabase_falso.py) sembrado con scripts/sembrar.py --solo-supabase, igual que el proyecto real
  (6 dueños, 7 mascotas, 7 documentos, 3 correos).
- Telegram FALSO (objetos de tests/test_telegram_privacidad.py) y modelo con GUION (no se llama a Gemini).
- APROBACIÓN SIMULADA: un callback «ok:<id>» fabricado por la prueba. No es una aprobación humana real.
Ninguna prueba se conecta a Supabase, QuickBooks, Telegram ni Gemini: httpx queda bloqueado en todo el archivo.

Lo que ya cubren otras pruebas a nivel de servicios (tests/test_supabase.py) no se repite aquí; esto recorre el camino
completo bot → agente → herramientas → cola → adaptador."""
from __future__ import annotations

import asyncio
import importlib.util
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

import vetagent.adaptadores.qbo as qbo_mod
import vetagent.servicios as servicios_mod
from vetagent import fabrica
from vetagent.adaptadores.memoria import CarteroArchivo, ContabilidadEnMemoria
from vetagent.bot import SOLO_PRIVADO, Bot
from vetagent.config import Config
from vetagent.pdf_simple import pdf_de_texto

from .ayudas import HOY, guion
from .supabase_falso import SupabaseFalso
from .test_telegram_privacidad import _update

RAIZ = Path(__file__).resolve().parents[1]
DRA, INTRUSO, GRUPO = 111, 999, -1001
CONFIG = Config(modo="supabase", supabase_url="https://proyecto-falso.supabase.co", supabase_key="sb_secret_" + "x" * 30,
                usuarios_permitidos=frozenset({DRA}))
ARCHIVO_ID = "abcd1234"  # id fijo del PDF recibido, para que el guion del modelo pueda nombrarlo
PDF_FICTICIO = pdf_de_texto(["INFORME MEDICO - DATOS FICTICIOS DE PRUEBA", "Paciente: Toby Gomez (ficticio)",
                             "Fecha de la consulta: 2026-12-01"])


@pytest.fixture(autouse=True)
def sin_red(monkeypatch):
    """Ninguna prueba de este archivo puede abrir una conexión ni crear el cliente de QuickBooks."""
    monkeypatch.setattr(httpx.Client, "send", lambda *a, **k: pytest.fail("conexión de red no permitida"))
    monkeypatch.setattr(httpx.AsyncClient, "send", lambda *a, **k: pytest.fail("conexión de red no permitida"))
    monkeypatch.setattr(qbo_mod, "QuickBooksSandbox", lambda *a, **k: pytest.fail("no debe usar QuickBooks"))
    monkeypatch.setattr(servicios_mod, "secrets", SimpleNamespace(token_hex=lambda n: ARCHIVO_ID))


def _supabase_sembrado() -> SupabaseFalso:
    spec = importlib.util.spec_from_file_location("sembrar_f10", RAIZ / "scripts" / "sembrar.py")
    sembrar = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sembrar)
    sb = SupabaseFalso(sembrado=False)
    assert sembrar.main(["--solo-supabase", "--confirmar", "CARGAR-FICTICIOS-also"], CONFIG, sb) == 0
    assert [len(sb.tablas[t]) for t in ("duenos", "mascotas", "documentos", "correos")] == [6, 7, 7, 3]
    sb.operaciones.clear()
    sb.subidas.clear()  # las 7 subidas de la siembra no cuentan
    return sb


def _bot(sb, *pasos) -> Bot:
    s = fabrica.servicios_supabase(CONFIG, sb=sb, cartero=CarteroArchivo(None), hoy=lambda: HOY)
    bot = Bot(fabrica.construir(CONFIG, llm=guion(*pasos), servicios=s))
    sb.operaciones.clear()  # la comprobación de identidad del ARRANQUE (select duenos) no es parte del mensaje
    return bot


def _texto(bot, texto, usuario=DRA, chat=DRA, tipo="private"):
    u = _update(usuario, chat, tipo, texto=texto)
    asyncio.run(bot.texto(u, None))
    return u


def _enviar_pdf(bot, contenido=PDF_FICTICIO, mime="application/pdf", nombre="informe_ficticio.pdf",
                nota="Informe de Toby del 2026-12-01", usuario=DRA, chat=DRA, tipo="private"):
    u = _update(usuario, chat, tipo)
    u.effective_message.document = SimpleNamespace(mime_type=mime, file_size=len(contenido), file_id="f1", file_name=nombre)
    u.effective_message.caption = nota

    async def descargar():
        return bytearray(contenido)

    class _TelegramFalso:
        async def get_file(self, _):
            return SimpleNamespace(download_as_bytearray=descargar)

    asyncio.run(bot.documento(u, SimpleNamespace(bot=_TelegramFalso())))
    return u


def _aprobacion_simulada(bot, accion_id, usuario=DRA, chat=DRA, tipo="private"):
    """APROBACIÓN SIMULADA (callback fabricado por la prueba), no una aprobación humana real."""
    u = _update(usuario, chat, tipo, data=f"ok:{accion_id}")
    asyncio.run(bot.boton(u, None))
    return u


def _guion_guardar(fecha="2026-12-01"):
    return (("buscar_mascota", {"nombre": "Toby"}),
            ("proponer_guardar_documento", {"mascota_id": 1, "archivo_id": ARCHIVO_ID, "tipo": "informe_medico", "fecha": fecha}),
            "Te dejé la propuesta para guardar el informe.")


# ── 10c. Facturas desde la contabilidad de DEMOSTRACIÓN, sin QuickBooks ──────────────────────────────────────────
def test_10c_ultima_factura_de_toby_sale_de_la_demo_sin_quickbooks():
    sb = _supabase_sembrado()
    bot = _bot(sb, ("buscar_mascota", {"nombre": "Toby"}), ("historial_facturas", {"mascota_id": 1, "cuantas": 1}),
               "La última factura de Toby es del 2026-11-20 por $165.00 y está pagada.")
    u = _texto(bot, "¿Cuál fue la última factura de Toby?")
    assert isinstance(bot.app.servicios.conta, ContabilidadEnMemoria)
    [factura] = bot.app.servicios.facturas_de_mascota(bot.app.servicios.mascota(1))[:1]
    assert factura.fecha == "2026-11-20" and factura.total == 165.0 and factura.pagada
    assert [(l.nombre, l.precio) for l in factura.lineas] == [("Acupuntura (60 min)", 120.0), ("Láser terapéutico", 45.0)]
    assert any("$165.00" in t and "pagada" in t for t in u.effective_chat.enviados)
    assert sb.escrituras() == []  # consultar no escribe en Supabase; QuickBooks y la red están bloqueados (fixture)


# ── 10d. PDF ficticio: propuesta → nada se escribe → aprobación simulada → se guarda en su carpeta ───────────────
def test_10d_el_pdf_solo_se_guarda_tras_la_aprobacion_y_no_toca_los_existentes():
    sb = _supabase_sembrado()
    antes_archivos = {k: dict(v) for k, v in sb.archivos.items()}
    antes_filas = [dict(f) for f in sb.tablas["documentos"]]
    bot = _bot(sb, *_guion_guardar())
    u = _enviar_pdf(bot)
    [propuesta] = bot.app.cola.pendientes(DRA)
    assert propuesta.tipo == "documento" and "Toby Gómez" in propuesta.resumen
    assert any("Aprobar" in str(b) for b in u.effective_chat.botones if b)  # se muestran ✅ / ❌
    assert sb.subidas == [] and sb.escrituras() == []  # ANTES del ✅: ni archivo en Storage ni fila en documentos
    assert len(sb.tablas["documentos"]) == 7

    aprobacion = _aprobacion_simulada(bot, propuesta.id)
    assert "✅ Hecho" in aprobacion.callback_query.editado
    [(ruta, opciones)] = sb.subidas
    assert ruta.startswith("mascota-1/informe_medico/2026-12-01-") and ruta.endswith(".pdf") and opciones["upsert"] == "false"
    nuevas = [f for f in sb.tablas["documentos"] if f not in antes_filas]
    assert len(nuevas) == 1 and nuevas[0]["archivo"] == ruta and nuevas[0]["mascota_id"] == 1
    assert nuevas[0]["ruta"].startswith("Toby Gómez/")
    # nada de lo que ya existía cambió (ni los 7 PDF de ejemplo ni sus filas)
    for bucket, archivos in antes_archivos.items():
        assert {k: v for k, v in sb.archivos[bucket].items() if k in archivos} == archivos
    assert [f for f in sb.tablas["documentos"] if f in antes_filas] == antes_filas


def test_10d_rechazar_la_propuesta_no_escribe_nada():
    sb = _supabase_sembrado()
    bot = _bot(sb, *_guion_guardar(), "Entendido, no lo guardo.")
    _enviar_pdf(bot)
    [propuesta] = bot.app.cola.pendientes(DRA)
    u = _update(DRA, DRA, data=f"no:{propuesta.id}")  # RECHAZO SIMULADO
    asyncio.run(bot.boton(u, None))
    assert sb.subidas == [] and sb.escrituras() == []


# ── 10e. Duplicados ──────────────────────────────────────────────────────────────────────────────────────────────
def test_10e_el_mismo_informe_dos_veces_no_se_duplica():
    sb = _supabase_sembrado()
    bot = _bot(sb, *_guion_guardar(), *_guion_guardar())
    _enviar_pdf(bot)
    _aprobacion_simulada(bot, bot.app.cola.pendientes(DRA)[0].id)
    assert len(sb.subidas) == 1
    u = _enviar_pdf(bot)  # mismo PDF, misma mascota, tipo y fecha
    assert bot.app.cola.pendientes(DRA) == []  # ni siquiera se propone
    assert len(sb.subidas) == 1 and len(sb.tablas["documentos"]) == 8
    assert u.effective_chat.enviados  # el agente respondió (el detalle lo redacta el modelo)


def test_10e_tampoco_se_duplica_un_informe_sembrado():
    sb = _supabase_sembrado()  # Toby ya tiene el informe médico del 2026-11-20
    bot = _bot(sb, *_guion_guardar("2026-11-20"))
    _enviar_pdf(bot, nota="Informe de Toby del 2026-11-20")
    assert bot.app.cola.pendientes(DRA) == [] and sb.subidas == [] and sb.escrituras() == []


# ── 10f. Formatos no autorizados ─────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("mime,nombre,contenido", [
    ("text/plain", "notas.txt", b"texto ficticio"),
    ("image/jpeg", "foto.jpg", b"\xff\xd8\xff\xe0 ficticio"),
    ("image/png", "radiografia.png", b"\x89PNG ficticio"),
    ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", "informe.docx", b"PK ficticio"),
    ("application/zip", "archivos.zip", b"PK ficticio"),
    (None, "sin_tipo", b"?"),
])
def test_10f_lo_que_no_es_pdf_se_rechaza_sin_llegar_al_agente(mime, nombre, contenido):
    sb = _supabase_sembrado()
    bot = _bot(sb, *_guion_guardar())
    u = _enviar_pdf(bot, contenido=contenido, mime=mime, nombre=nombre)
    assert u.effective_message.respuestas == ["Por ahora solo recibo PDFs."]
    assert bot.app.servicios.archivos == {} and bot.app.cola.pendientes(DRA) == [] and sb.operaciones == []


def test_10f_un_archivo_que_dice_ser_pdf_pero_no_lo_es_se_rechaza_al_recibirlo():
    """Riesgo 3: antes generaba una propuesta que fallaba al aprobarla; ahora se rechaza al llegar."""
    sb = _supabase_sembrado()
    bot = _bot(sb, *_guion_guardar())
    bot.app.agente = _ModeloEspia()
    u = _enviar_pdf(bot, contenido=b"esto es texto, no un PDF", nombre="falso.pdf")  # tipo declarado: application/pdf
    [respuesta] = u.effective_message.respuestas
    assert "no es un PDF" in respuesta and "texto" in respuesta
    assert bot.app.agente.llamadas == 0 and bot.app.servicios.archivos == {} and bot.app.cola.pendientes(DRA) == []
    assert sb.operaciones == [] and sb.subidas == []


# ── 10g. Persistencia tras reinicializar los componentes (sin detener procesos reales) ───────────────────────────
def test_10g_el_documento_sigue_disponible_tras_reconstruir_el_bot():
    sb = _supabase_sembrado()
    bot = _bot(sb, *_guion_guardar())
    _enviar_pdf(bot)
    _aprobacion_simulada(bot, bot.app.cola.pendientes(DRA)[0].id)
    del bot  # «reinicio»: servicios, agente y caché nuevos sobre el MISMO Supabase
    nuevo = _bot(sb, ("documentos_de_mascota", {"mascota_id": 1}), "Toby tiene 3 informes médicos.")
    u = _texto(nuevo, "¿Qué documentos tiene Toby?")
    docs = nuevo.app.servicios.docs.de_mascota(1)
    assert sorted(d.fecha for d in docs) == ["2026-11-06", "2026-11-20", "2026-12-01"]
    nuevo_doc = next(d for d in docs if d.fecha == "2026-12-01")
    assert nuevo.app.servicios.docs.leer(nuevo_doc) == PDF_FICTICIO
    assert u.effective_chat.enviados


# ── 10h. Acceso: el bloqueo ocurre ANTES de leer Supabase o llamar al modelo ─────────────────────────────────────
class _ModeloEspia:
    def __init__(self):
        self.llamadas = 0

    def invoke(self, *a, **k):
        self.llamadas += 1
        raise AssertionError("no debe llamar al modelo")


CASOS_BLOQUEO = [
    pytest.param(INTRUSO, INTRUSO, "private", "Este asistente es privado.", id="intruso-en-privado"),
    pytest.param(DRA, GRUPO, "group", SOLO_PRIVADO, id="dra-en-grupo"),
    pytest.param(DRA, GRUPO, "supergroup", SOLO_PRIVADO, id="dra-en-supergrupo"),
    pytest.param(INTRUSO, GRUPO, "group", SOLO_PRIVADO, id="intruso-en-grupo"),
]


@pytest.mark.parametrize("usuario,chat,tipo,aviso", CASOS_BLOQUEO)
def test_10h_texto_bloqueado_sin_leer_supabase_ni_llamar_al_modelo(usuario, chat, tipo, aviso):
    sb = _supabase_sembrado()
    bot = _bot(sb, "nada")
    bot.app.agente = _ModeloEspia()
    u = _texto(bot, "¿De quién es Toby? Dame su teléfono", usuario, chat, tipo)
    assert bot.app.agente.llamadas == 0 and sb.operaciones == []
    assert aviso in (u.effective_message.respuestas + u.effective_chat.enviados)
    assert not any("Laura" in t or "555" in t for t in u.effective_message.respuestas + u.effective_chat.enviados)


@pytest.mark.parametrize("usuario,chat,tipo,aviso", CASOS_BLOQUEO)
def test_10h_un_pdf_bloqueado_no_crea_propuestas(usuario, chat, tipo, aviso):
    sb = _supabase_sembrado()
    bot = _bot(sb, "nada")
    bot.app.agente = _ModeloEspia()
    _enviar_pdf(bot, usuario=usuario, chat=chat, tipo=tipo)
    assert bot.app.agente.llamadas == 0 and sb.operaciones == []
    assert bot.app.servicios.archivos == {} and bot.app.cola.todas(chat) == []


@pytest.mark.parametrize("usuario,chat,tipo,aviso", CASOS_BLOQUEO)
def test_10h_una_aprobacion_desde_fuera_no_ejecuta(usuario, chat, tipo, aviso):
    sb = _supabase_sembrado()
    bot = _bot(sb, *_guion_guardar())
    _enviar_pdf(bot)  # la Dra. deja una propuesta pendiente en su chat
    [propuesta] = bot.app.cola.pendientes(DRA)
    sb.operaciones.clear()
    _aprobacion_simulada(bot, propuesta.id, usuario, chat, tipo)  # alguien la «aprueba» desde fuera
    assert bot.app.cola.pendientes(DRA) == [propuesta] or bot.app.cola.pendientes(DRA)[0].estado == "pendiente"
    assert sb.subidas == [] and sb.escrituras() == []
