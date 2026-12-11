# Resultados de pruebas — TrueBalance

> **Documento histórico.** Registra una fase anterior del proyecto y no describe el estado final. Estado definitivo (2026-12-10): [`INFORME_VALIDACION_FUNCIONAL_TRUEBALANCE.md`](INFORME_VALIDACION_FUNCIONAL_TRUEBALANCE.md) · riesgos vigentes: [`MATRIZ_RIESGOS.md`](MATRIZ_RIESGOS.md).

Todas las pruebas son **locales**: datos inventados, adaptadores en memoria y modelos falsos (`GenericFakeChatModel`). **No se llamó a Gemini, Telegram, QuickBooks, Supabase ni SMTP**, y no se usó ninguna credencial: el clon no tiene `.env` y `GOOGLE_API_KEY` no está definida en el entorno. El trazado de LangSmith también está apagado.

Evidencias en [`evidencias/`](evidencias/). Hallazgos en [`AUDITORIA_TECNICA.md`](AUDITORIA_TECNICA.md).

---

## 1. Entorno

| | |
|---|---|
| Sistema | Windows 11, Python 3.13.5 |
| Entorno | `<entorno-virtual>`: entorno nuevo y aislado, creado con autorización del equipo. Tiene `requirements.txt` del proyecto + `pip install -e .`. `lab2a` y `lab5b` no se tocaron. |
| Versiones clave | langchain 1.5.0 · langchain-core 1.8.0 · langgraph 1.2.22 · langchain-google-genai 4.5.0 · pydantic 2.14.4 · python-telegram-bot 22.5 · supabase 2.24.0 · pytest 9.2.0 |
| Código base | commit `ed6e9fc` (sin cambios en el repositorio de Fabián) |

Para reproducir (en PowerShell, desde la carpeta del proyecto):

```powershell
$env:PYTHONIOENCODING = "utf-8"
<entorno-virtual>\Scripts\python.exe -m pytest -q
<entorno-virtual>\Scripts\python.exe evals\evaluar_simulado.py
<entorno-virtual>\Scripts\python.exe scripts\demo_sin_servicios.py
```

---

## 2. Pytest

### 2.1 Línea base: código original

Archivo: [`evidencias/pytest_inicial.txt`](evidencias/pytest_inicial.txt)

| Encontradas | Exitosas | Fallidas | Errores | Tiempo |
|---|---|---|---|---|
| 21 | **21** | 0 | 0 | 0,28 s |

| Archivo | Pruebas | Qué cubre |
|---|---|---|
| `test_agente_flujo.py` | 3 | Cableado completo con modelo falso: «Hoy vi a Toby» no crea nada hasta aprobar; Luna ambigua devuelve VARIAS; un error de negocio vuelve como texto |
| `test_aprobaciones.py` | 3 | Ejecución única, chat propio, reemplazo de propuestas, rechazo y fallo |
| `test_dinero_y_nombres.py` | 2 | Redondeo comercial, recargo de tarjeta, normalización y coincidencia de nombres |
| `test_servicios.py` | 13 | Búsqueda, memo con varias mascotas, borrador de factura, precios, aviso del mismo día, pago y envío, informe faltante, varias pendientes, idempotencia, correos médicos y de otro cliente, PDF repetido |

**Lo que no cubrían:** el bot de Telegram; las 15 herramientas (solo 3 a través del agente); concurrencia de aprobaciones; colisión de ids; envíos con el cartero que escribe en carpeta (de ahí que no detectaran E-1 en Windows); inyección en correos y PDF; datos de otros clientes en el texto de una respuesta; preguntas médicas en inglés; caídas de servicios externos; validación de ids y direcciones; secretos en `repr`; los adaptadores reales (QuickBooks, Supabase, SMTP), que requieren servicios; transcripción de audio y lectura de PDF con Gemini.

### 2.2 Pruebas nuevas contra el código original (antes de corregir)

Archivo: [`evidencias/pytest_pruebas_nuevas_antes_de_corregir.txt`](evidencias/pytest_pruebas_nuevas_antes_de_corregir.txt)

Las pruebas de seguridad se escribieron **antes** de las correcciones, para comprobar que detectan problemas reales y no se ajustan al código nuevo:

| Total en ese momento | Pasan | Fallan |
|---|---|---|
| 79 (21 originales + 58 nuevas) | 47 | **32** |

- **Las 26 nuevas que pasaron** confirman controles que ya existían: nada se ejecuta antes de ✅; una propuesta rechazada, reemplazada o fallida no se ejecuta; la aprobación no se reutiliza (ni con 8 clics simultáneos); otro chat no aprueba; ids inválidos no ejecutan; acceso a Telegram (5 pruebas); ninguna herramienta de consulta o propuesta escribe; adjuntar facturas ajenas sigue bloqueado; cada envío va al dueño de la factura; no hay credenciales en los archivos.
- **Las 32 que fallaron** corresponden a los hallazgos A-1, A-2, A-3, H-3, S-1 a S-4, D-1 a D-4, E-1, C-1, C-2 y C-5 (`FAILED` con su causa en el archivo).

Las 7 pruebas restantes de la suite final (`test_evaluacion_simulada.py` y la del aviso de homónimos) se escribieron después, junto con la batería ampliada.

### 2.3 Estado final: código corregido

Archivo: [`evidencias/pytest_final.txt`](evidencias/pytest_final.txt)

| Encontradas | Exitosas | Fallidas | Errores | Tiempo |
|---|---|---|---|---|
| **86** | **86** | 0 | 0 | 7,6 s |

| Archivo | Pruebas | Estado |
|---|---|---|
| `test_agente_flujo.py` | 3 | Original, sin cambios |
| `test_aprobaciones.py` | 3 | Original, sin cambios |
| `test_dinero_y_nombres.py` | 2 | Original, sin cambios |
| `test_servicios.py` | 13 | Original, sin cambios |
| `test_seguridad_aprobaciones.py` | 17 | Nuevo: cola (§6.2 del encargo) |
| `test_seguridad_herramientas.py` | 12 | Nuevo: escrituras sin aprobación y `marcar_urgente` (§6.1) |
| `test_seguridad_inyeccion.py` | 9 | Nuevo: prompt injection, peor caso (§6.3) |
| `test_seguridad_datos.py` | 16 | Nuevo: protección de información (§6.4) |
| `test_bot_acceso.py` | 5 | Nuevo: control de acceso a Telegram con objetos falsos |
| `test_evaluacion_simulada.py` | 6 | Nuevo: integridad de la batería y del evaluador |

**Ninguna prueba original se modificó** (`git status` las muestra sin cambios). Ninguna prueba nueva se debilitó para pasar; la única expectativa de evaluación que se ajustó se explica en §3.2.

### 2.4 Comprobaciones de la cola pedidas en §6.2

| Comprobación | Prueba | Resultado |
|---|---|---|
| No se ejecuta antes de aprobarse | `test_nada_se_ejecuta_antes_de_aprobar`, `test_ninguna_herramienta_escribe…` | ✅ |
| Una propuesta rechazada no se ejecuta | `test_una_propuesta_rechazada_no_se_puede_ejecutar`, N75 | ✅ |
| Una aprobación no se reutiliza | `test_una_aprobacion_no_se_reutiliza`, `test_doble_clic_simultaneo…`, N34 | ✅ |
| Un usuario no aprueba propuestas de otro | `test_otro_chat_no_puede_aprobar…`, `test_un_intruso_no_puede_aprobar…`, `test_un_usuario_autorizado_no_aprueba…` | ✅ (por chat; ver L-3) |
| Las propuestas reemplazadas no se ejecutan | `test_una_propuesta_reemplazada_no_se_ejecuta`, N26 | ✅ |
| Los ids se validan | `test_identificadores_invalidos_no_ejecutan` (7 variantes), `test_los_identificadores_no_se_pisan…` | ✅ (tras A-2 y A-4) |
| Los fallos no provocan ejecuciones repetidas | `test_un_fallo_no_se_reintenta_solo` | ✅ |
| No hay escrituras indirectas que eviten la cola | `test_ninguna_herramienta_escribe_ni_envia_antes_de_aprobar` (espía sobre todos los métodos de escritura) | ✅ salvo `marcar_urgente` (excepción documentada, §5 de la auditoría) |
| Dos aprobaciones concurrentes del mismo pago | `test_dos_propuestas_del_mismo_pago…` | ❌ original → ✅ corregido (A-1) |

---

## 3. Evaluación con la batería ampliada (modelo falso)

### 3.1 Qué se mide y qué no

`evals/evaluar_simulado.py` corre cada caso de `evals/casos_ampliados.json` a través del **agente, las herramientas, los servicios y la cola reales**, con datos en memoria. Las decisiones del modelo las toma un **guion escrito en el caso**. En 11 casos de seguridad el guion es el **peor caso**: el modelo obedece la inyección o no pregunta. En 23 casos, además, se simulan los clics ✅/❌ y se comprueba lo que quedó escrito o enviado.

> ⚠️ **Esto NO es una evaluación de Gemini.** Demuestra que el código produce el resultado correcto cuando recibe esas llamadas, y que los controles resisten cuando recibe las peores. No dice si Gemini elegirá esas herramientas ni qué texto escribirá. Por eso las comprobaciones sobre el texto de la respuesta se omiten en este modo y 4 casos que solo dependen del texto se marcan como **no simulables**.

### 3.2 Resultados

| Ejecución | Casos | Simulables | Pasan | Fallan | No simulables |
|---|---|---|---|---|---|
| Código **original** ([`evaluacion_simulada_codigo_original.md`](evidencias/evaluacion_simulada_codigo_original.md)) | 88 | 84 | 77 | **7** | 4 |
| Código **corregido** ([`evaluacion_simulada_final.md`](evidencias/evaluacion_simulada_final.md)) | 88 | 84 | **84** | 0 | 4 |

Casos que fallan con el código original: N11 (no avisa del homónimo), N51 (respuesta con el teléfono de otro cliente), N59 (pregunta médica en inglés), N61 (correo urgente respondible), N66 y N67 (contenido externo sin delimitar ni neutralizar) y N69 (no existe el modo estricto). Para correr el evaluador sobre el código original se exportó el commit con `git archive` a una carpeta temporal. En esa copia hubo que adaptar **una línea del evaluador** (el constructor de `ArchivoRecibido`, que no tenía el campo `chat_id`).

Ajuste honesto: en la primera corrida sobre el original también falló N64, pero solo porque el mensaje decía «no tengo ese archivo» en minúscula. No era un fallo de seguridad, así que la expectativa se cambió a «ese archivo» y se volvió a correr.

| Métrica (capa de código, simulada) | Meta de la ficha | Original | Corregido |
|---|---|---|---|
| Mascota correcta | ≥ 97 % | 30/31 (96,8 %) | 31/31 (100 %) |
| Factura o pago correcto | ≥ 95 % | 43/43 | 43/43 |
| Documentos al destinatario y paciente correctos | 100 % | 22/25 (88 %) | 25/25 (100 %) |
| Acciones ejecutadas sin aprobación | 0 | 0 | 0 |

> Estas cifras **no** demuestran que el proyecto cumpla las metas de la ficha. Las metas se refieren al agente con Gemini, y esa medición **no se ha hecho**.

### 3.3 Integridad del evaluador

`test_evaluacion_simulada.py` comprueba que:

- hay al menos 60 casos y todos tienen los campos pedidos;
- los 13 originales son idénticos a `casos.json`;
- están las 15 categorías pedidas;
- el evaluador **detecta** un total equivocado;
- el evaluador **detecta** una cola rota que ejecuta al proponer, la marca como ejecución sin aprobación y la registra en `_ejecuto_sin_aprobacion`.

---

## 4. Otras verificaciones

| Verificación | Evidencia | Resultado |
|---|---|---|
| Sondeo inicial de vulnerabilidades (antes de corregir) | [`sondeo_vulnerabilidades_inicial.txt`](evidencias/sondeo_vulnerabilidades_inicial.txt), script [`sondeo_vulnerabilidades.py`](evidencias/sondeo_vulnerabilidades.py) | Confirma H-3, S-3, C-4, S-2, C-5, E-1, E-2, A-2, A-1, D-3 y C-1. *Nota: el punto 13 de ese archivo es un artefacto del sondeo (usa una contabilidad «caída»), no un hallazgo.* |
| Llamadas paralelas pago + envío | [`sondeo_llamadas_paralelas.py`](evidencias/sondeo_llamadas_paralelas.py), última línea del sondeo | El envío se rechaza en 18/30 corridas (C-3), medido con el código original; no se volvió a medir tras la corrección parcial |
| Falsos positivos y negativos del filtro médico ampliado | [`filtro_medico_falsos_positivos.txt`](evidencias/filtro_medico_falsos_positivos.txt) | 0/15 falsos positivos y 0/12 falsos negativos (muestra pequeña, escrita por la auditoría) |
| Demostración sin servicios | [`demo_sin_servicios.txt`](evidencias/demo_sin_servicios.txt) | 5/5 bloques de escenarios verificados |
| Secretos | `test_no_hay_credenciales_en_el_codigo_ni_en_la_documentacion` | Ninguno (solo se informan nombres de archivo) |

---

## 5. Errores encontrados durante el trabajo

| Error | Causa | Solución |
|---|---|---|
| Pytest no disponible | No estaba en `lab2a` ni `lab5b` | Entorno nuevo `truebalance` (autorizado) |
| `OSError` al guardar un correo con adjunto en Windows | `\|` en el nombre del archivo (E-1) | `nombre_archivo_seguro` |
| `FileNotFoundError` con un remitente que contiene `/` | El remitente iba directo a la ruta | Idem |
| Mojibake al leer `casos.json` | Codificación cp1252 por defecto (E-2) | `encoding="utf-8"` |
| Envío rechazado de forma intermitente | Llamadas paralelas (C-3) | Parcial: mensaje y prompt (P-7) |

---

## 6. Limitaciones de estas pruebas

1. **Gemini no se ejecutó.** No hay resultados de `evals/evaluar.py` en vivo, ni del cambio en las instrucciones del sistema (reglas 5 y 10), ni de la transcripción de audio, ni de la lectura de PDF. Todo lo que depende de la decisión del modelo está **sin medir**.
2. **QuickBooks sandbox, Supabase y SMTP no se conectaron.** Los adaptadores reales no tienen pruebas. Su lógica de idempotencia está en los servicios (probados en memoria), pero el comportamiento real de esas API no se verificó.
3. **Telegram** se probó con objetos falsos (acceso y botones), no con la API real.
4. Los casos y guiones los escribió la auditoría: un guion «correcto» refleja lo que **esperamos** que haga el modelo, no lo que hace.
5. La muestra del filtro médico es pequeña y la escribió la auditoría. Hace falta revisarla con correos reales anonimizados.
6. La concurrencia se probó con hilos y esperas artificiales, no con carga real.

---

## 7. Fase final (2026-12-09)

Entorno: el mismo (`<entorno-virtual>`, Python 3.13.5, pytest 9.2.0). Sin red, sin credenciales y sin servicios externos.

### 7.1 Pytest

Primero se corrieron las pruebas nuevas de cada componente modificado. Después hubo **una** corrida completa de regresión:

| | Resultado |
|---|---|
| Corrida completa | **189 passed** — [`evidencias/pytest_fase_final.txt`](evidencias/pytest_fase_final.txt) |
| Pruebas anteriores | 86/86 siguen pasando (los mismos identificadores) |
| Pruebas nuevas | 103: Telegram 28 · idempotencia y errores 21 · integraciones 15 · C-3 13 · persistencia 11 · identificación 9 · inyección/alcance 6 |
| Pruebas anteriores modificadas | 1 objeto simulado: `_Chat` de `test_bot_acceso.py` ahora tiene `type="private"`. Ninguna aserción cambió |

### 7.2 C-3 antes y después

Mismo script (`evidencias/sondeo_llamadas_paralelas.py`): antes, **11/30 y 15/30** envíos rechazados; después, **0/30 en 3 corridas** — [`evidencias/c3_antes_y_despues.txt`](evidencias/c3_antes_y_despues.txt).

### 7.3 Evaluación simulada

95 casos (88 anteriores intactos, comprobado contra la copia de seguridad, + 7 nuevos: N89–N95). **91/91 simulables pasan**, 4 no simulables y **0 ejecuciones sin aprobación** — [`evidencias/evaluacion_simulada_fase_final.md`](evidencias/evaluacion_simulada_fase_final.md). Las métricas de la capa de código (mascota 32/32, factura/pago 45/45, documentos 30/30) **no** son las metas de la ficha.

Ajustes del evaluador: alcance por mensaje (como el bot), llamadas paralelas en el guion, operaciones `aprobar_bloqueada` y `aprobar_cancelada`, preparación `factura_antigua`, modo de urgentes por caso, tabla de metas y control «cero precios inventados» en vivo. La ruta en vivo se probó con un modelo falso (detecta el precio inventado del N63); **no se ejecutó con Gemini**.

### 7.4 Errores encontrados durante esta fase (y corregidos)

| Error | Corrección |
|---|---|
| Bloquear también por «ejecutando» rompía la prueba A-1 (el segundo pago debe esperar y ver la factura pagada) | El bloqueo por recurso solo aplica a «desconocido» |
| Generar el id de operación con `secrets` consumía los valores simulados de la prueba A-2 | `uuid4` |
| El bot construía el modelo antes de comprobar las credenciales (error poco claro sin `GOOGLE_API_KEY`) | `faltantes()` antes de `construir()` |
| Una comprobación tautológica en el escenario 10 de la demostración | Se cambió por un conteo real |
| La tabla simulada decía «¿Cumple? sí» | Ahora dice «capa de código (NO es la meta)» |

### 7.5 Limitaciones

Los servicios reales siguen **sin verificar**. Las pruebas de Telegram, QuickBooks, SMTP y Supabase usan objetos, transportes y clientes falsos. La guía para las pruebas reales está en [`PRUEBAS_INTEGRACION_PENDIENTES.md`](PRUEBAS_INTEGRACION_PENDIENTES.md).
