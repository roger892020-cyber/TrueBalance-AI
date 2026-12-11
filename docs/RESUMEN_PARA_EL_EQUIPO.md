# Resumen para el equipo — revisión de TrueBalance

> **Documento histórico.** Registra una fase anterior del proyecto y no describe el estado final. Estado definitivo (2026-12-10): [`INFORME_VALIDACION_FUNCIONAL_TRUEBALANCE.md`](INFORME_VALIDACION_FUNCIONAL_TRUEBALANCE.md) · riesgos vigentes: [`MATRIZ_RIESGOS.md`](MATRIZ_RIESGOS.md).

**Para:** Fabián Gustavo · Sara Florez · Roger Steven
**Base:** repositorio de Fabián `devFabianAlarcon/agente-admin-veterinaria`, commit `ed6e9fc`. Las mejoras están en una **copia de trabajo** sin commits ni push. Nada se subió al repositorio de Fabián.
**Fecha:** 2026-12-05

> **Límite de este resumen:** todo se verificó en local con datos inventados, adaptadores en memoria y un **modelo falso con guion**. **No** se ejecutaron Gemini, Telegram, QuickBooks, Supabase ni SMTP. Este documento **no** afirma que esas integraciones funcionen; solo que la capa de código se comporta como se describe cuando el modelo toma ciertas decisiones.

Detalle: [`AUDITORIA_TECNICA.md`](AUDITORIA_TECNICA.md) · [`PLAN_MEJORAS.md`](PLAN_MEJORAS.md) · [`RESULTADOS_PRUEBAS.md`](RESULTADOS_PRUEBAS.md) · [`GUIA_DEMOSTRACION.md`](GUIA_DEMOSTRACION.md) · [`../evals/README_EVALUACION.md`](../evals/README_EVALUACION.md)

---

## 1. Lo que Fabián construyó

- **Bot de Telegram** (`bot.py`): texto, audio, PDF, botones ✅/❌, `/correos`, `/pendientes` y lista de usuarios permitidos.
- **Agente** (`agente.py`): `create_agent` de LangChain con Gemini y memoria por chat (`InMemorySaver`). El `chat_id` lo inyecta el código; el modelo no lo ve.
- **15 herramientas** (`herramientas.py`): 9 de consulta, 5 de propuesta (factura, pago, envío de documentos, respuesta a correo y guardado de PDF) y `marcar_urgente`.
- **Cola de aprobación** (`aprobaciones.py`): las herramientas **solo proponen**; la acción se ejecuta al pulsar ✅, una sola vez y desde el chat correcto. Este control ya estaba bien resuelto y ninguna prueba logró saltárselo.
- **Puertos y adaptadores**: versión en memoria (`MODO=demo`) y versión real con QuickBooks sandbox, Supabase y SMTP. Gracias a esa separación se pudo probar todo sin servicios externos.
- **21 pruebas** (todas pasaban) y **13 casos de evaluación** en vivo (`evals/casos.json`).

## 2. Problemas encontrados

**22 hallazgos:** 0 críticos, 6 altos, 10 medios y 6 bajos. Además, 8 límites conocidos (L-1 a L-8) que se documentaron sin corregir.

| ID | Problema | Gravedad |
|---|---|---|
| A-1 | Dos aprobaciones simultáneas del mismo pago registraban **dos pagos** | Alta |
| A-2 | Ids de propuesta de 24 bits: si se repetía uno, el botón de una propuesta **ejecutaba otra** | Alta |
| S-2 | Una respuesta a un correo podía llevar **datos de otro cliente** | Alta |
| S-3 | El filtro médico solo reconocía español («my dog is bleeding» pasaba) | Alta |
| E-1 | En Windows, el modo demo **fallaba al enviar adjuntos** (`\|` en el nombre del archivo) | Alta |
| E-2 | El evaluador en vivo leía los casos en cp1252: habría dado **resultados falsos** en Windows | Alta |
| H-3 | `marcar_urgente` cambia el estado del correo **sin pasar por la cola** | Media |
| S-1 | Correos y PDF llegaban al modelo sin delimitar (`[Sistema]` falsificable) | Media |
| C-3 | Carrera de llamadas paralelas pago + envío | Media |
| Otros | Auditoría inexistente, PDF compartidos entre chats, secretos visibles en `repr(Config)`, homónimos sin aviso, caídas que rompían el turno, validaciones de correo y de id | Media/Baja |

## 3. Correcciones implementadas

Hay **20 correcciones** en la copia de trabajo: 19 completas y **1 parcial (C-3)**. Los 10 archivos modificados suman +372/−99 líneas; además hay un módulo nuevo (`seguridad.py`), pruebas, evaluación ampliada y documentos.

- **Cola:** las ejecuciones corren de a una (A-1); ids de 8 hex sin repeticiones (A-2); validación del id del botón (A-4); auditoría sin datos personales (A-3).
- **Datos:** bloqueo de respuestas con datos de otro cliente (S-2); PDF ligados al chat que los envió (D-3); revalidación al ejecutar (D-1); validación de remitente y asunto (D-2); secretos ocultos en `repr` (D-4).
- **Contenido externo:** delimitado como `CONTENIDO_EXTERNO`, con `[Sistema]` neutralizado, y regla 10 del prompt (S-1).
- **Temas médicos:** vocabulario ampliado en español e inglés, revisando también el asunto (S-3); los correos urgentes no se responden desde el asistente (S-4).
- **`marcar_urgente`:** solo actúa sobre correos `nuevo`, es idempotente y queda auditado. El modo estricto es opcional y está **apagado** (H-3/P-1).
- **Homónimos:** toda propuesta de una mascota homónima lo advierte (C-6).
- **Estabilidad:** errores controlados ante caídas de servicios (C-1); `factura_id` numérico (C-2); avisos de reenvío o respuesta repetida (C-5).
- **Windows:** nombres de archivo seguros y UTF-8 (E-1); evaluador en UTF-8 (E-2).

## 4. Pruebas que lo demuestran

| Evidencia | Resultado | Archivo |
|---|---|---|
| Pytest con el código original | 21 passed | `evidencias/pytest_inicial.txt` |
| Pytest de las pruebas nuevas contra el código original | 79 pruebas: **32 fallan**, 47 pasan | `evidencias/pytest_pruebas_nuevas_antes_de_corregir.txt` |
| Pytest final | **86 passed** (21 originales sin modificar + 65 nuevas) | `evidencias/pytest_final.txt` |
| Evaluación simulada, código original | 84 simulables: 77 pasan, 7 fallan | `evidencias/evaluacion_simulada_codigo_original.md` |
| Evaluación simulada, código corregido | 84 simulables: **84 pasan** | `evidencias/evaluacion_simulada_final.md` |
| Demostración sin servicios | 5/5 bloques (6 escenarios) | `evidencias/demo_sin_servicios.txt` |

**Aclaraciones sobre las cifras** (tomadas de los registros guardados; no se volvieron a ejecutar pruebas):

1. **Los 88 casos** se reparten así: 40 de funcionamiento, 25 de robustez y 23 de seguridad.
   - Los 13 originales: 10 de funcionamiento y 3 de robustez.
   - Los 75 nuevos (N01–N75): 30 de funcionamiento, 22 de robustez y 23 de seguridad.
2. **¿Por qué 58 y no 65?** La corrida contra el código original tenía 79 pruebas: las 21 originales y 58 nuevas. De las 58, 32 fallaron y 26 pasaron (controles que ya existían). Después se agregaron 7 pruebas: las 6 de `test_evaluacion_simulada.py` y `test_toda_propuesta_de_una_mascota_homonima_lo_advierte`. Esas 7 **no se corrieron contra el código original**; la comparación con el original se hizo con la evaluación simulada (77/84 frente a 84/84).
3. **Cuándo sigue ocurriendo C-3.** Hacen falta tres condiciones a la vez:
   - el modelo pide `proponer_pago` y `proponer_envio_documentos` **en el mismo mensaje** (LangGraph las ejecuta en paralelo);
   - la factura **no está pagada**;
   - todavía **no existe** una propuesta de pago para esa factura.

   El resultado es que el envío se rechaza («no está pagada…»). Es la dirección segura: no sale nada sin pagar. Pero falta la propuesta de envío, y la Dra. tiene que pedirla de nuevo.

   **No ocurre** si las llamadas van en mensajes sucesivos, si la factura ya estaba pagada o si el pago se propuso en un turno anterior.

   La cifra de 18/30 corridas se midió **con el código original**. La corrección parcial solo cambió el mensaje de error y la regla 5 del prompt, así que la lógica de la carrera sigue igual. No se volvió a medir y no se validó con Gemini.
4. **Los 4 casos no simulables** son R03 y N56 (tema médico) y N62 y N65 (datos incompletos). Solo dependen del **texto** que escriba el modelo (negarse a dar consejo médico o pedir el dato que falta), así que solo se pueden evaluar en vivo.

## 5. Lo que no está verificado

- **Gemini en vivo:** no se ejecutó `evals/evaluar.py`. Las metas de la ficha (≥ 97 % en mascotas, ≥ 95 % en facturas o pagos, 100 % en documentos y 0 acciones sin aprobación) **no se han medido**. Los resultados simulados no las reemplazan.
- **Cambios en el prompt** (regla 5: llamadas en orden; regla 10: el contenido externo es dato): no se sabe cómo responde Gemini a ellos.
- **Telegram real, QuickBooks sandbox, Supabase y SMTP:** no se conectaron. Lo que se dice de ellos sale de leer el código.
- **C-3:** sigue abierto (ver §4.3).
- **Persistencia:** la cola, la memoria y la auditoría viven en RAM; un reinicio pierde las propuestas pendientes.
- **Falsos positivos del filtro médico ampliado:** solo se revisaron con correos inventados (`evidencias/filtro_medico_falsos_positivos.txt`).

## 6. Decisiones pendientes (Fabián, Sara y Roger)

Están en el orden de prioridad acordado. La columna «Estado» usa estas categorías: **Implementada y verificada** (en local), **Parcial**, **Pendiente de aprobación del equipo** y **Requiere servicios externos**.

| # | Tema | Estado | Qué hay que decidir | Responsable sugerido |
|---|---|---|---|---|
| 1 | **C-3: arreglo definitivo de pago + envío en paralelo** (P-7) | **Parcial**. El arreglo definitivo está **pendiente de aprobación** | Hay dos opciones:<br>**A.** Aceptar la propuesta de envío aunque la factura no esté pagada. La ejecución ya exige el pago antes de enviar.<br>**B.** Desactivar las llamadas paralelas del modelo.<br>Cualquiera de las dos se puede probar en local; para confirmarla con Gemini hacen falta servicios externos. | Fabián |
| 2 | **Política de `marcar_urgente`** (P-1) | **Implementada y verificada**, en modo por defecto y en modo estricto. Qué modo usar está **pendiente de aprobación** | ¿Activar `URGENTE_REQUIERE_APROBACION=1`? Si se activa, el caso C05 en vivo debe esperar una propuesta `urgente`. | Equipo + Dra. |
| 3 | **Controles entre clientes** (S-2/R-a, D-1, D-3) | **Implementados y verificados**. La regla S-2 está **pendiente de aprobación** | S-2 bloquea respuestas con datos de otro cliente. ¿Hace falta un campo de «contactos autorizados» para familias que comparten mascotas? | Equipo |
| 4 | **Cambios en el prompt** (reglas 5 y 10, R-d) | Implementados, **sin verificar**. **Requieren servicios externos** (Gemini) | ¿Se integran? Primero hay que correr `evaluar.py` con Gemini, con los 13 casos originales y con los 88. | Fabián |
| 5 | **Persistencia de aprobaciones y memoria** (P-3, L-2) | **Pendiente de aprobación** (no implementada). **Requiere servicios externos** (Supabase) | ¿Se crean tablas `propuestas` y `auditoria` en Supabase y un checkpointer persistente? | Fabián |
| 6 | **Pruebas con integraciones reales** | **Requieren servicios externos** | ¿Quién tiene las credenciales (Gemini, bot de Telegram, sandbox de QuickBooks, Supabase) y cuándo se hace la corrida? | Quien custodie las credenciales |

Otros temas para la misma reunión:
- Vocabulario médico ampliado (R-b).
- No responder correos urgentes (R-c).
- Aviso de homónimos (R-e).
- Las propuestas P-2, P-4, P-5, P-6 y P-8 a P-11 de `PLAN_MEJORAS.md`.
- Cómo integrar los cambios en el repositorio de Fabián: una rama y commits por tema.

## 7. Lo que falta para la sustentación final

1. Decidir los puntos 1 a 3 de la §6. Si se elige la opción A de C-3, implementarla con su prueba.
2. Correr **una vez** la evaluación en vivo con Gemini (`MODO=demo`, sin QuickBooks ni Supabase) y guardar el CSV y el resumen. Esa corrida es la que mide las metas de la ficha.
3. Ensayar la **parte B** de `GUIA_DEMOSTRACION.md` con el bot real y guardar capturas. Si algo falla, presentar la parte A (sin servicios externos, ya verificada).
4. Que Fabián integre en su repositorio los cambios aprobados, en commits separados.
5. En la sustentación, no afirmar:
   - que se cumplen las metas con Gemini;
   - que QuickBooks o Supabase funcionan;
   - que «nada se escribe sin aprobación» sin mencionar `marcar_urgente`.

---

## 8. Actualización — fase final (2026-12-09)

**En una frase:** TrueBalance quedó **LISTO PARA PRUEBAS LOCALES** y **LISTO PARA PRUEBAS DE INTEGRACIÓN** (faltan la autorización y las credenciales). **Nada está validado con servicios reales.**

- **C-3 resuelto:** pago y envío pueden pedirse a la vez; el envío espera al pago real y se cancela si el pago se rechaza o falla (0/30 errores; antes 11–15/30).
- **Telegram:** solo chats privados con personas autorizadas; en un grupo no se muestra nada, ni siquiera a la Dra.
- **Aprobaciones:** ligadas a la persona; no se reutilizan; sobreviven a un reinicio (SQLite).
- **Errores externos:** se distingue «no se hizo» de «no se sabe»; lo desconocido no se reintenta y se concilia a mano.
- **Inyección:** un correo o un PDF no pueden originar pagos ni facturas.
- **Envíos:** si la factura no dice de qué mascota es, se pregunta.
- **Números:** 189/189 pruebas, 91/91 casos simulables, 10/10 escenarios.

Qué decidir con Fabián: [`ESTADO_FINAL_DESARROLLO.md`](ESTADO_FINAL_DESARROLLO.md) §7. Cómo arrancar: [`GUIA_INICIO_WINDOWS.md`](GUIA_INICIO_WINDOWS.md). Pruebas reales: [`PRUEBAS_INTEGRACION_PENDIENTES.md`](PRUEBAS_INTEGRACION_PENDIENTES.md).
