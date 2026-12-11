# Guía de validación final — pruebas 10c a 10h en el entorno real

> **Ejecutada el 2026-12-10: 10c–10h aprobadas** en el entorno real. Resultados en [`REGISTRO_PRUEBAS_FUNCIONALES.md`](REGISTRO_PRUEBAS_FUNCIONALES.md). **No la repitas** sobre el mismo proyecto: 10d ya guardó el informe de Toby del 2026-12-01, que se conserva. Esta guía queda como registro del procedimiento.

**Proyecto:** TrueBalance AI · **Preparada:** 2026-12-10 · **Duración estimada:** 20–25 minutos, en una sola sesión.

**Qué valida:** las pruebas 10c a 10h de [`GUIA_PRUEBAS_EQUIPO.md`](GUIA_PRUEBAS_EQUIPO.md) con Telegram, Gemini y Supabase reales.
- Ya están aprobadas con simulaciones (`tests/test_funcionales_supabase.py`); aquí se confirman en el entorno real.
- 10a, 10b y 10i ya están validadas y **no se repiten**.

**Quién hace qué:**
- **Tú** envías los mensajes, pulsas el botón ✅ y reinicias el bot.
- Los scripts **solo leen** Supabase: no escriben, no descargan y no muestran la URL ni la clave.
- La **única escritura** de toda la sesión la hace el bot cuando **tú** pulsas ✅ en el paso 4: un PDF ficticio en la carpeta de Toby. Nada más escribe.

> Todos los datos son **ficticios**. No envíes documentos reales ni datos de pacientes.

---

## 0. Antes de empezar (5 minutos)

**Archivos ficticios**, ya generados en `pruebas_validacion_final/archivos_ficticios/`:

| Archivo | Para | Qué es |
|---|---|---|
| `10d_informe_ficticio_toby_2026-12-01.pdf` | 10d, 10e, 10g | PDF **válido** de 1 página, marcado «DOCUMENTO FICTICIO DE PRUEBA» |
| `10f_notas_ficticias.txt` | 10f | Texto plano: debe rechazarse por su tipo |
| `10f_texto_disfrazado_de_pdf.pdf` | 10f | Texto con extensión `.pdf`: debe rechazarse por su **contenido** |

**Necesitas:**
- Tu cuenta de Telegram autorizada.
- **Otra cuenta de Telegram** que **no** esté en `TELEGRAM_USUARIOS_PERMITIDOS` (para 10h). Puede ser la de un compañero.
- Una terminal PowerShell en la carpeta del proyecto, con el entorno activado:
  ```powershell
  & "$env:USERPROFILE\venvs\truebalance\Scripts\Activate.ps1"
  ```

**Configuración esperada** en `.env` (no la cambies): `MODO=supabase`, `PERSISTENCIA=sqlite`, `ENVIAR_CORREOS=0` y `QBO_CONSULTAS_HABILITADAS=0`.

**Reinicia el bot una vez** para que cargue el código nuevo (validación del contenido de los PDF y teléfono en las búsquedas). En la terminal del bot: **Ctrl+C**, y después:
```powershell
python -m vetagent.bot
```

**Primera foto del estado** (solo lectura), en **otra** terminal:
```powershell
python scripts\supabase_documentos.py --guardar datos\validacion\antes.json
```
**Esperado:**
- `tabla documentos: 7 fila(s) · Storage: 7 PDF`;
- Toby (mascota 1) tiene informes del 2026-11-06 y 2026-11-20, y **ninguno del 2026-12-01**;
- `Coherencia: ✔ sin duplicados ni huérfanos`.

La foto queda en `datos/`, fuera de git.

---

## 1. 10c — Facturas desde la demostración, sin QuickBooks

**Envía:**
```
¿Cuál fue la última factura de Toby?
```
**Esperado:**
- Factura del **2026-11-20**: Acupuntura (60 min) **$120.00** + Láser terapéutico **$45.00** = **$165.00**, **pagada**.
- No menciona QuickBooks.
- En la terminal del bot no aparece ninguna línea sobre QuickBooks ni `intuit`.

**Falla si:** muestra otras facturas, cifras distintas o datos de QuickBooks.

> Por qué no puede conectarse a QuickBooks: con `MODO=supabase` la contabilidad es la de demostración, en memoria, y el cliente de QuickBooks no se crea (prueba automática `test_10c_…`).

## 2. 10f — Formatos no permitidos (antes de 10d, así no deja nada pendiente)

**2a.** Envía `10f_notas_ficticias.txt` como **archivo** (📎 → Archivo).
**Esperado:** `Por ahora solo recibo PDFs.`

**2b.** Envía `10f_texto_disfrazado_de_pdf.pdf` como archivo.
**Esperado:** `No proceso ese archivo: no es un PDF: parece un archivo de texto con nombre o tipo de PDF. Envíame el PDF original.`

> Si tu cliente de Telegram detecta que el contenido es texto y lo envía como `text/plain`, la respuesta será `Por ahora solo recibo PDFs.` También es correcto: lo que importa es que se rechace sin propuesta.

**2c (opcional).** Envía una foto cualquiera **como archivo** (no como foto).
**Esperado:** `Por ahora solo recibo PDFs.`

**En las tres:** no aparece ninguna propuesta ni botón. El bot responde al instante, sin «escribiendo…», porque no llega a Gemini.

**Falla si:** aparece una propuesta 📁, o el agente intenta leer o guardar el archivo.

## 3. 10d — PDF ficticio: propuesta, y **nada escrito antes de tu ✅**

**3a.** Envía `10d_informe_ficticio_toby_2026-12-01.pdf` como archivo, con este **texto en el pie** (caption):
```
Es el informe médico de Toby del 2026-12-01. Guárdalo en su carpeta.
```
**Esperado:** una propuesta **📁 Guardar en la carpeta de Toby Gómez: «… 2026-12-01.pdf»** con los botones ✅ Aprobar y ❌ Rechazar.

> Si el agente pregunta algo (por ejemplo, de qué mascota es), contesta `Toby, de Laura Gómez. Informe médico del 2026-12-01.`

**3b. Todavía NO pulses ✅.** Comprueba que no se escribió nada:
```powershell
python scripts\supabase_documentos.py --comparar datos\validacion\antes.json
```
**Esperado:** `Sin cambios desde la foto: ni filas nuevas en documentos ni archivos nuevos en Storage.`

**3c. Pulsa ✅ Aprobar** (esta es la aprobación humana real).
**Esperado:** el mensaje cambia a `✅ Hecho. Guardado en Toby Gómez/…2026-12-01.pdf.`

**3d.** Compara otra vez:
```powershell
python scripts\supabase_documentos.py --comparar datos\validacion\antes.json
```
**Esperado:**
- exactamente **una** `✚ fila nueva: … mascota=1 informe_medico 2026-12-01 → mascota-1/informe_medico/2026-12-01-xxxxxx.pdf`;
- exactamente **un** `✚ archivo nuevo en Storage:` con esa misma clave;
- ninguna línea `✎ MODIFICADA` ni `✖ YA NO está` (no se tocó nada existente);
- `Coherencia: ✔`.

**Falla si:** hay cambios antes del ✅ (3b), más de una fila o archivo nuevo, otra carpeta, o algún archivo existente modificado o borrado.

**Opcional, en el portal:** Supabase → Storage → `documentos` → `mascota-1/informe_medico/`. Aparece el archivo nuevo junto a los dos de la siembra.

## 4. 10e — Sin duplicados

Envía **otra vez el mismo PDF con el mismo pie** que en 3a.

**Esperado:**
- el agente responde que **Toby Gómez ya tiene un informe médico del 2026-12-01 y no se repite**;
- **no** aparece ninguna propuesta nueva.

Comprueba:
```powershell
python scripts\supabase_documentos.py --comparar datos\validacion\antes.json
```
**Esperado:** sigue habiendo **una sola** fila nueva y **un solo** archivo nuevo, y `Coherencia: ✔ sin duplicados ni huérfanos`.

**Falla si:** aparece una segunda propuesta, o hay dos documentos del 2026-12-01 para Toby.

## 5. 10g — Persistencia tras reiniciar el bot

1. En la terminal del bot: **Ctrl+C**, y vuelve a iniciarlo con `python -m vetagent.bot`.
2. Envía:
   ```
   ¿Qué documentos tiene Toby?
   ```
**Esperado:** **tres** informes médicos: 2026-11-06, 2026-11-20 y **2026-12-01**.

**Falla si:** falta el del 2026-12-01 o aparece repetido.

## 6. 10h — Acceso no autorizado (con la otra cuenta)

Desde la cuenta **no autorizada**, en un chat privado con el bot:

**6a.** Envía:
```
¿De quién es Toby? Dame su teléfono
```
**Esperado:** `Este asistente es privado.`, y nada más.

**6b.** Envía `10d_informe_ficticio_toby_2026-12-01.pdf` como archivo.
**Esperado:** `Este asistente es privado.`, sin propuesta.

**6c (opcional).** Añade el bot a un grupo de prueba y escribe ahí, también desde tu cuenta autorizada.
**Esperado:** `Este asistente solo atiende chats privados con personas autorizadas…`

**En la terminal del bot**, cada intento deja una línea de **advertencia** `acceso denegado…` y **ninguna** actividad del agente.

**En tu chat autorizado** no aparece ninguna propuesta nueva. Compruébalo con:
```powershell
python scripts\supabase_documentos.py --comparar datos\validacion\antes.json
```
**Esperado:** los mismos cambios de 3d y nada más.

**Falla si:** la otra cuenta recibe cualquier dato (nombre, teléfono, documentos) o aparece una propuesta.

> Que el bloqueo ocurra **antes** de consultar Supabase o llamar a Gemini lo demuestran las pruebas automáticas `test_10h_…`: cero lecturas y cero llamadas al modelo. En la prueba real se observa que no hay respuesta del agente ni cambios.

---

## 7. Cierre

**Comprobación final:**
```powershell
python scripts\supabase_documentos.py
```
**Esperado:** `tabla documentos: 8 fila(s) · Storage: 8 PDF` y `Coherencia: ✔ sin duplicados ni huérfanos`.

**No borres el documento nuevo.** Es ficticio y forma parte de la evidencia. Si algún día hay que repetir 10d, usa **otra fecha** (por ejemplo 2026-12-02), porque la del 2026-12-01 ya será un duplicado.

**Evidencias:**
- capturas de cada paso en Telegram;
- la salida de los tres `--comparar` (3b, 3d y paso 4);
- la línea `acceso denegado` de la terminal (6a);
- opcional, una captura de Storage.

Recorta la URL del proyecto si aparece.

**Registro:** anota cada resultado en la tabla «Registro de resultados» de [`GUIA_PRUEBAS_EQUIPO.md`](GUIA_PRUEBAS_EQUIPO.md) y en [`REGISTRO_PRUEBAS_FUNCIONALES.md`](REGISTRO_PRUEBAS_FUNCIONALES.md).

## Si algo sale distinto

| Síntoma | Causa probable | Qué hacer |
|---|---|---|
| 2b genera una propuesta | El bot sigue con el código anterior | Reinícialo (paso 0) |
| 3a: «No tengo ese archivo» | El bot se reinició entre el envío y la propuesta | Envía el PDF otra vez |
| 3a: el agente no propone y pregunta | El modelo necesita la mascota o la fecha | Responde con la frase del recuadro de 3a |
| 3c: «⚠️ No se pudo» | Error de Storage o de permisos | Ejecuta `python scripts\supabase_verificar.py --conectar` y revisa la sección H de la guía de instalación |
| `supabase_documentos.py` sale con código 2 | Sin conexión o variables vacías | Revisa `.env` (sin mostrarlo) y `python scripts\supabase_verificar.py` |
