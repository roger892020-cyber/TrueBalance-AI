"""Mascotas, documentos y correos de clientes en Supabase (tablas de supabase/esquema.sql y el bucket de documentos).

Fase Supabase (2026-12-10, copia del equipo; NO validado todavía contra un Supabase real):
- cliente(): exige https y una clave de SERVIDOR (secret «sb_secret_…» o la JWT service_role). Una clave pública
  (anon / publishable) se rechaza: con RLS sin políticas devolvería tablas vacías sin error y el bot creería que no hay
  mascotas. La clave nunca llega al modelo, a Telegram ni a los registros (FiltroSecretos).
- MascotasSupabase(clave_contable=…): qué identificador de cliente se usa para buscar facturas. En MODO=supabase (híbrido)
  la contabilidad es la de DEMOSTRACIÓN, cuyos clientes son «C<id del dueño>»; nunca el qbo_customer_id de la tabla.
- DocumentosSupabase: valida PDF (firma %PDF- y tamaño), tipo, fecha y la clave de Storage antes de subir o leer;
  nunca sobrescribe (upsert=false + ruta y archivo únicos).
"""
from __future__ import annotations

import base64
import json
import re
import secrets
import time
from typing import Callable

from supabase import Client, create_client

from ..aprobaciones import ErrorNegocio
from ..archivos import clave_storage, ruta_documento
from ..config import Config
from ..modelos import Correo, Documento, Dueno, Mascota

TIPOS_DOCUMENTO = ("informe_medico", "factura")
_FECHA = re.compile(r"\d{4}-\d{2}-\d{2}")
_CLAVE_STORAGE = re.compile(r"mascota-(\d+)/(informe_medico|factura)/\d{4}-\d{2}-\d{2}[A-Za-z0-9-]*\.pdf")


class ErrorSupabase(ErrorNegocio):
    """Configuración o dato inválido, detectado ANTES de llamar a Supabase (no se hizo nada). El mensaje nunca lleva la
    clave ni la URL completa."""


def _rol_jwt(clave: str) -> str | None:
    """El «role» de una clave JWT de Supabase (sin verificar la firma: solo para rechazar claves públicas)."""
    partes = clave.split(".")
    if len(partes) != 3:
        return None
    try:
        carga = partes[1] + "=" * (-len(partes[1]) % 4)
        return str(json.loads(base64.urlsafe_b64decode(carga)).get("role") or "")
    except (ValueError, json.JSONDecodeError):
        return None


def permiso_denegado(error: BaseException) -> bool:
    """¿Es el error 42501 de Postgres («permission denied»)? Pasa cuando las tablas existen pero el rol de la clave no
    tiene permisos: en un proyecto con la concesión automática desactivada, si no se ejecutó la migración 001."""
    return str(getattr(error, "code", "") or "") == "42501" or "permission denied" in str(error).lower()


AYUDA_PERMISOS = "permiso denegado (42501): ejecuta supabase/migraciones/001_seguridad_e_indices.sql en el SQL Editor"


def validar_credenciales(url: str, clave: str) -> None:
    if not url or not clave:
        raise ErrorSupabase("Faltan SUPABASE_URL y/o SUPABASE_KEY en .env.")
    if not url.startswith("https://") or " " in url:
        raise ErrorSupabase("SUPABASE_URL debe ser la Project URL https://<proyecto>.supabase.co.")
    if clave.startswith("sb_secret_"):
        return
    if clave.startswith("sb_publishable_"):
        raise ErrorSupabase("SUPABASE_KEY es una clave PUBLICABLE: el bot necesita una clave secreta de servidor (sb_secret_…).")
    rol = _rol_jwt(clave)
    if rol == "service_role":
        return
    if rol in ("anon", "authenticated"):
        raise ErrorSupabase(f"SUPABASE_KEY es la clave «{rol}» (pública): el bot necesita la secret key o la service_role.")
    raise ErrorSupabase("SUPABASE_KEY no parece una clave de Supabase (sb_secret_… o JWT service_role).")


def cliente(config: Config) -> Client:
    validar_credenciales(config.supabase_url, config.supabase_key)
    return create_client(config.supabase_url, config.supabase_key)


def clave_contable_qbo(d: dict) -> str:
    """MODO=real: el Customer del sandbox de QuickBooks. Sin él, un identificador propio (nunca vacío: dos dueños sin
    qbo_customer_id compartirían «» y se mezclarían sus facturas)."""
    return str(d.get("qbo_customer_id") or f"sin-qbo-{d['id']}")


def clave_contable_demo(d: dict) -> str:
    """MODO=supabase: la contabilidad de demostración identifica a cada cliente como «C<id del dueño>»."""
    return f"C{int(d['id'])}"


class MascotasSupabase:
    def __init__(self, sb: Client, clave_contable: Callable[[dict], str] = clave_contable_qbo, ttl: float = 0.0) -> None:
        self.sb, self.clave_contable, self.ttl = sb, clave_contable, ttl
        self._cache: tuple[float, list[Mascota]] | None = None

    def todas(self) -> list[Mascota]:
        if self.ttl and self._cache and time.monotonic() - self._cache[0] < self.ttl:
            return list(self._cache[1])
        filas = self.sb.table("mascotas").select("*, duenos(*)").execute().data
        cuenta: dict[int, int] = {}
        for f in filas:
            cuenta[f["dueno_id"]] = cuenta.get(f["dueno_id"], 0) + 1
        mascotas = [self._mascota(f, cuenta[f["dueno_id"]]) for f in filas]
        if self.ttl:
            self._cache = (time.monotonic(), mascotas)
        return list(mascotas)

    def duenos(self) -> list[dict]:
        return self.sb.table("duenos").select("id, nombre, apellido, email").execute().data

    def obtener(self, mascota_id: int) -> Mascota | None:
        return next((m for m in self.todas() if m.id == int(mascota_id)), None)

    def _mascota(self, f: dict, hermanos: int) -> Mascota:
        d = f["duenos"]
        dueno = Dueno(d["id"], d["nombre"], d["apellido"], d["email"], d.get("telefono") or "", self.clave_contable(d))
        return Mascota(f["id"], f["nombre"], f["especie"], dueno, tuple(f.get("alias") or ()), hermanos)


class DocumentosSupabase:
    def __init__(self, sb: Client, bucket: str, max_bytes: int = 10 * 1024 * 1024) -> None:
        self.sb, self.bucket, self.max_bytes = sb, bucket, max_bytes

    def de_mascota(self, mascota_id: int) -> list[Documento]:
        filas = self.sb.table("documentos").select("*").eq("mascota_id", int(mascota_id)).execute().data
        return [Documento(f["mascota_id"], f["tipo"], str(f["fecha"]), f["ruta"], f["archivo"]) for f in filas]

    def guardar(self, mascota: Mascota, tipo: str, fecha: str, nombre: str, contenido: bytes) -> Documento:
        if tipo not in TIPOS_DOCUMENTO:
            raise ErrorSupabase("Tipo de documento inválido.", codigo="tipo_documento_invalido")
        if not _FECHA.fullmatch(fecha or ""):
            raise ErrorSupabase("Fecha inválida (AAAA-MM-DD).", codigo="fecha_invalida")
        if not contenido or not contenido.startswith(b"%PDF-"):
            raise ErrorSupabase("El archivo no es un PDF válido: no se guarda.", codigo="pdf_invalido")
        if len(contenido) > self.max_bytes:
            raise ErrorSupabase("El PDF supera el tamaño máximo permitido: no se guarda.", codigo="pdf_demasiado_grande")
        ruta = ruta_documento(mascota, tipo, nombre)
        if self.sb.table("documentos").select("id").eq("ruta", ruta).execute().data:
            raise FileExistsError(f"ya existe {ruta}")
        archivo = clave_storage(mascota, tipo, fecha, "-" + secrets.token_hex(3))
        # upsert=false: Supabase rechaza sobrescribir; un archivo nunca se pisa
        self.sb.storage.from_(self.bucket).upload(archivo, contenido, {"content-type": "application/pdf", "upsert": "false"})
        self.sb.table("documentos").insert({"mascota_id": mascota.id, "tipo": tipo, "fecha": fecha, "ruta": ruta, "archivo": archivo}).execute()
        return Documento(mascota.id, tipo, fecha, ruta, archivo)

    def leer(self, documento: Documento) -> bytes:
        # La clave sale de la tabla, pero se valida igual: solo la carpeta de ESA mascota y un nombre sin «..» ni «/» extra.
        m = _CLAVE_STORAGE.fullmatch(documento.archivo or "")
        if not m or int(m.group(1)) != int(documento.mascota_id):
            raise ErrorSupabase("Referencia de documento inválida: no se lee.", codigo="documento_ref_invalida")
        return self.sb.storage.from_(self.bucket).download(documento.archivo)


class BuzonSupabase:
    """Los correos de clientes (inventados) viven en la tabla correos: el agente nunca lee un buzón real."""

    def __init__(self, sb: Client) -> None:
        self.sb = sb

    def nuevos(self) -> list[Correo]:
        filas = self.sb.table("correos").select("*").eq("estado", "nuevo").order("recibido").execute().data
        return [self._correo(f) for f in filas]

    def obtener(self, correo_id: int) -> Correo | None:
        filas = self.sb.table("correos").select("*").eq("id", int(correo_id)).execute().data
        return self._correo(filas[0]) if filas else None

    def marcar(self, correo_id: int, estado: str) -> None:
        self.sb.table("correos").update({"estado": estado}).eq("id", int(correo_id)).execute()

    @staticmethod
    def _correo(f: dict) -> Correo:
        return Correo(f["id"], f["de"], f["asunto"], f["cuerpo"], str(f["recibido"]), f["estado"])
