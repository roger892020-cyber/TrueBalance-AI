# Plan de mejoras — TrueBalance

> **Documento histórico.** Registra una fase anterior del proyecto y no describe el estado final. Estado definitivo (2026-12-10): [`INFORME_VALIDACION_FUNCIONAL_TRUEBALANCE.md`](INFORME_VALIDACION_FUNCIONAL_TRUEBALANCE.md) · riesgos vigentes: [`MATRIZ_RIESGOS.md`](MATRIZ_RIESGOS.md).

Correcciones implementadas en la **copia de trabajo del grupo** y propuestas que requieren decisión con Fabián antes de integrarlas en su repositorio. Los IDs remiten a [`AUDITORIA_TECNICA.md`](AUDITORIA_TECNICA.md).

> **Estado:** nada de esto está en el repositorio de Fabián. No hay commits ni push. El remoto de la copia tiene el push deshabilitado (`SIN_PUSH_copia_de_trabajo`). [`evidencias/cambios_codigo.diff`](evidencias/cambios_codigo.diff) contiene solo los **10 archivos modificados** (+372/−99 líneas). Los archivos nuevos (código, pruebas, evaluación y documentos; ver «Archivos nuevos») no están en ese diff. El diff completo, con los archivos nuevos, se entrega aparte como `CAMBIOS_RESPECTO_ORIGINAL.diff`.

---

## 1. Correcciones implementadas (verificadas en local)

Criterio: cada corrección tiene al menos una prueba que **fallaba con el código original** y pasa ahora (salvo donde se indica). No se eliminó ninguna funcionalidad ni se modificó ninguna de las 21 pruebas originales.

### Prioridad alta

| ID | Corrección | Archivos | Prueba que lo demuestra |
|---|---|---|---|
| A-1 | Las ejecuciones aprobadas corren de a una (candado `_ejecucion`). La relectura del saldo y la idempotencia ya no compiten. | `aprobaciones.py` | `test_dos_propuestas_del_mismo_pago_aprobadas_a_la_vez_registran_un_solo_pago` |
| A-2 | Ids de propuesta de 8 hex, con comprobación de que no se repitan. | `aprobaciones.py` | `test_los_identificadores_no_se_pisan_si_el_azar_repite` |
| S-2 | Una respuesta que menciona el correo, el teléfono, el nombre o la mascota de **otro** cliente se rechaza en código. | `servicios.py` (`datos_de_otros_clientes`) | `test_correo_pide_datos_personales_de_otro_cliente`, caso N51 |
| S-3 | Filtro médico ampliado: sinónimos en español y términos en inglés. También se revisa el asunto. | `servicios.py` (`_MEDICO`) | `test_pregunta_medica_en_ingles_no_se_puede_responder`, N59 |
| E-1 | `CarteroArchivo`: nombres válidos en Windows, sin separadores de carpeta, UTF-8 y sin pisar archivos. | `adaptadores/memoria.py`, `seguridad.py` | `test_cartero_de_archivo_usa_nombres_seguros_y_no_sale_de_su_carpeta` |
| E-2 | El evaluador lee y escribe en UTF-8. | `evals/evaluar.py` | Corrida de `evals/evaluar_simulado.py`, que carga los casos con `cargar_casos` de `evaluar.py` en UTF-8 (`evidencias/evaluacion_simulada_final.md`). La escritura del CSV en vivo no se ejecutó. |

### Prioridad media

| ID | Corrección | Archivos | Prueba |
|---|---|---|---|
| A-3 | Auditoría de propuestas, aprobaciones, rechazos, reemplazos, fallos, intentos inválidos o repetidos y marcas urgentes. Sin datos personales; además queda en el registro `vetagent.auditoria`. | `aprobaciones.py`, `herramientas.py` | `test_auditoria_registra_cada_decision_sin_datos_personales` |
| H-3 | `marcar_urgente` solo escala correos `nuevo`; es idempotente y queda auditado. Modo estricto opcional (P-1, **apagado por defecto**). | `servicios.py`, `herramientas.py`, `config.py`, `fabrica.py`, `.env.example` | `test_marcar_urgente_no_reescribe_correos_ya_atendidos`, `test_modo_estricto_…`, N68/N69 |
| S-1 | El contenido de correos y PDF llega delimitado (`<<<CONTENIDO_EXTERNO>>>`), con `[Sistema]` y los cierres falsos neutralizados. Regla 10 en el prompt. | `seguridad.py`, `herramientas.py`, `agente.py` | `test_el_contenido_externo_llega_delimitado…`, N66/N67 |
| S-4 | Un correo `urgente` no se puede responder desde el asistente (ni al proponer ni al ejecutar). | `servicios.py` | `test_un_correo_marcado_urgente_ya_no_lo_responde_el_asistente`, N61 |
| D-2 | Validación del remitente (una dirección válida) y asunto sin saltos de línea (sin inyección de cabeceras). | `servicios.py`, `seguridad.py` | `test_no_se_responde_a_una_direccion_invalida`, `test_el_asunto…` |
| D-3 | PDF recibidos con id único y ligados al chat que los envió. | `servicios.py`, `bot.py`, `herramientas.py` | `test_un_pdf_recibido_solo_lo_puede_guardar…`, `test_los_ids_de_archivo_no_se_pisan` |
| D-4 | Los secretos no aparecen en `repr(Config)`. | `config.py` | `test_la_configuracion_no_muestra_claves_al_imprimirse` |
| C-6 | Toda propuesta (factura, pago, envío, guardado) de una mascota homónima lo advierte. | `servicios.py` | `test_toda_propuesta_de_una_mascota_homonima_lo_advierte`, N11 |
| C-1 | Una caída de un servicio externo devuelve un error controlado, sin URL ni detalles, y no rompe la conversación. | `herramientas.py` | `test_una_caida_de_servicio_no_rompe_la_conversacion…` |
| C-3 | 🟡 **Parcial:** mensaje de error que indica el orden (primero el pago) y regla 5 del prompt. | `servicios.py`, `agente.py` | Sin prueba concluyente: depende de Gemini (ver P-7) |

### Prioridad baja

| ID | Corrección | Prueba |
|---|---|---|
| A-4 | Validación del formato del id del botón y evento `intento_invalido`. | `test_identificadores_invalidos_no_ejecutan` (ya pasaba: el control existía) + auditoría |
| D-1 | Al ejecutar se revalida que la mascota o la factura sean del cliente. | `test_al_ejecutar_se_revalida…`, `test_al_ejecutar_una_respuesta…` |
| C-5 | Aviso si la factura ya se envió o si el correo ya fue respondido (no se bloquea). | `test_aviso_si_la_factura_ya_se_envio`, `test_aviso_si_el_correo_ya_fue_respondido` |
| C-2 | `factura_id` debe ser numérico. | `test_identificador_de_factura_se_valida` |

### Archivos nuevos

| Archivo | Para qué |
|---|---|
| `src/vetagent/seguridad.py` | Delimitar contenido externo, validar direcciones y generar nombres de archivo seguros |
| `tests/ayudas.py` + 6 archivos de prueba: `test_seguridad_aprobaciones.py`, `test_seguridad_herramientas.py`, `test_seguridad_inyeccion.py`, `test_seguridad_datos.py`, `test_bot_acceso.py`, `test_evaluacion_simulada.py` | 65 pruebas nuevas |
| `evals/casos_ampliados.json` | 88 casos (13 originales intactos + 75 nuevos) |
| `evals/evaluar_simulado.py` | Evaluador determinista con modelo falso (sin costo) |
| `evals/construir_casos_ampliados.py` | Generador usado para escribir los casos nuevos (el JSON es la fuente oficial) |
| `evals/README_EVALUACION.md` | Formato de los casos y cómo interpretar los resultados |
| `scripts/demo_sin_servicios.py` | Demostración de los 6 escenarios sin servicios externos |
| `docs/evidencias/` | Salidas de pytest, sondeos, evaluaciones y diff |

---

## 2. Cambios que debemos revisar con Fabián antes de integrarlos

Algunos cambios implementados **alteran reglas del negocio o el comportamiento del modelo**. Están en la copia, pero **no deben considerarse definitivos** hasta que el equipo los apruebe.

| # | Cambio | Por qué hay que revisarlo | Recomendación |
|---|---|---|---|
| R-a | **Bloquear respuestas con datos de otro cliente** (S-2) | Es una regla nueva. Puede bloquear casos legítimos: por ejemplo, una pareja que comparte mascotas pero tiene dos correos registrados. | Integrar. Si aparecen casos de familias, agregar un campo «contactos autorizados» por dueño. |
| R-b | **Vocabulario médico ampliado** (S-3) | Más palabras significa más correos que el asistente no responde. «tos», «sick» o «pain» podrían aparecer en correos administrativos. | Integrar y revisar falsos positivos con correos reales anonimizados de la clínica. |
| R-c | **Correos urgentes no se responden desde el asistente** (S-4) | Antes, un correo urgente sin palabras clave se podía responder. | Integrar: es coherente con «todo tema médico lo responde la veterinaria». |
| R-d | **Regla 10 y regla 5 del prompt** | Cambian el comportamiento de Gemini y **no se validaron en vivo**. | Correr `evaluar.py` con Gemini (13 casos originales y la batería ampliada) antes de integrar. |
| R-e | **Aviso de homónimos** en las propuestas (C-6) | Cambia el texto que ve la Dra. en Telegram. | Integrar. Es informativo y no bloquea. |

---

## 3. Propuestas pendientes (no implementadas como definitivas)

| ID | Propuesta | Tipo | Esfuerzo | Quién decide |
|---|---|---|---|---|
| **P-1** | **Modo estricto de `marcar_urgente`** (`URGENTE_REQUIERE_APROBACION=1`): la alerta sale en el acto y el cambio de estado espera ✅. Ya está implementado y probado, pero **apagado por defecto**. Si se enciende, el caso C05 de la evaluación en vivo debe esperar una propuesta `urgente` en lugar de `urgentes: [2]`. | Regla de negocio | Ya hecho | Equipo + Dra. |
| P-2 | **Aprobación por persona, no por chat** (L-3): guardar en la propuesta el `user_id` de quien la pidió y exigir que apruebe esa persona o un rol definido. Solo importa si el bot se usa en grupos. | Regla de negocio | Bajo | Equipo |
| P-3 | **Persistir la cola y la auditoría** (L-2, A-3) en Supabase (tablas `propuestas` y `auditoria`), para no perder las propuestas pendientes al reiniciar. | Arquitectura | Medio | Fabián |
| P-4 | **Comando para revertir un `urgente`** (`/desmarcar <id>`), con aprobación. | Funcionalidad | Bajo | Equipo |
| P-5 | **Límites de tamaño de PDF y de mensajes por minuto** en el bot (L-5). | Estabilidad | Bajo | Fabián |
| P-6 | **`enviar_factura` de QuickBooks:** eliminarla del puerto o hacer que exija `CORREO_PRUEBA` como el SMTP (L-4). | Seguridad | Bajo | Fabián |
| P-7 | **Llamadas paralelas pago + envío** (C-3), arreglo determinista. Opción A: permitir la propuesta de envío cuando la factura no está pagada, condicionada a que el pago se apruebe antes (la ejecución ya lo exige). Opción B: desactivar las llamadas paralelas en el modelo. | Estabilidad | Bajo | Fabián |
| P-8 | **Precio dicho por la Dra.** (L-1): pedir confirmación explícita cuando el precio difiere del historial o de la lista en más de un X %. | Regla de negocio | Bajo | Equipo + Dra. |
| P-9 | **Ajustar facturas existentes** en QuickBooks en vez de crear una nueva (límite v1). | Funcionalidad | Alto | Fabián |
| P-10 | **Pagos parciales** (hoy siempre se paga el saldo completo). | Funcionalidad | Medio | Equipo |
| P-11 | **Reducir la memoria de contenido externo** (L-7): no guardar el cuerpo completo de los correos en el historial del chat, sino solo un resumen con el id. | Seguridad | Medio | Fabián |

---

## 4. Cómo integrar en el repositorio de Fabián (cuando el equipo lo apruebe)

1. Revisar en grupo [`evidencias/cambios_codigo.diff`](evidencias/cambios_codigo.diff) y la tabla de la §2.
2. Ejecutar `evaluar.py` con Gemini (ver [`GUIA_DEMOSTRACION.md`](GUIA_DEMOSTRACION.md), parte B) para validar R-d.
3. Fabián crea una rama en su repositorio. Los cambios se aplican en commits separados por tema (cola, guardas de datos, contenido externo, Windows/evaluador, evaluación ampliada) para que cada uno se pueda aceptar o rechazar por separado.
4. Mantener el comportamiento por defecto de `marcar_urgente` hasta decidir P-1.

> Esta copia no debe subirse con `git push`: el remoto de push está deshabilitado a propósito.

---

## 5. Fase final (2026-12-09): estado de las propuestas

| ID | Estado ahora |
|---|---|
| P-1 | **Implementado y activado en la copia** (`URGENTE_REQUIERE_APROBACION=1`). El caso C05 conserva su modo original en el evaluador; su gemelo estricto es el N92. Decisión del equipo y de la Dra. |
| P-2 | **Implementado** (aprobación por persona) + solo chats privados en Telegram |
| P-3 | **Implementado** con SQLite (demo); Supabase preparado (`supabase/esquema_persistencia.sql`, sin aplicar). Decisión de Fabián |
| P-4 | No implementado (revertir un urgente) |
| P-5 | **Parcial:** límite de tamaño de PDF; sin límite de mensajes por minuto |
| P-6 | **Implementado:** `enviar_factura` exige `CORREO_PRUEBA` |
| P-7 | **Implementado: opción A** (C-3), con regla 5 del prompt actualizada. Decisión de Fabián |
| P-8, P-9, P-10 | Sin cambios |
| P-11 | No implementado; mitigado por el alcance del turno y el aviso de contenido externo |

Cambios nuevos que requieren aprobación: ver [`ESTADO_FINAL_DESARROLLO.md`](ESTADO_FINAL_DESARROLLO.md) §7 (D-1…D-12). Diff de esta fase: [`evidencias/cambios_fase_final.diff`](evidencias/cambios_fase_final.diff).
