# Estado real de las integraciones — TrueBalance AI

Fecha de corte: **2026-12-10**. Copia de trabajo mantenida por Roger; pendiente de la revisión de Fabián.

Criterio: algo está «probado» solo si se ejecutó contra el servicio real y hay una evidencia identificable. Tener el código preparado o pruebas con un modelo simulado **no** cuenta como integración real.

| Integración | Estado | Evidencia | Qué falta |
|---|---|---|---|
| **Google Gemini** | ✅ Probado con solicitudes reales | `docs/evidencias/integracion/i1_gemini-20261209-111252.*`. Validaciones controladas en `evals/resultados/resultados-20261209-*.csv` (casos seleccionados; la última, N73 y N96 con 3 intentos cada uno). Análisis en `docs/PREPARACION_GEMINI.md` | La batería completa de 96 casos |
| **Telegram** | ✅ Probado con consultas y botones | Prueba manual de Roger con `@TrueBalanceVetAI_bot` en modo demostración. La auditoría local del 2026-12-09 registra una propuesta de factura **rechazada** con ❌ y otra **aprobada** con ✅ y ejecutada en memoria. Las capturas no están en el repositorio | Repetir con la guía de pruebas y guardar capturas. Verificar por escrito los escenarios de acceso (grupo, usuario no autorizado) |
| **Facturación** | ✅ Probada en modo demostración | Pruebas automatizadas, `scripts/demo_sin_servicios.py` (10/10) y la prueba por Telegram | La factura vive en memoria; no se registra en ningún sistema contable |
| **QuickBooks Online Sandbox — consultas** | 🔶 Lectura real verificada (2026-12-10) | Roger completó OAuth 2.0 con su app de Development. Desde Python, con el cliente de solo lectura: 31 facturas en total, 20 con saldo pendiente. La herramienta `consultar_facturas_quickbooks` está probada con un modelo simulado y QuickBooks simulado (60 pruebas entre `test_qbo_consultas.py` y `test_qbo_revision.py`). Informe: `INFORME_INTEGRACION_QUICKBOOKS.md` | **Prueba manual por Telegram con Gemini, reportada por Roger (2026-12-10):** la consulta de pendientes funcionó y la auditoría registró `consulta_qbo` (20 pendientes, 5 mostradas). Con la consulta desactivada, el bot avisó «no disponible». La demo siguió funcionando y no hubo escrituras. Falta adjuntar las capturas al repositorio |
| **QuickBooks Online Sandbox — escrituras** | ⏳ Pendiente | El adaptador (`qbo.py`) sabe crear facturas y pagos para `MODO=real`, pero **no se ha probado** y las consultas no pueden usarlo | Decidir si se habilita, probar `requestid` (idempotencia) y la siembra |
| **SMTP (correo)** | ⏳ Pendiente de prueba real | Adaptador `correo_smtp.py`. Con `ENVIAR_CORREOS=0` los correos se guardan en `salida_correos/` | Cuenta de prueba, `ENVIAR_CORREOS=1` con `CORREO_PRUEBA`, y verificación de que todo va solo a esa dirección |
| **Supabase** | ⏳ Pendiente de prueba real | `supabase/esquema.sql`, `supabase/esquema_persistencia.sql` (este último es una propuesta) y el adaptador `supabase_repo.py` | Proyecto de Supabase, ejecutar los esquemas, decidir la gestión de la clave `service_role` y probar |
| **Audio (notas de voz)** | ⏳ Implementado, sin verificar | El bot recibe la nota de voz y la transcribe con Gemini (`agente.transcribir`). No hay prueba automatizada ni prueba real documentada | Enviar una nota de voz real y conservar la evidencia |
| **PDF** | 🧪 Verificado solo en local | Pruebas automatizadas con un modelo simulado: solo se aceptan PDF, hay un límite de tamaño, el PDF queda ligado al chat que lo envió, sobrevive a reinicios con SQLite, un PDF malicioso solo puede proponer guardarse y un PDF que dice «hoy vi a Toby» no fundamenta una factura | Lectura del PDF con Gemini real y recepción por Telegram, documentadas |
| **Persistencia SQLite** | ✅ Verificada en local | Pruebas automatizadas y `datos/estado.sqlite3` en la prueba por Telegram | — |
| **Evaluación de 96 casos** | ⏳ Preparada, pendiente de ejecución completa | Casos en `evals/casos_ampliados.json`. Evaluador con métricas A/B/C, trazas y reanudación (`evals/README_EVALUACION.md`). Estimación: ~310 llamadas | Autorización del equipo, decisión de Fabián sobre el indicador oficial y cuota disponible |

## Lo que no se debe afirmar

- Que las facturas se registran en QuickBooks: en la demo, no. Desde el bot solo se **consultan** las facturas del sandbox.
- Que las facturas del sandbox son de la clínica: son de la empresa de prueba de Intuit.
- Que se envían correos reales: con `ENVIAR_CORREOS=0` no sale ninguno.
- Que hay datos en Supabase: no se ha conectado.
- Que el agente fue evaluado con los 96 casos con Gemini real: solo con casos seleccionados.
- Que el audio o la lectura de PDF funcionan con Gemini real: no está documentado.

## Riesgos residuales

Están en [`SEGURIDAD_FINAL.md`](SEGURIDAD_FINAL.md) (R-4 a R-12). Las decisiones pendientes del equipo están en [`PENDIENTES_INTEGRACION.md`](PENDIENTES_INTEGRACION.md).
