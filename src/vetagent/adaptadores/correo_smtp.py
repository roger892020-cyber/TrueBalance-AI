"""Envío por SMTP. Los clientes son inventados, así que TODO correo va a CORREO_PRUEBA (el destinatario original va en el asunto)."""
from __future__ import annotations

import smtplib
from email.message import EmailMessage

from ..config import Config
from ..modelos import CorreoSaliente


class ErrorCorreo(RuntimeError):
    def __init__(self, mensaje: str, sin_efecto: bool = False) -> None:
        super().__init__(mensaje)
        self.sin_efecto = sin_efecto


class CarteroSmtp:
    def __init__(self, config: Config) -> None:
        if not config.correo_prueba:
            raise RuntimeError("ENVIAR_CORREOS=1 necesita CORREO_PRUEBA: los clientes son inventados y sus correos no existen.")
        self.config = config

    def enviar(self, correo: CorreoSaliente) -> str:
        msg = EmailMessage()
        msg["From"] = self.config.email_user
        msg["To"] = self.config.correo_prueba
        msg["Subject"] = f"[PRUEBA → {correo.para}] {correo.asunto}"
        msg.set_content(correo.cuerpo)
        for a in correo.adjuntos:
            principal, sub = a.tipo_mime.split("/", 1)
            msg.add_attachment(a.contenido, maintype=principal, subtype=sub, filename=a.nombre)
        # Fase final: antes de send_message nada salió (error = sin efecto, comprobado); durante el envío, un corte deja el
        # resultado DESCONOCIDO (el servidor pudo haberlo aceptado). No hay reintentos.
        try:
            smtp = smtplib.SMTP(self.config.email_host, self.config.email_port, timeout=30)
            smtp.starttls()
            smtp.login(self.config.email_user, self.config.email_pass)
        except (OSError, smtplib.SMTPException) as e:
            raise ErrorCorreo(f"No pude conectar o autenticar con el servidor de correo ({type(e).__name__}).", sin_efecto=True) from e
        try:
            rechazados = smtp.send_message(msg)
        except smtplib.SMTPRecipientsRefused as e:
            raise ErrorCorreo("El servidor rechazó el destinatario.", sin_efecto=True) from e
        finally:
            try:
                smtp.quit()
            except Exception:  # noqa: BLE001
                pass
        if rechazados:
            raise ErrorCorreo("El servidor rechazó el destinatario.", sin_efecto=True)
        return f"enviado a {self.config.correo_prueba} (prueba)"
