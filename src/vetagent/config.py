"""Configuración desde .env. Nunca imprime claves (auditoría: los secretos se excluyen del repr)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parents[2]
# demo: todo en memoria · supabase (híbrido): mascotas, dueños, documentos y correos en Supabase; facturas y pagos en la
# contabilidad de DEMOSTRACIÓN (nunca QuickBooks) · real: Supabase + QuickBooks sandbox (escrituras; no validado)
MODOS = ("demo", "supabase", "real")


@dataclass(frozen=True)
class Config:
    modo: str = "demo"
    modelo: str = "google_genai:gemini-3.5-flash-lite"
    telegram_token: str = field(default="", repr=False)
    usuarios_permitidos: frozenset[int] = field(default_factory=frozenset)
    supabase_url: str = ""
    supabase_key: str = field(default="", repr=False)
    supabase_bucket: str = "documentos"
    qbo_client_id: str = ""
    qbo_client_secret: str = field(default="", repr=False)
    qbo_redirect_uri: str = "http://localhost:3000/quickbooks/callback"
    qbo_tokens_file: Path = RAIZ / ".qbo_tokens.json"
    # Consultas de SOLO LECTURA a QuickBooks Sandbox desde el agente, sin cambiar a MODO=real (desactivadas por defecto)
    qbo_consultas: bool = False
    enviar_correos: bool = False
    correo_prueba: str = ""
    email_host: str = "smtp.gmail.com"
    email_port: int = 587
    email_user: str = ""
    email_pass: str = field(default="", repr=False)
    empresa: str = "TrueBalance"
    tarifa_tarjeta: float = 0.0299
    zona_horaria: str = "America/New_York"
    # Política de la COPIA DE DEMOSTRACIÓN (fase final; pendiente de aprobación del equipo): el cambio de estado «urgente»
    # también espera ✅ (la alerta a la Dra. sale igual en el acto). El comportamiento ORIGINAL de Fabián es False
    # (URGENTE_REQUIERE_APROBACION=0) y sigue disponible y documentado.
    urgente_requiere_aprobacion: bool = True
    # Persistencia de la cola de aprobaciones, la auditoría y los PDF recibidos: memoria | sqlite | supabase
    persistencia: str = "memoria"
    ruta_estado: Path = RAIZ / "datos" / "estado.sqlite3"
    # Horas que una propuesta sigue aprobable (0 = sin vencimiento)
    propuesta_vigencia_horas: float = 24.0
    # Tamaño máximo de un PDF recibido por Telegram (MB)
    pdf_max_mb: float = 10.0

    def faltantes(self, para: str = "bot") -> list[str]:
        """Qué variables faltan para arrancar (solo NOMBRES, nunca valores). para: bot | consola | real."""
        faltan = []
        if para in ("bot", "consola") and not os.environ.get("GOOGLE_API_KEY") and self.modelo.startswith("google_genai:"):
            faltan.append("GOOGLE_API_KEY")
        if para == "bot":
            if not self.telegram_token:
                faltan.append("TELEGRAM_BOT_TOKEN")
        if self.modo not in MODOS:
            faltan.append(f"MODO válido ({' | '.join(MODOS)})")
        if self.modo == "supabase":
            faltan += [n for n, v in (("SUPABASE_URL", self.supabase_url), ("SUPABASE_KEY", self.supabase_key)) if not v]
        if self.modo == "real" or para == "real":
            faltan += [n for n, v in (("SUPABASE_URL", self.supabase_url), ("SUPABASE_KEY", self.supabase_key),
                                      ("QBO_CLIENT_ID", self.qbo_client_id), ("QBO_CLIENT_SECRET", self.qbo_client_secret)) if not v]
            if not self.qbo_tokens_file.exists():
                faltan.append(f"{self.qbo_tokens_file.name} (corre scripts/qbo_autorizar.py)")
        if self.qbo_consultas:
            faltan += [n for n, v in (("QBO_CLIENT_ID", self.qbo_client_id), ("QBO_CLIENT_SECRET", self.qbo_client_secret))
                       if not v and n not in faltan]
            nombre = f"{self.qbo_tokens_file.name} (corre scripts/qbo_autorizar.py)"
            if not self.qbo_tokens_file.exists() and nombre not in faltan:
                faltan.append(nombre)
        if self.persistencia == "supabase":
            faltan += [n for n, v in (("SUPABASE_URL", self.supabase_url), ("SUPABASE_KEY", self.supabase_key)) if not v and n not in faltan]
        if self.enviar_correos:
            faltan += [n for n, v in (("CORREO_PRUEBA", self.correo_prueba), ("EMAIL_USER", self.email_user), ("EMAIL_PASS", self.email_pass)) if not v]
        return faltan

    def secretos(self) -> list[str]:
        """Los valores secretos configurados (para ocultarlos de los registros). Nunca se imprimen."""
        return [v for v in (self.telegram_token, self.supabase_key, self.qbo_client_secret, self.email_pass,
                            os.environ.get("GOOGLE_API_KEY", "")) if v and len(v) >= 6]

    @classmethod
    def desde_entorno(cls) -> "Config":
        load_dotenv(RAIZ / ".env")
        e = os.environ.get
        ids = frozenset(int(x) for x in e("TELEGRAM_USUARIOS_PERMITIDOS", "").replace(" ", "").split(",") if x.isdigit())
        tokens = Path(e("QBO_TOKENS_FILE", ".qbo_tokens.json"))
        return cls(
            modo=e("MODO", "demo").strip().lower(),
            modelo=e("MODELO", cls.modelo),
            telegram_token=e("TELEGRAM_BOT_TOKEN", ""),
            usuarios_permitidos=ids,
            supabase_url=e("SUPABASE_URL", ""),
            supabase_key=e("SUPABASE_KEY", ""),
            supabase_bucket=e("SUPABASE_BUCKET", "documentos"),
            qbo_client_id=e("QBO_CLIENT_ID", ""),
            qbo_client_secret=e("QBO_CLIENT_SECRET", ""),
            qbo_redirect_uri=e("QBO_REDIRECT_URI", cls.qbo_redirect_uri),
            qbo_tokens_file=tokens if tokens.is_absolute() else RAIZ / tokens,
            qbo_consultas=e("QBO_CONSULTAS_HABILITADAS", "0").strip().lower() in ("1", "true", "si", "sí", "yes"),
            enviar_correos=e("ENVIAR_CORREOS", "0") == "1",
            correo_prueba=e("CORREO_PRUEBA", ""),
            email_host=e("EMAIL_HOST", "smtp.gmail.com"),
            email_port=int(e("EMAIL_PORT", "587") or 587),
            email_user=e("EMAIL_USER", ""),
            email_pass=e("EMAIL_PASS", ""),
            empresa=e("EMPRESA", "TrueBalance"),
            tarifa_tarjeta=float(e("TARIFA_TARJETA", "0.0299") or 0.0299),
            zona_horaria=e("ZONA_HORARIA", "America/New_York"),
            # Copia de demostración: por defecto 1 (estricto). Con URGENTE_REQUIERE_APROBACION=0 vuelve el modo original.
            urgente_requiere_aprobacion=e("URGENTE_REQUIERE_APROBACION", "1").strip() != "0",
            persistencia=e("PERSISTENCIA", "memoria").strip().lower(),
            ruta_estado=_ruta(e("RUTA_ESTADO", "datos/estado.sqlite3")),
            propuesta_vigencia_horas=float(e("PROPUESTA_VIGENCIA_HORAS", "24") or 24),
            pdf_max_mb=float(e("PDF_MAX_MB", "10") or 10),
        )


def _ruta(valor: str) -> Path:
    ruta = Path(valor)
    return ruta if ruta.is_absolute() else RAIZ / ruta
