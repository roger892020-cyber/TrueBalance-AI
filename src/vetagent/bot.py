"""El bot de Telegram (gratis, sin servidor: usa polling).

    python -m vetagent.bot

- Texto y audios de la Dra. → el agente.
- PDFs → quedan en espera; el agente propone en qué carpeta guardarlos.
- Cada propuesta llega con ✅ Aprobar / ❌ Rechazar. Solo el clic ejecuta, y una sola vez.
- /correos atiende los correos nuevos de clientes · /pendientes vuelve a mostrar lo que falta aprobar o conciliar.

Fase final (copia de trabajo; propuesta de integración, ver docs/SEGURIDAD_FINAL.md):
- SOLO chats privados con usuarios autorizados. En grupos, supergrupos y canales el bot no atiende a nadie (tampoco a un
  usuario autorizado), no muestra propuestas y no acepta clics: así no se divulga información administrativa a terceros.
  En un chat privado de Telegram el id del chat es el id de la persona; se exige que coincidan.
- Los botones validan formato, chat y PERSONA (la propuesta queda ligada a quien la pidió).
- Cada turno lleva su alcance según lo que lo disparó: /correos solo puede proponer respuestas, urgentes y envíos al dueño
  registrado; un PDF recibido solo puede proponer guardarlo; los avisos de sistema no proponen nada.
- Resultado desconocido (se cortó la comunicación al escribir): no se reintenta; se ofrecen botones para conciliar.
- Los registros ocultan los secretos configurados (token, claves).
"""
from __future__ import annotations

import asyncio
import logging
import re

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes, MessageHandler, filters

from .agente import transcribir
from .aprobaciones import Accion, ErrorNegocio, OperacionBloqueada
from .config import Config
from .estado_turno import conversar
from .fabrica import App, construir
from .seguridad import FiltroSecretos, neutralizar
from .validacion_pdf import motivo_pdf_invalido

log = logging.getLogger("vetagent")

LIMITE = 4000  # Telegram corta en 4096
_CALLBACK = re.compile(r"(ok|no|ch|cn):([0-9a-f]{8})")
SOLO_PRIVADO = "Este asistente solo atiende chats privados con personas autorizadas. Aquí no puedo mostrar ni hacer nada."

# Telegram recibe TEXTO PLANO (sin parse_mode): así un dato con «_», «*» o «<» nunca rompe el mensaje. Gemini escribe en
# Markdown, y sus marcas llegaban tal cual («**QBO-1037**»). Se quitan solo las marcas de formato, nunca el contenido.
_NEGRITA = re.compile(r"\*\*(?=\S)(.+?)(?<=\S)\*\*|__(?=\S)(.+?)(?<=\S)__")
_VINETA = re.compile(r"^([ \t]*)[*-][ \t]+", re.MULTILINE)
_TITULO = re.compile(r"^[ \t]*#{1,6}[ \t]+", re.MULTILINE)
_CODIGO = re.compile(r"`([^`\n]+)`")


def texto_plano(texto: str) -> str:
    """Quita el formato Markdown de una respuesta del modelo para mostrarla como texto plano en Telegram:
    **negrita** y __negrita__ → negrita · «* punto» / «- punto» → «• punto» · «## Título» → «Título» · `código` → código.
    No toca asteriscos sueltos (p. ej. «2 * 3»), guiones de fechas ni montos."""
    texto = _NEGRITA.sub(lambda m: m.group(1) or m.group(2), texto or "")
    texto = _VINETA.sub(lambda m: m.group(1) + "• ", texto)
    texto = _TITULO.sub("", texto)
    return _CODIGO.sub(r"\1", texto)


def configurar_registros(secretos: list[str]) -> None:
    logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", level=logging.INFO)
    logging.getLogger("httpx").setLevel(logging.WARNING)  # la URL de Telegram lleva el token: no se registra
    filtro = FiltroSecretos(secretos)
    for manejador in logging.getLogger().handlers:
        manejador.addFilter(filtro)


class Bot:
    def __init__(self, app: App) -> None:
        self.app = app
        self.candados: dict[int, asyncio.Lock] = {}

    # ── Quién puede usarlo ────────────────────────────────────────────
    async def _permitido(self, update: Update) -> bool:
        """Chat privado + persona en la lista + el chat es de esa persona. Todo lo demás se rechaza sin revelar datos."""
        usuario, chat = update.effective_user, update.effective_chat
        permitidos = self.app.config.usuarios_permitidos
        tipo = getattr(chat, "type", None)
        if chat is None or tipo != "private":
            log.warning("acceso denegado: chat %s de tipo %s (solo se atienden chats privados)", getattr(chat, "id", "?"), tipo)
            await self._negar(update, SOLO_PRIVADO)
            return False
        if usuario is None or usuario.id not in permitidos:
            log.warning("acceso denegado al usuario de Telegram %s", usuario.id if usuario else "?")
            if not permitidos:
                await self._negar(update, f"Tu ID de Telegram es {usuario.id if usuario else '?'}. "
                                          "Agrégalo a TELEGRAM_USUARIOS_PERMITIDOS en .env y reinicia el bot.")
            else:
                await self._negar(update, "Este asistente es privado.")
            return False
        if chat.id != usuario.id:  # en Telegram, un chat privado tiene el mismo id que la persona
            log.warning("acceso denegado: el chat %s no es el chat privado del usuario %s", chat.id, usuario.id)
            await self._negar(update, SOLO_PRIVADO)
            return False
        return True

    @staticmethod
    async def _negar(update: Update, texto: str) -> None:
        consulta = getattr(update, "callback_query", None)
        if consulta is not None:
            try:
                await consulta.answer(texto[:190], show_alert=True)
            except TypeError:  # objetos falsos de las pruebas
                await consulta.answer()
            return
        if update.effective_message:
            await update.effective_message.reply_text(texto)

    @staticmethod
    def _usuario(update: Update) -> int | None:
        return update.effective_user.id if update.effective_user else None

    # ── Un turno con el agente ────────────────────────────────────────
    async def turno(self, update: Update, texto: str, alcance: str = "todo") -> None:
        chat_id = update.effective_chat.id
        async with self.candados.setdefault(chat_id, asyncio.Lock()):
            await update.effective_chat.send_action("typing")
            try:
                # Respuesta VERIFICADA (estado_turno): si el modelo afirma una propuesta o una ejecución que la cola no tiene,
                # o P2 bloqueó la factura, el texto lo construye el código con el estado real.
                estado = await asyncio.to_thread(conversar, self.app, chat_id, texto, self._usuario(update), alcance)
                respuesta, aviso_estado = estado.respuesta, estado.aviso_estado
            except Exception:  # noqa: BLE001
                log.exception("el agente falló")
                respuesta, aviso_estado = "Tuve un problema técnico (puede ser el límite gratuito de Gemini). Intenta de nuevo en un minuto.", ""
            await update.effective_chat.send_message(texto_plano(respuesta)[:LIMITE])
            if aviso_estado:
                await update.effective_chat.send_message(aviso_estado[:LIMITE])
            for aviso in self.app.herramientas.avisos_de(chat_id):
                await update.effective_chat.send_message(aviso[:LIMITE])
            for accion in self.app.cola.sin_mostrar(chat_id):
                await self._mostrar(update, accion)

    async def _mostrar(self, update: Update, accion: Accion) -> None:
        botones = InlineKeyboardMarkup([[InlineKeyboardButton("✅ Aprobar", callback_data=f"ok:{accion.id}"),
                                         InlineKeyboardButton("❌ Rechazar", callback_data=f"no:{accion.id}")]])
        await update.effective_chat.send_message(accion.resumen[:LIMITE], reply_markup=botones)

    async def _mostrar_conciliacion(self, update: Update, accion: Accion) -> None:
        evidencia = self.app.servicios.revisar_operacion(accion.tipo, accion.datos)
        botones = InlineKeyboardMarkup([[InlineKeyboardButton("✔ Sí se hizo", callback_data=f"ch:{accion.id}"),
                                         InlineKeyboardButton("✖ No se hizo", callback_data=f"cn:{accion.id}")]])
        texto = (f"❓ Resultado DESCONOCIDO — {accion.resumen}\n\n{accion.resultado}\n\n🔎 {evidencia}\n"
                 "Compruébalo en el sistema y elige. Nada se reintenta solo.")
        await update.effective_chat.send_message(texto[:LIMITE], reply_markup=botones)

    # ── Manejadores ───────────────────────────────────────────────────
    async def inicio(self, update: Update, _: ContextTypes.DEFAULT_TYPE) -> None:
        if await self._permitido(update):
            await update.effective_message.reply_text(
                "Hola, soy el asistente administrativo. Escríbeme o mándame un audio: «Hoy vi a Toby», «Luna pagó por transferencia»…\n"
                "/correos atiende los correos de clientes · /pendientes muestra lo que falta aprobar.\n"
                "Nada se crea ni se envía sin tu ✅.")

    async def texto(self, update: Update, _: ContextTypes.DEFAULT_TYPE) -> None:
        if await self._permitido(update):
            await self.turno(update, update.effective_message.text)

    async def audio(self, update: Update, contexto: ContextTypes.DEFAULT_TYPE) -> None:
        if not await self._permitido(update):
            return
        mensaje = update.effective_message
        voz = mensaje.voice or mensaje.audio
        archivo = await contexto.bot.get_file(voz.file_id)
        contenido = bytes(await archivo.download_as_bytearray())
        try:
            texto = await asyncio.to_thread(transcribir, self.app.llm, contenido, voz.mime_type or "audio/ogg")
        except Exception:  # noqa: BLE001
            log.exception("no se pudo transcribir")
            await mensaje.reply_text("No pude entender el audio. ¿Me lo escribes?")
            return
        await mensaje.reply_text(f"🎙️ «{texto}»")
        await self.turno(update, texto)

    async def documento(self, update: Update, contexto: ContextTypes.DEFAULT_TYPE) -> None:
        if not await self._permitido(update):
            return
        doc = update.effective_message.document
        if doc.mime_type != "application/pdf":
            await update.effective_message.reply_text("Por ahora solo recibo PDFs.")
            return
        maximo = int(self.app.config.pdf_max_mb * 1024 * 1024)
        if doc.file_size and doc.file_size > maximo:
            await update.effective_message.reply_text(f"El PDF pesa más de {self.app.config.pdf_max_mb:g} MB: no lo proceso.")
            return
        if doc.file_size == 0:
            await update.effective_message.reply_text("El archivo está vacío: no lo proceso.")
            return
        archivo = await contexto.bot.get_file(doc.file_id)
        contenido = bytes(await archivo.download_as_bytearray())
        # Riesgo 3 (2026-12-10): el MIME y el nombre los declara quien envía; se valida el CONTENIDO (firma, estructura y
        # tamaño real) antes de guardarlo en memoria, de que lo vea el agente o de que pueda proponerse su guardado.
        motivo = await asyncio.to_thread(motivo_pdf_invalido, contenido, maximo)
        if motivo:
            log.warning("PDF rechazado en el chat %s: %s", update.effective_chat.id, motivo)
            await update.effective_message.reply_text(f"No proceso ese archivo: {motivo}. Envíame el PDF original.")
            return
        # id único y ligado al chat que lo envió (auditoría: antes un id repetido podía pisar otro PDF pendiente)
        archivo_id = self.app.servicios.recibir_archivo(doc.file_name or "documento.pdf", contenido, update.effective_chat.id)
        nombre = neutralizar((doc.file_name or "documento.pdf")[:120]).replace("]", ")")  # el nombre lo eligió un tercero
        nota = update.effective_message.caption or ""
        await self.turno(update, f"[Archivo PDF recibido: archivo_id={archivo_id}, nombre={nombre}] {nota}".strip(), alcance="documento")

    async def correos(self, update: Update, _: ContextTypes.DEFAULT_TYPE) -> None:
        if await self._permitido(update):
            await self.turno(update, "[Sistema] Revisa los correos nuevos de clientes y atiende cada uno según las reglas.", alcance="correos")

    async def pendientes(self, update: Update, _: ContextTypes.DEFAULT_TYPE) -> None:
        if not await self._permitido(update):
            return
        chat_id = update.effective_chat.id
        pendientes = self.app.cola.pendientes(chat_id)
        por_conciliar = self.app.cola.por_conciliar(chat_id)
        if not pendientes and not por_conciliar:
            await update.effective_message.reply_text("No hay nada pendiente de aprobar.")
        for accion in pendientes:
            await self._mostrar(update, accion)
        for accion in por_conciliar:
            await self._mostrar_conciliacion(update, accion)

    async def boton(self, update: Update, _: ContextTypes.DEFAULT_TYPE) -> None:
        consulta = update.callback_query
        if consulta is None or not await self._permitido(update):
            return
        coincide = _CALLBACK.fullmatch(str(consulta.data or ""))
        if not coincide:
            self.app.cola.registrar("intento_invalido", chat_id=update.effective_chat.id, motivo="callback con formato inválido")
            await consulta.answer()
            await update.effective_chat.send_message("Esa propuesta no existe.")
            return
        await consulta.answer()
        decision, accion_id = coincide.groups()
        chat_id, usuario_id = update.effective_chat.id, self._usuario(update)
        try:
            if decision == "ok":
                accion = await asyncio.to_thread(self.app.cola.aprobar, accion_id, chat_id, usuario_id)
            elif decision == "no":
                accion = self.app.cola.rechazar(accion_id, chat_id, usuario_id)
            else:
                accion = self.app.cola.conciliar(accion_id, chat_id, decision == "ch", usuario_id)
        except OperacionBloqueada as e:
            # No se consumió: los botones siguen ahí para aprobar cuando se cumpla la condición (p. ej. después del pago).
            await update.effective_chat.send_message(f"⏸️ {e}")
            return
        except ErrorNegocio as e:
            await consulta.edit_message_reply_markup(None)
            await update.effective_chat.send_message(str(e))
            return
        marcas = {"hecha": f"✅ Hecho. {accion.resultado}", "fallo": f"⚠️ No se pudo (no se hizo nada): {accion.resultado}",
                  "rechazada": "❌ Rechazada.", "no_ejecutada": f"✖ Conciliada como NO hecha. {accion.resultado}",
                  "desconocido": f"❓ Resultado desconocido: {accion.resultado}"}
        await consulta.edit_message_text(f"{accion.resumen}\n\n{marcas.get(accion.estado, accion.estado)}"[:LIMITE])
        if accion.estado == "desconocido":
            await self._mostrar_conciliacion(update, accion)
        if decision in ("ok", "no"):
            for cancelada in [a for a in self.app.cola.todas(chat_id) if a.estado == "cancelada" and accion.clave and a.depende_de == accion.clave]:
                await update.effective_chat.send_message(f"🚫 También se canceló la propuesta {cancelada.id}: {cancelada.resultado}"[:LIMITE])
        if accion.estado in ("fallo", "rechazada") and decision in ("ok", "no"):
            # el agente se entera para preguntar qué cambiar o explicar el problema (sin poder proponer nada en este turno)
            await self.turno(update, f"[Sistema] La propuesta {accion.id} ({accion.tipo}) quedó {accion.estado}"
                                     + (f": {accion.resultado}" if accion.resultado else "") + ". Pregunta brevemente qué hacer.",
                             alcance="sistema")


def main() -> None:
    config = Config.desde_entorno()
    configurar_registros(config.secretos())
    faltan = config.faltantes("bot")
    if faltan:  # solo nombres de variables, nunca valores
        raise SystemExit("✖ Faltan variables en .env: " + ", ".join(faltan) + ". Ver docs/GUIA_INICIO_WINDOWS.md.")
    app = construir(config)
    bot = Bot(app)
    tg = Application.builder().token(app.config.telegram_token).build()
    tg.add_handler(CommandHandler("start", bot.inicio))
    tg.add_handler(CommandHandler("correos", bot.correos))
    tg.add_handler(CommandHandler("pendientes", bot.pendientes))
    tg.add_handler(CallbackQueryHandler(bot.boton))  # todo callback pasa por la validación de formato, chat y persona
    tg.add_handler(MessageHandler(filters.VOICE | filters.AUDIO, bot.audio))
    tg.add_handler(MessageHandler(filters.Document.ALL, bot.documento))
    tg.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, bot.texto))
    log.info("Bot en marcha (modo %s, modelo %s, persistencia %s, urgente con aprobación=%s, consultas QuickBooks Sandbox=%s). "
             "Ctrl+C para salir.", app.config.modo, app.config.modelo, app.config.persistencia,
             app.config.urgente_requiere_aprobacion, "activadas (solo lectura)" if app.herramientas.qbo is not None else "desactivadas")
    tg.run_polling(allowed_updates=[Update.MESSAGE, Update.CALLBACK_QUERY])


if __name__ == "__main__":
    main()
