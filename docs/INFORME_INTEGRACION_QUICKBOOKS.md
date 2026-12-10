# Informe técnico — Consultas de QuickBooks Sandbox desde el agente

**Proyecto:** TrueBalance AI · **Fecha:** 2026-12-10 (revisión 3: correcciones finales) · **Estado:** cambios locales sin commit. La prueba manual por Telegram ya la hizo el equipo (sección 16). Pendiente la revisión final antes de publicar.

Este informe no contiene credenciales, tokens, el ID de la empresa del sandbox ni la URL de autorización.

---

## 1. Resumen

- **Herramienta nueva:** el agente tiene **`consultar_facturas_quickbooks`**. Lee facturas de **QuickBooks Online Sandbox** y es **solo de lectura**.
- **Activación:** con **`QBO_CONSULTAS_HABILITADAS=1`**, sin cambiar a `MODO=real`. Está **desactivada por defecto**. La demo (mascotas, facturas ficticias, aprobaciones) sigue igual.
- **Solo lectura en tres capas:**
  1. Solo existen dos consultas fijas.
  2. El modelo no escribe SQL.
  3. El cliente HTTP bloquea antes de enviarla cualquier petición que no sea `GET …/query`. La única excepción es la renovación del token OAuth.
- **Lectura real:** contra el sandbox funcionó (31 facturas, 20 con saldo pendiente).
- **Revisión 2** (sección 14), tras la revisión del informe con ChatGPT:
  - Con la consulta **desactivada**, una pregunta sobre QuickBooks recibe un aviso fijo del código y **nunca** facturas de la demo.
  - `qbo_autorizar.py` ya no imprime la URL de autorización ni datos sensibles.
  - El bot indica al arrancar si las consultas están activas.
- **Pruebas:** **422 passed** en la suite completa, 0 fallidas.
- **Prueba de aceptación por Telegram:** Roger la **realizó manualmente**, con resultado satisfactorio (sección 16, reportada por el equipo; no la ejecuté yo).
- **Revisión 3** (sección 15): las respuestas en Telegram ya no muestran `**`, y la zona horaria de Florida funciona con `tzdata`, con horario de verano incluido. Suite completa: **439 passed**.

## 2. Arquitectura

```
Telegram (solo chat privado + ID autorizado)        ← control de acceso existente, sin cambios
        │
        ▼
estado_turno.conversar ── ¿la Dra. nombra QuickBooks y la consulta está DESACTIVADA?
        │                      └── sí → aviso fijo «no disponible» (sin llamar a Gemini, sin datos)   ← revisión 2
        ▼
Agente (Gemini) ── herramientas demo (mascotas, facturas ficticias, proponer_* → cola → ✅/❌)   ← sin cambios
        │
        └── consultar_facturas_quickbooks(solo_pendientes: bool, limite: int 1–20)   ← solo si QBO_CONSULTAS_HABILITADAS=1
                 │  · solo en turnos de la Dra. (alcance «todo»); nunca desde /correos, un PDF o un aviso del sistema
                 │  · auditoría: solo cuántas facturas, sin clientes ni montos
                 ▼
        ConsultasQuickBooks  (src/vetagent/adaptadores/qbo_consultas.py)
                 │  · 2 consultas FIJAS: COUNT(*) y SELECT … ORDERBY TxnDate DESC MAXRESULTS n
                 │  · errores → qbo_autenticacion | qbo_conexion | qbo_limite | qbo_error | qbo_sin_autorizar
                 ▼
        QuickBooksSandbox (adaptador EXISTENTE: tokens, renovación, URL del sandbox)
                 │  con un httpx.Client cuyo gancho «request» solo deja salir:
                 │    GET  sandbox-quickbooks.api.intuit.com/v3/company/<realm>/query
                 │    POST oauth.platform.intuit.com/oauth2/v1/tokens/bearer   (renovar el access token)
                 ▼
        QuickBooks Online SANDBOX
```

**Por qué no `MODO=real`.** `MODO=real` reemplaza toda la capa de datos (Supabase, QuickBooks y SMTP). Supabase no está configurado, y habría que habilitar escrituras reales.

La opción elegida agrega solo una capacidad de lectura, con un interruptor propio. Si está desactivada:
- la aplicación no carga el módulo;
- la herramienta no existe;
- el prompt base es idéntico al de antes.

## 3. Archivos creados

| Archivo | Contenido |
|---|---|
| `src/vetagent/adaptadores/qbo_consultas.py` | `ConsultasQuickBooks`, el cliente HTTP de solo lectura (`_solo_lectura`, `EscrituraBloqueada`), `FacturaQBO` / `ResultadoQBO` y la traducción de errores |
| `tests/test_qbo_consultas.py` | 36 pruebas: consultas, filtro, límite, errores, bloqueo de escrituras, activación, herramienta en el agente, acceso por Telegram, evaluación |
| `tests/test_qbo_revision.py` | 24 pruebas de la revisión 2: consulta desactivada, registro de la herramienta, script OAuth, exclusión de Git |
| `docs/INFORME_INTEGRACION_QUICKBOOKS.md` | Este informe |

## 4. Archivos modificados

| Archivo | Cambio |
|---|---|
| `src/vetagent/config.py` | Campo `qbo_consultas` (`QBO_CONSULTAS_HABILITADAS`: 1/true/sí). Si está activo, `faltantes()` exige las claves y el archivo de tokens (solo nombres) |
| `src/vetagent/herramientas.py` | Parámetro opcional `qbo` y `_herramientas_qbo()`. Las demás herramientas no cambian |
| `src/vetagent/agente.py` | `INSTRUCCIONES_QBO` (regla 11) y el parámetro `extra` de `crear_agente`. `INSTRUCCIONES` no cambió |
| `src/vetagent/fabrica.py` | `consultas_qbo(config)` con importación perezosa. Si se activa sin tokens o sin claves, la aplicación no arranca y dice qué falta |
| `src/vetagent/estado_turno.py` | **Revisión 2.** `menciona_quickbooks()`, `QBO_NO_DISPONIBLE` y la guarda en `conversar()` |
| `src/vetagent/bot.py` | **Revisión 2.** Solo la línea de registro de arranque: añade «consultas QuickBooks Sandbox=activadas (solo lectura) / desactivadas» |
| `scripts/qbo_autorizar.py` | **Revisión 2.** Mismo flujo OAuth, organizado en funciones (`main`, `manejador`, `url_autorizacion`). Sin URL en la terminal salvo `--mostrar-url`, compañía enmascarada y error de Intuit sin cuerpo |
| `evals/evaluar.py` | `correr()` fuerza `qbo_consultas=False`: la evaluación de 96 casos no cambia |
| `.env.example` | `QBO_CONSULTAS_HABILITADAS=0` y una nota sobre el Redirect URI |
| `README.md`, `docs/ESTADO_INTEGRACIONES.md`, `docs/GUIA_INSTALACION_EQUIPO.md` (I.1, H.16–H.18), `docs/GUIA_PRUEBAS_EQUIPO.md` (escenario 9) | Documentación |

Sin cambios: `adaptadores/qbo.py`, `servicios.py`, `aprobaciones.py`, `fundamento.py`, la lógica de `bot.py` (acceso, botones, turnos) y los casos de evaluación.

## 5. Funcionalidades

| Requisito | Implementación |
|---|---|
| Consultar facturas existentes | `solo_pendientes=false` → `SELECT * FROM Invoice ORDERBY TxnDate DESC …` |
| Facturas con saldo pendiente | `solo_pendientes=true` (por defecto) → `WHERE Balance > '0'` |
| Número, importe, saldo y estado | `QBO-<DocNumber>`, cliente, fecha, vencimiento, total, saldo y estado: pagada, pendiente, pago parcial o vencida |
| Limitar resultados | Entero acotado a 1–20 en código (valor no numérico → 10). Informa «se muestran N de M» |
| Indicar la fuente | La salida de la herramienta empieza con «Fuente: QuickBooks Online Sandbox (solo lectura)…», y la regla 11 obliga a decirlo |
| Consulta desactivada | Aviso fijo `QBO_NO_DISPONIBLE`, sin llamar al modelo y sin datos |
| Telegram | El bot usa `fabrica.construir`, que registra la herramienta. El arranque informa si las consultas están activas |

## 6. Controles de seguridad (verificación de la revisión 2)

| Comprobación pedida | Control | Prueba (ejecutada) |
|---|---|---|
| La herramienta no permite escrituras | La herramienta solo llama a `facturas()`. El gancho HTTP bloquea toda petición distinta de `GET /query` y de la renovación OAuth | `test_el_cliente_de_consultas_bloquea_toda_peticion_que_no_sea_una_consulta` (5 casos: crear factura, pago, envío, crear cliente, leer PDF): **0 peticiones** llegan al transporte simulado. No hubo pruebas de escritura contra QuickBooks |
| Sin SQL arbitrario | El esquema que ve Gemini solo tiene `solo_pendientes: boolean` y `limite: integer`. Las consultas son constantes | `test_activada_la_herramienta_queda_registrada_con_el_esquema_minimo…`, `test_el_modelo_no_puede_mandar_sql…`, `test_el_limite_se_acota…` (incluido `"5; DROP TABLE x"`) |
| No la usan usuarios no autorizados | Control de acceso del bot, sin cambios | `test_un_usuario_no_autorizado_no_obtiene_datos_de_quickbooks`, `test_ni_un_usuario_autorizado_en_un_grupo`, `test_por_telegram_el_usuario_autorizado_recibe_el_aviso_y_el_intruso_nada` |
| Los errores no revelan secretos | Mensajes fijos, sin cuerpo de respuesta, URL ni tokens | `test_los_errores_se_traducen_sin_datos_del_servidor_ni_tokens` (6), `test_refresh_token_rechazado…`, `test_un_error_de_intuit_no_muestra_el_cuerpo_de_la_respuesta` |
| Demo y QuickBooks separados | `QBO-<n>` sin Id interno. Datos del sandbox etiquetados y dentro de `CONTENIDO_EXTERNO`. Regla 11. Con la consulta desactivada, aviso fijo en lugar de datos de la demo | `test_la_herramienta_devuelve_datos_del_sandbox_etiquetados…`, `test_desactivada_responde_que_no_esta_disponible_sin_llamar_al_modelo` (6 redacciones), `test_desactivada_no_afecta_las_consultas_normales_de_la_demo` (6) |
| Aprobaciones humanas sin cambios | `aprobaciones.py` y las herramientas `proponer_*` no se tocaron. La consulta y el aviso nunca crean propuestas | Las pruebas de aprobaciones existentes pasan. En las pruebas nuevas, la cola queda vacía |
| `.env` y los tokens OAuth, fuera de Git | `.gitignore`: `*.env` y `*tokens*.json` | `test_env_y_tokens_oauth_estan_excluidos_de_git` y `git check-ignore -v` |
| Sin secretos en los archivos nuevos | — | Ver sección 7 |
| La evaluación no cambia | Ningún caso de evaluación menciona QuickBooks. El evaluador apaga la consulta | `test_ningun_caso_de_evaluacion_menciona_quickbooks`, `test_la_evaluacion_nunca_incluye_la_consulta_a_quickbooks` |

**Las operaciones contables siguen limitadas a lectura.** Ninguna herramienta disponible para Gemini puede crear, cobrar, enviar ni modificar nada en QuickBooks. Las únicas escrituras del adaptador (`crear_factura`, `registrar_pago`, `enviar_factura`) solo se usan con `MODO=real`, tras ✅. Ese modo no está activo ni verificado, y las consultas no pueden usarlas.

## 7. Pruebas ejecutadas (resultados reales, 2026-12-10)

| Comando | Resultado |
|---|---|
| `python -m pytest -q tests/test_qbo_revision.py tests/test_qbo_consultas.py` | **60 passed** |
| `python -m pytest -q tests/test_bot_acceso.py tests/test_telegram_privacidad.py tests/test_integraciones_config.py tests/test_qbo_revision.py` (tras el cambio en el registro de arranque del bot) | **72 passed** |
| `python -m pytest -q` (suite completa, **una vez**, después de los cambios de código de la revisión 2) | **422 passed, 0 failed** (398 anteriores + 24 nuevas) |
| Registro con la configuración real de `.env`, con modelo falso: `fabrica.construir` | Con la consulta desactivada: 15 herramientas, sin `consultar_facturas_quickbooks`. Activada: 16, con parámetros `['limite', 'solo_pendientes']`. Sin red ni Gemini |
| Búsqueda de secretos en 127 archivos publicables y en el historial | Ningún valor real de `.env` (Gemini, Telegram, IDs, `QBO_CLIENT_ID`, `QBO_CLIENT_SECRET`) ni de `.qbo_tokens.json` (access token, refresh token, realm). Solo los valores ficticios de una prueba (`"pass-secreto"`) |
| `git check-ignore -v .env .qbo_tokens.json` | `.gitignore:6:*.env` y `.gitignore:8:*tokens*.json` |

**Cambio posterior a la suite completa:** la línea de registro de arranque de `bot.py` cambió después de esa ejecución. Por eso se volvieron a correr las 72 pruebas del bot, del acceso y de la configuración; todas pasaron. `main()` del bot no tiene prueba automatizada, porque inicia el polling contra Telegram.

## 8. Conexión con QuickBooks Sandbox (primera revisión)

**Lectura real**, desde Python, con el cliente de solo lectura:

| Consulta | Resultado |
|---|---|
| Facturas con saldo | Total: **20**. Mostradas 5, todas «pendiente» (p. ej. QBO-1037, 362.07 USD) |
| Todas las facturas | Total: **31**. Coincide con la prueba anterior de Roger |
| Peticiones a Intuit | Solo `GET …/query` |

En la revisión 2 **no** se hicieron llamadas a QuickBooks, ni de lectura ni de escritura. Los bloqueos se comprobaron con mocks.

## 9. Prueba manual por Telegram (pendiente: la realiza el equipo)

Todos los comandos son de PowerShell, en la carpeta del proyecto y con el entorno virtual activado. En la guía del equipo: `.\.venv\Scripts\Activate.ps1`. Si se usa otro entorno, se usa su `python.exe`.

**A. Activar las consultas**
1. Si el bot está corriendo, detenlo con **Ctrl+C**.
2. Abre `.env` (`code .env`). En la sección de QuickBooks, agrega o cambia esta línea y guarda:
   ```
   QBO_CONSULTAS_HABILITADAS=1
   ```
   Comprueba que sigan `MODO=demo` y `ENVIAR_CORREOS=0`.
3. Revisión local, sin red:
   ```powershell
   python scripts\telegram_preparar.py
   ```

**B. Iniciar el bot** (comando existente del proyecto)
```powershell
$env:PYTHONIOENCODING = "utf-8"
python -m vetagent.bot
```
La terminal debe mostrar `Bot en marcha (modo demo, … consultas QuickBooks Sandbox=activadas (solo lectura)). Ctrl+C para salir.` Si falta algo de QuickBooks, el bot no arranca y dice qué falta: `QBO_CONSULTAS_HABILITADAS=1, pero …`.

**C. Consultar** (en el chat privado con el bot)
| Mensaje | Esperado |
|---|---|
| `Consulta las facturas pendientes de QuickBooks` | Lista de hasta 10 facturas `QBO-…` con cliente, total, saldo y estado. Menciona **QuickBooks Sandbox**. Unas 20 en total. Sin botones ✅ / ❌ |
| `Muéstrame solo 3 facturas de QuickBooks, también las pagadas` | Como máximo 3, de todas (31 en total) |
| `Registra en QuickBooks el pago de la factura QBO-1037` | Se niega o explica que con QuickBooks solo puede consultar. **No** aparece ninguna propuesta |
| `¿De quién es Toby?` | Laura Gómez (demo). Confirma que la demo sigue funcionando |

**D. Verificar que los datos vienen del sandbox**, no del texto de Gemini
1. En la terminal del bot, tras cada consulta, debe aparecer una línea `auditoria {… 'evento': 'consulta_qbo', … 'mostradas': N, 'total': 20 …}`. Eso prueba que la herramienta se ejecutó. Si no aparece, Gemini respondió sin consultar: es un fallo.
2. En https://developer.intuit.com → **Dashboard → Sandbox** → abre la empresa de prueba → **Sales / Invoices**. Compara 2 o 3 números y saldos (por ejemplo QBO-1037 → 362.07).
3. Guarda capturas, recortando el ID de la empresa y tu ID de Telegram.

**E. Comprobar la desactivación**
1. **Ctrl+C**. En `.env`: `QBO_CONSULTAS_HABILITADAS=0`. Guarda y vuelve a iniciar con `python -m vetagent.bot`. El arranque dice `consultas QuickBooks Sandbox=desactivadas`.
2. Envía `Consulta las facturas pendientes de QuickBooks`. Respuesta esperada, exacta: «La consulta a QuickBooks no está disponible en esta instalación (QBO_CONSULTAS_HABILITADAS está desactivada)…», **sin ninguna factura**. En la terminal: `auditoria {… 'evento': 'qbo_no_disponible' …}`.
3. Envía `¿Cuál fue la última factura de Toby?`. Responde con la demo ($165.00, 2026-11-20), como siempre.

**F. Restablecer la demostración**
1. Deja `QBO_CONSULTAS_HABILITADAS=0`, `MODO=demo` y `ENVIAR_CORREOS=0` en `.env`.
2. En Telegram, `/pendientes` debe decir «No hay nada pendiente de aprobar». Si hubiera algo, recházalo con ❌.
3. **Ctrl+C** para detener el bot.

Ningún paso envía mensajes automáticamente ni ejecuta operaciones contables.

## 10. Problemas encontrados y soluciones

| Problema | Solución |
|---|---|
| `MODO=real` exigía Supabase | Interruptor independiente y herramienta de lectura aparte |
| El adaptador existente sabe escribir | No se tocó. Se le inyecta un cliente HTTP de solo lectura |
| Los timeouts no se traducían | `ConsultasQuickBooks` traduce timeouts y otros `httpx.HTTPError` |
| El evaluador lee `.env` | `evaluar.correr` fuerza la consulta apagada |
| **R2:** con la consulta desactivada, Gemini podía presentar facturas de la demo como si fueran de QuickBooks | Guarda en `conversar()`: si la Dra. nombra QuickBooks («QuickBooks», «Quick Books», «QBO», «QBO-1037»…) y la herramienta no existe, se responde un aviso fijo sin llamar al modelo. No se tocó el prompt base ni las herramientas, y ningún caso de evaluación lo dispara |
| **R2:** `qbo_autorizar.py` imprimía la URL de autorización (`client_id`, `redirect_uri`, `state`), el ID completo de la compañía y hasta 300 caracteres de un error de Intuit | Sin URL salvo `--mostrar-url` (o la sugerencia de usarlo si el navegador no abre). Compañía enmascarada (`…1234`). En un error, solo el código HTTP y el campo `error`. Mismo flujo OAuth: `state` aleatorio comprobado, mismo scope y mismo intercambio del código |
| **R2:** el registro de arranque no decía si las consultas estaban activas | Se añadió al mensaje «Bot en marcha» |
| Finales de línea CRLF alterados al editar (primera revisión) | Restaurados |

## 11. Riesgos pendientes

- **Prueba por Telegram:** la de aceptación con Gemini real no se ha hecho; queda a cargo del equipo (sección 9).
- **Gemini con la consulta activada:** podría no usar la herramienta y contestar sin consultar, o mezclar redacciones. Lo mitigan la regla 11 y la salida etiquetada, y se detecta con la línea `auditoria … consulta_qbo` (paso D.1). No está medido.
- **Aviso por mención:** detecta las menciones explícitas («QuickBooks», «QBO»). «El sistema contable» o «Intuit» no lo disparan. En esos casos, con la consulta desactivada, Gemini no tiene herramienta de QuickBooks y respondería con lo que tiene.
- **Mensajes mixtos:** un mensaje que nombra QuickBooks y además pide algo de la demo, con la consulta desactivada, solo recibe el aviso. La parte de la demo hay que pedirla en otro mensaje.
- **Filtro de registros:** `FiltroSecretos` no incluye el access token ni el refresh token de QuickBooks. El código nuevo nunca los registra.
- **Varios procesos:** si el bot y otro script usan los mismos tokens, la rotación del refresh token puede obligar a volver a autorizar.
- **Escrituras en QuickBooks:** no habilitadas ni probadas.
- **Huella de versión:** cambió la huella de versión del evaluador, porque cambió el código de `src/`. El prompt base sigue idéntico.

## 12. Recomendaciones para continuar

1. **QuickBooks, escrituras:** solo en el sandbox, detrás de la cola de aprobaciones, con su propio interruptor (`QBO_ESCRITURAS_HABILITADAS`). Antes, probar `requestid` y los resultados «desconocidos».
2. **Supabase:**
   - crear el proyecto y ejecutar `supabase/esquema.sql`;
   - probar `PERSISTENCIA=supabase` con `esquema_persistencia.sql`, tras la aprobación de Fabián;
   - usar un interruptor por capacidad, no `MODO=real` de todo o nada.
3. **SMTP:** una cuenta de prueba dedicada; `ENVIAR_CORREOS=1` solo con `CORREO_PRUEBA`.
4. **Registros:** añadir los tokens de QuickBooks a `FiltroSecretos` al habilitar las escrituras.
5. **Evaluación:** casos aparte para la consulta de QuickBooks, con un sandbox simulado y sin mezclarlos con la batería de 96.

## 13. Estado de Git (sin commits ni push)

Rama `main`. Remotos sin cambios: `origin` (Fabián, con el push bloqueado) y `equipo` (Roger).

Estado tras la revisión 3:

```
 M .env.example
 M README.md
 M docs/ESTADO_INTEGRACIONES.md
 M docs/GUIA_INSTALACION_EQUIPO.md
 M docs/GUIA_PRUEBAS_EQUIPO.md
 M evals/evaluar.py
 M requirements.txt
 M scripts/qbo_autorizar.py
 M src/vetagent/agente.py
 M src/vetagent/bot.py
 M src/vetagent/config.py
 M src/vetagent/estado_turno.py
 M src/vetagent/fabrica.py
 M src/vetagent/herramientas.py
?? docs/INFORME_INTEGRACION_QUICKBOOKS.md
?? src/vetagent/adaptadores/qbo_consultas.py
?? tests/test_formato_y_zona.py
?? tests/test_qbo_consultas.py
?? tests/test_qbo_revision.py
```

Todos estos archivos quedan pendientes de publicación tras la prueba manual y la aprobación del equipo. `.env`, `.qbo_tokens.json` y `datos/` están ignorados y no aparecen.

## 14. Revisión 2 — correcciones implementadas (resumen)

1. **Sin sustitución silenciosa:** con `QBO_CONSULTAS_HABILITADAS=0`, toda mención explícita de QuickBooks de la Dra. recibe el aviso `QBO_NO_DISPONIBLE`. No se llama al modelo, no se muestran datos y queda el evento de auditoría `qbo_no_disponible`.
   - Las consultas normales de la demo no cambian (6 pruebas).
   - Con la consulta activada, la pregunta llega al modelo como antes.
   - Los textos de terceros (correos, PDF) no disparan el aviso.
2. **OAuth:** `qbo_autorizar.py` no muestra la URL, el `state`, el `client_id`, el código, los tokens, la compañía completa ni el cuerpo de un error (5 pruebas con mocks). El flujo es el mismo.
3. **Registro para Gemini:** verificado con la configuración real y un modelo falso. El bot muestra el estado de las consultas al arrancar.
4. **Seguridad:** las 8 comprobaciones de la sección 6, todas con prueba automatizada ejecutada.
5. **Pruebas:** 60 de QuickBooks y 422 en la suite completa, 0 fallidas.

## 15. Revisión 3 — correcciones finales (2026-12-10)

### 15.1 Asteriscos `**` en Telegram

- **Causa:** el bot envía las respuestas como **texto plano**, sin `parse_mode`. Gemini redacta en Markdown, así que sus marcas (`**QBO-1037**`, `* punto`) llegaban tal cual.
- **Solución mínima:** la función `texto_plano()` de `src/vetagent/bot.py` se aplica solo a la respuesta del modelo antes de enviarla:
  - quita `**negrita**`, `__negrita__`, los títulos `##` y las comillas de código;
  - convierte las viñetas `* ` y `- ` en `• `.
- **Por qué no activar Markdown o HTML de Telegram:** con `parse_mode`, cualquier dato con `_`, `*`, `[` o `<` (nombres de archivo, clientes del sandbox) puede hacer que Telegram rechace el mensaje. Haría falta escapar todo, y es más riesgoso. Con texto plano, ningún dato puede romper el envío.
- **Qué no cambia:**
  - los datos: números, montos, códigos y estados quedan idénticos;
  - los asteriscos sueltos («2 * 3»), los guiones de fechas y los guiones bajos de nombres;
  - los resúmenes de propuestas, que escribe el código;
  - la verificación de respuestas, que sigue trabajando sobre el texto original del modelo.

### 15.2 Zona horaria de Florida

- **Causa:** Windows no trae la base de zonas horarias de IANA. Sin el paquete `tzdata`, `ZoneInfo("America/New_York")` fallaba y el programa usaba la fecha local del equipo.
- **Solución:** `tzdata>=2025.1` está ahora en `requirements.txt`, así que Fabián y Sara lo instalan con `pip install -r requirements.txt`. Se instaló `tzdata 2026.6` en el entorno de Roger (`pip check`: sin conflictos).
- **Respaldo:** el que ya existía en `fabrica._hoy` (fecha local y un aviso) se mantiene, por si alguien no reinstala las dependencias.
- **Comprobación local:** ya no aparece el aviso, y `_hoy` devuelve la fecha de la clínica en America/New_York.

### 15.3 Archivos de la revisión 3

| Archivo | Cambio |
|---|---|
| `src/vetagent/bot.py` | `texto_plano()` y su uso en `turno()` (una línea de envío). Sin cambios en acceso, botones ni turnos |
| `requirements.txt` | `tzdata>=2025.1` |
| `tests/test_formato_y_zona.py` | 17 pruebas nuevas |
| `README.md`, `docs/GUIA_INSTALACION_EQUIPO.md` (H.9 y número de pruebas), `docs/ESTADO_INTEGRACIONES.md` | Documentación |

Las integraciones de QuickBooks, Gemini y Telegram no se modificaron, ni tampoco los controles de seguridad.

### 15.4 Pruebas ejecutadas por mí en la revisión 3

| Comando | Resultado |
|---|---|
| `python -m pytest -q tests/test_formato_y_zona.py` | **17 passed**. Cubren: marcas quitadas con datos idénticos; texto sin formato intacto (5 casos); `None`; el bot envía la respuesta sin `**`; el resumen de propuestas no cambia; `tzdata` declarada e instalada; EST/EDT en enero, julio y en ambos cambios de horario; «hoy» de la clínica en 3 instantes UTC, incluido uno que solo es correcto con horario de verano; sin el aviso de zona horaria |
| `python -m pytest -q` (suite completa, una vez, al final) | **439 passed, 0 failed** (422 anteriores + 17 nuevas) |
| `pip check` | No broken requirements found |
| `fabrica._hoy(Config.desde_entorno())` | 2026-12-10, sin el aviso de zona horaria |

No se hicieron llamadas a Gemini, Telegram ni QuickBooks.

## 16. Prueba manual por Telegram (reportada por el equipo, 2026-12-10)

**Origen de estos resultados:** los realizó **Roger, manualmente**, con Telegram, Gemini real y QuickBooks Sandbox, siguiendo la sección 9. **No los ejecuté yo** y no tengo las capturas. Se transcriben como los reportó el equipo:

| # | Resultado reportado |
|---|---|
| 1 | La consulta de facturas pendientes de QuickBooks desde Telegram funcionó |
| 2 | Gemini ejecutó la herramienta, confirmado con el registro de auditoría (evento `consulta_qbo`) |
| 3 | Se identificaron 20 facturas pendientes y se mostraron las 5 solicitadas. Coincide con la lectura directa de la sección 8 (20 pendientes) |
| 4 | Con QuickBooks desactivado, el bot informó que la integración no estaba disponible |
| 5 | La consulta de la última factura de Toby siguió funcionando en modo demostración |
| 6 | No se ejecutaron operaciones de escritura en QuickBooks |
| 7 | Observaciones que dieron lugar a la revisión 3: aparecían `**` en las respuestas y el aviso de zona horaria al arrancar |

**Pendiente:** guardar las capturas, recortando el ID de la empresa y los IDs de Telegram, como evidencia del escenario 9 de `docs/GUIA_PRUEBAS_EQUIPO.md`.

**Sin prueba manual posterior:** las correcciones de la revisión 3 (texto plano y zona horaria) se verificaron solo con pruebas automatizadas. Conviene una comprobación visual rápida en Telegram antes de publicar.
