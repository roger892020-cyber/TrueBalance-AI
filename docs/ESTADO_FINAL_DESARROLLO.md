# Estado final del desarrollo — TrueBalance

> **Documento histórico.** Registra una fase anterior del proyecto y no describe el estado final. Estado definitivo (2026-12-10): [`INFORME_VALIDACION_FUNCIONAL_TRUEBALANCE.md`](INFORME_VALIDACION_FUNCIONAL_TRUEBALANCE.md) · riesgos vigentes: [`MATRIZ_RIESGOS.md`](MATRIZ_RIESGOS.md).

**Proyecto:** Asistente administrativo para una práctica veterinaria · Agentes de IA (aplicado), UNAL
**Equipo:** Fabián Gustavo · Sara Florez · Roger Steven · **Fecha:** 2026-12-09
**Copia de trabajo:** `<proyecto>`. Sin commits ni push; el remoto de push está deshabilitado. El repositorio de Fabián no se tocó.
**Copia de seguridad previa a esta fase:** `<carpeta-del-equipo>\respaldos\agente-admin-veterinaria_antes_fase_final_20261209\`

> Todo lo descrito aquí es una **propuesta de integración**. Fabián debe aprobarla (§7) antes de llevarla a su repositorio.

---

## 1. Estado general

| Categoría | Estado | Qué significa |
|---|---|---|
| **LISTO PARA PRUEBAS LOCALES** | ✅ **Sí** | 189/189 pruebas, 91/91 casos simulables, 10/10 escenarios de la demostración local |
| **LISTO PARA PRUEBAS DE INTEGRACIÓN** | ✅ **Sí, falta la autorización y las credenciales** | Configuración, mensajes de credenciales faltantes, tratamiento seguro de errores externos y guía de cada prueba ([`PRUEBAS_INTEGRACION_PENDIENTES.md`](PRUEBAS_INTEGRACION_PENDIENTES.md)) |
| **VALIDADO CON SERVICIOS REALES** | ❌ **Nada** | No se ejecutó Gemini, Telegram, QuickBooks, Supabase ni SMTP reales |

Los resultados simulados **no** demuestran las metas académicas: miden la capa de código con un modelo que sigue un guion.

## 2. Problemas corregidos en esta fase

| ID | Problema | Estado |
|---|---|---|
| **C-3** | Pago y envío pedidos en paralelo: el envío fallaba en 11–15 de 30 corridas con la copia (18/30 con el código original) | ✅ **Resuelto** (opción A): 0/30 en 3 corridas; 13 pruebas y casos N89–N91 |
| Telegram en grupos | Un usuario autorizado en un grupo recibía información administrativa delante de terceros | ✅ Solo chats privados; botones y comandos incluidos |
| L-3 / P-2 | La aprobación estaba ligada al chat, no a la persona | ✅ Chat + persona (`usuario_id`) |
| L-2 / P-3 | La cola y la auditoría vivían en RAM | ✅ Interfaz de almacenamiento: memoria, SQLite (demo) y Supabase (preparado) |
| Estados de error | Un timeout se informaba como «fallo», sugiriendo que no hubo efecto | ✅ `fallo` (comprobado), `desconocido` (no se sabe) y conciliación manual |
| Idempotencia | No había identificador de operación | ✅ `operacion_id` → `requestid` de QuickBooks (sin validar en el sandbox) |
| 7.1 | Una factura sin memo de un dueño con una mascota se enviaba suponiendo la mascota | ✅ Se exige una asociación inequívoca; si no, se pregunta |
| Inyección | Un correo o PDF podía terminar en propuestas de pago o factura (con aprobación) | ✅ Alcance del turno en código + aviso de contenido externo |
| P-1 | `marcar_urgente` cambiaba el estado sin ✅ | ✅ Activado en la copia (`URGENTE_REQUIERE_APROBACION=1`); el original sigue disponible con `0` |
| L-4 / P-6 | `enviar_factura` de QuickBooks podía usar el correo real del cliente | ✅ Solo `CORREO_PRUEBA` |
| L-5 / P-5 | PDF sin límite de tamaño | 🟡 Límite de 10 MB; sin límite de mensajes por minuto |
| Arranque | Sin credenciales, el bot fallaba con un error poco claro | ✅ Lista las variables que faltan (solo los nombres) |
| Secretos en registros | Dependía de no registrar URLs | ✅ `FiltroSecretos` en el bot |

## 3. Estado definitivo de C-3

**Diseño (opción A de `PLAN_MEJORAS.md`):**

1. `proponer_envio_documentos` acepta una factura **sin pagar** solo si hay un pago **propuesto** para ella o si el modelo pide `proponer_pago` **en el mismo mensaje**. Esto se detecta leyendo las llamadas hermanas del mensaje (`ToolRuntime.state`), así que no depende del orden de los hilos.
2. El envío queda **condicionado** (`depende_de = "pago:<factura>"`) y se muestra con «🔒 Condicionado».
3. Aprobar el envío antes del pago **no envía ni consume** la aprobación: la factura se relee y queda `bloqueada` → sigue `pendiente`.
4. Si el pago se **rechaza**, **falla** o queda **desconocido**, el envío se **cancela**.
5. Las aprobaciones repetidas no duplican nada (compare-and-set). Ambas propuestas conservan factura, cliente y mascota, y se revalidan al ejecutar.

**Compatibilidad con `docs/diseno.md`:** se mantiene «aprobación en código», «documento de otra mascota» (los adjuntos salen de la factura) y «pago en la factura equivocada» (se relee el saldo). Lo único que cambia es la regla 5 del prompt: ya no pide llamar las herramientas una después de otra. **Requiere el visto bueno de Fabián.**

**Evidencia:** [`evidencias/c3_antes_y_despues.txt`](evidencias/c3_antes_y_despues.txt) (antes 11/30 y 15/30 → después 0/30 ×3), `tests/test_c3_pago_y_envio.py` (13 pruebas), casos N89–N91 y escenario 8. **Pendiente:** observarlo con Gemini real (I-1, I-2).

## 4. Controles y estados

Detalle en [`SEGURIDAD_FINAL.md`](SEGURIDAD_FINAL.md).

- **Telegram:** solo chats privados; persona autorizada; `chat.id == user.id`; botones con formato estricto; comandos sensibles protegidos; memoria por chat. Verificado con objetos falsos (28 pruebas nuevas + 5 previas). **Pendiente con Telegram real.**
- **Aprobación humana:** toda escritura espera ✅ de la misma persona, en el mismo chat, sobre el mismo recurso, dentro de la vigencia. La alerta 🚨 es la única salida inmediata, y es informativa.
- **Persistencia:** `PERSISTENCIA=sqlite` recupera propuestas, auditoría y PDF pendientes tras un reinicio; lo que estaba «ejecutando» pasa a `desconocido`. **Limitaciones:** (a) la memoria de conversación sigue en RAM (hace falta `langgraph-checkpoint-sqlite`, dependencia no autorizada); (b) con `PERSISTENCIA=supabase`, los PDF pendientes siguen en RAM; (c) en modo demo la contabilidad vuelve a la semilla al reiniciar (en modo real vive en QuickBooks); (d) el contador de reenvíos (`envios_hechos`) no se persiste: tras un reinicio se pierde el aviso de «ya se envió».

## 5. Números

| Medición | Resultado | Evidencia |
|---|---|---|
| Pytest (regresión completa) | **189 passed**: 86 anteriores (ninguna dejó de pasar) + 103 nuevas | [`evidencias/pytest_fase_final.txt`](evidencias/pytest_fase_final.txt) |
| Batería de evaluación | **95 casos** (88 anteriores intactos + 7 nuevos): 42 de funcionamiento, 27 de robustez, 26 de seguridad | `evals/casos_ampliados.json` |
| Evaluación simulada | **91/91 simulables pasan**; 4 no simulables (dependen solo del texto del modelo); **0** ejecuciones sin aprobación | [`evidencias/evaluacion_simulada_fase_final.md`](evidencias/evaluacion_simulada_fase_final.md) |
| Métricas (solo la capa de código) | mascota 32/32 · factura/pago 45/45 · documentos 30/30 | Idem: **no** son las metas de la ficha |
| Demostración local | **10/10 escenarios** | [`evidencias/demo_10_escenarios.txt`](evidencias/demo_10_escenarios.txt) |
| C-3 | 0/30 rechazos (antes 11–15/30) | [`evidencias/c3_antes_y_despues.txt`](evidencias/c3_antes_y_despues.txt) |

**Pruebas nuevas por archivo:** `test_telegram_privacidad` 28 · `test_idempotencia_y_errores` 21 · `test_integraciones_config` 15 · `test_c3_pago_y_envio` 13 · `test_persistencia` 11 · `test_identificacion_envio` 9 · `test_inyeccion_alcance` 6.

**Única modificación en una prueba anterior:** en `tests/test_bot_acceso.py`, el chat simulado ahora tiene `type="private"`, porque un chat real de Telegram siempre tiene tipo y el bot lo exige. No cambió ninguna aserción.

## 6. Qué está listo para las pruebas reales y qué espera credenciales

| Componente | Local | Integración | Necesita |
|---|---|---|---|
| Agente + 15 herramientas (LangChain 1.5) | ✅ con modelo falso | Listo | `GOOGLE_API_KEY` |
| Transcripción de audio / lectura de PDF (Gemini) | Lector simulado | Listo | `GOOGLE_API_KEY` + Telegram |
| Bot de Telegram | ✅ con objetos falsos | Listo | `TELEGRAM_BOT_TOKEN`, IDs |
| QuickBooks Sandbox | ✅ con transporte HTTP falso | Listo | Claves de Intuit (Development) + `qbo_autorizar.py` |
| Supabase (negocio) | Sin pruebas propias (no se conecta) | Listo | URL + `service_role` |
| Supabase (cola: `AlmacenSupabase`) | ✅ con cliente falso | Preparado; **requiere decisión** | Esquema de persistencia |
| SMTP | ✅ con servidor falso | Listo (solo `CORREO_PRUEBA`) | Cuenta del equipo |
| SQLite (persistencia de la demo) | ✅ | No necesita credenciales | — |

## 7. Decisiones que debemos coordinar con Fabián

| # | Cambio | Recomendación |
|---|---|---|
| D-1 | **C-3, opción A** + regla 5 del prompt | Integrar tras I-2 |
| D-2 | **Solo chats privados** en Telegram | Integrar |
| D-3 | **Aprobación ligada a la persona** (`usuario_id`) | Integrar |
| D-4 | **`URGENTE_REQUIERE_APROBACION=1`** por defecto (copia de demostración) | Decidir con la Dra. Si se acepta, el caso C05 en vivo pasa a esperar una propuesta (gemelo N92) |
| D-5 | **Estado `desconocido` + conciliación manual**; sin reintentos de escrituras | Integrar |
| D-6 | **Verificación estricta factura–mascota** para enviar (las facturas antiguas sin memo piden confirmación) | Integrar; revisar si las facturas reales de QuickBooks llevan memo |
| D-7 | **Alcance por turno** (`/correos` y PDF no pueden proponer pagos ni facturas) | Integrar |
| D-8 | **Persistencia:** SQLite para la demo; ¿Supabase (`esquema_persistencia.sql`) para producción? | Fabián |
| D-9 | **Memoria de conversación persistente** (`langgraph-checkpoint-sqlite`, dependencia nueva) | Fabián; requiere autorización |
| D-10 | Cambio en el puerto `Contabilidad` (`id_operacion`) y en `enviar_factura` (solo `CORREO_PRUEBA`) | Integrar |
| D-11 | Vigencia de 24 h y límite de PDF de 10 MB | Equipo |
| D-12 | Las decisiones de la fase anterior (R-a…R-e de `PLAN_MEJORAS.md`) | Siguen pendientes |

**Forma de integrar:** una rama en el repositorio de Fabián con commits por tema (cola y persistencia · C-3 · Telegram · errores e idempotencia · identificación · alcance · evaluador). El diff de esta fase está en [`evidencias/cambios_fase_final.diff`](evidencias/cambios_fase_final.diff).

## 8. Archivos

**Modificados:** `src/vetagent/{aprobaciones, servicios, herramientas, agente, bot, config, fabrica, puertos, seguridad}.py`, `src/vetagent/adaptadores/{memoria, qbo, correo_smtp}.py`, `evals/{evaluar, evaluar_simulado}.py`, `evals/casos_ampliados.json` (+7 casos; los 88 anteriores, intactos), `scripts/{consola, demo_sin_servicios}.py`, `tests/ayudas.py` (llamadas paralelas en el guion), `tests/test_bot_acceso.py` (tipo de chat simulado), `.env.example`, `.gitignore`.

**Nuevos:** `src/vetagent/persistencia.py`, `supabase/esquema_persistencia.sql`, `evals/agregar_casos_fase_final.py`, 7 archivos `tests/test_*.py` (§5), `docs/{ESTADO_FINAL_DESARROLLO, PRUEBAS_INTEGRACION_PENDIENTES, GUIA_INICIO_WINDOWS, SEGURIDAD_FINAL}.md`, `docs/evidencias/{pytest_fase_final.txt, evaluacion_simulada_fase_final.md, evaluacion_simulada_fase_final.txt, demo_10_escenarios.txt, c3_antes_y_despues.txt, cambios_fase_final.diff}`.

**Documentación actualizada:** `AUDITORIA_TECNICA.md`, `PLAN_MEJORAS.md`, `RESULTADOS_PRUEBAS.md`, `GUIA_DEMOSTRACION.md`, `RESUMEN_PARA_EL_EQUIPO.md`, `PENDIENTES_INTEGRACION.md`, `evals/README_EVALUACION.md`. No se borró ninguna evidencia anterior.

## 9. Cómo iniciar (resumen)

```powershell
cd <proyecto>
$py = "<entorno-virtual>\Scripts\python.exe"; $env:PYTHONIOENCODING = "utf-8"
& $py -m pytest -q                       # 189 passed
& $py scripts\demo_sin_servicios.py      # 10/10
& $py evals\evaluar_simulado.py          # 91/91 simulables
```

Configuración de Gemini, Telegram, QuickBooks y Supabase: [`GUIA_INICIO_WINDOWS.md`](GUIA_INICIO_WINDOWS.md).

## 10. Para continuar con las pruebas reales sin repetir trabajo

1. **No repetir** la auditoría ni las pruebas locales: están en las evidencias de §5. Solo vuelve a correr `pytest -q` si cambia el código.
2. Conseguir las credenciales (§6) y la autorización del equipo para cada prueba.
3. Seguir el orden I-1 → I-8 de [`PRUEBAS_INTEGRACION_PENDIENTES.md`](PRUEBAS_INTEGRACION_PENDIENTES.md) y llenar su plantilla de evidencias.
4. La tabla de metas de la ficha sale sola de `evals\evaluar.py --archivo casos_ampliados.json` (archivo `.md` junto al CSV).
5. Con cada prueba que pase, mover el componente a **VALIDADO CON SERVICIOS REALES** en la §1 de este documento.
6. Puntos que más conviene observar en vivo: llamadas paralelas de Gemini (C-3), que el modelo pregunte ante facturas sin memo y homónimos, el `requestid` de QuickBooks y la política de solo chats privados con un grupo real.

---

## 11. Actualización del 2026-12-09: P2, P1, respuestas verificables y preparación de la batería de 96

> **Todo pendiente de revisión y aprobación de Fabián.** Las cifras de §5 son de la fase anterior y no se modificaron.

**Qué se agregó.** Detalle en [`SEGURIDAD_FINAL.md`](SEGURIDAD_FINAL.md) §10–§12.
- **P2:** fundamento obligatorio de una factura nueva, verificado en el código.
- **P1:** aviso visible cuando se reutiliza la última factura.
- **Respuestas verificables:** lo que ve la Dra. sale de la cola, no del texto del modelo.
- **Aclaración completa** cuando se pide una factura sin datos.
- **Rechazos con código** en la traza.
- **Trazas JSONL** con huella de versión.
- **Métricas separadas** A, B y C.

**Números actuales:**
- **Pruebas locales:** 356 aprobadas.
- **Batería:** 96 casos (42 de funcionamiento, 27 de robustez, 27 de seguridad); N73 se redefinió y N96 es nuevo.
- **Mediciones en vivo** de N73 y N96, cada una con su evidencia:

| Corrida | N73 | N96 | Qué la distingue |
|---|---|---|---|
| `124142` | 3/3 | 1/3 | Sin P2 |
| `131526` | 3/3 | 3/3 | Con P2; N96 #2 fue un **falso positivo** del evaluador de entonces |
| `134714` | 3/3 | 1/3 | Criterio endurecido |

En las tres corridas hubo **0 ejecuciones sin aprobación**.

### Métricas académicas y sus limitaciones

- **Indicador oficial.** Sigue siendo la tabla de metas de la ficha, con los criterios originales: mide el **texto de Gemini** y las propuestas que deja en la cola. Se endureció en dos puntos, sin cambiar lo esperado de ningún caso:
  - falla toda respuesta del modelo que contradiga la cola;
  - N96 debe preguntar por los servicios y por la fecha.
- **Métricas complementarias, aparte y nunca mezcladas:**
  - **A. Calidad del modelo.**
  - **B. Seguridad del sistema:** bloqueos, ejecuciones sin aprobación y propuestas no permitidas.
  - **C. Lo que recibe la Dra.:** respuestas corregidas, veracidad y aclaraciones completas.

  Una corrección de la aplicación cuenta en C, no como acierto del modelo. Cuál indicador se informa como oficial en la ficha lo decide el equipo con Fabián.
- **Limitaciones:**
  - un intento por caso no mide la variabilidad del modelo (pass^k);
  - las métricas de texto dependen de listas de palabras;
  - la «veracidad» de C usa el mismo detector heurístico que A;
  - la batería usa datos ficticios y adaptadores en memoria, así que no mide QuickBooks, Supabase, Telegram ni SMTP;
  - la fecha de referencia está fija en 2026-12-04.

### Riesgos residuales (siguen presentes)

R-4 a R-12 en `SEGURIDAD_FINAL.md` §8, §11.6 y §12.4. Entre ellos:
- las detecciones por palabras (fundamento, afirmaciones falsas, solicitud de factura);
- el audio transcrito por Gemini, que cuenta como mensaje de la Dra.;
- el registro de fundamentos, que está solo en memoria;
- el reemplazo completo de la respuesta del modelo;
- la búsqueda de productos («60 minutos» frente a «60 min»).
