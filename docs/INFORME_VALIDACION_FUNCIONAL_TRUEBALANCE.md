# Informe técnico definitivo — TrueBalance AI

**Asistente administrativo veterinario basado en un agente de IA con aprobación humana**
Curso *Agentes de IA (aplicado)* · Universidad Nacional de Colombia
**Equipo:** Fabián Alarcón · Sara Flórez Hurtado · Roger Steven Ramírez R.
**Versión:** definitiva · **Fecha de corte:** 2026-12-10

> Todos los dueños, mascotas, facturas, correos y documentos que aparecen en este informe son **ficticios**. El informe no contiene credenciales, URL de proyectos, identificadores de Telegram ni URL firmadas.

---

## Tipos de evidencia

Cada resultado indica de qué tipo de evidencia proviene:

| Código | Tipo de validación | Quién la hizo | Qué demuestra |
|---|---|---|---|
| **[A]** | Prueba automatizada con *mocks* | pytest, sin red ni claves | La **lógica** del código con servicios sustituidos. No demuestra el comportamiento de Gemini ni de la red reales |
| **[M]** | Prueba manual real | Equipo (Roger), con Telegram, Gemini y Supabase reales | El comportamiento de punta a punta. La aprobación ✅ la pulsó una persona |
| **[V]** | Verificación directa | Asistente de desarrollo (Claude), **solo lectura** | Contraste con archivos locales (auditoría SQLite, fotos de la tabla) o con Supabase (consultas, listado de Storage, peticiones HTTP sin credenciales) |
| **[U]** | Resultado reportado por el usuario | Equipo | Observación del equipo sin archivo de respaldo en el repositorio, como capturas o salidas de consola |
| **[I]** | Implementado, no validado | — | El código existe, pero no se ha probado en el entorno real |

---

## 1. Resumen ejecutivo

TrueBalance AI es un asistente por Telegram para el trabajo administrativo de una clínica veterinaria. Un agente de LangChain con **Gemini 3.5 Flash Lite** consulta dueños, mascotas, facturas y documentos. También **propone** operaciones: facturas, pagos, envíos y guardado de PDF. Ninguna se ejecuta hasta que una persona autorizada pulsa **✅**. El modelo decide qué hacer y cómo redactarlo; el código garantiza datos, precios, totales, destinatarios y ejecución única.

En la fase final se integró **Supabase** como base de datos y almacenamiento de documentos, en la configuración `MODO=supabase`. La contabilidad siguió siendo de demostración para no escribir en QuickBooks.

**Resultados al cierre:**

| Ámbito | Resultado | Tipo |
|---|---|---|
| Pruebas automatizadas | **625 aprobadas, 0 fallidas** (`python -m pytest -q`, 35.28 s) | [A] |
| Seguridad de la base de datos | **33/33** comprobaciones de `supabase/verificar_seguridad.sql` | [M][U] |
| Escenario funcional con Supabase | **9/9 aprobadas** (10a–10i) en el entorno real | [M][V][U], detalle en §15 |
| Gemini real | I-1: 9/9 comprobaciones; validaciones controladas N73 3/3 y N96 1/3; **0 operaciones sin aprobación** | [M] con evidencia en archivo |
| Hallazgos de seguridad de la fase | 6 identificados y corregidos con pruebas de regresión | [A] |
| Escrituras remotas del asistente de desarrollo | **Ninguna**: solo lecturas autorizadas | [V] |

**Conclusión breve:** el sistema cumple sus objetivos funcionales en el entorno de desarrollo con datos ficticios. Los controles verificados reducen los riesgos identificados, pero **no** se afirma que el sistema esté libre de vulnerabilidades: quedan riesgos residuales (§17) y componentes sin validar en el entorno real (§18).

## 2. Planteamiento del problema

Una clínica veterinaria pequeña dedica tiempo considerable a tareas administrativas repetitivas:
- buscar al dueño de un paciente y su historial de facturas;
- preparar facturas a partir de lo atendido;
- registrar pagos;
- enviar documentos al cliente correcto;
- archivar informes médicos;
- atender correos.

Estas tareas son propensas a errores con consecuencias reales: cobrar un servicio no prestado, enviar un informe a otro cliente o duplicar un documento.

Un agente de lenguaje natural puede reducir ese trabajo, pero introduce riesgos propios:
- **alucinaciones:** inventar precios u operaciones;
- **inyección de instrucciones:** desde correos o PDF de terceros;
- **acciones no autorizadas;**
- **exposición de datos personales y de credenciales.**

**Pregunta de diseño:** ¿cómo aprovechar un agente de IA para el trabajo administrativo sin que una decisión del modelo pueda, por sí sola, escribir datos, cobrar o enviar información?

## 3. Objetivos

**General:** construir y validar un agente de IA con herramientas que resuelva tareas administrativas de una clínica veterinaria, con aprobación humana obligatoria para toda operación sensible.

**Específicos:**
1. Responder consultas en lenguaje natural sobre dueños, mascotas, facturas, documentos y correos.
2. Preparar facturas, pagos, envíos y guardado de documentos **sin ejecutarlos** hasta la aprobación humana.
3. Integrar servicios reales (Gemini, Telegram, Supabase y QuickBooks Sandbox) sin comprometer datos ni credenciales.
4. Resistir la inyección de instrucciones desde correos, PDF y datos externos.
5. Evaluar el sistema con evidencias verificables, separando claramente lo simulado de lo real.

## 4. Alcance

**Incluido y validado:**
- conversación por Telegram con Gemini;
- consultas de dueños, mascotas, facturas y documentos;
- propuestas con aprobación ✅/❌;
- recepción y validación de PDF;
- guardado de documentos en Supabase Storage;
- prevención de duplicados;
- control de acceso;
- persistencia de la cola y de la auditoría en SQLite;
- contabilidad de demostración;
- consultas de solo lectura a QuickBooks Sandbox, validadas en una prueba anterior.

**Incluido, no validado en el entorno real [I]:**
- escrituras en QuickBooks Sandbox (`MODO=real`);
- envío de correo por SMTP;
- transcripción de notas de voz;
- `PERSISTENCIA=supabase`;
- evaluación completa de 96 casos con Gemini.

**Fuera del alcance:**
- datos reales de clientes;
- producción;
- QuickBooks de producción, bloqueado técnicamente;
- despliegue en servidores;
- interfaz web;
- facturación electrónica oficial.

## 5. Arquitectura del sistema

Documentación detallada: [`ARQUITECTURA.md`](ARQUITECTURA.md). Diagramas: [`diagramas/`](diagramas/README.md).

```
Telegram ─► bot.py ── control de acceso (lista de usuarios, solo chat privado, chat = persona)
              │        validación estructural de PDF (validacion_pdf.py)
              ▼
        estado_turno ── alcance del turno · respuestas verificadas · aclaraciones (P2)
              ▼
        Agente LangChain (create_agent) ◄──► Gemini 3.5 Flash Lite
              │  solo herramientas fijas con parámetros tipados (sin SQL, sin red libre)
              ▼
        herramientas.py ── consultas · propuestas (proponer_*)
              ▼
        Cola de aprobaciones ── ✅/❌ · ejecución única · auditoría · SQLite
              ▼
        servicios.py ── reglas de negocio · adaptadores según MODO
              ├─ Supabase: dueños, mascotas, documentos (Storage privado), correos
              ├─ Contabilidad de demostración (memoria): facturas y pagos
              ├─ Cartero a archivo (salida_correos/): correos
              └─ QuickBooks Sandbox: consultas de solo lectura (opcional, desactivadas en la validación)
```

**Principio rector:** *el modelo propone, la persona aprueba, el código ejecuta*.

## 6. Tecnologías utilizadas

| Capa | Tecnología | Versión |
|---|---|---|
| Lenguaje | Python | 3.13.5 (requiere ≥ 3.11) |
| Agente | LangChain (`create_agent`) · LangGraph | 1.5.0 · 1.2.22 |
| Modelo | Google Gemini mediante `langchain-google-genai` | `gemini-3.5-flash-lite` · 4.5.0 |
| Canal | python-telegram-bot (polling) | 22.5 |
| Base de datos y archivos | Supabase (Postgres + Storage) mediante `supabase-py` | 2.24.0 |
| Persistencia local | SQLite (biblioteca estándar) | — |
| Contabilidad externa (opcional) | QuickBooks Online Sandbox (OAuth 2.0, `httpx`) | httpx 0.28.1 |
| Validación de datos | Pydantic | 2.14.4 |
| Zona horaria | `tzdata` (America/New_York) | 2026.6 |
| Pruebas | pytest | 9.2.0 |

Las versiones instaladas en el entorno de validación coinciden con las fijadas en `requirements.txt`; se revisó con `pip freeze` el 2026-12-10.

## 7. Diseño del agente

- **Construcción:** `create_agent` de LangChain con Gemini, instrucciones del sistema en `agente.py` y memoria de conversación por chat.
- **Separación de responsabilidades:**
  - **Gemini** interpreta la intención, elige herramientas y redacta.
  - **El código** busca datos, calcula precios y totales, valida destinatarios y ejecuta tras la aprobación.
- **Alcance por turno** (`estado_turno.py`): `todo`, `correos`, `documento` o `sistema`. Un turno de correos o de documento no puede crear pagos ni facturas.
- **P2 · fundamento obligatorio:** una factura solo se propone si la Dra. declaró una atención (paciente y servicios o fecha) en sus propios mensajes. Un PDF o un correo de un tercero no sirve de fundamento.
- **P1 · aviso de reutilización:** si se reutiliza una factura anterior, la propuesta lo advierte.
- **Respuestas verificadas:** si el modelo afirma algo que la cola contradice («ya creé la factura»), la Dra. recibe la versión corregida por el código.
- **Contenido externo como datos:** correos y textos de PDF llegan envueltos (`envolver_externo`), y las marcas que imitan al sistema se neutralizan.

## 8. Herramientas disponibles

Definidas en `src/vetagent/herramientas.py`. Ninguna acepta SQL, nombres de tabla ni URL.

| Herramienta | Tipo | Función |
|---|---|---|
| `buscar_mascota` | Consulta | Mascota, dueño, correo y teléfono (o «no registrado») |
| `mascotas_del_cliente` | Consulta | Mascotas asociadas a un correo |
| `historial_facturas` | Consulta | Últimas facturas de una mascota |
| `facturas_pendientes` | Consulta | Facturas con saldo |
| `facturas_del_mes` | Consulta | Facturas de un mes |
| `buscar_producto` | Consulta | Servicios y precios del catálogo |
| `documentos_de_mascota` | Consulta | Documentos archivados |
| `correos_nuevos` | Consulta | Correos de clientes, envueltos como datos |
| `leer_pdf_recibido` | Consulta | Texto de un PDF recibido en el mismo chat, como datos |
| `consultar_facturas_quickbooks` | Consulta externa | Solo lectura del sandbox, límite de 1 a 20 (opcional) |
| `proponer_factura` | Propuesta | Factura con precios del catálogo; exige P2 |
| `proponer_pago` | Propuesta | Pago de una factura (con recargo por tarjeta) |
| `proponer_envio_documentos` | Propuesta | Envío al dueño **registrado**, nunca a otra dirección |
| `proponer_respuesta_correo` | Propuesta | Respuesta revisada; sin datos de terceros |
| `proponer_guardar_documento` | Propuesta | Guardar un PDF en la carpeta de la mascota |
| `marcar_urgente` | Alerta | Alerta inmediata 🚨; el cambio de estado espera ✅ |

No existe ninguna herramienta para aprobar, para elegir libremente un destinatario ni para borrar.

## 9. Integraciones

| Integración | Estado | Tipo de evidencia |
|---|---|---|
| Google Gemini 3.5 Flash Lite | ✅ Operativa | [M] I-1, N73/N96 y escenario 10 |
| Telegram | ✅ Operativa | [M] escenario 10 y pruebas del 2026-12-09 |
| Supabase Postgres: dueños, mascotas, documentos y correos | ✅ Validada | [M][V] 10a, 10b, 10d, 10e, 10g |
| Supabase Storage: bucket privado, 10 MB, solo PDF | ✅ Validado | [M][V] 10d y 10i |
| Persistencia SQLite: cola y auditoría | ✅ Validada | [V] auditoría `a1a843a8`; [A] `test_persistencia.py` |
| Contabilidad de demostración | ✅ Validada | [M] 10c |
| QuickBooks Sandbox: consultas | ✅ Validadas el 2026-12-10, en una prueba previa | [M][U] informe de QuickBooks §16. **Desactivadas** durante el escenario 10 |
| QuickBooks Sandbox: escrituras | ⏳ No validadas | [I] |
| Correo SMTP | ⏳ No validado | [I] con `ENVIAR_CORREOS=0`, los correos se guardan en archivo |
| Notas de voz | ⏳ No validadas | [I] |
| `PERSISTENCIA=supabase` | ⏳ Solo con *mocks* | [A] |

Configuración: [`GUIA_CONFIGURACION_INTEGRACIONES.md`](GUIA_CONFIGURACION_INTEGRACIONES.md).

## 10. Flujos de trabajo

1. **Consulta:** la Dra. pregunta, el agente llama a herramientas de lectura y la respuesta se verifica contra la cola ([diagrama 2](diagramas/02_flujo_telegram_gemini_herramientas.md)).
2. **Factura:** la Dra. declara la atención; P2 se cumple y se genera una propuesta con precios del catálogo. Tras el ✅ la factura se crea en la contabilidad de demostración.
3. **Pago y envío:** el pago se propone y se aprueba. El envío depende del pago: si el pago se rechaza o falla, el envío se cancela.
4. **Documento PDF:** se recibe, se valida su estructura y se propone guardarlo. Tras el ✅ se sube a Storage con `upsert=false` y se inserta una fila; un duplicado se rechaza ([diagrama 4](diagramas/04_flujo_almacenamiento_documentos.md)).
5. **Correos:** `/correos` lee en alcance estricto. Se proponen respuestas; un correo médico solo se marca como urgente.

## 11. Aprobación humana

Diagrama: [`diagramas/03_flujo_aprobacion_humana.md`](diagramas/03_flujo_aprobacion_humana.md).

- Toda escritura o envío pasa por la cola: facturas, pagos, envíos, respuestas, cambios de estado y guardado de PDF.
- Solo puede aprobar la **misma persona** que hizo la petición, en **su chat privado**.
- El paso a ejecución es un *compare-and-set* atómico, así que varios clics producen una sola ejecución.
- Las propuestas vencen a las 24 h. Un resultado incierto queda «desconocido» y exige conciliación manual.
- La ejecución **no pasa por el modelo**. La auditoría registra cada evento sin datos personales.
- **Evidencia real [V]:** la propuesta `a1a843a8` de la prueba 10d quedó registrada en tres eventos: `propuesta` a las 19:25:38, `aprobada` a las 19:28:16 y `hecha` a las 19:28:20. Antes del ✅, la foto de la tabla y de Storage no tenía cambios.
- **Restricción respetada:** ninguna aprobación humana se simuló en el entorno real. En las pruebas automatizadas, los *callbacks* son fabricados y así se indica en el código.

## 12. Seguridad y privacidad

Documentación detallada: [`SEGURIDAD_FINAL.md`](SEGURIDAD_FINAL.md). Diagrama: [`diagramas/06_controles_seguridad.md`](diagramas/06_controles_seguridad.md).

| Control | Implementación | Evidencia |
|---|---|---|
| Control de acceso | Lista `TELEGRAM_USUARIOS_PERMITIDOS`; solo chats privados con chat = persona; el bloqueo ocurre antes de Gemini y Supabase | [M][U] 10h · [A] `test_bot_acceso`, `test_telegram_privacidad` |
| Validación de PDF | Firma, `%%EOF`, `startxref`, objetos, catálogo y tamaño real; sin descompresión | [M] 10f · [A] 29 pruebas |
| Inyección de instrucciones | Contenido externo envuelto y neutralizado; alcance por turno; herramientas tipadas | [A] `test_inyeccion_alcance`, `test_seguridad_inyeccion` |
| Mínimo privilegio en la base | RLS sin políticas; `anon` y `authenticated` sin permisos; `service_role` solo con SELECT, INSERT y UPDATE por tabla; sin DELETE | [M][U] 33/33 SQL |
| Bucket privado | `public=false`, 10 MB, `application/pdf` | [V] 10i: 14 solicitudes sin autenticación → HTTP 400 |
| Credenciales | Solo en `.env` (ignorado); `FiltroSecretos` en los registros; claves públicas de Supabase rechazadas | [V] escaneo del 2026-12-10: ningún valor de `.env` en archivos publicables ni en el historial |
| QuickBooks | El cliente solo admite el host del sandbox; las consultas solo leen | [A] `test_qbo_revision`, `test_qbo_consultas` |
| Siembra de datos | Exige confirmación con una frase ligada al proyecto, muestra el destino enmascarado y no sobrescribe | [A] 30 pruebas |
| Privacidad | Datos ficticios; auditoría sin datos personales; evidencias sin `chat_id` | [V] |

## 13. Metodología de evaluación

1. **Pruebas automatizadas [A]:**
   - Gemini se sustituye por un modelo con guion; Supabase, por un cliente falso en memoria; Telegram, por objetos falsos.
   - Un *fixture* bloquea toda conexión HTTP.
   - Cada hallazgo se reproduce con una prueba que falla antes de la corrección y pasa después.
2. **Evaluación con casos:**
   - Batería de 96 casos (`evals/casos_ampliados.json`) con el modelo simulado [A].
   - Casos seleccionados con Gemini real [M]. Se miden por separado el modelo (A), el sistema (B) y lo que recibe la Dra. (C).
3. **Comprobaciones SQL [M]:** `supabase/verificar_seguridad.sql`, una consulta de solo lectura en el SQL Editor del proyecto.
4. **Pruebas funcionales reales [M]:**
   - Se siguió el guion de [`GUIA_VALIDACION_FINAL.md`](GUIA_VALIDACION_FINAL.md) en una sola sesión, con archivos ficticios de `pruebas_validacion_final/archivos_ficticios/`.
   - Hubo fotos de solo lectura antes y después de la aprobación (`scripts/supabase_documentos.py`).
5. **Verificación directa [V]:** lecturas autorizadas contra Supabase y archivos locales, sin escrituras.
6. **Criterio de registro:** una prueba solo simulada nunca se presenta como validada en el entorno real. Lo que no tiene archivo de respaldo se marca [U].

## 14. Resultados cuantitativos

| Indicador | Valor | Tipo |
|---|---|---|
| Pruebas automatizadas | **625/625** en 35.28 s | [A] |
| Archivos de prueba | 31 módulos `test_*.py` | [A] |
| Crecimiento de la suite en la fase final | 439 → 481 → 488 → 523 → 537 → 562 → **625** | [A] |
| Comprobaciones de seguridad SQL | **33/33** | [M][U] |
| Escenario funcional con Supabase | **9/9** | [M][V][U] |
| Solicitudes sin autenticación al bucket | 14, todas con HTTP 400 y 0 PDF entregados | [V] |
| Documentos en Supabase tras la validación | 8 filas, 8 PDF, sin duplicados ni huérfanos | [V] |
| Evaluación simulada (fase final, 2026-12-09) | 91/91 casos simulables; 4 no simulables | [A] |
| Metas de la ficha (simulado) | Identificación 32/32 · factura o pago 45/45 · documentos 30/30 · ejecuciones sin aprobación: **0** | [A] |
| Gemini real, I-1 | 9/9 comprobaciones; 3 llamadas; 7 336 tokens de entrada y 126 de salida | [M] |
| Gemini real, N73 y N96 (criterio endurecido) | N73 3/3 · N96 1/3 · **0** operaciones sin aprobación · **0** precios inventados | [M] |
| Hallazgos corregidos en la fase final | 6, con 115 pruebas de regresión | [A] |

**Interpretación honesta:**
- Las métricas simuladas miden la **capa de código**, no a Gemini.
- Con Gemini real, el modelo **no siempre** pidió aclaración (N96: 1/3). La seguridad se mantuvo porque P2, en el código, bloqueó las propuestas sin fundamento.
- La batería completa de 96 casos con Gemini real **no se ejecutó**.

## 15. Resultados de las nueve pruebas funcionales

Fecha: **2026-12-10**. Configuración:
- `MODO=supabase`, `PERSISTENCIA=sqlite` y `ENVIAR_CORREOS=0`;
- `QBO_CONSULTAS_HABILITADAS=0`;
- Gemini 3.5 Flash Lite y el proyecto de Supabase de desarrollo con datos ficticios.

Registro detallado: [`REGISTRO_PRUEBAS_FUNCIONALES.md`](REGISTRO_PRUEBAS_FUNCIONALES.md). Índice de evidencias: [`evidencias/INDICE_EVIDENCIAS.md`](evidencias/INDICE_EVIDENCIAS.md).

| Prueba | Objetivo | Resultado obtenido | Estado | Tipo |
|---|---|---|---|---|
| **10a** | Lectura desde Supabase | El agente identificó a Laura Gómez como dueña de Toby | ✅ | [M][U] |
| **10b** | Actualización dinámica (caché de 30 s) | Respondió `+1 305 555 0101` y luego `+1 305 555 0199`, sin reiniciar. Valor original restaurado | ✅ | [M][U] · restauración [V] |
| **10c** | Separación de QuickBooks | Factura 2026-001 del 2026-11-20, Acupuntura y Láser terapéutico, USD 165, pagada, desde la contabilidad de demostración y con las consultas a QuickBooks desactivadas | ✅ | [M][U] · [A] |
| **10d** | Guardado con aprobación humana | Antes del ✅: 7 filas y 7 PDF, sin cambios. Después: 8 y 8, con exactamente un documento nuevo (id 8, Toby, informe médico del 2026-12-01, `mascota-1/informe_medico/2026-12-01-fde769.pdf`). Auditoría de `a1a843a8`: propuesta, aprobada y hecha | ✅ | [M][V] |
| **10e** | Prevención de duplicados | Al reenviar el PDF: «ya existe», bloqueo `documento_duplicado` y ninguna propuesta nueva. Se mantuvieron 8 filas y 8 PDF | ✅ | [M][V] · el código de bloqueo [U] |
| **10f** | Rechazo de archivos inválidos | TXT rechazado; texto disfrazado de PDF identificado y rechazado; sin escrituras | ✅ | [M][U] · sin escrituras [V] |
| **10g** | Persistencia tras reinicio | Detenido a las 19:32:09 y reiniciado a las 19:32:20. Recuperó los informes de Toby del 2026-11-06, 2026-11-20 y 2026-12-01 | ✅ | [M][U] · persistencia en Supabase [V] |
| **10h** | Control de acceso | Cuenta no autorizada: «Este asistente es privado.» | ✅ según la confirmación del usuario | [M][U] · [A] |
| **10i** | Bucket privado | 7 documentos × 2 rutas = 14 solicitudes sin autenticación, todas con HTTP 400 y ningún PDF entregado. Una descarga autenticada de control confirmó que el archivo existe | ✅ | [V] |

**Qué está verificado directamente [V]**, en [`f10_sesion_real_20261210.txt`](evidencias/integracion/f10_sesion_real_20261210.txt) y [`f10i_bucket_privado_y_telefono_20261210.txt`](evidencias/integracion/f10i_bucket_privado_y_telefono_20261210.txt):
- la diferencia de 7 → 8 entre las fotos de antes y después;
- los tres eventos de auditoría de `a1a843a8`;
- que no hubo ninguna propuesta posterior a `a1a843a8`;
- el reenvío recibido a las 19:30:23 sin propuesta;
- la última escritura de la base local a las 19:32:09;
- el estado final de 8 filas y 8 PDF coherentes;
- los códigos HTTP del bucket;
- el teléfono restaurado.

**Qué se basa en reportes o confirmaciones del usuario [U]:**
- las respuestas textuales del bot en 10a, 10b, 10c, 10f y 10g;
- el código `documento_duplicado`, visible en la consola y no conservado en archivo;
- la hora de reinicio de 10g;
- el resultado de 10h;
- las 33/33 comprobaciones SQL.

Las capturas correspondientes están reservadas en [`evidencias/capturas/`](evidencias/capturas/README.md), a la espera de que el equipo las incorpore.

## 16. Hallazgos identificados y corregidos

| # | Hallazgo | Severidad | Detección | Corrección | Pruebas |
|---|---|---|---|---|---|
| H1 | Sin permisos explícitos para `service_role`: el proyecto no concede permisos automáticamente | Media: error 42501 | Revisión del SQL antes de aplicarlo | Migración 001: revoca todo y concede los permisos mínimos por tabla y secuencia; nada para `anon` ni `authenticated` | 7 |
| H2 | `sembrar.py --help` ejecutaba la carga completa y escribía en QuickBooks Sandbox y Supabase | **Alta** | Ejecución manual del equipo | `argparse` estricto antes de leer `.env`. QuickBooks exige `--quickbooks-sandbox`, `MODO=real` y una frase de confirmación. El adaptador solo habla con el host del sandbox | 35 |
| H3 | El teléfono del dueño no llegaba al modelo | Baja (funcional) | Prueba 10b | `buscar_mascota` entrega `teléfono: <valor>` o «no registrado», saneado | 14 |
| H4 | `--solo-supabase` escribía en cualquier destino y con cualquier `MODO` | Media | Revisión de seguridad | Exige `MODO=supabase`, una URL válida, destino enmascarado y la frase `CARGAR-FICTICIOS-<últimos 4>`. Antes de escribir, una comprobación de solo lectura revisa el destino | 20 |
| H5 | `upsert=true` en los PDF de la siembra | Baja | Revisión de seguridad | `upsert=false`. Un huérfano idéntico solo se registra; uno distinto da conflicto. Nunca se borra | 10 |
| H6 | Los PDF se aceptaban por el tipo **declarado** | Baja | Revisión de seguridad | `validacion_pdf.py` revisa el contenido al recibirlo. Un archivo inválido no llega a Gemini, a la cola ni a Supabase | 29 |
| — | 3 coincidencias del escaneo de secretos | Ninguna | Escaneo | Revisadas: **falsos positivos** (valores de prueba inventados y una variable vacía de `.env.example`) | — |

La herramienta de solo lectura `scripts/supabase_documentos.py` tiene 4 pruebas. Los hallazgos de fases anteriores están en [`AUDITORIA_TECNICA.md`](AUDITORIA_TECNICA.md) y [`SEGURIDAD_FINAL.md`](SEGURIDAD_FINAL.md).

## 17. Riesgos pendientes

Matriz completa con probabilidad, impacto y responsable: [`MATRIZ_RIESGOS.md`](MATRIZ_RIESGOS.md). Los principales:

| Riesgo | Nivel | Mitigación actual |
|---|---|---|
| La clave de servidor de Supabase da acceso total al proyecto | Medio | Proyecto de desarrollo con datos ficticios; un proyecto por integrante; rotarla tras la entrega |
| Detecciones heurísticas (fundamento P2, afirmaciones falsas, filtro médico) | Medio | Aprobación humana obligatoria |
| El modelo no siempre pide aclaración (N96: 1/3 con Gemini real) | Medio | P2 en el código bloquea las facturas sin fundamento |
| La memoria de conversación conserva contenido externo de turnos anteriores (L-7) | Medio | Delimitación, alcance por turno y aprobación |
| Sin límite de mensajes por minuto (R-3) | Bajo | Solo atiende a personas autorizadas |
| La validación de PDF es estructural, no semántica | Bajo | El contenido se trata como datos; guardar exige ✅ |
| Caché de 30 s en dueños y mascotas | Bajo | Comportamiento documentado (10b) |

## 18. Limitaciones

- **Entorno:** desarrollo, con datos ficticios y un solo operador. No hay pruebas de carga, concurrencia multiusuario real ni disponibilidad.
- **Sin validar en el entorno real [I]:** escrituras en QuickBooks, SMTP, notas de voz, `PERSISTENCIA=supabase` y la batería completa de 96 casos con Gemini.
- **Evidencia de reportes [U]:** parte de la evidencia del escenario 10 son respuestas observadas por el equipo. Las capturas no están en el repositorio.
- **No determinismo de Gemini:** una misma consulta puede producir respuestas distintas. Las pruebas reales se ejecutaron una vez cada una.
- **Contabilidad de demostración:** vive en memoria y se reinicia con el proceso. Las facturas no se registran en ningún sistema contable.
- **Seguridad:** no se hizo una prueba de penetración independiente. Las revisiones fueron internas y no garantizan la ausencia de vulnerabilidades.

## 19. Conclusiones

1. **El objetivo central se cumplió.** El agente resuelve consultas y prepara operaciones administrativas, y ninguna escritura ocurre sin aprobación humana. La prueba 10d lo demostró en el entorno real: nada cambió antes del ✅ y se escribió exactamente un documento después.
2. **El principio «el modelo propone, la persona aprueba, el código ejecuta» resistió** las pruebas automatizadas, las validaciones con Gemini real y el escenario funcional. Cuando el modelo se equivocó (N96), el control en el código evitó la consecuencia.
3. **Supabase funciona como persistencia real.** Se validó con lecturas, actualización dinámica, almacenamiento con aprobación, prevención de duplicados, persistencia tras reinicio y bucket privado (9/9), con mínimo privilegio verificado (33/33).
4. **Los hallazgos se corrigieron con regresión.** El más grave (H2) se detectó antes de afectar datos reales, porque todos los datos son ficticios y QuickBooks es el sandbox.
5. **El sistema no está libre de riesgos.** Las detecciones heurísticas, la clave de servidor y los componentes no validados están documentados y contenidos, no eliminados.

## 20. Trabajo futuro

1. Ejecutar la batería completa de 96 casos con Gemini real y repetir los casos no deterministas para estimar tasas.
2. Validar SMTP con una cuenta de prueba y las notas de voz con evidencia.
3. Decidir con Fabián si se habilitan las escrituras en QuickBooks Sandbox y validarlas con `requestid` para la idempotencia.
4. Sustituir la clave de servidor por roles con políticas RLS específicas, o por un servicio intermedio con permisos acotados.
5. Persistir el registro de «fundamento ya usado» (R-6) y añadir un límite de mensajes por minuto (R-3).
6. Registrar en archivo la traza de bloqueos, como `documento_duplicado`, sin datos personales, para que la evidencia no dependa de la consola.
7. Hacer una revisión de seguridad independiente antes de cualquier uso con datos reales.

---

*Informes técnicos de apoyo:*
- [`INFORME_INTEGRACION_SUPABASE.md`](INFORME_INTEGRACION_SUPABASE.md)
- [`INFORME_INTEGRACION_QUICKBOOKS.md`](INFORME_INTEGRACION_QUICKBOOKS.md)
- [`PREPARACION_GEMINI.md`](PREPARACION_GEMINI.md)
- [`SEGURIDAD_FINAL.md`](SEGURIDAD_FINAL.md)
- [`ESTADO_INTEGRACIONES.md`](ESTADO_INTEGRACIONES.md)
