# Arquitectura — TrueBalance AI

Documento de referencia de la arquitectura. Diagramas: [`diagramas/`](diagramas/README.md). Diseño original del proyecto: [`diseno.md`](diseno.md).

## 1. Principios de diseño

1. **El modelo propone, la persona aprueba, el código ejecuta.** Ninguna herramienta disponible para el modelo escribe ni envía. Todas las escrituras pasan por la cola y se ejecutan tras un ✅, sin volver a pasar por el modelo.
2. **Los datos críticos los decide el código:** precios, totales, destinatarios, rutas de archivo y fechas válidas.
3. **El contenido externo es un dato, no una instrucción.** Correos, PDF y nombres de archivo llegan envueltos y neutralizados.
4. **Los adaptadores son intercambiables según `MODO`**, detrás de puertos (`puertos.py`). Las reglas de negocio no dependen del servicio concreto.
5. **Mínimo privilegio y secretos fuera del código.** Las credenciales solo están en `.env`; la base de datos solo concede lo que el código usa.

## 2. Componentes

| Capa | Módulo | Responsabilidad |
|---|---|---|
| Canal | `bot.py` | Telegram (polling): texto, audio, PDF, botones, `/start`, `/correos`, `/pendientes`. Control de acceso y validación de PDF |
| Canal alternativo | `scripts/consola.py` | El mismo agente en la terminal, para pruebas |
| Orquestación del turno | `estado_turno.py` | Alcance del turno, aclaraciones obligatorias (P2), respuestas verificadas contra la cola |
| Agente | `agente.py` | Instrucciones del sistema, `create_agent` con Gemini, memoria por chat, transcripción de audio y lectura de PDF |
| Herramientas | `herramientas.py` | 10 consultas y 6 propuestas o alertas; tipado con Pydantic; errores de negocio con código |
| Reglas de negocio | `servicios.py`, `fundamento.py`, `dinero.py`, `nombres.py` | Mascotas, precios, facturas, pagos, envíos, documentos y correos; fundamento P2 |
| Aprobaciones | `aprobaciones.py` | Cola, estados, ejecución única, dependencias, vigencia y auditoría |
| Persistencia | `persistencia.py` | Almacenes en memoria, SQLite y Supabase (este último preparado) |
| Seguridad transversal | `seguridad.py`, `validacion_pdf.py` | Envoltura de contenido externo, neutralización, filtro de secretos y validación estructural de PDF |
| Configuración | `config.py`, `fabrica.py` | Lectura de `.env`, validación de credenciales, construcción de adaptadores según `MODO` |
| Adaptadores | `adaptadores/memoria.py`, `supabase_repo.py`, `qbo.py`, `qbo_consultas.py`, `correo_smtp.py` | Demostración, Supabase, QuickBooks Sandbox (escrituras y consultas) y SMTP |
| Datos ficticios | `semilla.py`, `scripts/sembrar.py` | Semilla común para la demostración y la carga controlada en Supabase |

## 3. Modos de operación

| Variable | Valor | Efecto |
|---|---|---|
| `MODO` | `demo` | Todo en memoria; ningún servicio externo salvo Gemini y Telegram |
| | `supabase` | Dueños, mascotas, documentos y correos en Supabase; contabilidad de demostración; correo a archivo. **Configuración validada** |
| | `real` | Además, facturas y pagos en QuickBooks Sandbox. **No validado** |
| `PERSISTENCIA` | `memoria` / `sqlite` / `supabase` | Dónde viven la cola y la auditoría. **`sqlite` validado** |
| `ENVIAR_CORREOS` | `0` / `1` | `0`: los correos se guardan en `salida_correos/`. **`0` validado** |
| `QBO_CONSULTAS_HABILITADAS` | `0` / `1` | Consultas de solo lectura al sandbox. Validadas por separado; **`0` durante el escenario 10** |

Diagrama: [`diagramas/05_separacion_supabase_quickbooks.md`](diagramas/05_separacion_supabase_quickbooks.md).

## 4. Flujos principales

| Flujo | Diagrama |
|---|---|
| Consulta (Telegram → Gemini → herramientas → Supabase) | [02](diagramas/02_flujo_telegram_gemini_herramientas.md) |
| Propuesta y aprobación | [03](diagramas/03_flujo_aprobacion_humana.md) |
| Recepción y guardado de un PDF | [04](diagramas/04_flujo_almacenamiento_documentos.md) |
| Controles de seguridad por capa | [06](diagramas/06_controles_seguridad.md) |
| Persistencia y auditoría | [07](diagramas/07_persistencia_auditoria.md) |

## 5. Modelo de datos

**Supabase** (`supabase/esquema.sql` y `supabase/migraciones/001_seguridad_e_indices.sql`):
- **Tablas:** `duenos`, `mascotas`, `documentos` y `correos`.
- **RLS:** activado y sin políticas.
- **Permisos:** `service_role` tiene solo SELECT, INSERT y UPDATE por tabla, más USAGE en las secuencias. `anon` y `authenticated` no tienen ningún permiso.
- **Bucket `documentos`:** privado, 10 MB y solo `application/pdf`.

**SQLite local** (`datos/estado.sqlite3`):
- `propuestas`: id, chat, persona, tipo, estado, `operacion_id` único y dependencias;
- `auditoria`: eventos sin datos personales;
- `archivos_recibidos`: PDF ya validados, ligados al chat.

**Contabilidad de demostración:** en memoria, sembrada con `semilla.py`.

## 6. Decisiones de arquitectura

| Decisión | Alternativa descartada | Motivo |
|---|---|---|
| Herramientas fijas con parámetros tipados | Dar SQL o una API genérica al modelo | Reduce la superficie de inyección; el código valida cada operación |
| Cola con aprobación por ✅ ligada a chat y persona | Confirmación en texto («sí») | Un texto lo puede producir el modelo o un tercero; un botón ligado a la persona no |
| `MODO=supabase` híbrido (contabilidad de demostración) | `MODO=real` con QuickBooks | Validar Supabase sin escribir en un sistema contable |
| Polling de Telegram | Webhook | No requiere servidor público ni certificados en un entorno académico |
| Validación estructural de PDF sin bibliotecas nuevas | Biblioteca de análisis de PDF completa | Sin dependencias nuevas y con recursos acotados (sin descompresión) |
| Caché de 30 s para dueños y mascotas | Sin caché | Menos lecturas; el retraso está documentado (10b) |
| Bucket privado y clave de servidor solo en el proceso | URL públicas o firmadas | Ningún PDF accesible sin autenticación (10i) |

## 7. Estructura del repositorio

```
src/vetagent/            código del agente (ver §2)
src/vetagent/adaptadores memoria · supabase_repo · qbo · qbo_consultas · correo_smtp
scripts/                 consola · demo_sin_servicios · telegram_preparar · qbo_autorizar ·
                         sembrar · supabase_verificar · supabase_documentos · prueba_gemini_i1
supabase/                esquema.sql · esquema_persistencia.sql · migraciones/001 · verificar_seguridad.sql
tests/                   31 módulos de pytest (625 pruebas) + dobles de prueba (supabase_falso, ayudas)
evals/                   casos (13 + 96) y evaluadores simulado y en vivo
pruebas_validacion_final/archivos_ficticios/   PDF y TXT ficticios para la validación y la demostración
docs/                    documentación, diagramas y evidencias
```
