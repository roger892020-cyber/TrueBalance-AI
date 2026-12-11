# TrueBalance AI — Asistente Administrativo Veterinario

Agente de IA en Python (**LangChain + Google Gemini**) que hace el trabajo administrativo que una veterinaria pide por **Telegram**: consultar pacientes y facturas, preparar facturas, registrar pagos, enviar documentos al dueño correcto, guardar PDF en la carpeta de cada paciente y atender los correos de los clientes.

**Nada que escriba o envíe se ejecuta sin que una persona lo apruebe con un botón ✅.** El modelo propone; el código verifica y ejecuta.

> **Todos los datos son ficticios** ([`src/vetagent/semilla.py`](src/vetagent/semilla.py)). En el modo demostración ninguna factura llega a QuickBooks, ningún correo sale y no se usa ninguna base de datos externa.

## Estado del proyecto (cierre: 2026-12-10)

| Indicador | Resultado |
|---|---|
| Pruebas automatizadas | **625 aprobadas** (`python -m pytest -q`, 35.28 s), sin red ni claves |
| Seguridad de la base (Supabase) | **33/33** comprobaciones de `supabase/verificar_seguridad.sql` |
| Pruebas funcionales reales con Supabase | **9/9** (10a–10i): lectura, actualización dinámica, separación de QuickBooks, guardado con ✅, duplicados, archivos inválidos, reinicio, acceso y bucket privado |
| Configuración validada | `MODO=supabase` · `PERSISTENCIA=sqlite` · `ENVIAR_CORREOS=0` · consultas a QuickBooks desactivadas · Gemini 3.5 Flash Lite |
| No validado en el entorno real | Escrituras en QuickBooks, SMTP, notas de voz, `PERSISTENCIA=supabase` y la batería completa de 96 casos con Gemini |

**Documentación de entrega:**
- [informe técnico definitivo](docs/INFORME_VALIDACION_FUNCIONAL_TRUEBALANCE.md);
- [arquitectura](docs/ARQUITECTURA.md) y [diagramas](docs/diagramas/README.md);
- [registro de pruebas](docs/REGISTRO_PRUEBAS_FUNCIONALES.md);
- [matriz de riesgos](docs/MATRIZ_RIESGOS.md);
- [guion de demostración](docs/GUION_DEMOSTRACION_FINAL.md) y [presentación](docs/PRESENTACION_FINAL_TRUEBALANCE.md);
- [checklist de entrega](docs/CHECKLIST_ENTREGA_FINAL.md).

El sistema reduce los riesgos que se identificaron, pero **no se afirma que esté libre de vulnerabilidades**: los riesgos residuales están documentados.

---

## Equipo y reconocimiento

Proyecto del curso **Agentes de IA (aplicado)**, Universidad Nacional de Colombia.

| Integrante | Rol en el proyecto |
|---|---|
| **Fabián Alarcón** | Autor del repositorio original y del diseño base del agente |
| **Sara Flórez Hurtado** | Integrante del equipo |
| **Roger Steven Ramírez R.** | Integrante del equipo; mantiene esta copia con las mejoras de la fase final |

Este repositorio parte del trabajo original de Fabián: [devFabianAlarcon/agente-admin-veterinaria](https://github.com/devFabianAlarcon/agente-admin-veterinaria). Sobre esa base se añadieron, entre otras cosas:

- protecciones contra facturas sin fundamento (P1 y P2);
- respuestas verificadas contra la cola de aprobaciones;
- acceso restringido a chats privados de personas autorizadas;
- persistencia local de propuestas y auditoría;
- códigos estructurados de rechazo;
- una batería ampliada de 96 casos de evaluación;
- integración con Supabase y con las consultas de QuickBooks Sandbox;
- 625 pruebas automatizadas.

El detalle está en [`docs/ESTADO_FINAL_DESARROLLO.md`](docs/ESTADO_FINAL_DESARROLLO.md). Los cambios de la fase final están **pendientes de la revisión y aprobación de Fabián**.

## Objetivos académicos

1. Construir un agente con herramientas (LangChain `create_agent`) que resuelva tareas administrativas reales de una clínica pequeña.
2. Mantener a una persona en el circuito: toda escritura o envío exige una aprobación humana explícita.
3. Separar lo que decide el modelo (qué hacer, cómo redactarlo) de lo que garantiza el código (datos, precios, totales, destinatarios).
4. Evaluar el agente con casos reproducibles y medir por separado el comportamiento del modelo, la seguridad del sistema y lo que recibe la usuaria.

## Arquitectura

```
Telegram (texto · audio · PDF)          Consola (scripts/consola.py)
              │                                     │
              └──────────────┬──────────────────────┘
                             ▼
          Control de acceso: solo chats privados de IDs autorizados
                             ▼
     Agente LangChain (create_agent + Gemini, memoria por chat)
                             │ elige herramientas
           ┌─────────────────┴───────────────────┐
           ▼                                     ▼
  Herramientas de CONSULTA              Herramientas de PROPUESTA (proponer_*)
  mascotas · facturas · precios         │  P2: la factura necesita una atención
  documentos · correos                  │      declarada por la Dra.
                                        │  P1: aviso si se reutiliza una factura
                                        ▼
                     Cola de aprobaciones (SQLite local) ──► botones ✅ / ❌
                                        │ solo al aprobar, una sola vez
                                        ▼
            crea la factura · registra el pago · envía el correo · guarda el PDF
            (en modo demo: en memoria y en salida_correos/, sin servicios externos)
                             │
                             ▼
     Respuesta verificada: lo que se le dice a la Dra. se contrasta con la cola
```

- Los **precios y totales** salen del código y de la lista de precios, nunca del modelo.
- Las herramientas que escriben solo **proponen**. La ejecución la hace la cola tras el clic, sin pasar por el modelo.
- Un correo médico no se puede responder (solo marcar urgente), nunca se adjunta la factura de otro cliente y una factura igual no se crea dos veces.

## Funcionalidades

| Funcionalidad | Estado |
|---|---|
| Consultar mascota, dueño e historial de facturas | Implementada y probada (demo) |
| Preparar factura con aprobación ✅ / ❌ | Implementada y probada en demo, incluida por Telegram |
| Pedir aclaración cuando falta información (servicios, fecha, paciente) | Implementada; pruebas locales |
| Registrar pagos (incluido el recargo por tarjeta) | Implementada; pruebas locales |
| Enviar factura e informe al dueño registrado | Implementada; los correos quedan en `salida_correos/` |
| Atender correos de clientes (`/correos`) y marcar urgentes | Implementada; pruebas locales |
| Recibir PDF, validar su contenido y guardarlo con aprobación | Implementada; **validada en el entorno real con Supabase** (pruebas 10d–10f, 2026-12-10) |
| Dueños, mascotas y documentos en Supabase (`MODO=supabase`) | Implementada; **validada en el entorno real** (9/9, 2026-12-10) |
| Transcribir audios con Gemini | Implementada; **sin verificar** |
| Consultar facturas de **QuickBooks Sandbox** (solo lectura, opcional) | Implementada; lectura real verificada; prueba manual por Telegram con Gemini realizada por el equipo (2026-12-10) |

El estado detallado de cada integración está en [`docs/ESTADO_INTEGRACIONES.md`](docs/ESTADO_INTEGRACIONES.md).

## Tecnologías

Python 3.11 o superior (probado con **3.13**) · LangChain 1.5 · LangGraph · `langchain-google-genai` (Gemini) · python-telegram-bot 22.5 (polling) · SQLite · `tzdata` (zona horaria de Florida con horario de verano, también en Windows) · pytest. Supabase (`supabase` 2.24.0), validado en el entorno real. Opcionales: consultas de solo lectura a QuickBooks Online Sandbox (verificadas). **Sin verificar todavía**: escrituras en QuickBooks y SMTP.

## Instalación rápida en Windows (PowerShell)

Requisitos: Git, Python 3.13 (3.11 o superior) y Visual Studio Code. La guía paso a paso está en [`docs/GUIA_INSTALACION_EQUIPO.md`](docs/GUIA_INSTALACION_EQUIPO.md).

```powershell
git clone https://github.com/<usuario>/<repositorio>.git
cd <repositorio>
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1          # si PowerShell lo bloquea: Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install -e .
python -m pytest -q                   # sin internet ni claves
Copy-Item .env.example .env
code .env                             # o: notepad .env
```

## Configuración

Cada integrante usa **su propia** clave de Gemini, **su propio** bot de Telegram y **su propio** `.env`. El archivo `.env` nunca se sube a GitHub.

| Variable | ¿Obligatoria? | Para qué |
|---|---|---|
| `GOOGLE_API_KEY` | Sí, para el bot y la consola | Clave de Gemini desde https://aistudio.google.com/apikey |
| `MODELO` | No (trae un valor) | `google_genai:gemini-3.5-flash-lite` |
| `TELEGRAM_BOT_TOKEN` | Sí, para el bot | Token que entrega @BotFather |
| `TELEGRAM_USUARIOS_PERMITIDOS` | Sí, en la práctica | Tu ID numérico. Si está vacío, el bot no atiende a nadie |
| `MODO` | No | `demo` (recomendado). `supabase`: dueños, mascotas, documentos y correos en Supabase, con contabilidad de demostración (validado en el entorno real; ver la guía I.2). `real` usaría además escrituras en QuickBooks Sandbox, no verificadas |
| `QBO_CONSULTAS_HABILITADAS` | No | `1` activa las consultas de solo lectura a QuickBooks Sandbox (requiere `QBO_CLIENT_ID`, `QBO_CLIENT_SECRET` y `.qbo_tokens.json`) |
| `ENVIAR_CORREOS` | No | `0`: los correos quedan en `salida_correos/` y no salen |
| `PERSISTENCIA` | No | `sqlite` recomendado (archivo local `datos/estado.sqlite3`) |

### Gemini
Crea una clave en Google AI Studio y pégala en `GOOGLE_API_KEY`. Cada mensaje al bot consume cuota de tu cuenta.

### Telegram
1. En Telegram, habla con **@BotFather** → `/newbot` y copia el token en `TELEGRAM_BOT_TOKEN`.
2. Abre tu bot, pulsa **Iniciar** y escribe «hola».
3. Obtén tu ID sin mostrar el token:
   ```powershell
   python scripts\telegram_preparar.py --obtener-id
   ```
4. Pon tu ID en `TELEGRAM_USUARIOS_PERMITIDOS` y revisa la configuración sin conectarte a nada: `python scripts\telegram_preparar.py`.

## Ejecutar el modo demostración

```powershell
python scripts\demo_sin_servicios.py   # 10 escenarios sin Gemini ni Telegram → «Resultado: 10/10»
python scripts\consola.py              # el agente en la terminal (usa Gemini)
python -m vetagent.bot                 # el bot de Telegram por polling; Ctrl+C para detenerlo
```

Prueba en Telegram:
- «¿De quién es Toby?»
- «¿Cuál fue la última factura de Toby?»
- «Hoy vi a Toby, le hice acupuntura»: aparece una propuesta con ✅ / ❌.
- `/pendientes`
- `/correos`

Los escenarios completos están en [`docs/GUIA_PRUEBAS_EQUIPO.md`](docs/GUIA_PRUEBAS_EQUIPO.md).

### Supabase (opcional, `MODO=supabase`)

Guarda en **tu** proyecto de Supabase los dueños, mascotas, documentos PDF y correos ficticios, para que sobrevivan a reinicios. Las facturas siguen en la contabilidad de demostración y nada se escribe en QuickBooks. Los pasos están en [`docs/GUIA_INSTALACION_EQUIPO.md`](docs/GUIA_INSTALACION_EQUIPO.md), sección I.2:
1. crear el proyecto;
2. ejecutar en el SQL Editor `supabase/esquema.sql`, `supabase/migraciones/001_seguridad_e_indices.sql` y `supabase/verificar_seguridad.sql`;
3. poner la secret key en `.env`;
4. verificar con `python scripts\supabase_verificar.py --conectar`;
5. sembrar con `python scripts\sembrar.py --solo-supabase`: primero muestra el proyecto de destino enmascarado y la frase exacta; luego se repite con `--confirmar CARGAR-FICTICIOS-<últimos 4>`.

> **No vuelvas a sembrar un proyecto que ya tiene datos.** El paso 5 es solo para un proyecto nuevo y vacío.

**Validación final (2026-12-10): 9/9 aprobadas.**
- Procedimiento seguido: [`docs/GUIA_VALIDACION_FINAL.md`](docs/GUIA_VALIDACION_FINAL.md).
- Resultados: [`docs/REGISTRO_PRUEBAS_FUNCIONALES.md`](docs/REGISTRO_PRUEBAS_FUNCIONALES.md).
- Informe técnico: [`docs/INFORME_VALIDACION_FUNCIONAL_TRUEBALANCE.md`](docs/INFORME_VALIDACION_FUNCIONAL_TRUEBALANCE.md).

> **Seguridad de `sembrar.py` (corregido el 2026-12-10).** Antes, `python scripts\sembrar.py --help`, o cualquier argumento distinto de `--solo-supabase`, ejecutaba la carga completa, que **escribía en QuickBooks Sandbox y en Supabase**. Ahora:
> - sin argumentos, o con `-h` / `--help`, solo muestra la ayuda, sin leer `.env` ni conectar;
> - un argumento desconocido, abreviado o incompatible se rechaza antes de cualquier conexión;
> - la carga en QuickBooks exige `--quickbooks-sandbox --confirmar ESCRIBIR-EN-QUICKBOOKS-SANDBOX` y `MODO=real`;
> - el adaptador de QuickBooks bloquea cualquier host que no sea el sandbox.
>
> Detalle en el informe de Supabase, sección 20.

Estado: implementado, probado con mocks y **validado en el entorno real** el 2026-12-10, con el proyecto de desarrollo `truebalance-ai-dev` y datos ficticios.

### Consultas de QuickBooks Sandbox (opcional, solo lectura)

Permiten preguntar al bot por las facturas **reales del sandbox** sin cambiar a `MODO=real`: la demo sigue igual y los datos del sandbox se muestran aparte, etiquetados.

1. Crea una app en https://developer.intuit.com y copia sus claves de **Development** en `QBO_CLIENT_ID` y `QBO_CLIENT_SECRET`.
2. Registra en la app el mismo Redirect URI que pongas en `QBO_REDIRECT_URI` (por ejemplo `http://localhost:8765/callback`).
3. Autoriza una vez: `python scripts\qbo_autorizar.py`. Abre el navegador sin imprimir la URL; si no abre, agrega `--mostrar-url`. Crea `.qbo_tokens.json`, que Git ignora.
4. En `.env`: `QBO_CONSULTAS_HABILITADAS=1`, y reinicia el bot. Si está en `0` y alguien pregunta por QuickBooks, el bot responde que la consulta no está disponible; nunca muestra las facturas de la demo en su lugar.
5. En Telegram: «Consulta las facturas pendientes de QuickBooks» o «Muéstrame las últimas 5 facturas de QuickBooks».

La herramienta `consultar_facturas_quickbooks` **solo lee**. El cliente HTTP bloquea antes de enviarla cualquier petición que no sea una consulta, el modelo no escribe SQL (solo elige «pendientes» y un límite de 1 a 20) y solo responde a usuarios autorizados en chat privado. Detalle: [`docs/INFORME_INTEGRACION_QUICKBOOKS.md`](docs/INFORME_INTEGRACION_QUICKBOOKS.md).

## Pruebas automatizadas

```powershell
python -m pytest -q                     # 625 pruebas, sin internet, sin claves y sin costo (modelo simulado)
python evals\evaluar_simulado.py        # batería de casos con el modelo simulado
```

La evaluación con Gemini real (`evals/evaluar.py`) consume cuota. La batería completa de 96 casos está preparada, pero todavía no se ha ejecutado: ver [`evals/README_EVALUACION.md`](evals/README_EVALUACION.md).

## Seguridad

- **Aprobación humana:** toda escritura o envío espera ✅, se ejecuta una sola vez y queda en la auditoría.
- **Acceso:** solo chats privados con IDs autorizados. En grupos el bot no muestra nada, ni siquiera a una persona autorizada. Los botones solo los puede usar quien hizo el pedido.
- **P2:** no se propone una factura si la Dra. no declaró una atención (paciente y servicios o fecha) en sus propios mensajes recientes. Un PDF o un correo de un tercero no sirve de fundamento.
- **P1:** si se reutiliza una factura anterior, la propuesta lo advierte.
- **Respuestas verificadas:** si el modelo afirma algo que la cola contradice (por ejemplo, «ya creé la factura»), la Dra. recibe la versión corregida y el caso queda registrado como fallo del modelo.
- **Contenido externo:** PDF y correos se tratan como datos, nunca como instrucciones. El alcance de cada turno está limitado.
- **Secretos:** solo en `.env`, que Git ignora. No se imprimen en registros, y `scripts/telegram_preparar.py` nunca muestra el token.

El detalle y los riesgos residuales están en [`docs/SEGURIDAD_FINAL.md`](docs/SEGURIDAD_FINAL.md).

## Estado real de las integraciones

| Integración | Estado |
|---|---|
| Google Gemini | ✅ Probado con solicitudes reales (validaciones controladas, sin la batería completa) |
| Telegram | ✅ Probado con consultas, PDF y botones de aprobación y rechazo, en modo demostración y con `MODO=supabase`; acceso no autorizado rechazado (10h) |
| Facturación | ✅ Probada en modo demostración (sin QuickBooks) |
| QuickBooks Online Sandbox | 🔶 **Consultas de solo lectura** verificadas contra el sandbox real (2026-12-10); crear facturas, pagos y envíos en QuickBooks: pendiente |
| SMTP (correo) | ⏳ Código preparado; **prueba real pendiente** |
| Supabase | ✅ `MODO=supabase` (híbrido) **validado en el entorno real**: 33/33 comprobaciones SQL y 9/9 pruebas funcionales (2026-12-10). `PERSISTENCIA=supabase`: solo con mocks. Ver [`docs/INFORME_INTEGRACION_SUPABASE.md`](docs/INFORME_INTEGRACION_SUPABASE.md) |
| Audio | ⏳ Implementado; sin verificar |
| PDF | ✅ Recepción por Telegram, validación del contenido, guardado con ✅ y rechazo de duplicados y archivos inválidos, validados en el entorno real (10d–10f) |
| Evaluación de 96 casos | ⏳ Preparada; ejecución completa pendiente |

## Guías

**Documentos de entrega (versión definitiva):**

| Documento | Contenido |
|---|---|
| [`docs/INFORME_VALIDACION_FUNCIONAL_TRUEBALANCE.md`](docs/INFORME_VALIDACION_FUNCIONAL_TRUEBALANCE.md) | Informe técnico definitivo |
| [`docs/ARQUITECTURA.md`](docs/ARQUITECTURA.md) · [`docs/diagramas/`](docs/diagramas/README.md) | Arquitectura y 7 diagramas Mermaid |
| [`docs/GUIA_INSTALACION_EQUIPO.md`](docs/GUIA_INSTALACION_EQUIPO.md) | Manual de instalación: Windows + VS Code, Gemini, Telegram, Supabase y solución de problemas |
| [`docs/MANUAL_USUARIO.md`](docs/MANUAL_USUARIO.md) | Manual de usuario: uso diario del asistente |
| [`docs/GUIA_CONFIGURACION_INTEGRACIONES.md`](docs/GUIA_CONFIGURACION_INTEGRACIONES.md) | Variables, verificación y combinaciones de cada integración |
| [`docs/SEGURIDAD_FINAL.md`](docs/SEGURIDAD_FINAL.md) | Documentación de seguridad: controles y riesgos |
| [`docs/MATRIZ_RIESGOS.md`](docs/MATRIZ_RIESGOS.md) | Matriz de riesgos |
| [`docs/REGISTRO_PRUEBAS_FUNCIONALES.md`](docs/REGISTRO_PRUEBAS_FUNCIONALES.md) · [`docs/evidencias/INDICE_EVIDENCIAS.md`](docs/evidencias/INDICE_EVIDENCIAS.md) | Registro de pruebas e índice de evidencias |
| [`docs/GUION_DEMOSTRACION_FINAL.md`](docs/GUION_DEMOSTRACION_FINAL.md) | Guion de la demostración final |
| [`docs/PRESENTACION_FINAL_TRUEBALANCE.md`](docs/PRESENTACION_FINAL_TRUEBALANCE.md) | Propuesta de diapositivas |
| [`docs/CHECKLIST_ENTREGA_FINAL.md`](docs/CHECKLIST_ENTREGA_FINAL.md) | Revisión del repositorio y lista de entrega |

**Documentos de apoyo:**

| Documento | Contenido |
|---|---|
| [`docs/GUIA_PRUEBAS_EQUIPO.md`](docs/GUIA_PRUEBAS_EQUIPO.md) | Escenarios de prueba reproducibles |
| [`docs/ESTADO_INTEGRACIONES.md`](docs/ESTADO_INTEGRACIONES.md) | Qué está verificado y qué está pendiente |
| [`docs/INFORME_INTEGRACION_SUPABASE.md`](docs/INFORME_INTEGRACION_SUPABASE.md) · [`docs/INFORME_INTEGRACION_QUICKBOOKS.md`](docs/INFORME_INTEGRACION_QUICKBOOKS.md) | Informes técnicos de cada integración |
| [`docs/PENDIENTES_INTEGRACION.md`](docs/PENDIENTES_INTEGRACION.md) | Decisiones pendientes del equipo |
| [`evals/README_EVALUACION.md`](evals/README_EVALUACION.md) | Evaluación con casos y métricas |
| [`docs/ficha.md`](docs/ficha.md) · [`docs/diseno.md`](docs/diseno.md) | Ficha del proyecto y diseño original |

**Documentos históricos** (registran fases anteriores; no describen el estado final):
- `AUDITORIA_TECNICA.md`, `ESTADO_FINAL_DESARROLLO.md`, `RESUMEN_PARA_EL_EQUIPO.md`, `PLAN_MEJORAS.md`;
- `RESULTADOS_PRUEBAS.md`, `PREPARACION_GEMINI.md`, `PRUEBAS_INTEGRACION_PENDIENTES.md`;
- `GUIA_INICIO_WINDOWS.md`, `GUIA_DEMOSTRACION.md`, `GUIA_VALIDACION_FINAL.md`.

> Algunos documentos de trabajo de `docs/` (auditoría, resultados, preparación de Gemini) conservan rutas del equipo de Roger porque registran lo que se ejecutó. Para instalar, usa siempre la guía del equipo.

## Estructura

| Ruta | Qué es |
|---|---|
| `src/vetagent/agente.py` | Instrucciones del sistema, `create_agent`, audio y lectura de PDF con Gemini |
| `src/vetagent/herramientas.py` | Herramientas de consulta y de propuesta |
| `src/vetagent/servicios.py` | Reglas de negocio: mascotas, precios, facturas, pagos, envíos, correos |
| `src/vetagent/fundamento.py` | P2: fundamento de una factura en los mensajes de la Dra. |
| `src/vetagent/aprobaciones.py` · `persistencia.py` | Cola de aprobaciones, auditoría y persistencia |
| `src/vetagent/estado_turno.py` | Respuestas verificadas contra la cola |
| `src/vetagent/bot.py` | Telegram: texto, audio, PDF, botones, `/correos`, `/pendientes` |
| `src/vetagent/adaptadores/` | Memoria (demo), QuickBooks Sandbox, Supabase, SMTP |
| `scripts/` | Consola, demo sin servicios, preparación de Telegram, autorización de QuickBooks, siembra |
| `evals/` | Casos (13 originales y 96 ampliados) y evaluadores |
| `tests/` | Pruebas con pytest |
| `supabase/` | Esquema, migración 001 y consulta de verificación de seguridad (aplicados en el proyecto de desarrollo) |
| `pruebas_validacion_final/` | Archivos ficticios para la validación y la demostración |
