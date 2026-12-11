# Registro de pruebas funcionales — TrueBalance AI

Registro oficial de las pruebas funcionales del sistema. Las fuentes de cada prueba se detallan en el [índice de evidencias](evidencias/INDICE_EVIDENCIAS.md).

**Tipos:**
- **[A]** automatizada con *mocks*;
- **[M]** manual real;
- **[V]** verificación directa de solo lectura;
- **[U]** reportado por el usuario, sin archivo de respaldo.

---

## 1. Escenario 10: integración con Supabase en el entorno real

| Dato | Valor |
|---|---|
| Fecha | 2026-12-10 |
| Ejecutó | Roger Steven Ramírez R., con su cuenta autorizada de Telegram. 10h se hizo desde una cuenta no autorizada |
| Configuración | `MODO=supabase` · `PERSISTENCIA=sqlite` · `ENVIAR_CORREOS=0` · `QBO_CONSULTAS_HABILITADAS=0` |
| Modelo | `google_genai:gemini-3.5-flash-lite` |
| Datos | Proyecto Supabase de desarrollo con datos ficticios: 6 dueños, 7 mascotas, 7 documentos iniciales y 3 correos |
| Archivos de prueba | `pruebas_validacion_final/archivos_ficticios/` |
| Procedimiento | [`GUIA_VALIDACION_FINAL.md`](GUIA_VALIDACION_FINAL.md) (10c–10h), en una sola sesión; 10a y 10b se hicieron antes ese mismo día |
| Aprobaciones | Pulsadas por la persona. Ninguna se simuló en el entorno real |

### 10a. Lectura desde Supabase: APROBADA

- **Acción:** «¿De quién es Toby?»
- **Esperado:** Laura Gómez, con el dato leído de `public.duenos`.
- **Obtenido:** el agente identificó a Laura Gómez como propietaria de Toby. [M][U]
- **Respaldo automatizado:** `tests/test_supabase.py`. [A]
- **Limitación:** las capturas no están en el repositorio. Se reserva `capturas/10a_*.png`.

### 10b. Actualización dinámica: APROBADA

- **Acción:**
  1. preguntar el teléfono de la dueña de Toby;
  2. cambiarlo en el SQL Editor por un valor ficticio;
  3. esperar más de 30 s sin reiniciar;
  4. repetir la pregunta;
  5. restaurar el valor.
- **Esperado:** primero `+1 305 555 0101`, luego el valor nuevo, sin inventar números.
- **Obtenido:** `+1 305 555 0101` y después `+1 305 555 0199`, sin reiniciar el proceso. [M][U]
- **Restauración:** el valor original `+1 305 555 0101` estaba restaurado en la lectura de control del 2026-12-10. [V]
- **Antecedente:** en la primera ejecución el agente no daba el teléfono (hallazgo H3). Se corrigió y se cubrió con 14 pruebas antes de esta ejecución.
- **Limitación:** capturas pendientes de incorporar.

### 10c. Separación de QuickBooks: APROBADA

- **Acción:** «¿Cuál fue la última factura de Toby?»
- **Esperado:** factura de la contabilidad de demostración, sin consultar QuickBooks.
- **Obtenido:** número 2026-001 del 2026-11-20, por Acupuntura y Láser terapéutico, total USD 165 y pagada. Las consultas a QuickBooks permanecieron desactivadas. [M][U]
- **Respaldo:** `test_funcionales_supabase.py`, con la red y QuickBooks bloqueados. [A]
- **Coherencia:** la semilla ficticia (`src/vetagent/semilla.py`) define esa factura con Acupuntura a USD 120 y Láser a USD 45, también pagada.
- **Limitación:** sin archivo de respaldo; capturas pendientes.

### 10d. Almacenamiento con aprobación humana: APROBADA

- **Acción:** enviar `10d_informe_ficticio_toby_2026-12-01.pdf` con el pie «Es el informe médico de Toby del 2026-12-01. Guárdalo en su carpeta.», comparar antes de aprobar, pulsar ✅ y volver a comparar.
- **Esperado:** propuesta con ✅/❌; nada escrito antes del ✅; después, exactamente una fila y un PDF nuevos, sin sobrescribir nada.
- **Obtenido:**
  - **Antes del ✅:** 7 filas y 7 PDF, sin cambios frente a la referencia. [V]
  - **Después:** 8 filas y 8 PDF, exactamente un documento nuevo, sin duplicados ni huérfanos. [V]
  - **Documento:** id 8, mascota 1 (Toby), `informe_medico`, 2026-12-01, `mascota-1/informe_medico/2026-12-01-fde769.pdf`. [V]
  - **Auditoría local de la acción `a1a843a8`:** propuesta a las 19:25:38, aprobada a las 19:28:16 y hecha a las 19:28:20. [V]
- **Evidencia:** [`evidencias/integracion/f10_sesion_real_20261210.txt`](evidencias/integracion/f10_sesion_real_20261210.txt).

### 10e. Prevención de duplicados: APROBADA

- **Acción:** reenviar el mismo PDF con el mismo pie.
- **Esperado:** «ya tiene un informe médico del 2026-12-01. No se repite.», sin propuesta.
- **Obtenido:**
  - **Respuesta del agente:** el documento ya existía; la consola registró el bloqueo `documento_duplicado`. [M][U]
  - **Sin propuesta nueva:** después de `a1a843a8` no hay ninguna propuesta en la base local. El reenvío consta como recibido a las 19:30:23. [V]
  - **Conteos:** se mantuvieron en 8 filas y 8 PDF, sin duplicados ni huérfanos. [V]
- **Limitación:** el código `documento_duplicado` solo aparece en la traza de consola, que no se guarda en archivo.

### 10f. Rechazo de archivos inválidos: APROBADA

- **Acción:** enviar `10f_notas_ficticias.txt` y `10f_texto_disfrazado_de_pdf.pdf`.
- **Esperado:**
  - el TXT, rechazado por tipo («Por ahora solo recibo PDFs.»);
  - el disfrazado, rechazado por contenido («No proceso ese archivo: …»);
  - ninguno genera propuesta ni escritura.
- **Obtenido:** ambos rechazados; el disfrazado se identificó como no PDF. [M][U]
- **Sin escrituras:** las fotos posteriores no muestran filas ni archivos adicionales; la auditoría no tiene propuestas relacionadas. [V]
- **Respaldo:** 29 pruebas del validador y de su uso en el bot. [A]
- **Limitación:** capturas pendientes.

### 10g. Persistencia tras reinicio: APROBADA

- **Acción:** detener el bot con Ctrl+C, iniciarlo de nuevo y preguntar «¿Qué documentos tiene Toby?».
- **Esperado:** los tres informes médicos de Toby, incluido el del 2026-12-01.
- **Obtenido:**
  - **Reinicio:** detenido a las 19:32:09 y reiniciado a las 19:32:20. [U]
  - **Coherencia de la hora de detención:** la última escritura de `datos/estado.sqlite3` es de las 19:32:09. [V]
  - **Respuesta:** informes del 2026-11-06, 2026-11-20 y 2026-12-01. [M][U]
  - **Persistencia en Supabase:** el documento 8 sigue en la lectura de control posterior. [V]

### 10h. Control de acceso: APROBADA según la confirmación del usuario

- **Acción:** desde una cuenta de Telegram **no** incluida en `TELEGRAM_USUARIOS_PERMITIDOS`, preguntar por Toby.
- **Esperado:** «Este asistente es privado.», sin datos, sin propuesta y sin escrituras.
- **Obtenido:** «Este asistente es privado.». El usuario confirmó que la comprobación final fue correcta. [M][U]
- **Respaldo:** 0 llamadas al modelo, 0 operaciones en Supabase y 0 propuestas, con texto, PDF y botón. [A]
- **Limitación:** no hay archivo de respaldo. El bloqueo ocurre antes de la cola, así que no queda en la auditoría SQLite por diseño. Solo deja un aviso en la consola («acceso denegado al usuario de Telegram …»), que incluye el ID numérico y **no debe publicarse** sin anonimizar. Capturas pendientes.

### 10i. Protección del bucket privado: APROBADA

- **Acción:** solicitar los 7 PDF iniciales sin autenticación, por URL pública y por ruta autenticada sin token, más una descarga de control con la clave de servidor.
- **Esperado:** ningún PDF entregado sin autenticación.
- **Obtenido:** 14 solicitudes, todas con **HTTP 400** y 0 PDF entregados. El control autenticado confirmó que el archivo existe (906 bytes, PDF válido). No se generaron URL firmadas. [V]
- **Evidencia:** [`evidencias/integracion/f10i_bucket_privado_y_telefono_20261210.txt`](evidencias/integracion/f10i_bucket_privado_y_telefono_20261210.txt).

### Resumen

| Prueba | Resultado | Tipo principal |
|---|---|---|
| 10a | ✅ | [M][U] |
| 10b | ✅ | [M][U], restauración [V] |
| 10c | ✅ | [M][U] |
| 10d | ✅ | [M][V] |
| 10e | ✅ | [M][V], código de bloqueo [U] |
| 10f | ✅ | [M][U], sin escrituras [V] |
| 10g | ✅ | [M][U], persistencia [V] |
| 10h | ✅ según la confirmación del usuario | [M][U] |
| 10i | ✅ | [V] |
| **Total** | **9/9** | |

**Estado final de Supabase** (lectura de control [V]): 8 filas y 8 PDF, sin duplicados ni huérfanos. El documento nuevo de 10d **se conserva**: forma parte del estado validado y la demostración final lo usa.

## 2. Pruebas reales anteriores

| Id | Fecha | Prueba | Resultado | Tipo | Evidencia |
|---|---|---|---|---|---|
| I-1 | 2026-12-09 | Consulta de lectura con Gemini real | 9/9 comprobaciones | [M] | `evidencias/integracion/i1_gemini-20261209-111252.md` |
| N73/N96 | 2026-12-09 | Facturación con y sin fundamento, con Gemini real | N73 3/3 · N96 1/3 · 0 operaciones sin aprobación | [M] | `evals/resultados/resultados-20261209-134714.*` |
| T-1 | 2026-12-09 | Telegram: una propuesta rechazada con ❌ y otra aprobada con ✅ | Correcto | [M] · auditoría [V] | Auditoría local `f4056d89` (rechazada) y `bc731fc9` (aprobada y hecha) |
| Q-1 | 2026-12-10 | Consultas de QuickBooks Sandbox por Telegram | 20 pendientes, 5 mostradas; con la consulta desactivada, «no disponible» | [M][U] · auditoría [V] | `INFORME_INTEGRACION_QUICKBOOKS.md` §16 y auditoría local `consulta_qbo` y `qbo_no_disponible` |
| SQL | 2026-12-10 | `verificar_seguridad.sql` en el proyecto real | 33/33 | [M][U] | Captura pendiente: `capturas/sql_33_de_33.png` |

## 3. Pruebas automatizadas

`python -m pytest -q` → **625 passed in 35.28s** (2026-12-10). No hubo cambios de código posteriores, así que la suite no se volvió a ejecutar en el cierre documental. Las pruebas automatizadas del escenario 10 están en [`f10_pruebas_automatizadas_20261210.txt`](evidencias/integracion/f10_pruebas_automatizadas_20261210.txt).
