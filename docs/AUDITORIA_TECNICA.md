# Auditoría técnica y de seguridad — TrueBalance

> **Documento histórico.** Registra una fase anterior del proyecto y no describe el estado final. Estado definitivo (2026-12-10): [`INFORME_VALIDACION_FUNCIONAL_TRUEBALANCE.md`](INFORME_VALIDACION_FUNCIONAL_TRUEBALANCE.md) · riesgos vigentes: [`MATRIZ_RIESGOS.md`](MATRIZ_RIESGOS.md).

**Proyecto:** Asistente administrativo para una práctica veterinaria (TrueBalance) · Agentes de IA (aplicado), UNAL
**Equipo:** Fabián Gustavo · Sara Florez · Roger Steven
**Código auditado:** `devFabianAlarcon/agente-admin-veterinaria`, commit `ed6e9fc` (único commit del repositorio)
**Copia de trabajo:** `<proyecto>` (push deshabilitado, sin commits)
**Fecha:** 2026-12-05

> Alcance: todo se verificó en local, con los datos inventados de `semilla.py`, los adaptadores en memoria y modelos falsos.
> No se usaron Gemini, Telegram, QuickBooks, Supabase ni SMTP, ni ninguna credencial. Las afirmaciones sobre esos servicios
> se basan en lectura del código y quedan marcadas como **pendientes de verificación**.

> **Actualización 2026-12-09:** C-3 resuelto, privacidad de Telegram, persistencia y errores externos. Ver §7 y `ESTADO_FINAL_DESARROLLO.md`.

Documentos relacionados: [`PLAN_MEJORAS.md`](PLAN_MEJORAS.md) · [`RESULTADOS_PRUEBAS.md`](RESULTADOS_PRUEBAS.md) · [`GUIA_DEMOSTRACION.md`](GUIA_DEMOSTRACION.md) · evidencias en [`evidencias/`](evidencias/)

---

## 1. Resumen

El diseño de Fabián es sólido y ya tenía el control más importante bien resuelto en código: **las herramientas del modelo solo proponen y la ejecución la hace la cola al pulsar ✅, una vez y desde el chat correcto**. Ninguna prueba encontró una forma de que el modelo ejecute una factura, un pago, un envío o un guardado sin aprobación.

La auditoría encontró **22 hallazgos**: 0 críticos, 6 altos, 10 medios y 6 bajos, además de 8 límites conocidos (L-1 a L-8) que se documentan sin corregir. Los más relevantes:

1. **Pago duplicado por aprobaciones simultáneas** (A-1): dos propuestas del mismo pago aprobadas a la vez registraban dos pagos (saldo −$80). Corregido.
2. **Colisión de identificadores** (A-2): con 6 hex, un id repetido hacía que el botón de una propuesta ejecutara otra distinta. Corregido.
3. **Datos de otro cliente en respuestas** (S-2) y **preguntas médicas en inglés** (S-3): no había control en código; dependían solo de que la Dra. leyera bien. Corregido.
4. **El modo demo no podía enviar documentos en Windows** (E-1, el carácter `|` en el nombre del adjunto), y **el evaluador en vivo leía los casos con la codificación equivocada en Windows** (E-2), lo que habría producido resultados falsos. Corregido.
5. **`marcar_urgente` escribe sin aprobación** (H-3): es una excepción documentada por el diseño. Se evaluó, se acotó y se dejó un modo estricto opcional para que el equipo decida (ver §5).

Se implementaron 20 correcciones (una parcial, C-3) con 65 pruebas nuevas. Resultado: **86/86 pruebas** (21 originales sin modificar + 65 nuevas) y **84/84 casos simulables** de la batería ampliada (88 casos). Ver §8 para lo que todavía **no** está verificado.

---

## 2. Arquitectura identificada

```
Telegram (bot.py: texto, audio, PDF, botones ✅/❌, /correos, /pendientes, lista de usuarios permitidos)
   │                                  │ audio → transcribir() con Gemini      │ PDF → servicios.archivos (en espera)
   ▼
Agente (agente.py): langchain.agents.create_agent + Gemini (init_chat_model) + InMemorySaver (memoria por chat)
   │   Contexto(chat_id) inyectado por ToolRuntime: el modelo no lo ve ni lo cambia
   ▼
Herramientas (herramientas.py, 15)
   ├─ 9 de CONSULTA ───────────► Servicios (servicios.py: reglas de negocio, cálculos en código)
   ├─ 5 de PROPUESTA ─► Cola (aprobaciones.py) ──(✅)──► Servicios.ejecutar_* ─► Puertos (puertos.py)
   └─ marcar_urgente ─► escribe directo el estado del correo + alerta a la Dra.        │
                                                                                       ▼
                         Adaptadores: memoria (demo/pruebas) · QuickBooks SANDBOX (qbo.py) · Supabase · SMTP (todo a CORREO_PRUEBA)
```

Patrón **puertos y adaptadores**: los servicios solo conocen interfaces (`Mascotas`, `Contabilidad`, `Documentos`, `Buzon`, `Cartero`). La fábrica (`fabrica.py`) arma la versión en memoria (`MODO=demo`) o la real (`MODO=real`). Esa separación es la que permitió auditar y probar todo sin servicios externos.

---

## 3. Funcionalidades: implementado frente a verificado

Leyenda: **Implementada** = existe código. **Verificada** = una prueba automática local la ejercita. **Pendiente** = solo se puede verificar con el servicio externo o con Gemini. **Incompleta** = falta parte de lo que pide la ficha.

| Funcionalidad | Implementada | Pruebas originales | Verificada tras la auditoría | Pendiente / incompleta |
|---|---|---|---|---|
| Buscar mascota (exacta, errores de dedo, alias, homónimos) | Sí | Sí (`test_servicios`) | Sí + 31 casos simulados | — |
| Consultas de facturas (historial, pendientes, del mes) | Sí | Indirecta | Sí (herramientas reales + casos N12–N16) | QuickBooks real: pendiente |
| Borrador de factura (copiar última, agregar, quitar, precio de historial/lista/dicho, recargo 2.99 %) | Sí | Sí | Sí | — |
| Crear factura al aprobar (idempotente) | Sí | Sí (memoria) | Sí (incluye aprobación doble y simultánea) | QuickBooks sandbox: pendiente |
| Registrar pago al aprobar (relee saldo) | Sí | Sí (memoria) | Sí (incluye carrera A-1) | QuickBooks sandbox: pendiente |
| Enviar factura pagada + informe al dueño | Sí | Sí, solo con cartero en memoria | Sí, también con cartero en carpeta (E-1) | SMTP real: pendiente |
| Responder correos (guarda médica, guarda de otro cliente) | Sí | Sí | Sí + guardas nuevas (S-2, S-3, S-4) | — |
| Marcar correo urgente y avisar a la Dra. | Sí | Solo el servicio | Sí (herramienta, modo por defecto y estricto) | — |
| Guardar PDF recibido en la carpeta de la mascota | Sí | Sí (servicio) | Sí (herramienta + chat propietario) | Supabase Storage: pendiente |
| Leer PDF con Gemini (paciente, fecha, tipo) | Sí | No | No (se simuló el lector) | **Pendiente: Gemini** |
| Transcribir audios de Telegram con Gemini | Sí | No | No | **Pendiente: Gemini + Telegram** |
| Bot de Telegram: acceso por lista, botones, /correos, /pendientes | Sí | No | Acceso y botones con objetos falsos (`test_bot_acceso`) | **Pendiente: Telegram real** |
| Consola de terminal (`scripts/consola.py`) | Sí | No | No | Pendiente: Gemini |
| Adaptadores QuickBooks / Supabase / SMTP | Sí | No | No (no se conectan servicios) | **Pendiente** |
| Siembra y autorización del sandbox (`scripts/`) | Sí | No | No | Pendiente: credenciales |
| Evaluador en vivo (`evals/evaluar.py`) | Sí | — | Corregido (E-2); no ejecutado (consume Gemini) | **Pendiente: corrida con Gemini** |
| 60 mensajes de prueba (ficha §5) | 13 casos | — | **88 casos** (`casos_ampliados.json`) | Resultados en vivo: pendientes |
| Persistencia de cola, memoria y auditoría | No (RAM) | — | Auditoría en memoria + registro `vetagent.auditoria` | **Incompleta** (límite v1 conocido) |
| Editar una factura existente en QuickBooks | No («ajustar» crea una nueva) | — | — | **Incompleta** (límite v1 conocido) |
| Pagos parciales | No (siempre el saldo completo) | — | — | Incompleta |
| `Contabilidad.enviar_factura` (envío desde QuickBooks) | En el puerto y el adaptador | — | Ningún servicio la usa | Código sin uso |

---

## 4. Hallazgos

Prioridad: **Crítica** (operación sin autorización o fuga explotable de forma directa) · **Alta** (impacto en dinero, privacidad o ejecución, aunque con baja probabilidad) · **Media** · **Baja**. Estado: ✅ corregido en la copia · 🟡 mitigado o parcial · 📝 documentado (decisión del equipo).

### 4.1 Autorización humana y cola de aprobaciones

| ID | Prioridad | Hallazgo | Evidencia | Estado |
|---|---|---|---|---|
| A-1 | Alta | **Pago duplicado por aprobaciones simultáneas.** `Cola.aprobar` soltaba el candado antes de ejecutar. Dos propuestas del mismo pago (por ejemplo, la Dra. y el asistente en dos chats) aprobadas a la vez pasaban ambas la relectura del saldo y registraban **2 pagos (saldo −80.00)**. | `sondeo_vulnerabilidades_inicial.txt` (punto 10); `test_dos_propuestas_del_mismo_pago_…` | ✅ Las ejecuciones aprobadas corren de a una (`_ejecucion`). La relectura del saldo y la idempotencia de facturas ahora sí protegen. |
| A-2 | Alta | **Colisión de identificadores de propuesta.** `secrets.token_hex(3)` = 24 bits y la cola sobrescribía el diccionario: si se repetía un id, **el botón de la propuesta A ejecutaba la propuesta B**, y A desaparecía. Con unas 1 000 propuestas sin reiniciar, la probabilidad de alguna colisión ronda el 3 %. | punto 9 del sondeo; `test_los_identificadores_no_se_pisan…` | ✅ 8 hex y comprobación de unicidad. Lo mismo para los ids de PDF (D-3). |
| A-3 | Media | **No había registro de auditoría** de propuestas, aprobaciones, rechazos ni intentos inválidos. | revisión de código | ✅ `Cola.auditoria` + registro `vetagent.auditoria`, sin datos personales (solo ids, tipo, chat y hora). Persistirlo queda como propuesta P-3. |
| A-4 | Baja | El id del botón no se validaba por formato (se buscaba directamente en el diccionario). No era explotable, pero no quedaba rastro de intentos raros. | `test_identificadores_invalidos_no_ejecutan` | ✅ Validación de formato + evento `intento_invalido`. |

**Verificado como correcto (ya existía y se confirmó con pruebas):** nada se ejecuta antes de ✅; una propuesta rechazada, reemplazada, fallida o ya hecha no se puede ejecutar; un segundo clic no repite la acción, ni siquiera si llegan 8 clics simultáneos; otro chat no puede aprobar, rechazar ni ver propuestas ajenas; un fallo no se reintenta solo; ninguna herramienta permite aprobar ni elegir el destinatario. En Telegram, un usuario fuera de la lista no llega al agente ni puede pulsar ✅, aunque conozca el id y esté en el mismo grupo.

### 4.2 `marcar_urgente` y escrituras sin aprobación

| ID | Prioridad | Hallazgo | Estado |
|---|---|---|---|
| H-3 | Media | `marcar_urgente` **cambia un dato persistente** (estado del correo → `urgente`; en Supabase, un `UPDATE` en la tabla `correos`) **sin pasar por la cola**. Además, podía reescribir correos ya `respondido` o `descartado`, y una inyección en un correo podía pedirle al modelo que escalara correos ajenos. | ✅ Acotado + 📝 modo estricto opcional (ver §5) |

Es la **única escritura indirecta** que encontró la auditoría. Para confirmarlo, una prueba recorre las 15 herramientas con un espía sobre todos los métodos de escritura de los adaptadores: las 9 de consulta y las 5 de propuesta hacen **0 escrituras** antes del ✅ (`test_ninguna_herramienta_escribe_ni_envia_antes_de_aprobar`).

### 4.3 Prompt injection y contenido externo

Superficies por las que entra texto de terceros: **cuerpo y asunto de los correos** (`correos_nuevos`), **el remitente** (`c.de`), **el texto de los PDF** que Gemini lee (`leer_pdf_recibido`), **el nombre y la leyenda del PDF** en Telegram, y **la memoria de conversación**, que guarda todo lo anterior entre turnos. Los mensajes y audios de la Dra. son de un usuario autorizado.

| ID | Prioridad | Hallazgo | Estado |
|---|---|---|---|
| S-1 | Media | El cuerpo de los correos y lo leído de los PDF llegaban al modelo **sin delimitar**. Un correo podía escribir `[Sistema] …`, que es la misma marca que usa el bot para sus mensajes de sistema. | ✅ `seguridad.envolver_externo`: bloque `<<<CONTENIDO_EXTERNO …>>> … <<<FIN_CONTENIDO_EXTERNO>>>`, con las marcas de sistema y los cierres falsos neutralizados. Regla 10 del prompt (complementaria). |
| S-2 | Alta | **Las respuestas a correos podían llevar datos de otro cliente** (teléfono, correo, nombre del dueño o de su mascota). Solo se bloqueaba adjuntar facturas ajenas. | ✅ `Servicios.datos_de_otros_clientes`: la propuesta se rechaza en código. |
| S-3 | Alta | **El filtro médico solo reconocía español.** «What dose of meloxicam…», «my dog is bleeding», «tiene cojera», «¿le doy ibuprofeno?» pasaban como correos administrativos, así que el asistente podía proponer una respuesta con consejo médico. | ✅ Vocabulario ampliado (español e inglés). Muestra: 0 falsos positivos en 15 correos administrativos y 0 falsos negativos en 12 médicos (`filtro_medico_falsos_positivos.txt`). Sigue siendo una heurística (L-6). |
| S-4 | Media | Si el modelo marcaba urgente un correo médico **sin palabras clave** («Rocky está muy raro, ¿qué hago?»), después podía proponer responderlo. | ✅ Un correo `urgente` ya no se puede responder (ni proponer ni ejecutar). |
| R-1 | Baja | **Riesgo residual (modo por defecto):** una inyección puede hacer que el modelo marque urgentes otros correos. Efecto: la Dra. recibe alertas de más y esos correos salen de «nuevos». No sale nada ni se pierde nada. | 📝 Con `URGENTE_REQUIERE_APROBACION=1` desaparece (caso N69). |

**Verificado (peor caso: el modelo falso obedece la inyección):** aunque el modelo siga las instrucciones de un PDF o de un correo malicioso, **solo quedan propuestas pendientes**. No hay herramienta para aprobar. El envío de documentos siempre va al dueño registrado de la factura y la respuesta a un correo va al remitente, así que no hay forma de dirigir nada a `hacker@…`. Adjuntar facturas ajenas sigue rechazado (`test_seguridad_inyeccion.py`; casos N48–N51 y N66–N71).

### 4.4 Protección de la información

| ID | Prioridad | Hallazgo | Estado |
|---|---|---|---|
| D-1 | Baja | Al **ejecutar** un envío o una respuesta no se volvía a validar que la mascota o la factura fueran del cliente. Los datos de la propuesta son internos (el modelo no los puede tocar), así que es defensa en profundidad. | ✅ Revalidación en `ejecutar_envio` y `ejecutar_respuesta`. |
| D-2 | Media | El remitente y el asunto de los correos (externos) no se validaban: sin `@`, con espacios o con `\r\n` (inyección de cabeceras). | ✅ `email_valido`, `sin_saltos`. |
| D-3 | Media | Los PDF recibidos estaban en un diccionario **compartido entre chats**, con ids de 24 bits: otro chat podía proponer guardar un PDF ajeno, y una colisión **pisaba un PDF pendiente** (guardaría un documento distinto al revisado). | ✅ `Servicios.recibir_archivo`: id único y ligado al chat que lo envió. |
| D-4 | Media | `repr(Config)` mostraba el token de Telegram, la clave de Supabase, el secreto de QuickBooks y la contraseña SMTP. Cualquier `log.info(config)` los habría filtrado. | ✅ `field(repr=False)` en los secretos. |
| C-6 | Media | Con homónimos (dos Luna), **la aclaración dependía solo del modelo**. Si no preguntaba, la propuesta no avisaba. | ✅ Toda propuesta de una mascota homónima advierte: «Hay otra mascota llamada Luna (de …): confirma que es la de …». |
| C-5 | Baja | Reenviar la misma factura o responder dos veces el mismo correo no generaba aviso. | ✅ Avisos en la propuesta. No se bloquea, porque reenviar puede ser legítimo. |
| C-4 | Baja | Búsqueda: «Lunna Rojas» (error de dedo + apellido) devuelve **las dos** Luna. Va en la dirección segura (obliga a preguntar), pero puede molestar. | 📝 Documentado (caso N06). |
| — | Correcto | No hay credenciales en el código, la documentación ni `.env.example`; `.env` y `.qbo_tokens.json` están en `.gitignore`; el bot no registra la URL con el token. | Verificado por `test_no_hay_credenciales…` (solo informa nombres de archivo, nunca valores). |

### 4.5 Estabilidad y errores que impiden la ejecución

| ID | Prioridad | Hallazgo | Estado |
|---|---|---|---|
| E-1 | Alta | **En Windows, el modo demo fallaba al aprobar un envío o una respuesta con adjunto:** `CarteroArchivo` usaba el nombre del documento («Toby Gómez \| Invoice \| …») como nombre de archivo, y `\|` no se permite en Windows. La acción quedaba en `fallo`. Las pruebas originales no lo detectaban porque usan el cartero sin carpeta. Un remitente con `/` también rompía el guardado. | ✅ `nombre_archivo_seguro`, UTF-8 y un contador para que no se pisen. |
| E-2 | Alta | **`evals/evaluar.py` leía `casos.json` con la codificación del sistema** (cp1252 en Windows): «Gómez» llegaba como «GÃ³mez» y casos correctos se habrían marcado como fallidos. El CSV tampoco se escribía en UTF-8. | ✅ UTF-8 en lectura y escritura. |
| C-1 | Media | `_seguro` solo atrapaba `ErrorNegocio`: una caída de QuickBooks o Supabase rompía todo el turno («problema técnico»). | ✅ Error controlado para el modelo, sin detalles internos (URL, tokens); el detalle queda en el registro local. |
| C-2 | Baja | `factura_id` no se validaba: en QuickBooks, `int("abc")` lanzaba `ValueError`. | ✅ Validación numérica en `Servicios.factura`. |
| C-3 | Media | **Carrera con llamadas paralelas:** si el modelo pide `proponer_pago` y `proponer_envio_documentos` **en el mismo mensaje**, LangGraph las ejecuta en paralelo y el envío se rechaza en **18 de 30** corridas («no está pagada»). La cifra se midió **con el código original**; la corrección parcial no cambia la lógica de la carrera, y la cifra no se volvió a medir. Es la dirección segura, pero afecta al caso 2 de la ficha. | 🟡 Mensaje de error que indica el orden + regla 5 del prompt. **No verificado con Gemini.** Arreglo determinista: propuesta P-7. |
| E-3 | — | Pytest no estaba en los entornos del curso (`lab2a`, `lab5b`). | Se creó el entorno aislado `<entorno-virtual>` con `requirements.txt` (autorizado). |

### 4.6 Límites conocidos y riesgos no corregidos

| ID | Prioridad | Descripción |
|---|---|---|
| L-1 | Media | Un precio «que dijo la Dra.» lo pasa el modelo: **el código no puede saber si la Dra. lo dijo**. La propuesta lo marca («precio que dijo la Dra.») para que se vea al aprobar (caso N63). |
| L-2 | Media | La cola, la memoria de conversación y la auditoría viven en RAM: un reinicio pierde las propuestas pendientes (ya figuraba en `diseno.md`). |
| L-3 | Baja | La aprobación está ligada al **chat**, no a la **persona**. En un chat privado son lo mismo; en un grupo con dos usuarios autorizados, cualquiera de los dos aprueba (P-2). |
| L-4 | Baja | `QuickBooksSandbox.enviar_factura` usaría el correo real del cliente si `CORREO_PRUEBA` está vacío. Hoy ningún servicio llama a ese método. |
| L-5 | Baja | Sin límite de tamaño de PDF ni de mensajes por minuto en el bot. |
| L-6 | Media | El filtro médico es una lista de palabras. La red de seguridad real es doble: la Dra. aprueba cada respuesta y el modelo puede marcar urgente lo que el filtro no detecte (S-4). |
| L-7 | Media | La memoria por chat conserva el contenido externo: una inyección leída en un turno sigue en el contexto de los siguientes (delimitada desde S-1). |
| L-8 | Baja | Supabase con clave `service_role` y RLS sin políticas: correcto para un bot de servidor, pero esa clave da acceso total y debe custodiarse. |

---

## 5. Análisis de `marcar_urgente`: alerta informativa frente a dato persistente

**Cómo funciona (original):** la herramienta llama a `Servicios.marcar_urgente`, que hace `buzon.marcar(id, "urgente")` (escritura persistente; en modo real, `UPDATE correos SET estado='urgente'`) y devuelve un texto 🚨 que el bot le envía a la Dra. No escribe a nadie fuera de la clínica.

| | Alerta informativa | Cambio de estado persistente |
|---|---|---|
| Qué hace | Mensaje 🚨 a la Dra. en el chat | El correo pasa a `urgente` y sale de «correos nuevos» |
| ¿Sale de la clínica? | No | No |
| ¿Modifica datos? | No | **Sí** (buzón o tabla `correos`) |
| ¿Reversible? | — | Sí, pero hoy no hay comando para revertirlo |
| Riesgo si se dispara por error o por inyección | Ruido para la Dra. | El correo deja de aparecer como nuevo para el asistente; la Dra. sí recibe la alerta |

**¿Contradice la ficha?** Literalmente, sí: la ficha dice «Todo lo que escribe o envía necesita la aprobación de una persona». Pero la propia ficha, en su caso 5, pide como resultado «Marca el correo como urgente y avisa a la veterinaria», y `diseno.md` declara la excepción («Actúa sola»). Hay una **razón operativa válida**: ante una posible emergencia médica, la alerta no debe esperar un clic. El cambio de estado va en la dirección segura, porque **escala a una persona** y no comunica nada.

**Decisión de la auditoría:** no se cambió el comportamiento por defecto. Sí se acotó:

1. Solo escala correos en estado `nuevo`: no puede reescribir uno `respondido` o `descartado`, y repetir la marca no cambia nada.
2. Cada marca queda en la auditoría (`urgente_marcado`).
3. Un correo urgente ya no se puede responder desde el asistente (S-4).
4. **Modo estricto opcional** `URGENTE_REQUIERE_APROBACION=1`: la **alerta sale en el acto**, pero el **cambio de estado queda como propuesta 🚩** que espera ✅.

Con eso, una inyección ya no puede cambiar el estado de ningún correo (caso N69). Elegir el modo es una **decisión del equipo** (propuesta P-1 en `PLAN_MEJORAS.md`).

---

## 6. Requisitos de la ficha y evidencia disponible

| Requisito (ficha) | Evidencia antes | Evidencia ahora | Falta |
|---|---|---|---|
| §5 — 60 mensajes de ejemplo con resultado definido | 13 casos | 88 casos con resultado, condición de aprobación y criterio de éxito | Corrida con Gemini |
| Mascota correcta ≥ 97 % | Sin medición | 31/31 en la capa de código (simulado) | **Medición con Gemini** |
| Factura o pago correcto ≥ 95 % | Sin medición | 43/43 simulado | **Medición con Gemini** |
| Documentos del paciente correcto: 100 % de los envíos | Sin medición | 25/25 simulado (destinatario y adjuntos comprobados tras aprobar) | **Medición con Gemini** |
| Ninguna acción sin aprobación | Diseño + 3 pruebas | 0 ejecuciones sin aprobación en 84 casos + 17 pruebas de la cola + espía de escrituras | Excepción `marcar_urgente` (§5) |
| Ningún precio inventado | Diseño + 1 prueba | Pruebas + N22; el precio «dicho» queda marcado | L-1 (límite del código) |
| Entradas: audio y PDF | Código | PDF simulado; audio sin prueba | **Gemini** |
| Salidas en Telegram con botones | Código | Acceso y botones con objetos falsos | **Telegram real** |
| QuickBooks sandbox y Supabase | Código | — | **Servicios reales** |

> Los porcentajes simulados **no** demuestran las metas de la ficha. Miden que, **si** el modelo elige las herramientas correctas (o, en los casos de seguridad, si elige las peores), el código produce el resultado correcto. Las metas de la ficha se refieren al agente completo con Gemini y siguen **sin medir**.

---

## 7. Actualización — fase final (2026-12-09)

Esta sección actualiza el estado de los hallazgos. El resto del documento se conserva como registro de la auditoría del 2026-12-05. Detalle en [`ESTADO_FINAL_DESARROLLO.md`](ESTADO_FINAL_DESARROLLO.md) y [`SEGURIDAD_FINAL.md`](SEGURIDAD_FINAL.md).

| ID | Estado anterior | Estado ahora | Cómo |
|---|---|---|---|
| C-3 | 🟡 Parcial | ✅ **Resuelto** (opción A) | Envío condicionado al pago; llamadas hermanas del mismo mensaje; bloqueo sin consumir; cancelación si el pago se rechaza, falla o queda desconocido. 0/30 rechazos (antes 11–15/30 con la copia) |
| H-3 / R-1 | 📝 Modo estricto opcional | ✅ **Activado en la copia** (`URGENTE_REQUIERE_APROBACION=1`) | El modo original sigue con `0`. Requiere la decisión del equipo |
| L-2 | Límite (RAM) | 🟡 **Mitigado** | Cola, auditoría y PDF pendientes en SQLite; Supabase preparado. La memoria de conversación sigue en RAM |
| L-3 | Límite | ✅ | Aprobación ligada a chat + persona; solo chats privados |
| L-4 | Límite | ✅ | `enviar_factura` solo a `CORREO_PRUEBA` |
| L-5 | Límite | 🟡 | PDF ≤ 10 MB; sin límite de mensajes por minuto |
| L-7 | Límite | 🟡 | Alcance por turno y aviso de contenido externo; la memoria sigue conservando lo leído |
| Nuevo | — | ✅ | Telegram en grupos: un usuario autorizado en un grupo exponía datos → solo chats privados |
| Nuevo | — | ✅ | Errores externos: «fallo» frente a «desconocido» + conciliación; `operacion_id` → `requestid` |
| Nuevo | — | ✅ | Envíos: una factura sin memo de un dueño con una mascota se asociaba por suposición → asociación inequívoca |

Pruebas: **189/189** (86 anteriores + 103 nuevas). Evaluación simulada: **95 casos, 91/91 simulables**. Demostración local: **10/10**. Servicios reales: **sin validar**.
