"""Arma la aplicación según MODO: demo (memoria), supabase (híbrido: datos administrativos en Supabase, contabilidad de
demostración) o real (Supabase + QuickBooks sandbox + SMTP)."""
from __future__ import annotations

import functools
import logging
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from langchain_core.language_models import BaseChatModel

from .adaptadores.memoria import BuzonEnMemoria, CarteroArchivo, ContabilidadEnMemoria, DocumentosEnMemoria, MascotasEnMemoria
from .agente import INSTRUCCIONES_QBO, crear_agente, lector_pdf, modelo
from .aprobaciones import Cola
from .config import MODOS, RAIZ, Config
from .herramientas import Herramientas
from .servicios import Servicios

log = logging.getLogger(__name__)


@dataclass
class App:
    config: Config
    servicios: Servicios
    cola: Cola
    herramientas: Herramientas
    llm: BaseChatModel
    agente: object


def almacen_para(config: Config):
    """memoria (pruebas, modo original) · sqlite (recomendado para la demo: sobrevive a reinicios) · supabase (preparado)."""
    if config.persistencia == "sqlite":
        from .persistencia import AlmacenSQLite

        return AlmacenSQLite(config.ruta_estado)
    if config.persistencia == "supabase":
        from .adaptadores.supabase_repo import ErrorSupabase, cliente
        from .persistencia import AlmacenSupabase

        try:
            return AlmacenSupabase(cliente(config))
        except ErrorSupabase as e:
            raise SystemExit(f"✖ PERSISTENCIA=supabase: {e}") from None
    if config.persistencia != "memoria":
        raise SystemExit(f"✖ PERSISTENCIA={config.persistencia!r} no existe: usa memoria, sqlite o supabase.")
    return None


def cola_para(s: Servicios, almacen=None, vigencia: timedelta | None = None) -> Cola:
    return Cola({
        "factura": s.ejecutar_factura,
        "pago": s.ejecutar_pago,
        "envio": s.ejecutar_envio,
        "respuesta": s.ejecutar_respuesta,
        "documento": s.ejecutar_guardado,
        "urgente": s.ejecutar_urgente,  # solo se usa con URGENTE_REQUIERE_APROBACION=1
    }, almacen=almacen, vigencia=vigencia)


def servicios_demo(config: Config, cartero=None, hoy=None) -> Servicios:
    mascotas = MascotasEnMemoria()
    return Servicios(mascotas, ContabilidadEnMemoria(), DocumentosEnMemoria(mascotas, config.empresa), BuzonEnMemoria(),
                     cartero or CarteroArchivo(RAIZ / "salida_correos"), config.empresa, config.tarifa_tarjeta,
                     hoy or (lambda: _hoy(config)))


def servicios_supabase(config: Config, sb=None, cartero=None, hoy=None) -> Servicios:
    """MODO=supabase (híbrido, mínimo y seguro): dueños, mascotas, documentos PDF y correos de clientes en Supabase;
    facturas y pagos en la contabilidad de DEMOSTRACIÓN en memoria (nunca QuickBooks: no hay escrituras externas que no
    estén validadas); los correos salientes siempre a salida_correos/ (SMTP no validado).
    Antes de arrancar se comprueba que Supabase y la demo describen a los MISMOS dueños (ver verificar_identidad)."""
    from .adaptadores.supabase_repo import BuzonSupabase, DocumentosSupabase, ErrorSupabase, MascotasSupabase, cliente, clave_contable_demo

    if sb is None:
        try:
            sb = cliente(config)
        except ErrorSupabase as e:
            raise SystemExit(f"✖ MODO=supabase: {e}") from None
    mascotas = MascotasSupabase(sb, clave_contable=clave_contable_demo, ttl=30)
    verificar_identidad(mascotas)
    return Servicios(mascotas, ContabilidadEnMemoria(), DocumentosSupabase(sb, config.supabase_bucket, int(config.pdf_max_mb * 1024 * 1024)),
                     BuzonSupabase(sb), cartero or CarteroArchivo(RAIZ / "salida_correos"), config.empresa, config.tarifa_tarjeta,
                     hoy or (lambda: _hoy(config)))


def verificar_identidad(mascotas) -> None:
    """La contabilidad de demostración asocia sus facturas a «C<id del dueño>». Si en Supabase el dueño con ese id fuera OTRA
    persona, las facturas ficticias de Laura Gómez aparecerían a nombre de otro cliente. Por eso, cada dueño de Supabase
    cuyo id existe en la demo debe tener el mismo nombre, apellido y correo; si no, la aplicación no arranca.
    (Los dueños con ids nuevos están permitidos: simplemente no tienen facturas de demostración.)"""
    from . import semilla
    from .adaptadores.supabase_repo import AYUDA_PERMISOS, permiso_denegado

    try:
        filas = mascotas.duenos()
    except Exception as e:  # noqa: BLE001 — sin conexión, tabla inexistente, clave rechazada…
        if permiso_denegado(e):
            raise SystemExit(f"✖ MODO=supabase: no se pudo leer la tabla duenos: {AYUDA_PERMISOS}.") from None
        raise SystemExit(f"✖ MODO=supabase: no se pudo leer la tabla duenos ({type(e).__name__}). "
                         "Revisa SUPABASE_URL, SUPABASE_KEY y que se haya ejecutado supabase/esquema.sql.") from None
    demo = {d["id"]: (d["nombre"], d["apellido"], d["email"].lower()) for d in semilla.DUENOS}
    distintos = [f["id"] for f in filas
                 if f["id"] in demo and (f["nombre"], f["apellido"], str(f["email"]).lower()) != demo[f["id"]]]
    if distintos:
        raise SystemExit(f"✖ MODO=supabase: los dueños con id {distintos} no coinciden con los de la demostración; sus facturas "
                         "ficticias se mezclarían con otras personas. Siembra los datos con  python scripts/sembrar.py --solo-supabase  "
                         "o usa ids nuevos.")


def servicios_reales(config: Config) -> Servicios:
    from .adaptadores.correo_smtp import CarteroSmtp
    from .adaptadores.qbo import QuickBooksSandbox
    from .adaptadores.supabase_repo import BuzonSupabase, DocumentosSupabase, MascotasSupabase, cliente

    sb = cliente(config)
    cartero = CarteroSmtp(config) if config.enviar_correos else CarteroArchivo(RAIZ / "salida_correos")
    return Servicios(MascotasSupabase(sb), QuickBooksSandbox(config), DocumentosSupabase(sb, config.supabase_bucket), BuzonSupabase(sb),
                     cartero, config.empresa, config.tarifa_tarjeta, lambda: _hoy(config))


def _hoy(config: Config) -> date:
    """La fecha de hoy en la zona de la clínica. Windows no trae la base de zonas horarias (paquete tzdata): sin ella,
    ZoneInfo falla y la consola y el bot no arrancaban. En ese caso se usa la fecha local del equipo y se avisa una vez."""
    try:
        zona = ZoneInfo(config.zona_horaria)
    except ZoneInfoNotFoundError:
        _avisar_sin_zona(config.zona_horaria)
        return date.today()
    return datetime.now(zona).date()


@functools.cache
def _avisar_sin_zona(nombre: str) -> None:
    log.warning("No se encontró la zona horaria %s (en Windows falta el paquete tzdata): se usa la fecha local del equipo.", nombre)


def consultas_qbo(config: Config):
    """Consultas de solo lectura a QuickBooks Sandbox, solo si QBO_CONSULTAS_HABILITADAS=1. Si está activada pero no se puede
    preparar (faltan claves o tokens), la aplicación no arranca: mejor un error claro que una herramienta que siempre falla."""
    if not config.qbo_consultas:
        return None
    from .adaptadores.qbo_consultas import ConsultasQuickBooks, ErrorConsultaQBO  # import perezoso: la demo no lo carga

    try:
        return ConsultasQuickBooks(config)
    except ErrorConsultaQBO as e:
        raise SystemExit(f"✖ QBO_CONSULTAS_HABILITADAS=1, pero {e}") from None


def construir(config: Config | None = None, llm: BaseChatModel | None = None, servicios: Servicios | None = None) -> App:
    config = config or Config.desde_entorno()
    if servicios is None:
        if config.modo not in MODOS:  # un MODO mal escrito no debe caer en silencio en otro modo
            raise SystemExit(f"✖ MODO={config.modo!r} no existe: usa {' | '.join(MODOS)}.")
        servicios = {"real": servicios_reales, "supabase": servicios_supabase}.get(config.modo, servicios_demo)(config)
    llm = llm or modelo(config.modelo)
    almacen = almacen_para(config)
    if almacen is not None and hasattr(almacen, "archivo_guardar") and isinstance(servicios.archivos, dict) and not servicios.archivos:
        from .persistencia import ArchivosPersistentes

        servicios.archivos = ArchivosPersistentes(almacen)  # los PDF recibidos también sobreviven a un reinicio
    vigencia = timedelta(hours=config.propuesta_vigencia_horas) if config.propuesta_vigencia_horas > 0 else None
    cola = cola_para(servicios, almacen, vigencia)
    cola.recuperar_tras_reinicio()  # lo que quedó «ejecutando» al caerse pasa a «desconocido» (nunca se reintenta solo)
    qbo = consultas_qbo(config)
    herramientas = Herramientas(servicios, cola, lector_pdf(llm), config.urgente_requiere_aprobacion, qbo=qbo)
    extra = INSTRUCCIONES_QBO if qbo is not None else ""
    agente = crear_agente(llm, herramientas.lista(), config.empresa, servicios.hoy(), extra=extra)
    return App(config, servicios, cola, herramientas, llm, agente)
