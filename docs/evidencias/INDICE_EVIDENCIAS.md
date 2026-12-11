# Índice de evidencias — TrueBalance AI

Ninguna evidencia publicada contiene tokens, claves, URL de proyectos, URL firmadas, `chat_id` ni identificadores personales de Telegram. Se revisó el 2026-12-10 buscando los valores reales de `.env` en todos los archivos publicables y en el historial de git, sin mostrarlos.

**Tipos de validación:**
- **[A]** automatizada con *mocks*;
- **[M]** manual real;
- **[V]** verificación directa de solo lectura;
- **[U]** reportado por el usuario.

## 1. Validación funcional final con Supabase (2026-12-10)

| Id | Fecha | Descripción | Resultado esperado | Resultado obtenido | Tipo | Archivo de evidencia | Limitaciones |
|---|---|---|---|---|---|---|---|
| 10a | 2026-12-10 | Dueño de Toby desde Supabase | Laura Gómez | Laura Gómez | [M][U] | `capturas/10a_lectura_supabase.png` *(pendiente)* | Sin archivo en el repositorio |
| 10b | 2026-12-10 | Teléfono y caché de 30 s | 0101 → 0199 sin reiniciar | 0101 → 0199; restaurado | [M][U] · [V] | `integracion/f10i_bucket_privado_y_telefono_20261210.txt` (lectura antes de restaurar) · `capturas/10b_*.png` *(pendiente)* | La restauración se comprobó con una lectura posterior, documentada en el registro |
| 10c | 2026-12-10 | Factura desde la demostración, sin QuickBooks | USD 165 del 2026-11-20, pagada | 2026-001, USD 165, pagada | [M][U] · [A] | `capturas/10c_factura_demo.png` *(pendiente)* · `integracion/f10_pruebas_automatizadas_20261210.txt` | Respuesta observada, no registrada en archivo |
| 10d | 2026-12-10 | PDF guardado tras ✅ | 7 → 8, un documento nuevo, nada antes del ✅ | 7 → 8; id 8; auditoría de `a1a843a8` | [M][V] | `integracion/f10_sesion_real_20261210.txt` §1, §2 y §5 | — |
| 10e | 2026-12-10 | Reenvío del mismo PDF | Sin propuesta; «no se repite» | Sin propuesta; 8 y 8 | [M][V] · [U] | `integracion/f10_sesion_real_20261210.txt` §2, §3 y §5 | El código `documento_duplicado` solo se vio en la consola |
| 10f | 2026-12-10 | TXT y texto disfrazado de PDF | Ambos rechazados, sin escrituras | Ambos rechazados | [M][U] · [V] | `integracion/f10_sesion_real_20261210.txt` §5 (sin escrituras) · `capturas/10f_*.png` *(pendiente)* | El mensaje de rechazo no se conserva en archivo |
| 10g | 2026-12-10 | Persistencia tras reinicio | Tres informes de Toby | 11-06, 11-20 y 12-01 | [M][U] · [V] | `integracion/f10_sesion_real_20261210.txt` §4 y §5 · `capturas/10g_*.png` *(pendiente)* | La hora del reinicio es reportada |
| 10h | 2026-12-10 | Cuenta no autorizada | «Este asistente es privado.» | Igual | [M][U] · [A] | `capturas/10h_no_autorizado.png` *(pendiente)* | Solo confirmación del usuario. No queda en la auditoría SQLite por diseño; el aviso de consola incluye el ID numérico y no se publica |
| 10i | 2026-12-10 | Bucket privado sin autenticación | Ningún PDF entregado | 14 × HTTP 400 | [V] | `integracion/f10i_bucket_privado_y_telefono_20261210.txt` | No se probaron URL firmadas, por decisión de seguridad |
| SQL | 2026-12-10 | `verificar_seguridad.sql` | 33/33 | 33/33 | [M][U] | `capturas/sql_33_de_33.png` *(pendiente)* | Recortar la URL del proyecto en la captura |
| F10-A | 2026-12-10 | 10c–10h automatizadas | Todas pasan | Todas pasan | [A] | `integracion/f10_pruebas_automatizadas_20261210.txt` | Servicios y aprobaciones simulados |

## 2. Integraciones previas

| Id | Fecha | Descripción | Esperado | Obtenido | Tipo | Archivo de evidencia | Limitaciones |
|---|---|---|---|---|---|---|---|
| I-1 | 2026-12-09 | Gemini real, consulta de lectura | 9/9 comprobaciones | 9/9 | [M] | `integracion/i1_gemini-20261209-111252.md` y `.json` | Una sola consulta |
| EV-R | 2026-12-09 | Casos seleccionados con Gemini real | Según cada caso | N73 3/3 · N96 1/3 | [M] | `../../evals/resultados/resultados-20261209-*.csv`, `.md` y `.trazas.jsonl` | Muestra pequeña; modelo no determinista |
| EV-S | 2026-12-09 | Batería con modelo simulado | Casos simulables pasan | 91/91 | [A] | `evaluacion_simulada_fase_final.md` y `.txt` | No mide a Gemini |
| T-1 | 2026-12-09 | Telegram: rechazo y aprobación | ❌ no ejecuta; ✅ ejecuta una vez | Correcto | [M] · [V] | Auditoría local (no publicada); resumen en `../REGISTRO_PRUEBAS_FUNCIONALES.md` §2 | Capturas pendientes |
| Q-1 | 2026-12-10 | QuickBooks Sandbox, consultas por Telegram | Lectura; «no disponible» al desactivar | Correcto | [M][U] · [V] | `../INFORME_INTEGRACION_QUICKBOOKS.md` §16 | Capturas pendientes; recortar el realm |

## 3. Evidencias de desarrollo (fases anteriores)

| Archivo | Contenido | Tipo |
|---|---|---|
| `pytest_inicial.txt` | Suite sobre el código original | [A] |
| `pytest_pruebas_nuevas_antes_de_corregir.txt` | Pruebas nuevas que fallaban antes de corregir | [A] |
| `pytest_final.txt` · `pytest_fase_final.txt` | Suite tras las correcciones de cada fase | [A] |
| `demo_sin_servicios.txt` · `demo_10_escenarios.txt` | Demostración de 10 escenarios sin servicios | [A] |
| `evaluacion_simulada_*.md` y `.txt` | Evaluaciones con modelo simulado | [A] |
| `c3_antes_y_despues.txt` · `filtro_medico_falsos_positivos.txt` | Comprobaciones de hallazgos específicos | [A] |
| `sondeo_vulnerabilidades*.py` y `.txt` · `sondeo_llamadas_paralelas.py` | Sondeos locales de la auditoría | [A] |
| `cambios_codigo.diff` · `cambios_fase_final.diff` | Diferencias de código de fases anteriores | Registro |

> En los archivos `pytest_*.txt` las rutas locales se reemplazaron por `<proyecto>`, `<entorno-virtual>`, `<python>` y `<temp>`; el resto de la salida no cambió. No contienen secretos.

## 4. Capturas pendientes de incorporar

Ver [`capturas/README.md`](capturas/README.md). **No se fabrican capturas**: solo las aporta quien ejecutó la prueba.
