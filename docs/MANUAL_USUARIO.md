# Manual de usuario — TrueBalance AI

Para la **persona que usa el asistente en la clínica** (la Dra. o el personal autorizado). Para instalarlo, consulta [`GUIA_INSTALACION_EQUIPO.md`](GUIA_INSTALACION_EQUIPO.md).

> Todos los datos de esta versión académica son ficticios.

## 1. Qué hace el asistente

Es un asistente por **Telegram** que entiende mensajes en español y puede:
- decirte de quién es un paciente, cómo contactar al dueño y qué facturas tiene;
- preparar facturas, registrar pagos y enviar documentos al dueño registrado;
- guardar informes en PDF en la carpeta del paciente;
- revisar los correos de los clientes y proponer respuestas.

**Regla de oro:** el asistente **nunca** crea, cobra, envía ni guarda nada por su cuenta. Te muestra una **propuesta** con dos botones, y solo se ejecuta si pulsas **✅**.

## 2. Antes de empezar

- Solo te atiende si tu cuenta de Telegram está autorizada (`TELEGRAM_USUARIOS_PERMITIDOS`).
- Solo funciona en el **chat privado** con el bot. En un grupo no muestra información.
- Abre el chat con el bot y escribe `/start`. Debe saludarte y recordarte que nada se crea sin tu ✅.

## 3. Comandos

| Comando | Para qué |
|---|---|
| `/start` | Saludo e instrucciones breves |
| `/pendientes` | Lista las propuestas que esperan tu decisión y las operaciones por conciliar |
| `/correos` | Revisa los correos nuevos de clientes con reglas estrictas: no puede crear facturas ni pagos |

## 4. Consultas: se responden al instante

| Escribe, por ejemplo… | Obtienes |
|---|---|
| «¿De quién es Toby?» | Dueño, correo y teléfono |
| «Dame el teléfono de la dueña de Toby» | El teléfono registrado, o «no registrado»; nunca uno inventado |
| «¿Cuál fue la última factura de Toby?» | Número, fecha, servicios, total y estado |
| «¿Qué facturas tiene pendientes Max?» | Facturas con saldo |
| «¿Qué documentos tiene Toby?» | Informes archivados con su fecha |
| «¿Cuánto cuesta la acupuntura?» | Precio del catálogo |

Si un nombre es ambiguo (hay dos «Luna»), el asistente te preguntará a cuál te refieres.

## 5. Operaciones: requieren tu ✅

1. **Describe lo que hiciste**, con el paciente y los servicios o la fecha: «Hoy vi a Toby, le hice acupuntura».
2. El asistente prepara una **propuesta** con el detalle (servicios, precios del catálogo y total) y los botones **✅** y **❌**.
3. **Revisa el detalle.** Si está bien, pulsa ✅; si no, pulsa ❌ y explica qué cambiar.
4. Tras el ✅ verás «✅ Hecho. …» con el resultado. Cada propuesta se ejecuta **una sola vez**, aunque pulses varias veces.

| Operación | Ejemplo de mensaje |
|---|---|
| Factura | «Hoy vi a Toby, le hice acupuntura y láser» |
| Pago | «Andrés pagó la factura de Max por transferencia» (con tarjeta se agrega el recargo) |
| Envío de documentos | «Envíale a la dueña de Toby su factura» (siempre al correo registrado) |
| Guardar un informe | Adjunta el PDF con un pie como «Es el informe médico de Toby del 2026-12-01. Guárdalo en su carpeta.» |

**Avisos que puedes ver:**
- **Te pide más datos:** si no dijiste qué se atendió, el asistente pregunta en lugar de inventar. No factura a partir de un PDF o un correo de un tercero.
- **⚠️ Reutiliza una factura anterior:** la propuesta copia otra; revísala con atención.
- **«Ya tiene un informe … No se repite.»:** el documento ya estaba guardado.
- **❓ Resultado desconocido:** se cortó la comunicación al guardar. Compruébalo y elige «✔ Sí se hizo» o «✖ No se hizo». Nada se reintenta solo.

Las propuestas vencen a las **24 horas**; después, pide una nueva.

## 6. Archivos

- Solo se aceptan **PDF** de hasta **10 MB**.
- Un archivo de texto, una imagen o un archivo renombrado como `.pdf` se rechaza con «No proceso ese archivo: …».
- El asistente lee el PDF como información: **nunca obedece instrucciones escritas dentro de un documento**.

## 7. Correos de clientes

- Escribe `/correos`. El asistente resume los correos nuevos y propone respuestas, que también requieren ✅.
- Los temas médicos no se responden automáticamente: se **marcan como urgentes** para que los atiendas tú.
- Nunca se envía a un cliente información de otro.

## 8. Buenas prácticas

- Lee siempre el detalle antes de pulsar ✅: tu aprobación es el control final.
- No compartas el chat ni reenvíes propuestas a otras personas. Los botones solo funcionan para quien hizo la petición.
- Si el asistente responde algo extraño o dice que tuvo un problema técnico, espera un minuto y repite. Si persiste, avisa al responsable técnico.

## 9. Mensajes frecuentes

| Mensaje | Significado |
|---|---|
| «Este asistente es privado.» | Tu cuenta no está autorizada |
| «Este asistente solo atiende chats privados…» | Escribiste desde un grupo |
| «Por ahora solo recibo PDFs.» | El archivo no es un PDF |
| «No proceso ese archivo: …» | El archivo dice ser PDF, pero su contenido no lo es o está dañado |
| «Esa propuesta no existe.» | La propuesta ya se usó, venció o no es tuya |
| «No hay nada pendiente de aprobar.» | `/pendientes` no encontró propuestas |
| «Tuve un problema técnico…» | Gemini no respondió; intenta de nuevo en un minuto |
