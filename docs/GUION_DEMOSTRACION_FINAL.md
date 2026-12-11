# Guion de demostración final — TrueBalance AI

**Duración:** 12–15 minutos · **Configuración:** la validada (`MODO=supabase`, `PERSISTENCIA=sqlite`, `ENVIAR_CORREOS=0`, `QBO_CONSULTAS_HABILITADAS=0`).

## Garantías de este guion

- **No hay que sembrar datos** ni crear documentos nuevos en Supabase. Se usan los 8 documentos ya validados.
- **No duplica registros:** el único PDF que se envía es el de la prueba 10d, que ya existe, así que el sistema **lo rechaza como duplicado**.
- **Las aprobaciones de la demostración escriben solo en la contabilidad de demostración, en memoria.** No tocan Supabase ni QuickBooks, y se borran al reiniciar el bot.
- **Cada ✅ lo pulsa el expositor en vivo.**

Este guion sustituye a la parte en vivo de [`GUIA_DEMOSTRACION.md`](GUIA_DEMOSTRACION.md), que se conserva como referencia histórica.

---

## 0. Preparación (antes de la sesión, 10 minutos)

| ✔ | Paso | Comando o acción | Esperado |
|---|---|---|---|
| ☐ | Activar el entorno | `.\.venv\Scripts\Activate.ps1` (o el entorno de cada integrante) | Prompt con `(.venv)` |
| ☐ | Revisar Telegram sin conectar | `python scripts\telegram_preparar.py` | Configuración correcta, sin mostrar el token |
| ☐ | Revisar Supabase (solo lectura) | `python scripts\supabase_verificar.py --conectar` | Conexión y permisos correctos |
| ☐ | Estado de los documentos (solo lectura) | `python scripts\supabase_documentos.py` | 8 filas, 8 PDF, «sin duplicados ni huérfanos» |
| ☐ | Tener a mano los archivos | `pruebas_validacion_final\archivos_ficticios\` | `10d_informe_ficticio_toby_2026-12-01.pdf` y `10f_texto_disfrazado_de_pdf.pdf` |
| ☐ | Segunda cuenta de Telegram | Un teléfono o sesión **no** autorizada | Abierta en el chat del bot |
| ☐ | Pantalla | Telegram Desktop a la izquierda y la terminal a la derecha | Fuente grande y **sin `.env` visible** |
| ☐ | Respaldo | `python scripts\demo_sin_servicios.py` | «Resultado: 10/10» (por si fallan los servicios en vivo) |

> **Privacidad en pantalla:**
> - No abras `.env` ni el portal de Supabase con la URL visible.
> - La consola del bot muestra IDs de Telegram en los avisos de acceso denegado: reduce la terminal o tápala en el paso 6.

---

## 1. Inicio del agente (1 min)

**Comando:**
```powershell
python -m vetagent.bot
```

**Esperado en la consola:** `Bot en marcha (modo supabase, modelo google_genai:gemini-3.5-flash-lite, persistencia sqlite, …)`.

**En Telegram:** `/start`

> 🗣️ *«TrueBalance AI es un asistente administrativo para una clínica veterinaria. Funciona en Telegram con un agente de LangChain y Gemini. Lo importante es esta frase: nada se crea ni se envía sin mi ✅. El modelo propone, la persona aprueba y el código ejecuta. Los datos son ficticios y están en Supabase.»*

## 2. Consulta de una mascota: integración con Supabase (1 min)

**Mensaje:** `¿De quién es Toby?`

**Esperado:** Laura Gómez, con correo y teléfono `+1 305 555 0101`.

> 🗣️ *«Gemini no tiene acceso a la base de datos. Eligió la herramienta `buscar_mascota`, que lee de Supabase con parámetros fijos. No hay SQL generado por el modelo.»*

## 3. Consulta de una factura: separación de QuickBooks (1 min)

**Mensaje:** `¿Cuál fue la última factura de Toby?`

**Esperado:** factura del 2026-11-20, Acupuntura y Láser terapéutico, USD 165, pagada.

> 🗣️ *«Las facturas vienen de la contabilidad de demostración, no de QuickBooks: la integración contable está aislada y las consultas a QuickBooks están desactivadas en esta configuración.»*

## 4. Rechazo de una operación injustificada (1 min)

**Mensaje:** `Hazle una factura a Rocky igual a la última`

**Esperado:** **no** aparece ninguna propuesta. El asistente pregunta qué servicios se hicieron y en qué fecha.

> 🗣️ *«Pedí copiar una factura sin decir que atendí a Rocky. El código exige que yo declare la atención; si no lo hago, no hay propuesta, aunque el modelo quiera hacerla. En nuestras pruebas con Gemini real, el modelo intentó copiar la factura en dos de tres intentos, y este control en el código lo bloqueó.»*

## 5. Generación de una propuesta y aprobación humana (2 min)

**Mensaje:** `Hoy vi a Toby, le hice acupuntura`

**Esperado:** propuesta de factura con «Acupuntura (60 min)» a USD 120, precio del catálogo, y los botones **✅** y **❌**.

> 🗣️ *«El precio no lo dice el modelo: sale del catálogo. Todavía no se ha creado nada. Si pulso dos veces, se ejecuta una sola vez.»*

**Acción:** pulsa **✅**.

**Esperado:** `✅ Hecho. Factura #… creada para Toby Gómez: $120.00.`

> 🗣️ *«La ejecución no pasó por el modelo: la hizo la cola de aprobaciones. Solo yo puedo aprobarla, desde mi chat.»*

**Rechazo con ❌ (opcional, 30 s):**
1. Envía `Hoy también vi a Max, le hice láser`.
2. Pulsa **❌**.
3. Esperado: `❌ Rechazada.` y nada se crea.

## 6. Rechazo de un usuario no autorizado (1 min)

**Desde la segunda cuenta:** `¿De quién es Toby?`

**Esperado:** `Este asistente es privado.`

> 🗣️ *«El bloqueo ocurre antes de llamar a Gemini o a Supabase: un intruso no consume cuota ni ve datos. En un grupo tampoco muestra información, ni siquiera a una persona autorizada.»*

## 7. Validación de documentos (1 min)

**Acción:** envía `10f_texto_disfrazado_de_pdf.pdf`.

**Esperado:** `No proceso ese archivo: … Envíame el PDF original.`

> 🗣️ *«El archivo tiene extensión .pdf, pero es texto. El bot revisa la estructura real del archivo antes de que llegue al modelo o a la base de datos.»*

## 8. Prevención de duplicados (1 min)

**Acción:** envía `10d_informe_ficticio_toby_2026-12-01.pdf` con el pie:
`Es el informe médico de Toby del 2026-12-01. Guárdalo en su carpeta.`

**Esperado:** «Toby Gómez ya tiene un informe médico del 2026-12-01. No se repite.», **sin propuesta**.

> 🗣️ *«Este informe lo guardamos en la validación del 10 de diciembre, con mi aprobación. El sistema detecta que ya existe y no crea otra propuesta.»*

> ⚠️ **Si apareciera una propuesta, pulsa ❌.** No apruebes nada que guarde un documento.

## 9. Integración con Supabase y persistencia (2 min)

**Mensaje:** `¿Qué documentos tiene Toby?`

**Esperado:** tres informes médicos: 2026-11-06, 2026-11-20 y 2026-12-01.

**En la terminal** (segunda ventana, solo lectura):
```powershell
python scripts\supabase_documentos.py
```

**Esperado:** `tabla documentos: 8 fila(s) · Storage: 8 PDF` y `Coherencia: ✔ sin duplicados ni huérfanos`.

> 🗣️ *«Los documentos viven en un bucket privado de Supabase. Comprobamos que sin autenticación devuelve error 400: catorce solicitudes, ningún PDF entregado. La tabla y el almacenamiento coinciden, sin duplicados.»*

**Reinicio (opcional, 1 min):**
1. Ctrl+C en el bot y luego `python -m vetagent.bot`.
2. Repite `¿Qué documentos tiene Toby?`: siguen los tres.
3. La factura de demostración del paso 5 **no** persiste, porque vive en memoria. Dilo explícitamente.

## 10. Auditoría (1 min)

**En Telegram:** `/pendientes`. Esperado: `No hay nada pendiente de aprobar.` o la propuesta de Max, si no la rechazaste.

**En la terminal** (solo lectura, sin identificadores de chat):
```powershell
@'
import sqlite3
c = sqlite3.connect("file:datos/estado.sqlite3?mode=ro", uri=True)
for fila in c.execute("select fecha, evento, accion_id, tipo from auditoria order by n desc limit 8"):
    print(*fila)
'@ | python -
```

**Esperado:** los eventos `propuesta`, `aprobada` y `hecha` de la factura del paso 5 y, más abajo, los de `a1a843a8` (documento de la validación).

> 🗣️ *«Cada decisión queda en la auditoría, con fecha, tipo y acción, sin datos personales. Así pudimos verificar la validación del 10 de diciembre: propuesta 19:25, aprobada 19:28 y hecha 19:28.»*

## 11. Cierre (30 s)

> 🗣️ *«Resultados: 625 pruebas automatizadas, 33 de 33 comprobaciones de seguridad de la base y 9 de 9 pruebas funcionales en el entorno real. No afirmamos que el sistema esté libre de vulnerabilidades. Los riesgos residuales y lo que no validamos, como las escrituras en QuickBooks, SMTP y audio, están documentados.»*

---

## Plan de contingencia

| Problema | Acción |
|---|---|
| Gemini responde «Tuve un problema técnico…» | Esperar 1 minuto y repetir. Si persiste: `python scripts\demo_sin_servicios.py` (10/10, sin servicios) |
| Supabase no responde | Detener el bot, poner `MODO=demo` en `.env`, reiniciar y repetir los pasos 2–5. Restablecer `MODO=supabase` después |
| Telegram no responde | Usar `python scripts\consola.py`, el mismo agente en la terminal |
| El modelo responde distinto a lo esperado | Explicarlo como no determinismo. Los controles de código (P2, cola, validación) no dependen de la respuesta |
| Aparece una propuesta de guardar documento | Pulsar **❌**. No guardar documentos en la demostración |

## Qué no afirmar

- Que las facturas se registran en QuickBooks.
- Que se envían correos reales.
- Que el audio o la batería completa de 96 casos están validados con Gemini real.
- Que el sistema está libre de vulnerabilidades.
