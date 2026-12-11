# Guía de instalación para el equipo — TrueBalance AI

Para: Fabián, Sara, Roger y cualquier estudiante que quiera ejecutar el proyecto en **Windows + Visual Studio Code**.

Todos los comandos son de **PowerShell**, la terminal por defecto de VS Code en Windows. Donde dice `<repositorio>` o `<usuario>`, pon el nombre real.

> **Regla de oro:** las claves y los tokens solo van en tu archivo `.env` local. Nunca en el código, en un documento, en un chat, en una captura de pantalla ni en un commit.

---

## A. Requisitos

| Necesitas | Dónde | Comprobación |
|---|---|---|
| **Git** | https://git-scm.com/download/win (opciones por defecto) | `git --version` |
| **Python 3.13** (sirve 3.11 o superior; el proyecto se probó con 3.13.5) | https://www.python.org/downloads/ Marca **«Add python.exe to PATH»** | `py -3.13 --version` |
| **Visual Studio Code** | https://code.visualstudio.com/ + extensión **Python** (Microsoft) | `code --version` |
| Cuenta de **GitHub** | https://github.com | Para clonar el repositorio |
| Cuenta de **Google** | https://aistudio.google.com | Para tu clave de Gemini |
| Cuenta de **Telegram** | App móvil o https://desktop.telegram.org | Para crear tu bot |

Abre una terminal nueva después de instalar, para que tome el PATH.

---

## B. Descargar el proyecto

```powershell
cd $HOME\Documents
git clone https://github.com/<usuario>/<repositorio>.git
cd <repositorio>
code .
```

En VS Code abre la terminal con **Terminal → New Terminal** (`Ctrl+ñ` o `` Ctrl+` ``). Debe abrirse ya en la carpeta del proyecto.

---

## C. Crear el entorno virtual

Cada integrante crea su propio entorno dentro de la carpeta del proyecto (`.venv`, que Git ignora).

```powershell
# 1. Crear el entorno
py -3.13 -m venv .venv

# 2. Activarlo (el prompt empieza a mostrar «(.venv)»)
.\.venv\Scripts\Activate.ps1
#    Si aparece «la ejecución de scripts está deshabilitada», permítelo solo en esta ventana y repite:
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1

# 3. Instalar dependencias y el propio proyecto (paquete «vetagent», modo editable)
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install -e .

# 4. Comprobar
python --version                                   # Python 3.13.x
python -c "import vetagent, telegram, langchain; print('OK', telegram.__version__)"
python -m pytest -q                                # esperado: 625 passed (sin internet ni claves)
```

En VS Code elige el intérprete: `Ctrl+Shift+P` → **Python: Select Interpreter** → el que dice `.venv`.

**Consola de Windows y emojis:** para que la terminal muestre ✅, ❌ y tildes, ejecuta una vez por ventana:

```powershell
$env:PYTHONIOENCODING = "utf-8"
```

Cada vez que abras una terminal nueva, activa otra vez el entorno con `.\.venv\Scripts\Activate.ps1`.

---

## D. Configurar el archivo `.env`

```powershell
Copy-Item .env.example .env
code .env
```

`.env.example` es la plantilla pública, sin secretos. `.env` es tu copia privada, y Git la ignora. Estas son las variables que usa el código ([`src/vetagent/config.py`](../src/vetagent/config.py)):

| Variable | ¿Obligatoria? | Valor recomendado | Qué hace |
|---|---|---|---|
| `GOOGLE_API_KEY` | **Sí**, para el bot y la consola | tu clave (sección E) | Acceso a Gemini. **Secreta** |
| `MODELO` | No | `google_genai:gemini-3.5-flash-lite` | Modelo de Gemini, con el prefijo `google_genai:` |
| `TELEGRAM_BOT_TOKEN` | **Sí**, para el bot | tu token (sección F) | Identidad de tu bot. **Secreto** |
| `TELEGRAM_BOT_USERNAME` | No (recomendada) | username de tu bot, sin `@` | Solo la usa `scripts/telegram_preparar.py` para confirmar que el token es del bot correcto |
| `TELEGRAM_USUARIOS_PERMITIDOS` | **Sí**, en la práctica | tu ID numérico | Quién puede usar el bot. Si está vacío, no atiende a nadie. Varios IDs se separan con coma |
| `MODO` | No | `demo` | `demo`: datos ficticios en memoria. `real` usa Supabase y QuickBooks Sandbox (pendientes; no lo uses) |
| `ENVIAR_CORREOS` | No | `0` | `0`: los correos se guardan en `salida_correos/` y no salen |
| `PERSISTENCIA` | No | `sqlite` | Guarda propuestas y auditoría en `datos/estado.sqlite3` (local, ignorado por Git) |
| `URGENTE_REQUIERE_APROBACION` | No | `1` | Política de la copia de demostración |
| `ZONA_HORARIA` | No | `America/New_York` | Fecha «de hoy» de la clínica (ver H.9) |
| `PROPUESTA_VIGENCIA_HORAS`, `PDF_MAX_MB`, `RUTA_ESTADO`, `EMPRESA`, `TARIFA_TARJETA` | No | dejar como están | Ajustes de demostración |
| `QBO_CONSULTAS_HABILITADAS` | No | `0` | `1` activa las consultas de solo lectura a QuickBooks Sandbox (sección I.1). Requiere `QBO_CLIENT_ID`, `QBO_CLIENT_SECRET`, `QBO_REDIRECT_URI` y `.qbo_tokens.json` |
| `SUPABASE_*`, `EMAIL_*`, `CORREO_PRUEBA` y las demás `QBO_*` | No | **vacías** | Integraciones pendientes; no se usan en modo demo |

Si falta una variable obligatoria, el programa se detiene y dice **cuál** falta. Nunca muestra valores.

---

## E. Configurar Gemini

1. Entra a https://aistudio.google.com/apikey con tu cuenta de Google.
2. **Create API key**. Si te lo pide, elige o crea un proyecto.
3. Copia la clave y pégala en `.env`, en la línea `GOOGLE_API_KEY=`, sin comillas ni espacios. Guarda el archivo.
4. No la compartas. Cada mensaje que se envía al bot consume cuota de **tu** cuenta.

**Verificar el nombre del modelo.** El proyecto usa `gemini-3.5-flash-lite`. Los modelos disponibles cambian con el tiempo y según la cuenta. Para comprobarlo:

- Revisa la lista de modelos de tu cuenta en AI Studio o en https://ai.google.dev/gemini-api/docs/models.
- O consulta la lista desde Python. Esto hace **una llamada de lectura** a Google con tu clave, sin generar texto:
  ```powershell
  python -c "from dotenv import load_dotenv; load_dotenv(); from google import genai; print([m.name for m in genai.Client().models.list() if 'flash' in m.name])"
  ```

Si tu cuenta no tiene ese modelo, cambia `MODELO=google_genai:<nombre-del-modelo>` en `.env`, conservando el prefijo `google_genai:`. Avisa al equipo: los resultados de evaluación dependen del modelo.

---

## F. Configurar Telegram

**Por qué cada uno necesita su propio bot y su propio `.env`:**
- Un token solo admite **un programa leyendo a la vez** (polling). Si dos personas arrancan el mismo bot, chocan («Conflict»).
- El token da control total del bot: compartirlo es compartir el bot.
- El bot solo atiende los IDs de tu `.env`. Así pruebas sin mezclar conversaciones ni propuestas con otra persona.

**Pasos:**

1. En Telegram, busca **@BotFather**. Es el oficial, con insignia azul de verificación.
2. Envía `/newbot`.
3. Escribe un **nombre** visible, por ejemplo `TrueBalance Sara`.
4. Escribe un **username** que termine en `bot`, por ejemplo `TrueBalanceSara_bot`. Debe ser único.
5. BotFather responde con el **token** (`123456789:AA...`). No lo pegues en ningún chat.
6. Pégalo en `.env`, en `TELEGRAM_BOT_TOKEN=`, y guarda.
7. Abre tu bot (el enlace `t.me/<username>` que dio BotFather), pulsa **Iniciar** y escribe «hola». Por ahora el bot no contesta, porque todavía no está corriendo.
8. Obtén tu ID numérico:
   ```powershell
   python scripts\telegram_preparar.py --obtener-id
   ```
   El script hace solo dos lecturas a la API de Telegram (`getMe` y `getUpdates`). Muestra el ID, el nombre y el @usuario de quienes escribieron al bot **por chat privado**. No envía mensajes, no consume los mensajes y **nunca muestra el token**.

   > Recomendado: pon en `.env` `TELEGRAM_BOT_USERNAME=<username de tu bot, sin @>`. El script comprueba que el token sea de ese bot y, si no coincide, se detiene sin consultar nada más. Si lo dejas vacío, solo muestra de qué bot es el token.
9. Copia tu número en `.env`, en `TELEGRAM_USUARIOS_PERMITIDOS=` (por ejemplo `TELEGRAM_USUARIOS_PERMITIDOS=123456789`).
10. Valida la configuración sin conectarte a nada:
    ```powershell
    python scripts\telegram_preparar.py
    ```
    Debe decir: token «configurado, formato válido», `1 ID(s)`, `GOOGLE_API_KEY: configurada`, `MODO: demo` y `ENVIAR_CORREOS: 0`.
11. Inicia el bot:
    ```powershell
    $env:PYTHONIOENCODING = "utf-8"
    python -m vetagent.bot
    ```
    Verás «Bot en marcha (modo demo, …)». Escríbele `/start` en Telegram.
12. Para detenerlo, pulsa **Ctrl+C** en la terminal.

**Reglas de acceso** (implementadas en [`src/vetagent/bot.py`](../src/vetagent/bot.py)):
- Solo responde en **chats privados** con IDs autorizados.
- En grupos y canales no muestra nada, ni siquiera a una persona autorizada.
- Los botones ✅ / ❌ solo funcionan para quien hizo el pedido.

---

## G. Pruebas de funcionamiento (modo demostración)

Con el bot corriendo, escribe en tu chat privado. La guía [`GUIA_PRUEBAS_EQUIPO.md`](GUIA_PRUEBAS_EQUIPO.md) trae los escenarios completos y qué evidencia guardar.

| # | Envía | Esperado |
|---|---|---|
| 1 | `¿De quién es Toby?` | Laura Gómez. Sin botones |
| 2 | `¿Cuál fue la última factura de Toby?` | 20-nov-2026: acupuntura $120 + láser $45 = **$165.00**, pagada. Sin botones |
| 3 | `Hoy vi a Toby, le hice acupuntura` | Propuesta 🧾 con paciente, servicios y total, y botones ✅ Aprobar / ❌ Rechazar. **Nada creado todavía** |
| 4 | Pulsa **❌ Rechazar** | La propuesta queda rechazada. El agente pregunta qué cambiar. No se crea factura |
| 5 | `Hoy vi a Toby, le hice acupuntura y láser` | Nueva propuesta con dos líneas ($165.00) y botones |
| 6 | Pulsa **✅ Aprobar** | Mensaje de factura creada, con su número. Un segundo clic no la duplica |
| 7 | `¿Cuál fue la última factura de Toby?` | La factura de hoy |

**Importante:**
- En modo demostración las facturas viven **en memoria**. No se registran en QuickBooks ni en ningún sistema real.
- Al reiniciar el bot, los datos de la clínica vuelven al estado inicial ficticio. La cola de propuestas y la auditoría sí se conservan en `datos/estado.sqlite3`.
- La fecha «hoy» del bot es la fecha real del equipo. El evaluador usa una fecha fija (2026-12-04).

Sin Telegram, los mismos mensajes funcionan en la terminal con `python scripts\consola.py` (comandos `/ok <id>`, `/no <id>`, `/pendientes`, `/salir`). Para una prueba sin Gemini ni Telegram: `python scripts\demo_sin_servicios.py` → «Resultado: 10/10».

---

## H. Solución de problemas

| # | Síntoma | Causa probable | Solución |
|---|---|---|---|
| H.1 | `telegram_preparar.py` dice «Telegram rechazó el token» o el bot falla con `InvalidToken` | Token mal copiado (espacios, comillas, incompleto) o revocado | Vuelve a copiarlo de BotFather. Si lo expusiste, `/revoke` en BotFather y usa el nuevo |
| H.2 | El script dice «El token es del bot @X, no de @…» | `TELEGRAM_BOT_USERNAME` no coincide con el bot del token | Corrige el username o el token en `.env` (F.8) |
| H.3 | El bot responde «Este asistente es privado» o «Tu ID de Telegram es …» | Tu ID no está en `TELEGRAM_USUARIOS_PERMITIDOS` | Pon el número exacto (sin espacios raros) y **reinicia** el bot |
| H.4 | El bot responde «solo atiende chats privados» | Le escribiste en un grupo | Escríbele en el chat privado del bot |
| H.5 | El bot no responde nada | El bot no está corriendo, escribes a otro bot o Gemini falló | Revisa la terminal: debe decir «Bot en marcha». Comprueba el username |
| H.6 | `Conflict: terminated by other getUpdates request` | El mismo token se está leyendo en otra terminal u otra PC, o `--obtener-id` corre mientras el bot está activo | Detén la otra instancia (Ctrl+C) y espera unos segundos. Un token, un programa |
| H.7 | Error `429`, `RESOURCE_EXHAUSTED` o «quota» | Cuota de Gemini agotada | Espera a que se renueve o revisa tu cuota en AI Studio. No compartas claves para «sumar» cuota |
| H.8 | `404`, `NOT_FOUND` o «model not found» | El modelo no existe para tu cuenta | Verifica el nombre (sección E) y ajusta `MODELO` |
| H.9 | Aviso «No se encontró la zona horaria America/New_York» | Falta el paquete `tzdata` (Windows no trae la base de zonas horarias) | `tzdata` ya está en `requirements.txt`: con el entorno activado, `pip install -r requirements.txt`. Mientras falte, el programa usa la fecha local del equipo |
| H.10 | `ModuleNotFoundError: No module named 'vetagent'` (o `telegram`, `langchain`…) | Entorno sin activar, o faltó `pip install -e .` | Activa `.venv` y repite `pip install -r requirements.txt` y `pip install -e .` |
| H.11 | `py` no se reconoce, o se usa otra versión de Python | Python no está en el PATH | Reinstala Python con «Add to PATH», o usa la ruta completa de `python.exe` |
| H.12 | `Activate.ps1 no se puede cargar` | Política de ejecución de PowerShell | `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` (solo esa ventana) |
| H.13 | VS Code usa otro Python (las importaciones salen en rojo) | Intérprete equivocado | `Ctrl+Shift+P` → Python: Select Interpreter → `.venv` |
| H.14 | Caracteres raros o `UnicodeEncodeError` en la terminal | La consola de Windows usa cp1252 | `$env:PYTHONIOENCODING = "utf-8"` |
| H.15 | «Faltan variables en .env: …» | Variable obligatoria vacía | Complétala. El mensaje dice el nombre, nunca el valor |
| H.16 | «QBO_CONSULTAS_HABILITADAS=1, pero …» al arrancar | Faltan claves de Intuit o `.qbo_tokens.json` | Completa `QBO_CLIENT_ID` / `QBO_CLIENT_SECRET` y corre `python scripts\qbo_autorizar.py`, o pon `QBO_CONSULTAS_HABILITADAS=0` |
| H.17 | El bot dice que la autorización de QuickBooks expiró o fue revocada | El refresh token venció (Intuit: unos 100 días sin uso) o se revocó | `python scripts\qbo_autorizar.py` y reinicia el bot |
| H.18 | `redirect_uri` inválido al autorizar | `QBO_REDIRECT_URI` no coincide con el registrado en la app de Intuit | Deben ser idénticos (puerto y ruta incluidos) |
| H.19 | «MODO=supabase: SUPABASE_KEY es una clave PUBLICABLE / anon» | Copiaste la clave pública | Usa la **secret key** (`sb_secret_…`) o la service_role (I.2.3) |
| H.20 | «no se pudo leer la tabla duenos» | URL o clave incorrectas, sin internet o no se ejecutó `esquema.sql` | Revisa I.2 y corre `python scripts\supabase_verificar.py --conectar` |
| H.21 | «los dueños con id […] no coinciden con los de la demostración» | En tu Supabase hay otras personas con los ids 1–6 | Siembra con `--solo-supabase` o usa ids nuevos (7 en adelante) para tus datos |
| H.22 | «MODO='…' no existe» | `MODO` mal escrito | `demo`, `supabase` o `real` |
| H.23 | «permiso denegado (42501)» / `permission denied` | No se ejecutó la migración 001 (el proyecto no concede permisos automáticamente) | Ejecuta `supabase/migraciones/001_seguridad_e_indices.sql` y luego `supabase/verificar_seguridad.sql` |

---

## I. Integraciones

### I.1 Consultas de QuickBooks Sandbox (opcional, solo lectura)

Sirven para preguntar al bot por las facturas del **sandbox de QuickBooks**, la empresa de prueba de Intuit, sin salir del modo demo. Cada integrante usa **su propia** app de Intuit y sus propios tokens.

1. En https://developer.intuit.com crea una app (QuickBooks Online and Payments) y abre **Keys & credentials → Development**.
2. Copia `Client ID` y `Client Secret` en `QBO_CLIENT_ID` y `QBO_CLIENT_SECRET` de tu `.env`.
3. En la misma página, agrega un **Redirect URI**, por ejemplo `http://localhost:8765/callback`, y pon exactamente el mismo valor en `QBO_REDIRECT_URI`.
4. Autoriza una vez (abre el navegador y eliges la empresa de sandbox):
   ```powershell
   python scripts\qbo_autorizar.py
   ```
   El script no imprime la URL de autorización. Si el navegador no se abre, corre `python scripts\qbo_autorizar.py --mostrar-url` y no compartas ese enlace.
   Se crea `.qbo_tokens.json`, que Git ignora y **nunca se comparte**. Los tokens se renuevan solos al usarse.
5. En `.env`: `QBO_CONSULTAS_HABILITADAS=1`. Deja `MODO=demo`.
6. Reinicia el bot y escribe: «Consulta las facturas pendientes de QuickBooks».

El bot responde con número (`QBO-…`), cliente, fecha, total, saldo y estado, y aclara que los datos vienen de QuickBooks Sandbox. **Solo lee:** no puede crear, cobrar, enviar ni modificar nada en QuickBooks. Si la autorización expira, dice que hay que volver a correr `qbo_autorizar.py`.

### I.2 Supabase con `MODO=supabase` (híbrido; validado en el entorno real el 2026-12-10)

En `MODO=supabase`, los **dueños, mascotas, documentos PDF y correos de clientes** viven en **tu** proyecto de Supabase y sobreviven a reinicios. Las **facturas y pagos** siguen en la contabilidad de **demostración** (nunca QuickBooks), y los correos salientes van a `salida_correos/` (nunca SMTP). Cada integrante usa **su propio** proyecto: la clave da acceso total a la base.

**1. Crear el proyecto** (portal oficial https://supabase.com, plan gratuito)
1. **Sign in** (puede ser con GitHub) → **New project**.
2. Elige tu organización, un nombre (p. ej. `truebalance-sara`), una **Database password** fuerte (guárdala en tu gestor de contraseñas; la aplicación no la usa) y una **región** cercana. Plan **Free**.
3. Si el asistente ofrece opciones de seguridad, deja activada la **Data API** (la usa la biblioteca `supabase`), activa **RLS automático** y deja **desactivada** la *concesión automática de permisos a tablas nuevas* (los permisos los da la migración 001, solo los necesarios). Espera a que el proyecto esté listo.

**2. Crear las tablas y el bucket** (Supabase → **SQL Editor** → *New query*, pegar el archivo completo → **Run**, en este orden)
1. `supabase/esquema.sql`: dueños, mascotas, documentos, correos y el bucket privado `documentos` (solo PDF, 10 MB). No da permisos.
2. **Hoy no**: `supabase/esquema_persistencia.sql` solo hace falta con `PERSISTENCIA=supabase`; empezamos con `PERSISTENCIA=sqlite`. Si algún día se ejecuta, repite después los pasos 3 y 4.
3. `supabase/migraciones/001_seguridad_e_indices.sql` (**obligatoria**): índices y restricciones; da a `service_role` (la clave del bot) **solo** los permisos que usa el código; quita todo a `anon` y `authenticated`; deja el bucket privado, solo PDF y 10 MB. Sin ella, el bot recibe «42501: permission denied».
4. `supabase/verificar_seguridad.sql` (solo lectura): muestra una fila por comprobación. **Todas** deben salir ✅ (los ❌ aparecen primero). Comprueba RLS, que `anon` y `authenticated` no tengan permisos, que `service_role` tenga los necesarios y ningún permiso de borrar, y que el bucket sea privado, solo PDF y de 10 MB.
5. **Storage**: comprueba que el bucket `documentos` aparece y **no** es público.

Ningún script borra tablas ni datos. Repetir los archivos SQL no duplica nada.

**3. Copiar las credenciales a tu `.env`**
- **Project URL** (Project Settings → *Data API*, o el botón *Connect*) → `SUPABASE_URL=https://<tu-proyecto>.supabase.co`.
- **Clave de servidor** (Project Settings → *API Keys*): la **secret key** (`sb_secret_…`). En proyectos con claves antiguas, la **service_role** (pestaña *Legacy*). **No** uses la *publishable* ni la *anon*: el bot las rechaza, porque con RLS verían tablas vacías.
- `SUPABASE_BUCKET=documentos`.

**4. Verificar sin escribir nada**
```powershell
python scripts\supabase_verificar.py             # local: tipo de clave y formato de la URL, sin mostrarlas
python scripts\supabase_verificar.py --conectar  # solo lectura: tablas, bucket privado e identidad con la demo
```

**5. Sembrar los datos ficticios** (esto **escribe** en tu Supabase; hazlo solo cuando el equipo lo acuerde)
```powershell
python scripts\sembrar.py --solo-supabase        # NO escribe: muestra el destino enmascarado (abcd…wxyz) y la frase exacta
python scripts\sembrar.py --solo-supabase --confirmar CARGAR-FICTICIOS-wxyz   # (tus 4 últimos) 6 dueños, 7 mascotas, 3 correos, 7 PDF
python scripts\supabase_verificar.py --conectar  # ahora: 6 / 7 / 7 / 3 filas e «identidad con la demo: coincide»
python scripts\supabase_documentos.py            # solo lectura: 7 filas, 7 PDF, sin duplicados ni huérfanos
```
> **`sembrar.py` solo escribe con una opción explícita** (corregido el 2026-12-10):
> - Sin argumentos, o con `-h` / `--help`: solo muestra la ayuda. No lee `.env`, no conecta y no escribe.
> - `--solo-supabase`: escribe solo en Supabase y nunca crea el cliente de QuickBooks.
>   - Exige `MODO=supabase` y una URL `https://<proyecto>.supabase.co`.
>   - Sin `--confirmar`, solo muestra el destino **enmascarado** y la frase `CARGAR-FICTICIOS-<últimos 4>`.
>   - Antes de escribir, comprueba con lecturas que los dueños 1–6 no sean otras personas y que el bucket sea privado.
>   - Los PDF nunca se sobrescriben (`upsert=false`). Si un archivo idéntico ya estaba en Storage sin fila, solo se registra; si es distinto, se avisa del conflicto y no se toca. Nada se borra.
> - `--quickbooks-sandbox --confirmar ESCRIBIR-EN-QUICKBOOKS-SANDBOX`: carga completa. **Escribe en QuickBooks Sandbox** (productos, clientes, facturas y pagos) y en Supabase. Exige `MODO=real`, la frase exacta y la configuración completa. Úsala solo con autorización del equipo; con `MODO=supabase` se rechaza.
> - Cualquier otro argumento, abreviatura o combinación se rechaza (código 2) **antes** de leer `.env` o conectar.
>
> Antes de esta corrección, `python scripts\sembrar.py --help` **ejecutaba la carga completa**. Si alguien lo corrió con una versión anterior, puede haber datos ficticios en su QuickBooks Sandbox y Supabase. No son datos reales y no se duplican, pero conviene saberlo.

**6. Usarlo:** en `.env`, `MODO=supabase` (deja `PERSISTENCIA=sqlite`) y `python -m vetagent.bot`. Si falta algo, la clave es pública o los dueños de Supabase no coinciden con los de la demo, el bot **no arranca** y dice por qué, sin mostrar valores. Para volver atrás: `MODO=demo`.

### I.3 Pendientes

Las escrituras en QuickBooks (`MODO=real`) y SMTP tienen código preparado, pero **no se han verificado con servicios reales**. Supabase (`MODO=supabase`) sí se validó: 9/9 pruebas reales, ver [`REGISTRO_PRUEBAS_FUNCIONALES.md`](REGISTRO_PRUEBAS_FUNCIONALES.md). Para configurar cada integración, consulta [`GUIA_CONFIGURACION_INTEGRACIONES.md`](GUIA_CONFIGURACION_INTEGRACIONES.md); para el uso diario, [`MANUAL_USUARIO.md`](MANUAL_USUARIO.md). No cambies `MODO=real` ni `ENVIAR_CORREOS=1` sin acordarlo con el equipo. El estado completo está en [`ESTADO_INTEGRACIONES.md`](ESTADO_INTEGRACIONES.md) y las decisiones pendientes en [`PENDIENTES_INTEGRACION.md`](PENDIENTES_INTEGRACION.md).

## J. Antes de hacer commit

```powershell
git status                     # .env, datos/ y salida_correos/ NO deben aparecer
git check-ignore -v .env       # debe indicar la regla de .gitignore que lo excluye
```

Si una clave llega a GitHub por error, **revócala de inmediato** (BotFather `/revoke`, AI Studio) y avisa al equipo. Borrarla del repositorio no basta.
