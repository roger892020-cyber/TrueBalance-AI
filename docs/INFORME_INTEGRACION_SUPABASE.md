# Informe de integración con Supabase — TrueBalance AI

Fecha: 2026-12-10 · Equipo: Fabián Alarcón, Sara Flórez Hurtado, Roger Steven Ramírez R.

Leyenda de estados, usada en todo el informe:
- ✅ **Implementado**: el código existe.
- 🧪 **Probado con mocks**: verificado con un Supabase falso, sin red.
- 🌐 **Probado contra Supabase real**: verificado contra un proyecto real.
- ⏳ **Pendiente de validación**: falta la prueba real.

**En esta fase no hay nada en el estado 🌐**: no se hizo ninguna conexión ni escritura remota.

> **Actualización (2026-12-10, revisión previa a aplicar el SQL).** Ya existe el proyecto `truebalance-ai-dev`. Sus opciones: Norte de Virginia; Data API habilitada; **concesión automática de permisos a tablas nuevas desactivada**; RLS automático habilitado.
>
> Todavía no se ha ejecutado ningún SQL ni se han configurado las credenciales en `.env`. Una revisión externa (ChatGPT) detectó que, con esa opción desactivada, las tablas nacerían **sin permisos para `service_role`**, y el bot recibiría `42501: permission denied`.
>
> Corrección:
> - La migración 001 concede ahora a `service_role` **exactamente** los permisos que usa el código: tablas, secuencias y esquema. Ver la sección 9.1.
> - Se añadió la consulta de solo lectura `supabase/verificar_seguridad.sql`.
> - El mensaje de error ante un 42501 explica qué falta.
> - `esquema.sql` define el bucket con los mismos límites que la migración.
> - 7 pruebas nuevas.

---

## 1. Resumen

Se añadió `MODO=supabase`, un modo **híbrido**:

| Dato | Dónde vive en `MODO=supabase` |
|---|---|
| Dueños, mascotas | Tablas `duenos`, `mascotas` de Supabase (solo lectura desde el bot) |
| Documentos PDF | Bucket **privado** `documentos` + tabla `documentos` |
| Correos de clientes | Tabla `correos` (cambiar el estado requiere aprobación) |
| Facturas y pagos | Contabilidad de **demostración** en memoria; **nunca QuickBooks** |
| Correos salientes | Carpeta `salida_correos/`; **nunca SMTP** |
| Propuestas y auditoría | SQLite (recomendado) o Supabase (`PERSISTENCIA=supabase`) |

El modo `demo` sigue igual y es el predeterminado. El modo `real` no se activó ni se modificó.

Resultados:
- **481 pruebas pasaron** en la suite completa: 439 anteriores y **42 nuevas** de Supabase con mocks.
- La revisión de permisos añadió **7 pruebas**. Se ejecutaron todas las pruebas relacionadas (333 passed); la suite completa no se repitió. Ver la sección 10.
- Proyecto `truebalance-ai-dev` creado, sin SQL aplicado y sin credenciales en `.env`.

## 2. Estado inicial

Al empezar la fase ya existían:
- `supabase/esquema.sql`, con las 4 tablas, el bucket y RLS;
- `supabase/esquema_persistencia.sql`;
- el adaptador `supabase_repo.py` (`MascotasSupabase`, `DocumentosSupabase`, `BuzonSupabase`, `AlmacenSupabase`);
- `sembrar.py`, que escribía a la vez en QuickBooks y en Supabase.

Supabase solo se usaba con `MODO=real`, junto con escrituras en QuickBooks y SMTP, y nunca se había probado.

Problemas detectados:
1. **Sin validación de la clave.** Con una clave pública (anon o publishable), RLS devuelve tablas vacías sin error. El bot habría respondido «no encuentro a Toby» sin explicar la causa.
2. **Sin validación de los PDF.** Se subía lo que llegara, sin revisar la cabecera ni el tamaño, y podía sobrescribir archivos.
3. **Claves contables vacías.** Los dueños sin `qbo_customer_id` compartían la clave `""`, de modo que podían ver facturas ajenas.
4. **Ningún modo usaba solo Supabase.** Probarlo obligaba a escribir en QuickBooks.
5. **`sembrar.py` siempre tocaba QuickBooks.**
6. **Sin índices en las claves foráneas** ni revocación explícita a `anon` y `authenticated`.
7. **Un `MODO` mal escrito caía en silencio en `demo`.**

## 3. Arquitectura propuesta e implementada

```
Telegram ─► bot.py (lista de usuarios autorizados) ─► agente Gemini ─► herramientas fijas
                                                                    │
                                    Servicios ◄─────────────────────┘
          ┌──────────────┬──────────────┼───────────────┬───────────────┐
   MascotasSupabase  DocumentosSupabase  BuzonSupabase  Contabilidad    Cartero
   (lee, caché 30 s) (Storage privado)   (correos)      EnMemoria(demo) Archivo
          └──────────────┴──────────────┘
                 cliente supabase-py con la clave de servidor (solo en el proceso del bot)
```

Decisiones:
- **Modo híbrido** (`fabrica.servicios_supabase`). Persiste lo administrativo sin tocar QuickBooks ni SMTP, que no forman parte de esta fase.
- **Comprobación de identidad** (`fabrica.verificar_identidad`). La contabilidad de demostración asocia facturas a los ids 1–6, así que al arrancar se comprueba que esos ids de Supabase son las mismas personas (nombre, apellido y correo) que en la demostración. Si no coinciden, el bot **no arranca**. Así se evita mostrar las facturas de «Laura Gómez» a otra persona: **los datos de demo y de Supabase no se mezclan**. Los ids nuevos (7 en adelante) no tienen facturas.
- **Caché de 30 s** para dueños y mascotas. Reduce las consultas y aun así refleja en medio minuto los cambios hechos en el portal.
- **Arranque seguro**: si faltan variables, la clave es pública, el `MODO` no existe o la tabla `duenos` no se puede leer, el bot se detiene antes de conectar con Telegram, y el mensaje no incluye valores.

## 4. Componentes reutilizados

- `Servicios`, `Cola` de aprobaciones, `_escritura` (clasifica errores: `ErrorNegocio` y `ResultadoDesconocido`), herramientas del agente y `estado_turno`: **sin cambios**.
- Adaptadores existentes `MascotasSupabase`, `DocumentosSupabase`, `BuzonSupabase` y `AlmacenSupabase`: ampliados, sin cambiar su interfaz.
- `ContabilidadEnMemoria` y `CarteroArchivo` de la demostración.
- `semilla.py` como única fuente de los datos ficticios.
- El filtro de registros que oculta secretos, y el control de usuarios autorizados de Telegram.

## 5. Archivos modificados

| Archivo | Cambio |
|---|---|
| `src/vetagent/adaptadores/supabase_repo.py` | `ErrorSupabase`; `validar_credenciales` (https, rechazo de claves públicas); validación de PDF (cabecera `%PDF-`, 10 MB, tipo y fecha); sin duplicados ni sobrescritura (`upsert=false`); lectura restringida a la carpeta de la mascota; claves contables nunca vacías; caché con TTL |
| `src/vetagent/config.py` | `MODOS = ("demo", "supabase", "real")`; `faltantes()` exige URL y clave en `MODO=supabase` y avisa de un modo inválido |
| `src/vetagent/fabrica.py` | `servicios_supabase`, `verificar_identidad`; un modo inválido detiene el arranque; `PERSISTENCIA=supabase` valida la clave |
| `scripts/sembrar.py` | Opción `--solo-supabase` (no toca QuickBooks), idempotente; sin la opción, el comportamiento es el original |
| `.env.example` | Explicación de `MODO=supabase` y de qué clave usar (sin valores) |
| `supabase/esquema.sql` | Bucket con `file_size_limit` de 10 MB y solo `application/pdf` (coherente con la migración); aviso de que no concede permisos |
| `supabase/esquema_persistencia.sql` | Comentario: si se ejecuta después de 001, repetir 001 |
| `supabase/migraciones/001_seguridad_e_indices.sql` | (revisión) Permisos explícitos y mínimos para `service_role`, revocación a `anon`, `authenticated` y `service_role` antes de conceder, `usage` en el esquema y las secuencias |
| `src/vetagent/adaptadores/supabase_repo.py`, `src/vetagent/fabrica.py`, `scripts/supabase_verificar.py` | (revisión) `permiso_denegado()` y `AYUDA_PERMISOS`: un 42501 se explica como «ejecuta la migración 001», sin mostrar el texto del error ni secretos |
| `tests/supabase_falso.py` | (revisión) `denegar`: simula tablas sin permisos (error con código 42501) |
| `README.md`, `docs/ESTADO_INTEGRACIONES.md`, `docs/GUIA_INSTALACION_EQUIPO.md` (I.2, H.19–H.22), `docs/GUIA_PRUEBAS_EQUIPO.md` (escenario 10) | Documentación |

## 6. Archivos nuevos

| Archivo | Para qué |
|---|---|
| `supabase/migraciones/001_seguridad_e_indices.sql` | Índices, restricciones, revocación de permisos y bucket solo PDF de 10 MB. Idempotente y no destructiva |
| `supabase/verificar_seguridad.sql` | Consulta de **solo lectura** para el SQL Editor: una fila ✅ / ❌ por comprobación (sección 9.2) |
| `scripts/supabase_verificar.py` | Diagnóstico. Sin opciones, revisa la configuración local; con `--conectar`, hace solo `SELECT` sobre tablas y bucket y comprueba la identidad. Nunca muestra valores |
| `tests/supabase_falso.py` | Cliente falso de Supabase (tablas, Storage, fallos simulados y registro de operaciones) |
| `tests/test_supabase.py` | 42 pruebas |
| `docs/INFORME_INTEGRACION_SUPABASE.md` | Este informe |

## 7. Esquema de la base de datos

**Tablas** (`supabase/esquema.sql`):

| Tabla | PK | FK | Restricciones |
|---|---|---|---|
| `duenos` | `id bigint` | — | `nombre`, `apellido` y `email` no nulos; `email` y `qbo_customer_id` únicos; formato de correo (migración 001) |
| `mascotas` | `id bigint` | `dueno_id → duenos(id)` | `nombre` y `especie` no nulos; nombre no vacío (001); `alias text[]` |
| `documentos` | `id bigserial` | `mascota_id → mascotas(id)` | `tipo` ∈ {informe_medico, factura}; `ruta` y `archivo` únicos; formato de `archivo` y archivo dentro de la carpeta de su mascota (001) |
| `correos` | `id bigint` | — | `estado` ∈ {nuevo, urgente, respondido, descartado} |
| `propuestas`, `auditoria` | `id text` con patrón hexadecimal / `n bigserial` | — | Solo con `PERSISTENCIA=supabase` (`esquema_persistencia.sql`) |

**Índices** (001): `mascotas(dueno_id)`, `documentos(mascota_id)`, `correos(estado)`.

**Reproducibilidad:**
- `esquema.sql` **no concede permisos**: en este proyecto sin concesión automática, la migración 001 es obligatoria.
- Todos los scripts usan `if not exists` y `on conflict do nothing`, y comprueban si una restricción ya existe antes de crearla.
- Las restricciones nuevas se crean como `NOT VALID`, así que no fallan con datos previos y sí se aplican a los nuevos.
- **No hay `DROP`, `DELETE` ni `TRUNCATE`**; lo verifica una prueba automática.

## 8. Configuración de Storage

- Bucket `documentos`: **privado** (`public = false`), límite de **10 MB** (10485760 bytes) y solo `application/pdf`. `esquema.sql` lo crea así y la migración 001 lo fuerza aunque ya existiera. Coincide con `PDF_MAX_MB=10` del código; lo comprueba una prueba.
- Ruta de cada archivo: `mascota-<id>/<tipo>/<AAAA-MM-DD>-<sufijo>.pdf`, sin tildes ni datos personales en el nombre.
- La aplicación también valida la cabecera `%PDF-`, el tamaño y el patrón de la clave antes de subir o leer.
- Se sube con `upsert=false`: nunca sobrescribe.
- La descarga se hace con la clave de servidor; no se generan URL públicas ni firmadas.
- `supabase_verificar.py --conectar` avisa si el bucket es público o no restringe el tipo de archivo.

## 9. Controles de seguridad

| Control | Cómo se cumple | Estado |
|---|---|---|
| No exponer credenciales | Solo en `.env` (ignorado por git); los mensajes de error y el diagnóstico muestran nombres y tipo de clave, nunca valores; filtro de registros | ✅ 🧪 |
| Clave privilegiada solo en el servidor | **Justificación:** el bot no tiene usuarios con sesión de Supabase (Auth), así que con RLS sin políticas la única forma de leer es la clave de servidor. Queda en el proceso del bot; nunca llega al modelo (las herramientas no la reciben), a Telegram ni a un cliente | ✅ 🧪 |
| Mínimo privilegio | RLS activado sin políticas y `revoke all` a `anon` y `authenticated` en tablas y secuencias: una clave pública filtrada no lee nada. Se rechazan claves públicas para que el error sea visible | ✅ 🧪 · ⏳ en el portal real |
| Bucket privado | `public=false`, con verificación de solo lectura | ✅ 🧪 · ⏳ |
| Gemini no ejecuta SQL | El agente tiene las mismas herramientas fijas que en demo (prueba: mismos nombres y ningún argumento tipo SQL); las consultas se construyen en el adaptador con el *query builder* | ✅ 🧪 |
| Escrituras solo con aprobación humana | Guardar PDF y cambiar el estado de un correo pasan por la `Cola` (✅ / ❌); dueños y mascotas son solo lectura | ✅ 🧪 |
| Usuarios autorizados de Telegram | Sin cambios; prueba: un usuario no autorizado provoca **cero** lecturas en Supabase | ✅ 🧪 |
| Sin mezclar demo y Supabase | Comprobación de identidad al arrancar; claves contables nunca vacías | ✅ 🧪 |
| Configuración incompleta no opera | `faltantes()` y `SystemExit` antes de conectar | ✅ 🧪 |
| Resultado incierto no se repite | Un fallo de Storage se marca como «desconocido» y no se reintenta | ✅ 🧪 |

### 9.1 Permisos de la base (revisión para un proyecto sin concesión automática)

**Operaciones que hace el código**, extraídas de `supabase_repo.py`, `persistencia.py`, `sembrar.py` y `supabase_verificar.py`. Una prueba las vuelve a extraer y las compara con la migración:

| Tabla | Operaciones en el código | Permisos para `service_role` | Motivo |
|---|---|---|---|
| `duenos` | `select` (bot y verificación); `upsert` (sembrar) | SELECT, INSERT, UPDATE | Un upsert es `INSERT … ON CONFLICT DO UPDATE` |
| `mascotas` | `select` con su dueño; `upsert` (sembrar) | SELECT, INSERT, UPDATE | Igual |
| `documentos` | `select`; `insert` (PDF aprobado, sembrar) | SELECT, INSERT | Nunca se edita ni se borra |
| `correos` | `select`; `update` del estado (tras aprobación); `upsert` (sembrar) | SELECT, INSERT, UPDATE | — |
| `propuestas` | `select`, `insert`, `update` | SELECT, INSERT, UPDATE | Solo `PERSISTENCIA=supabase` (hoy no existe) |
| `auditoria` | `select`, `insert` | SELECT, INSERT | Solo añadir |
| `documentos_id_seq`, `auditoria_n_seq` | `nextval` al insertar | USAGE | Generar el id |
| esquema `public` | — | USAGE | Acceder a las tablas |

- SELECT acompaña a INSERT y UPDATE porque supabase-py pide la fila escrita de vuelta (`return=representation`).
- **Nadie recibe DELETE, TRUNCATE, REFERENCES ni TRIGGER.**
- `anon` y `authenticated` no reciben **nada**, ni en las tablas ni en las secuencias.
- No se crean políticas RLS. `service_role` tiene el atributo `BYPASSRLS` de Supabase, así que RLS no lo bloquea y no necesita políticas.
- **Revocar y conceder en el mismo bloque:** la migración hace `revoke all` a los tres roles y después `grant` dentro de un único bloque `do $$`, que es atómico. Así el resultado final es siempre exactamente esta tabla, aunque el proyecto hubiera concedido otros permisos antes. Repetirla no cambia nada.
- **Si se deja de sembrar más adelante,** se podría quitar `INSERT` y `UPDATE` de `duenos` y `mascotas`. Hoy hacen falta para `sembrar.py --solo-supabase`, que usa la misma clave.
- **Storage:** sus tablas internas (`storage.*`) las administra Supabase, y la opción de concesión automática solo afecta a tablas nuevas de `public`. La clave de servidor no está sujeta a RLS en Storage, y sin políticas en `storage.objects` las claves públicas no leen ni suben archivos.

**Compatibilidad de las claves `sb_secret_…`** (revisado en el código de la biblioteca; ⏳ falta confirmarlo contra el proyecto real):
- supabase-py 2.24 no exige que la clave tenga formato JWT; solo valida la URL.
- Manda la clave en las cabeceras `apikey` y `Authorization: Bearer`. Una prueba lo comprueba sin conectarse.
- Según la documentación de Supabase, el API Gateway acepta la clave secreta en esas cabeceras y la cambia por un JWT de corta duración con rol `service_role`. Por eso los permisos se conceden a `service_role`.
- La clave secreta de servidor no debe usarse desde un navegador; aquí solo la usa el proceso del bot.

### 9.2 Consulta de verificación (`supabase/verificar_seguridad.sql`)

Es una sola consulta `with … select`: no escribe nada. Devuelve una fila por comprobación, con los ❌ primero:
- existen las 4 tablas base;
- RLS activado y sin políticas en cada tabla;
- `anon` y `authenticated` sin ningún permiso (tampoco de lectura);
- `service_role` con los permisos necesarios y sin DELETE, TRUNCATE, REFERENCES ni TRIGGER;
- secuencias: USAGE para `service_role` y nada para los roles públicos;
- `service_role` con `BYPASSRLS`;
- bucket `documentos` existente, privado, de 10 MB y solo `application/pdf`;
- ninguna política de `storage.objects` para `anon`, `authenticated` o `public`.

Las tablas de `PERSISTENCIA=supabase` solo se revisan si existen.

## 10. Pruebas ejecutadas y resultados

Ejecutadas por mí en esta fase, sin red y con `tests/supabase_falso.py`:

- `tests/test_supabase.py`: **42 passed**.
- Suite completa (`python -m pytest`): **481 passed** (439 anteriores + 42).

Qué cubren las 42 pruebas:
- **Credenciales:**
  - se aceptan la secret key y la service_role;
  - se rechazan la publishable, la anon, la authenticated, un formato desconocido y una URL sin https;
  - un `MODO` mal escrito y las variables faltantes detienen el arranque.
- **Lecturas:**
  - Toby → Laura Gómez, con su última factura de $165 de la demo;
  - las dos Lunas;
  - la caché con TTL;
  - un dueño nuevo no recibe facturas de la demo;
  - las claves contables nunca están vacías.
- **Modo híbrido:**
  - nunca construye QuickBooks ni SMTP;
  - la identidad distinta impide arrancar;
  - si falta la tabla `duenos`, el arranque se detiene.
- **PDF:**
  - nada se escribe antes del ✅;
  - después del ✅ se guarda y sigue disponible tras un reinicio;
  - no se duplica ni se sobrescribe;
  - se rechazan un archivo que no es PDF y uno de más de 10 MB;
  - no se puede leer fuera de la carpeta de la mascota;
  - solo el chat que envió el archivo puede guardarlo.
- **Errores:** sin secretos en los mensajes; un fallo de Storage da «desconocido», con un solo intento.
- **Agente:**
  - las herramientas son las mismas que en demo y ninguna recibe SQL;
  - el estado de un correo cambia solo tras el clic;
  - un usuario de Telegram no autorizado no provoca lecturas;
  - sigue siendo compatible con las consultas de QuickBooks.
- **Scripts:**
  - `sembrar --solo-supabase` no toca QuickBooks y es idempotente (6 dueños, 7 mascotas, 7 documentos);
  - `supabase_verificar` no muestra la clave, con `--conectar` solo lee y detecta un bucket público;
  - la migración no contiene operaciones destructivas.

**Revisión de permisos** (7 pruebas nuevas; `tests/test_supabase.py` pasa a 49):
- los permisos de `service_role` son **exactamente** los que exigen las operaciones del código, sin DELETE;
- la migración no concede nada a `anon`, `authenticated` ni `public`, no crea políticas y hace revoke y grant en el mismo bloque;
- `esquema.sql`, la migración y `PDF_MAX_MB` coinciden en el bucket (privado, 10 MB, PDF);
- `verificar_seguridad.sql` es una sola consulta de lectura y cubre lo pedido;
- un 42501 detiene el bot con la instrucción «ejecuta la migración 001», sin secretos;
- `supabase_verificar.py --conectar` explica el 42501 y no escribe;
- la clave `sb_secret_` se envía en `apikey` y `Authorization` (sin conectar).

Pruebas ejecutadas en esta revisión: los 17 archivos de prueba que usan `fabrica` o Supabase, **333 passed**. No se repitió la suite completa: los demás archivos no importan nada de lo que cambió. Total esperado: 481 + 7 = 488.

**Contra Supabase real: ninguna prueba** (el SQL todavía no se aplicó).

## 11. Compatibilidad con Gemini y Telegram

- El agente, las instrucciones y las herramientas son idénticos a los de `MODO=demo`. Gemini no sabe de dónde vienen los datos.
- Telegram mantiene la lista de usuarios autorizados, el formato de texto plano, los botones ✅ / ❌ y la recepción de PDF. Antes de cualquier lectura en Supabase se aplica el filtro de usuario autorizado.
- Respuestas verificadas, P1 y P2: sin cambios.

## 12. Compatibilidad con QuickBooks Sandbox

- `MODO=supabase` **no usa QuickBooks** para la contabilidad; usa la demostración.
- Las consultas de solo lectura (`QBO_CONSULTAS_HABILITADAS=1`) siguen funcionando igual en cualquier modo; lo comprueba una prueba.
- **No hay escrituras en QuickBooks.** `sembrar.py --solo-supabase` no crea el cliente de QuickBooks ni modifica la columna `qbo_customer_id`.

## 13. Operaciones de lectura

| Operación | Tabla o recurso | Cuándo |
|---|---|---|
| Listar dueños y mascotas (con alias) | `duenos`, `mascotas` | Búsquedas del agente (caché de 30 s) y comprobación de identidad al arrancar |
| Documentos de una mascota | `documentos` | «¿Qué documentos tiene Toby?» |
| Descargar un PDF | Storage `documentos` | Al enviar un documento por Telegram (solo dentro de la carpeta de la mascota) |
| Correos | `correos` | Revisión del buzón |
| Diagnóstico | Todas, más metadatos del bucket | `supabase_verificar.py --conectar` (solo `SELECT`) |

## 14. Escrituras preparadas y sus restricciones

| Escritura | Restricciones | Estado |
|---|---|---|
| Guardar PDF (Storage + fila en `documentos`) | Aprobación humana; validación previa (PDF, 10 MB, tipo, fecha); sin duplicados (ruta única); sin sobrescribir; solo el chat que lo envió | ✅ 🧪 ⏳ |
| Cambiar el estado de un correo | Aprobación humana; solo los estados permitidos | ✅ 🧪 ⏳ |
| Propuestas y auditoría (`PERSISTENCIA=supabase`) | Las hace la cola, no el modelo | ✅ 🧪 ⏳ |
| Sembrar los datos ficticios | Manual, con `sembrar.py --solo-supabase`; idempotente; **requiere autorización del equipo** | ✅ 🧪 ⏳ |
| Crear o editar dueños y mascotas | **No existe.** Se hace en el portal | — |

Limitación: con `PERSISTENCIA=supabase`, los PDF pendientes de aprobación siguen en memoria y se pierden si el bot se reinicia antes del ✅. Por eso se recomienda `PERSISTENCIA=sqlite`.

## 15. Configuración pendiente en el portal

1. ~~Crear el proyecto~~: hecho (`truebalance-ai-dev`).
2. En el SQL Editor, en este orden:
   1. `supabase/esquema.sql`;
   2. `supabase/migraciones/001_seguridad_e_indices.sql`;
   3. `supabase/verificar_seguridad.sql`: **todas las filas ✅**.

   **No** ejecutar `esquema_persistencia.sql` (seguimos con `PERSISTENCIA=sqlite`).
3. Comprobar en Storage que el bucket `documentos` es privado.
4. Copiar la Project URL y la **secret key** al `.env` local.

Detalle paso a paso: `GUIA_INSTALACION_EQUIPO.md`, sección I.2.

## 16. Instrucciones para las pruebas reales

1. `python scripts\supabase_verificar.py` (local, sin red).
2. `python scripts\supabase_verificar.py --conectar` (solo lectura). Esperado: tablas vacías y bucket privado.
3. **Con autorización:** `python scripts\sembrar.py --solo-supabase`, y después repetir el paso 2. Esperado: 6 dueños, 7 mascotas, 7 documentos y 3 correos, e «identidad con la demo: coincide».
4. `.env`: `MODO=supabase` y `PERSISTENCIA=sqlite`; luego `python -m vetagent.bot`.
5. Escenario 10 de `GUIA_PRUEBAS_EQUIPO.md` (10a–10i), solo con PDF ficticios.
6. Anotar los resultados en el registro de la guía y actualizar `ESTADO_INTEGRACIONES.md` y este informe, pasando a 🌐 lo que se haya comprobado.

## 17. Riesgos pendientes

- **Permisos efectivos sin confirmar.** Están en la migración, pero solo `verificar_seguridad.sql` en el proyecto real los confirma. Lo mismo vale para que el API Gateway traduzca `sb_secret_` a `service_role`.
- **Nada probado contra Supabase real.** Pueden aparecer diferencias de la API (por ejemplo, en las respuestas de Storage o en el formato de las claves nuevas) que los mocks no reproducen.
- La **clave de servidor da acceso total** al proyecto. Si se filtra el `.env`, hay que rotarla en el portal. Por eso se recomienda un proyecto por integrante.
- PDF pendientes en memoria con `PERSISTENCIA=supabase` (sección 14).
- Las restricciones `NOT VALID` no revisan datos anteriores a la migración.
- Si un documento se sube a Storage y luego falla el `insert`, queda un archivo huérfano. Nunca se sobrescribe ni se duplica, y la operación se marca como «desconocida» para que una persona la revise.
- El plan gratuito pausa los proyectos inactivos; hay que reactivarlo desde el portal antes de la demostración.
- `MODO=real` (escrituras en QuickBooks y SMTP) sigue sin validar.

## 18. Estado de git

- **Sin commit, sin push y sin cambios en los remotos.** El último commit sigue siendo `7449b7b`.
- Modificados: `.env.example`, `README.md`, `docs/ESTADO_INTEGRACIONES.md`, `docs/GUIA_INSTALACION_EQUIPO.md`, `docs/GUIA_PRUEBAS_EQUIPO.md`, `scripts/sembrar.py`, `src/vetagent/adaptadores/supabase_repo.py`, `src/vetagent/config.py`, `src/vetagent/fabrica.py`.
- Modificados también en la revisión de permisos: `supabase/esquema.sql` y `supabase/esquema_persistencia.sql`.
- Nuevos (sin seguimiento): `supabase/verificar_seguridad.sql`, `scripts/supabase_verificar.py`, `supabase/migraciones/`, `tests/supabase_falso.py`, `tests/test_supabase.py`, `docs/INFORME_INTEGRACION_SUPABASE.md`.
- El `.env` sigue ignorado y no se incluyó en ningún archivo versionado.

## 19. Recomendaciones

1. Crear el proyecto de Supabase y hacer las pruebas de la sección 16 antes de la presentación; usar `MODO=demo` como respaldo.
2. Usar `PERSISTENCIA=sqlite` con `MODO=supabase`.
3. Un proyecto por integrante, nunca compartir la secret key, y rotarla si se expone.
4. Usar solo datos ficticios, de la semilla o de `GUIA_DEMOSTRACION.md`; nunca pacientes reales.
5. Después de la prueba real, considerar:
   - persistir los PDF pendientes;
   - una tarea que detecte archivos huérfanos en Storage;
   - validar las restricciones `NOT VALID` (`alter table … validate constraint`).
6. Mantener `MODO=real` desactivado hasta validar por separado las escrituras en QuickBooks Sandbox y SMTP.

---

## 20. Hallazgo de seguridad en `scripts/sembrar.py` y su corrección (2026-12-10)

**Estado reportado por Roger antes de este hallazgo.** No lo verifiqué yo:
- Supabase conectado;
- migración 001 aplicada y 33/33 comprobaciones de `verificar_seguridad.sql` ✅;
- clave secreta funcionando;
- bucket privado, solo PDF y de 10 MB;
- 6 dueños, 7 mascotas, 7 documentos y 3 correos ficticios;
- `MODO=supabase`, `PERSISTENCIA=sqlite` y `ENVIAR_CORREOS=0`.

**Hallazgo.** `python scripts/sembrar.py --help` no mostró la ayuda: **ejecutó la carga completa**, con escrituras en QuickBooks Sandbox y en Supabase.

**Causa raíz:**
1. Los argumentos no se validaban. La única comprobación era `if "--solo-supabase" not in argv:`. Cualquier otro argumento (`--help`, `-h`, un error de tipeo) o ninguno elegían la rama **más peligrosa**, la carga completa.
2. La configuración se leía y el cliente de Supabase se creaba **antes** de mirar los argumentos.
3. La escritura en QuickBooks no exigía `MODO=real` ni una confirmación.

El valor predeterminado era el que más escribía.

**Corrección:**
- `argparse` con `allow_abbrev=False` y un grupo mutuamente excluyente (`--solo-supabase` | `--quickbooks-sandbox`), más `--confirmar FRASE`.
- Los argumentos se analizan **lo primero**: antes de leer `.env`, importar adaptadores o crear clientes.
- Sin opción de destino, el script muestra la ayuda y termina con 0, **sin escribir**.
- `--quickbooks-sandbox` exige, en este orden y antes de crear ningún cliente:
  1. `MODO=real`;
  2. `--confirmar ESCRIBIR-EN-QUICKBOOKS-SANDBOX` exacto;
  3. `config.faltantes("real")` vacío. Si falta algo, el mensaje muestra solo nombres, nunca valores.
- `--solo-supabase` no importa ni crea `QuickBooksSandbox`.

**Comportamiento antes y después:**

| Invocación | Antes | Después |
|---|---|---|
| `sembrar.py` (sin argumentos) | ❌ Carga completa: QuickBooks + Supabase | Ayuda; sin `.env`, conexiones ni escrituras (código 0) |
| `-h` / `--help` | ❌ Carga completa | Solo la ayuda (código 0) |
| `--foo`, `--solo`, `extra` | ❌ Carga completa | Rechazado antes de todo (código 2) |
| `--solo-supabase` | Solo Supabase | Igual, y nunca crea el cliente de QuickBooks |
| `--solo-supabase --quickbooks-sandbox` | ❌ Solo Supabase (se ignoraba el resto) | Rechazado: incompatibles (código 2) |
| `--confirmar …` sin `--quickbooks-sandbox` | ❌ Carga completa | Rechazado (código 2) |
| `--quickbooks-sandbox` con `MODO=supabase` | No existía | Rechazado: exige `MODO=real` (código 2) |
| `--quickbooks-sandbox` sin la frase exacta | No existía | Rechazado (código 2) |
| `--quickbooks-sandbox --confirmar ESCRIBIR-EN-QUICKBOOKS-SANDBOX` con `MODO=real` y configuración completa | No existía | Carga completa en el **sandbox** |

**Restricción al sandbox en `QuickBooksSandbox`** (`src/vetagent/adaptadores/qbo.py`; revisado sin conexiones):
- `API` ya apuntaba solo a `sandbox-quickbooks.api.intuit.com`, y no había URL de producción en el código.
- Añadido un gancho de httpx `solo_sandbox`. Corta **antes de enviar** cualquier petición que no vaya por https a uno de estos hosts, escritos literalmente: `sandbox-quickbooks.api.intuit.com` (API) u `oauth.platform.intuit.com` (tokens, compartido por sandbox y producción). Se añade también a un cliente HTTP inyectado, conservando sus propios ganchos; por ejemplo, el de solo lectura de las consultas.
- Si alguien cambiara `API` a producción (`quickbooks.api.intuit.com`), a http o a otro host, la petición se bloquea con `ErrorQuickBooks(sin_efecto=True)`.
- `realm_id` debe ser numérico.
- Límite: si las claves y la compañía autorizadas fueran de producción, las llamadas al host del sandbox fallarían. No pueden llegar a producción.

**Aprobaciones humanas.** No cambió nada en `aprobaciones.py` ni en las herramientas. Las escrituras y envíos del agente siguen pasando por `Cola.proponer` y `Cola.aprobar` (botón ✅). Lo cubren pruebas existentes que siguen pasando en la suite completa:
- `test_seguridad_aprobaciones.py`, incluida `test_nada_se_ejecuta_antes_de_aprobar`;
- `test_supabase.py` (`test_guardar_un_pdf_espera_la_aprobacion…`, `test_las_escrituras_en_supabase_solo_ocurren_con_el_clic`).

`sembrar.py` es un script manual de administración, fuera del agente: Gemini no puede ejecutarlo.

**Pruebas nuevas** (`tests/test_sembrar_seguridad.py`, 35):
- Ayuda: `--help`, `-h`, y también combinadas con una opción; sin argumentos.
- Argumentos rechazados:
  - desconocidos y abreviaturas: `--helpp`, `--ayuda`, `--foo`, `extra`, `--solo`, `--quick`;
  - `--confirmar` sin valor;
  - combinaciones incompatibles.
- `--solo-supabase` sin QuickBooks.
- Bloqueos de QuickBooks: con `MODO=supabase`; sin confirmación o con una frase incorrecta (`si`, en minúsculas o vacía); con configuración incompleta, sin mostrar valores.
- Carga completa solo con todo en regla, usando un QuickBooks falso.
- Adaptador: usa el sandbox; bloquea producción, http y otros hosts **antes de enviar**; rechaza un realm no numérico; la renovación del token también queda restringida; el gancho se añade una sola vez y conserva los del cliente.
- En los casos de ayuda y de rechazo, un *fixture* hace fallar la prueba si se lee `.env`, se crea un cliente de Supabase o de QuickBooks o se abre cualquier conexión `httpx`.

**Resultado de la suite completa:** `python -m pytest -q` → **523 passed** (488 anteriores + 35 nuevas), sin red, solo con mocks y bases locales de prueba.

**Riesgos pendientes:**
- Las ejecuciones accidentales anteriores pueden haber dejado datos **ficticios** en QuickBooks Sandbox y en Supabase. El script es idempotente: no duplica ni borra. Se puede revisar en el portal del sandbox y con `supabase_verificar.py --conectar`, que solo lee. En Supabase, la carga completa también rellenó `qbo_customer_id` de los dueños; eso no afecta a `MODO=supabase`, que usa la clave `C<id>`.
- `--solo-supabase` sigue sin exigir un `MODO` concreto: escribe en el Supabase del `.env`.
- El servicio de tokens de Intuit es el mismo para sandbox y producción. La protección real está en el host de la API.
- `sembrar.py` sube los PDF de ejemplo con `upsert: true` en Storage. Solo afecta a las rutas `-semilla` de los datos ficticios; no se cambió porque no forma parte de este hallazgo.

**Operaciones remotas:** ninguna. No se ejecutó `sembrar.py` contra servicios reales, no hubo conexiones a Supabase ni a QuickBooks y no se modificó `.env`.

---

## 21. Hallazgo de la prueba funcional 10b: el agente no daba el teléfono del dueño (2026-12-10)

**Estado reportado por Roger.** No lo verifiqué yo:
- 523 pruebas y 33/33 comprobaciones SQL;
- conexión real con Supabase;
- `MODO=supabase`, `PERSISTENCIA=sqlite`, `ENVIAR_CORREOS=0` y consultas a QuickBooks desactivadas;
- bot con Gemini 3.5 Flash Lite;
- prueba 10a aprobada.

**Hallazgo.** A «Dame el teléfono de la dueña de Toby», el agente respondió que solo tenía el correo de Laura Gómez. Una consulta SQL de solo lectura confirmó que `public.duenos` (id 1) sí tiene el teléfono ficticio `+1 305 555 0101`.

**Revisión y causa raíz.** La revisión se hizo antes de cambiar código:

| Componente | Resultado |
|---|---|
| `modelos.Dueno` | Tiene `telefono: str = ""`. Correcto |
| `supabase_repo.MascotasSupabase._mascota` | Lee `select("*, duenos(*)")` y construye `Dueno(..., d.get("telefono") or "", ...)`. Correcto. (`duenos()` solo pide id, nombre, apellido y email, pero se usa únicamente para la comprobación de identidad al arrancar) |
| Demo (`memoria.py`) | También carga el teléfono. Correcto |
| **`herramientas._mascota()`** | **Causa raíz.** Es la línea que reciben Gemini, `buscar_mascota` y `mascotas_del_cliente`, y solo tenía `dueño: Nombre Apellido <correo>`. **El teléfono nunca llegaba al modelo**, ni en `MODO=supabase` ni en la demo |
| Restricciones de privacidad | No había ninguna regla deliberada que ocultara el teléfono a usuarios autorizados: ni en las instrucciones del agente ni en los documentos o pruebas. Era una omisión. La única regla sobre teléfonos (`servicios.datos_ajenos`) impide que una respuesta a un correo incluya datos de **otro** cliente, y se conserva |

Gemini respondió correctamente con lo que recibió: no inventó un teléfono.

**Corrección mínima** (`src/vetagent/herramientas.py`):
- `_mascota()` añade `· teléfono: <valor>`.
- El nuevo `_telefono()`:
  - si el campo es nulo, vacío, solo espacios o no existe, escribe **`teléfono: no registrado`**, para que el modelo no lo invente;
  - deja el valor en una sola línea (`sin_saltos`), quita marcas del sistema (`neutralizar`) y lo limita a 40 caracteres, para que un valor manipulado en la base no inyecte instrucciones.
- La descripción de `buscar_mascota` indica que devuelve el correo y el teléfono, y que «no registrado» significa que no lo hay: «nunca lo inventes».

No cambió el esquema SQL, RLS, los permisos, el repositorio, la caché, las aprobaciones ni el bot.

**Controles de privacidad conservados:**
- **Solo usuarios autorizados.** El bot rechaza a cualquier persona fuera de `TELEGRAM_USUARIOS_PERMITIDOS`, y a cualquier chat que no sea privado, **antes** de llamar al agente o leer Supabase.
- **Herramientas de solo lectura.** Las consultas no escriben; las escrituras siguen exigiendo el botón ✅.
- **Respuestas a correos.** Siguen bloqueando datos de otros clientes, teléfono incluido.
- **Sin secretos.** Ningún secreto llega al modelo.

**Caché y prueba 10b.** `MascotasSupabase` usa una caché de **30 s** (`ttl=30` en `servicios_supabase`). Un cambio de teléfono en el portal se ve en la primera consulta pasados 30 s, sin reiniciar el bot. Lo comprueba una prueba con un reloj simulado.

**Pruebas nuevas** (`tests/test_telefono_dueno.py`, 14):
- el repositorio lee el teléfono;
- `buscar_mascota` lo entrega al modelo en `MODO=supabase` y en la demo;
- `mascotas_del_cliente` también lo entrega;
- «no registrado» con `None`, `""`, espacios, salto de línea y columna ausente, sin dígitos inventados;
- un valor con salto de línea e intento de inyección queda en una línea;
- la descripción de la herramienta pide no inventar;
- un cambio se ve al caducar la caché (29 s, el valor anterior; 31 s, el nuevo) sin reiniciar y sin escrituras;
- un usuario autorizado recibe el teléfono por Telegram;
- un intruso recibe «Este asistente es privado.», sin lecturas en Supabase ni mensajes con datos.

Comprobación de regresión: sin la corrección, **11 de las 14 fallan**. Las 3 que pasan comprueban cosas que ya eran correctas: el repositorio, el intruso y el mensaje de Telegram con un modelo de guion.

**Suite completa:** `python -m pytest -q` → **537 passed** (523 + 14), sin red y solo con mocks.

**Estado de 10b:** **pendiente de validación manual**. No se marca como aprobada. Instrucciones en `GUIA_PRUEBAS_EQUIPO.md`, escenario 10, nota 10b.

**Operaciones remotas:** ninguna. No hubo conexiones a Supabase, QuickBooks, Telegram ni Gemini, ni se modificaron el `.env`, el esquema, RLS o los datos.

---

## 22. Validación funcional consolidada del escenario 10 y revisión de seguridad (2026-12-10)

### 22.1 Estado de partida

Reportado por Roger, no verificado por mí salvo donde se indica:
- 537 pruebas automatizadas y 33/33 comprobaciones SQL;
- 6 / 7 / 7 / 3 filas (dueños, mascotas, documentos, correos) — **verificado por mí con lecturas**;
- `MODO=supabase`, `PERSISTENCIA=sqlite`, `ENVIAR_CORREOS=0` y QuickBooks desactivado;
- bot con Gemini 3.5 Flash Lite;
- 10a y 10b aprobadas manualmente, con evidencias.

### 22.2 Comprobación del teléfono restaurado (solo lectura, Supabase real)

`select id, nombre, apellido, telefono from duenos where id = 1` → `Laura Gómez · +1 305 555 0199`. **El valor original (`+1 305 555 0101`) no está restaurado.** Como se pidió, se informa y **no se modificó**.

Mientras no se restaure, los datos de Supabase siguen coincidiendo con la demo, porque la comprobación de identidad mira nombre, apellido y correo, no el teléfono. Pero las respuestas sobre el teléfono de Laura darán el número de prueba.

### 22.3 Resultados por caso

| Caso | Cómo se validó | Resultado |
|---|---|---|
| 10a | Manual (Roger) | ✔ (reportado) |
| 10b | Manual (Roger), tras la corrección de la sección 21 | ✔ (reportado). Teléfono pendiente de restaurar |
| 10c Facturas sin QuickBooks | Automatizado, mocks | ✔ Última factura de Toby: 2026-11-20; Acupuntura (60 min) $120.00 y Láser terapéutico $45.00; total $165.00; pagada. Sale de `ContabilidadEnMemoria`. Con la red y `QuickBooksSandbox` bloqueados, nada intentó conectarse |
| 10d PDF con aprobación | Automatizado, mocks, **aprobación simulada** | ✔ PDF ficticio → propuesta 📁 con botones; **antes** del ✅, cero subidas y cero escrituras; después, una subida en `mascota-1/informe_medico/2026-12-01-<sufijo>.pdf` (`upsert=false`) y una fila en `documentos`; los 7 PDF sembrados y sus filas, intactos. Un ❌ no escribe nada |
| 10e Duplicados | Automatizado, mocks | ✔ Repetir el mismo informe (o uno de la siembra, 2026-11-20) no crea propuesta ni escribe |
| 10f No PDF | Automatizado, mocks | ✔ TXT, JPEG, PNG, DOCX, ZIP y sin tipo → «Por ahora solo recibo PDFs.», sin llegar al agente ni a Supabase. Un archivo que **dice** ser PDF y no lo es llega a propuesta, pero al aprobarlo falla (cabecera `%PDF-`) sin subir nada |
| 10g Persistencia | Automatizado, mocks (componentes reconstruidos; no se detuvo ningún proceso) | ✔ Tras reconstruir servicios, agente y caché sobre el mismo Supabase, el documento aparece y se lee byte a byte |
| 10h Acceso | Automatizado, mocks | ✔ Intruso en privado, Dra. en grupo o supergrupo e intruso en grupo, con texto, PDF y botón de aprobación: **0** llamadas al modelo, **0** operaciones en Supabase, 0 propuestas y ningún dato en las respuestas |
| 10i Bucket privado | **Supabase real, solo lectura** | ✔ Los 7 PDF ficticios: URL pública `/storage/v1/object/public/documentos/<archivo>` sin cabeceras → **HTTP 400**; ruta autenticada sin token → **HTTP 400**; ningún contenido PDF entregado. Control: con la clave de servidor, el primero se descarga (906 bytes, `%PDF-`), así que el 400 se debe a la protección y no a un archivo inexistente. No se usaron URLs firmadas; la URL del proyecto se omite en la evidencia |

**Pendiente de validación manual en Telegram real:** 10c–10h. Para 10d y 10g hay que guardar un PDF ficticio en el Supabase real, una **escritura** que requiere autorización explícita. No se hizo.

### 22.4 Pruebas y evidencias

- `tests/test_funcionales_supabase.py`: **25 pruebas** de punta a punta (bot → agente → herramientas → cola → adaptador) en `MODO=supabase`. Supabase está sembrado con `sembrar.py --solo-supabase` sobre el cliente falso, igual que el proyecto real.
  - En todo el archivo, un *fixture* bloquea `httpx` (síncrono y asíncrono) y `QuickBooksSandbox`.
  - Las aprobaciones están marcadas como **SIMULADAS**.
  - Reutiliza `SupabaseFalso`, el Telegram falso de `test_telegram_privacidad.py`, `guion` y `sembrar.py`.
  - No repite las pruebas de servicio de `test_supabase.py`.
- **Suite completa:** `python -m pytest -q` → **562 passed** (537 + 25), sin red.
- **Evidencias** (sin URL del proyecto, claves ni rutas locales):
  - `docs/evidencias/integracion/f10_pruebas_automatizadas_20261210.txt` (salida `-v` de las 25);
  - `docs/evidencias/integracion/f10i_bucket_privado_y_telefono_20261210.txt` (lecturas reales: teléfono, conteos y códigos HTTP).

### 22.5 Revisión de seguridad

| Tema | Hallazgo | Riesgo | Recomendación |
|---|---|---|---|
| 3 coincidencias del escaneo de secretos | Las tres son **falsos positivos**: el valor inventado «pass-secreto» asignado al campo de contraseña del correo (presente en `tests/test_seguridad_datos.py:103` y en la salida de pytest guardada en `docs/evidencias/pytest_pruebas_nuevas_antes_de_corregir.txt:48`) y `EMAIL_PASS=` **vacío** en `.env.example`, que el patrón une con la línea siguiente. Ninguna es una credencial real; las del historial de git son estas mismas | Ninguno | Opcional: usar valores de prueba que no parezcan contraseñas (`pass-falso`) |
| `--solo-supabase` sin validar el destino | Escribe en el Supabase del `.env` con cualquier `MODO`. No muestra a qué proyecto apunta | Bajo-medio: sembrar por error en otro proyecto (solo datos ficticios e idempotente) | Exigir `MODO=supabase` y mostrar la referencia del proyecto enmascarada (p. ej. `abcd…wxyz`) con una confirmación |
| `upsert: true` en los PDF de la siembra | Solo afecta a las claves `…-semilla.pdf`, que no pueden coincidir con las del bot: estas llevan un sufijo hexadecimal y «semilla» no lo es. Solo se sube si la fila no existe | Bajo: reescribe un PDF ficticio huérfano con el mismo contenido | Pasar a `upsert: false` y tratar «ya existe» como «ya estaba» |
| `.env` | Ignorado por git (`.gitignore:6`); **0 commits** en el historial; `.qbo_tokens.json` y `datos/` también ignorados; ninguno está versionado | Ninguno | Mantener |
| Mínimo privilegio | `service_role` con solo SELECT/INSERT/UPDATE según la tabla y sin DELETE; `anon` y `authenticated` sin permisos; bucket privado (33/33 reportado; 10i lo confirma desde fuera) | Bajo. La clave de servidor da acceso total al proyecto | Proyecto por integrante; rotar la clave si se expone |
| Separación simulado / real | `MODO=supabase`: contabilidad en memoria, correo a archivo, `ENVIAR_CORREOS=0`, QuickBooks sin crear y restringido al sandbox por host. 10c lo comprueba con la red bloqueada | Ninguno detectado | Mantener |
| Aprobaciones humanas | Toda escritura pasa por la cola; 10d, 10e y 10h lo verifican por Telegram (incluidas aprobaciones desde fuera, que no ejecutan) | Ninguno detectado | Mantener |
| Validación del PDF | El bot filtra por el tipo **declarado** (`mime_type`); el contenido (`%PDF-`) se valida al **aprobar**. Un archivo disfrazado genera una propuesta que luego falla sin escribir | Bajo | Validar `%PDF-` ya al recibir el archivo, para no mostrar una propuesta inútil |
| Inyección (contenido externo) | Correos y PDF van envueltos como datos (`envolver_externo`); se neutralizan marcas del sistema en nombres de archivo y en el teléfono; las herramientas no aceptan SQL | Bajo | (Este punto del pedido llegó cortado: ver 22.6) |

### 22.6 Notas

- El mensaje con este encargo llegó **truncado** en «Prevención de inyección de…». Se completó lo recibido; lo que faltara del pedido (otros puntos de la fase 3 y el formato del entregable) queda pendiente de confirmar.
- **Operaciones remotas:** solo **lecturas** en el Supabase real:
  - el teléfono de `duenos.id = 1`;
  - los conteos de las 4 tablas;
  - las claves de archivo de `documentos`;
  - una descarga de control con la clave de servidor, que no se guardó en disco;
  - 14 GET sin autenticación a Storage.

  No hubo escrituras, conexiones a QuickBooks, Telegram ni Gemini, cambios en `.env` ni procesos detenidos.

---

## 23. Cierre técnico: riesgos residuales corregidos y validación final preparada (2026-12-10)

Las tres recomendaciones de la sección 22.5 se aplicaron. El detalle completo está en `docs/INFORME_VALIDACION_FUNCIONAL_TRUEBALANCE.md` (sección 16).

1. **Destino de `--solo-supabase`:**
   - exige `MODO=supabase`, una URL `https://<ref>.supabase.co` y la frase `--confirmar CARGAR-FICTICIOS-<últimos 4>`;
   - el destino se muestra enmascarado;
   - antes de escribir, una comprobación de solo lectura rechaza un destino con otras personas en los ids 1–6, un bucket público o sin permisos;
   - todo se rechaza antes de conectar.
2. **PDF de la siembra:**
   - `upsert=false`;
   - sin duplicados por ruta ni por clave;
   - un huérfano idéntico solo se registra; uno distinto es un conflicto (código 1);
   - nunca se borra.
3. **Contenido de los PDF recibidos por Telegram:** `src/vetagent/validacion_pdf.py`, sin dependencias y con recursos acotados. Un inválido no llega a Gemini, a la cola ni a Supabase.

**Herramienta nueva:** `scripts/supabase_documentos.py`, de solo lectura. Toma una foto del estado, la compara antes y después y detecta duplicados y huérfanos.

**Lecturas reales del 2026-12-10:**
- 7 filas y 7 PDF coherentes;
- ningún documento de Toby del 2026-12-01;
- teléfono de Laura restaurado.

**Pruebas:** `tests/test_riesgos_residuales.py` (63). Suite completa: **625 passed in 35.28 s**.

**Validación real:** 10c–10h, en una sesión guiada (`docs/GUIA_VALIDACION_FINAL.md`) con archivos ficticios en `pruebas_validacion_final/archivos_ficticios/`. Ejecutada el 2026-12-10 (sección 24).

## 24. Validación funcional real completada (2026-12-10)

**Resultado: 9/9 pruebas del escenario 10 aprobadas en el entorno real.**
- **Configuración:** `MODO=supabase`, `PERSISTENCIA=sqlite`, `ENVIAR_CORREOS=0`, `QBO_CONSULTAS_HABILITADAS=0` y Gemini 3.5 Flash Lite.
- **Registro:** `docs/REGISTRO_PRUEBAS_FUNCIONALES.md`, con el tipo de evidencia de cada prueba.

**Verificado directamente**, con lecturas de archivos locales y de Supabase (`docs/evidencias/integracion/f10_sesion_real_20261210.txt`):
- fotos de la tabla y de Storage: 7 filas y 7 PDF antes del ✅; 8 y 8 después;
- documento nuevo: id 8, `mascota-1/informe_medico/2026-12-01-fde769.pdf`;
- auditoría local de `a1a843a8`: `propuesta` a las 19:25:38, `aprobada` a las 19:28:16 y `hecha` a las 19:28:20;
- ninguna propuesta posterior (10e);
- estado final: 8 filas y 8 PDF, sin duplicados ni huérfanos.

**Reportado por el usuario:**
- las respuestas del bot en 10a, 10b, 10c, 10f y 10g;
- el código `documento_duplicado` visto en la consola;
- la hora del reinicio;
- la confirmación de 10h.

**Estado del proyecto `truebalance-ai-dev`:** 6 dueños, 7 mascotas, 8 documentos y 3 correos, todos ficticios. **No se vuelve a sembrar.** El documento de 10d se conserva y lo usa la demostración final para mostrar el rechazo por duplicado.

**Pendientes de esta integración:**
- `PERSISTENCIA=supabase`, solo probada con mocks;
- las capturas de las pruebas (`docs/evidencias/capturas/`);
- rotar la clave secreta tras la entrega.
