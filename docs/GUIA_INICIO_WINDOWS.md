# Guía de inicio en Windows — TrueBalance

> **Documento histórico** (2026-12-09). Para instalar usa [`GUIA_INSTALACION_EQUIPO.md`](GUIA_INSTALACION_EQUIPO.md); para configurar integraciones, [`GUIA_CONFIGURACION_INTEGRACIONES.md`](GUIA_CONFIGURACION_INTEGRACIONES.md). Las secciones 5 y 6 describen una configuración anterior a `MODO=supabase`.

Para: Fabián · Sara · Roger. Copia de trabajo del grupo (sin commits ni push).
Fecha: 2026-12-09. Todos los comandos son de **PowerShell** y usan las rutas reales del proyecto.

> Nunca escribas credenciales en este ni en ningún otro documento, en el código o en un commit. Van solo en el archivo `.env` local, que git ignora.

---

## 1. Abrir el proyecto y elegir el entorno virtual

El entorno aislado del proyecto es `<entorno-virtual>` (Python 3.13). Ya tiene instaladas las dependencias de `requirements.txt` y el paquete `vetagent` en modo editable, apuntando a esta copia.

```powershell
cd <proyecto>
$py = "<entorno-virtual>\Scripts\python.exe"
$env:PYTHONIOENCODING = "utf-8"          # para que la consola de Windows muestre ✅, ❌ y tildes
& $py --version                          # Python 3.13.x
```

**Opcional: activar el entorno** (así `python` apunta a él):

```powershell
& <entorno-virtual>\Scripts\Activate.ps1
# Si PowerShell lo bloquea por la política de ejecución, solo para esta ventana:
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

**En VS Code:** `Ctrl+Shift+P` → «Python: Select Interpreter» → «Enter interpreter path…» → `<entorno-virtual>\Scripts\python.exe`.

No instales paquetes fuera de este entorno. Si hiciera falta reinstalar: `& $py -m pip install -r requirements.txt` y `& $py -m pip install -e .`.

---

## 2. Pruebas locales (sin internet ni credenciales)

```powershell
& $py -m pytest -q                                   # esperado: 189 passed
& $py -m pytest -q tests\test_c3_pago_y_envio.py     # solo un archivo
& $py evals\evaluar_simulado.py                      # 95 casos: 91 simulados pasan, 4 no simulables
& $py scripts\demo_sin_servicios.py                  # 10 escenarios: «Resultado: 10/10»
& $py scripts\demo_sin_servicios.py 7 8 10           # algunos
```

Nada de esto llama a Gemini, Telegram, QuickBooks, Supabase ni SMTP. El evaluador simulado deja su tabla en `evals\resultados\` (fuera de git).

---

## 3. El agente en modo demo

El modo demo (`MODO=demo`) usa los datos inventados de `src\vetagent\semilla.py` en memoria: **no necesita QuickBooks ni Supabase**. Los correos no salen: se guardan como archivos en `salida_correos\`. Sí necesita **Gemini** (el modelo), así que requiere `GOOGLE_API_KEY`.

```powershell
Copy-Item .env.example .env              # una sola vez; luego edita .env con el Bloc de notas
notepad .env
```

En `.env`, para la demo local:

| Variable | Valor para la demo | Nota |
|---|---|---|
| `MODO` | `demo` | |
| `GOOGLE_API_KEY` | tu clave de https://aistudio.google.com/apikey | **Secreta.** Consume cuota gratuita |
| `PERSISTENCIA` | `sqlite` | Las propuestas sobreviven a un reinicio (`datos\estado.sqlite3`, fuera de git) |
| `URGENTE_REQUIERE_APROBACION` | `1` | Política de la copia de demostración (ver §8) |
| `ENVIAR_CORREOS` | `0` | Ningún correo sale |

**Consola** (sin Telegram):

```powershell
& $py scripts\consola.py
# Comandos: /ok <id> · /no <id> · /pendientes · /correos · /sihecha <id> · /nohecha <id> · /salir
```

Si falta una variable, el programa se detiene y dice **cuál** falta (nunca muestra valores).

---

## 4. Configurar Gemini y Telegram (cuando se autorice la prueba real)

1. **Gemini:** crear la clave en AI Studio y ponerla en `GOOGLE_API_KEY`. `MODELO` ya trae `google_genai:gemini-3.5-flash-lite`.
2. **Telegram:** en Telegram, hablar con `@BotFather` → `/newbot` → copiar el token en `TELEGRAM_BOT_TOKEN`.
3. Arrancar el bot con `TELEGRAM_USUARIOS_PERMITIDOS` vacío, escribirle `/start` **en un chat privado**: responde con tu ID. Ponerlo en `.env` (varios separados por coma) y reiniciar.
4. Arrancar:

```powershell
& $py -m vetagent.bot                    # Ctrl+C para detenerlo
```

El bot **solo atiende chats privados** con personas de la lista. En un grupo no muestra nada, ni siquiera a una persona autorizada.

---

## 5. Configurar QuickBooks Sandbox (`MODO=real`)

Solo el **sandbox** (`sandbox-quickbooks.api.intuit.com`); el código no tiene URL de producción.

1. En https://developer.intuit.com crear una app y copiar las claves de **Development** en `QBO_CLIENT_ID` y `QBO_CLIENT_SECRET`.
2. En la app de Intuit, registrar el Redirect URI `http://localhost:3000/quickbooks/callback` (el de `QBO_REDIRECT_URI`).
3. Autorizar el sandbox (abre el navegador y guarda `.qbo_tokens.json`, fuera de git):

```powershell
& $py scripts\qbo_autorizar.py
```

4. Sembrar los datos inventados (QuickBooks y Supabase; se puede repetir sin duplicar). Exige `MODO=real` y la confirmación explícita. Sin opciones, el script solo muestra la ayuda:

```powershell
& $py scripts\sembrar.py --quickbooks-sandbox --confirmar ESCRIBIR-EN-QUICKBOOKS-SANDBOX
```

> Pendiente de autorización y credenciales: ninguno de estos pasos se ha ejecutado todavía.

---

## 6. Configurar Supabase (`MODO=real` y/o `PERSISTENCIA=supabase`)

1. Crear un proyecto en https://supabase.com (plan gratuito).
2. SQL Editor → pegar y ejecutar `supabase\esquema.sql` (datos del negocio).
3. Solo si se usará `PERSISTENCIA=supabase`: ejecutar también `supabase\esquema_persistencia.sql` (cola de aprobaciones y auditoría). **Es una propuesta: Fabián debe aprobarla antes.**
4. Project Settings → API: copiar `Project URL` en `SUPABASE_URL` y la clave **service_role** en `SUPABASE_KEY` (da acceso total: no compartirla, límite L-8).

Para la demo recomendamos `PERSISTENCIA=sqlite`, aunque `MODO=real`. El adaptador de Supabase para la cola está **preparado, pero no validado** con un Supabase real.

---

## 7. Proteger las credenciales

- Viven **solo** en `.env` y `.qbo_tokens.json`. Ambos están en `.gitignore`; antes de cualquier commit, revisa `git status`.
- No las pegues en chats, documentos, capturas de pantalla ni en el código.
- `repr(Config)` no muestra secretos, y el bot instala un filtro que reemplaza por `***` cualquier secreto configurado que aparezca en un registro.
- El token de Telegram va en la URL de la API: el registro de `httpx` está en nivel WARNING para no mostrarla.
- Si una clave se filtra: revócala en el servicio (BotFather `/revoke`, AI Studio, Supabase, Intuit) y crea una nueva.
- Usa siempre `ENVIAR_CORREOS=0` salvo en la prueba SMTP autorizada. Con `1`, **todo** correo va a `CORREO_PRUEBA`.

---

## 8. Opciones de seguridad configurables

| Variable | Copia de demostración | Original de Fabián | Qué cambia |
|---|---|---|---|
| `URGENTE_REQUIERE_APROBACION` | `1` | `0` | Con 1, la alerta 🚨 a la Dra. sale en el acto, pero el cambio de estado del correo a «urgente» espera ✅ |
| `PERSISTENCIA` | `sqlite` | (no existía: RAM) | Dónde viven las propuestas, la auditoría y los PDF pendientes |
| `PROPUESTA_VIGENCIA_HORAS` | `24` | (sin vencimiento) | Tiempo durante el que una propuesta sigue aprobable |
| `PDF_MAX_MB` | `10` | (sin límite) | Tamaño máximo de PDF que acepta el bot |

Para volver al comportamiento original de `marcar_urgente`: `URGENTE_REQUIERE_APROBACION=0`.

---

## 9. Escenarios de demostración

Ver [`GUIA_DEMOSTRACION.md`](GUIA_DEMOSTRACION.md). Parte A (local, 10 escenarios): `& $py scripts\demo_sin_servicios.py`. Parte B (en vivo): [`PRUEBAS_INTEGRACION_PENDIENTES.md`](PRUEBAS_INTEGRACION_PENDIENTES.md).

## 10. Problemas frecuentes

| Síntoma | Causa | Solución |
|---|---|---|
| `UnicodeEncodeError … cp1252` | Consola de Windows | `$env:PYTHONIOENCODING = "utf-8"` |
| `✖ Faltan variables en .env: GOOGLE_API_KEY…` | Falta la credencial | Completar `.env` (§3–§6) o usar la demo sin servicios |
| `No module named vetagent` | Otro intérprete | Usar `$py` o seleccionar el entorno en VS Code (§1) |
| El bot no responde en un grupo | Comportamiento esperado | Escribirle en privado |
| `Falta autorizar el sandbox` | No existe `.qbo_tokens.json` | `& $py scripts\qbo_autorizar.py` |
| `database is locked` | Dos bots con el mismo `datos\estado.sqlite3` | Dejar un solo bot en marcha (Telegram tampoco permite dos con el mismo token) |
