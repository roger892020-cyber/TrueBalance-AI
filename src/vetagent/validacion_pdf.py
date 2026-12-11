"""Validación del CONTENIDO de un PDF recibido (riesgo residual 3, 2026-12-10).

No se confía en la extensión ni en el MIME que declara Telegram: se mira el archivo. Sin dependencias y con recursos
acotados: primero el tamaño (antes de leer nada más) y después búsquedas lineales sobre bytes. No se descomprimen flujos
ni se interpreta el documento, así que un «PDF bomba» no puede agotar memoria ni CPU.

Comprobaciones (en orden):
1. vacío / demasiado grande (límite PDF_MAX_MB);
2. firma «%PDF-1.x» o «%PDF-2.0» al inicio (si no, se intenta decir qué parece: imagen, ZIP/Office, texto…);
3. estructura mínima: «%%EOF» al final, «startxref» con un desplazamiento que apunta dentro del archivo a una tabla
   «xref» o a un objeto (flujo de referencias cruzadas), al menos un «obj … endobj» y un catálogo (/Root o /Catalog).
Un archivo que no pasa NO llega al agente (Gemini), no genera propuestas y no se escribe en ningún sitio.
"""
from __future__ import annotations

import re

_FIRMA = re.compile(rb"%PDF-(1\.[0-7]|2\.0)")
_STARTXREF = re.compile(rb"startxref\s+(\d{1,12})\s+%%EOF[\s\x00]*$")
_OBJETO = re.compile(rb"\d{1,10}\s+\d{1,5}\s+obj\b")
COLA = 2048       # bytes finales donde deben estar startxref y %%EOF
HOLGURA = 64      # algunos generadores desplazan unos bytes el puntero de startxref

_FIRMAS_CONOCIDAS = (
    (b"\x89PNG", "una imagen PNG"), (b"\xff\xd8\xff", "una imagen JPEG"), (b"GIF8", "una imagen GIF"),
    (b"RIFF", "una imagen o audio (RIFF/WEBP)"), (b"PK\x03\x04", "un ZIP o un documento de Office (DOCX/XLSX)"),
    (b"\xd0\xcf\x11\xe0", "un documento de Office antiguo (DOC/XLS)"), (b"{\\rtf", "un documento RTF"),
    (b"<!DOCTYPE html", "una página HTML"), (b"<html", "una página HTML"), (b"MZ", "un programa (EXE)"),
)


def _parece(contenido: bytes) -> str:
    inicio = contenido[:16]
    for firma, descripcion in _FIRMAS_CONOCIDAS:
        if inicio.startswith(firma):
            return descripcion
    muestra = contenido[:512]
    if muestra and all(32 <= b < 127 or b in (9, 10, 13) for b in muestra):
        return "un archivo de texto"
    return "un archivo de otro tipo"


def motivo_pdf_invalido(contenido: bytes, max_bytes: int) -> str | None:
    """None si el contenido es un PDF estructuralmente válido; si no, el motivo en palabras sencillas."""
    if not contenido:
        return "el archivo está vacío"
    if len(contenido) > max_bytes:
        return f"pesa más de {max_bytes / (1024 * 1024):g} MB"
    if not _FIRMA.match(contenido):
        return f"no es un PDF: parece {_parece(contenido)} con nombre o tipo de PDF"
    cola = contenido[-COLA:]
    puntero = _STARTXREF.search(cola)
    if puntero is None:
        return "el PDF está incompleto o dañado (falta el final «startxref … %%EOF»)"
    desplazamiento = int(puntero.group(1))
    if not 0 < desplazamiento < len(contenido):
        return "el PDF está dañado (la tabla de referencias apunta fuera del archivo)"
    ventana = contenido[max(0, desplazamiento - HOLGURA): desplazamiento + HOLGURA + 32]
    if b"xref" not in ventana and not _OBJETO.search(ventana):
        return "el PDF está dañado (la tabla de referencias no está donde dice)"
    if not _OBJETO.search(contenido) or b"endobj" not in contenido:
        return "el PDF está dañado (no tiene objetos)"
    if b"/Root" not in contenido and b"/Catalog" not in contenido:
        return "el PDF está dañado (no tiene catálogo de páginas)"
    return None
