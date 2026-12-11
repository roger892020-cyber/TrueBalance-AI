# Guía de configuración de integraciones — TrueBalance AI

Resumen de **qué configurar para cada integración y cómo verificarla sin escribir nada**. Los pasos detallados (creación de cuentas y capturas del portal) están en [`GUIA_INSTALACION_EQUIPO.md`](GUIA_INSTALACION_EQUIPO.md), que se cita por sección para no duplicarla.

> **Reglas:**
> - Cada integrante usa **sus propias** credenciales en **su propio** `.env`, que git ignora.
> - Nunca pegues claves en chats, documentos, capturas ni commits.
> - Si una clave se expone, revócala y crea otra.

## 1. Configuración validada (referencia)

Esta es la configuración con la que se aprobaron las 9 pruebas funcionales del 2026-12-10:

```ini
MODO=supabase
PERSISTENCIA=sqlite
ENVIAR_CORREOS=0
QBO_CONSULTAS_HABILITADAS=0
MODELO=google_genai:gemini-3.5-flash-lite
PDF_MAX_MB=10
PROPUESTA_VIGENCIA_HORAS=24
URGENTE_REQUIERE_APROBACION=1
```

**Configuración de respaldo**, que no necesita Supabase: `MODO=demo`, con las mismas opciones.

## 2. Resumen por integración

| Integración | Variables | Guía detallada | Verificación sin escritura | Estado |
|---|---|---|---|---|
| **Gemini** | `GOOGLE_API_KEY`, `MODELO` | Instalación §E | `python scripts\prueba_gemini_i1.py`: sin `--ejecutar` solo revisa la configuración | ✅ Validada |
| **Telegram** | `TELEGRAM_BOT_TOKEN`, `TELEGRAM_BOT_USERNAME`, `TELEGRAM_USUARIOS_PERMITIDOS` | Instalación §F | `python scripts\telegram_preparar.py`: revisa sin mostrar el token. `--obtener-id` da tu ID | ✅ Validada |
| **Supabase** | `SUPABASE_URL`, `SUPABASE_KEY` (secret / `service_role`), `SUPABASE_BUCKET=documentos`, `MODO=supabase` | Instalación §I.2 | `python scripts\supabase_verificar.py --conectar` y `python scripts\supabase_documentos.py` (solo lectura) | ✅ Validada |
| **QuickBooks Sandbox (consultas)** | `QBO_CLIENT_ID`, `QBO_CLIENT_SECRET`, `QBO_REDIRECT_URI`, `QBO_TOKENS_FILE`, `QBO_CONSULTAS_HABILITADAS=1` | Instalación §I.1 · [`INFORME_INTEGRACION_QUICKBOOKS.md`](INFORME_INTEGRACION_QUICKBOOKS.md) | `python scripts\qbo_autorizar.py` crea `.qbo_tokens.json`; después, consulta por Telegram | ✅ Validada (2026-12-10) |
| **QuickBooks Sandbox (escrituras)** | Las anteriores y `MODO=real` | — | — | ⏳ No validada |
| **SMTP** | `ENVIAR_CORREOS=1`, `CORREO_PRUEBA`, `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USER`, `EMAIL_PASS` | — | Todo correo iría solo a `CORREO_PRUEBA` | ⏳ No validada |
| **Persistencia local** | `PERSISTENCIA=sqlite`, `RUTA_ESTADO=datos/estado.sqlite3` | — | Se crea al iniciar el bot | ✅ Validada |

## 3. Supabase paso a paso (resumen)

1. Crea un proyecto **de desarrollo** propio en https://supabase.com.
2. En el SQL Editor ejecuta, en orden:
   1. `supabase/esquema.sql`;
   2. `supabase/migraciones/001_seguridad_e_indices.sql`;
   3. `supabase/verificar_seguridad.sql`, que debe dar **33/33** ✅.
3. En `.env`:
   - `SUPABASE_URL=https://<proyecto>.supabase.co`;
   - `SUPABASE_KEY` = la **secret key** (`sb_secret_…`). Una clave *publishable* o *anon* se rechaza.
4. Verifica la configuración: `python scripts\supabase_verificar.py --conectar`. Solo lee.
5. **Solo en un proyecto nuevo y vacío**, carga los datos ficticios:
   1. ejecuta `python scripts\sembrar.py --solo-supabase`: muestra el destino enmascarado y la frase exacta, y no escribe;
   2. repítelo con `--confirmar CARGAR-FICTICIOS-<últimos 4>`.
6. Comprueba el resultado: `python scripts\supabase_documentos.py` debe indicar coherencia.

> **No vuelvas a sembrar un proyecto que ya tiene datos.** La siembra no sobrescribe ni duplica, pero no hace falta repetirla. El proyecto del equipo ya tiene 8 documentos validados.

## 4. Combinaciones permitidas

| `MODO` | `PERSISTENCIA` | `QBO_CONSULTAS_HABILITADAS` | Uso |
|---|---|---|---|
| `demo` | `sqlite` | `0` | Demostración sin servicios de datos (respaldo) |
| `supabase` | `sqlite` | `0` | **Configuración validada** |
| `demo` o `supabase` | `sqlite` | `1` | Consultas de QuickBooks Sandbox, etiquetadas aparte |
| `real` | cualquiera | cualquiera | **No usar** en la entrega: escrituras en QuickBooks no validadas |

## 5. Problemas frecuentes

| Síntoma | Causa probable | Solución |
|---|---|---|
| «Este asistente es privado.» con tu cuenta | Tu ID no está en `TELEGRAM_USUARIOS_PERMITIDOS` | `python scripts\telegram_preparar.py --obtener-id` y reinicia el bot |
| Error 42501 en Supabase | No se aplicó la migración 001 | Ejecuta la migración y `verificar_seguridad.sql` |
| El bot rechaza la clave de Supabase | Es la *publishable* o *anon* | Usa la *secret key* |
| «Tuve un problema técnico…» | Cuota o red de Gemini | Espera un minuto; revisa la cuota en AI Studio |
| «La consulta a QuickBooks no está disponible…» | `QBO_CONSULTAS_HABILITADAS=0` | Es lo esperado en la configuración validada |

Más casos en [`GUIA_INSTALACION_EQUIPO.md`](GUIA_INSTALACION_EQUIPO.md) §H.
